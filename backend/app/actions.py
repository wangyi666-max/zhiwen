"""Write-operation Action Gateway: request -> approve -> execute -> rollback with audit.

Actions are configured per business pack under routing.actions. The search/ask
engine and MCP never execute actions; only this gateway can, and every state
transition is persisted and audited.
"""
from __future__ import annotations

import json
import uuid
from typing import Any

import httpx

from . import appdb, config, tenant as tenant_mod
from .pack import PackConfig

def _is_admin(role_id: str) -> bool:
    return role_id in set(config.AUTH_ADMIN_ROLES)


def _catalog(pack: PackConfig) -> list[dict[str, Any]]:
    raw = (pack.routing or {}).get("actions") or []
    out: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        out.append({
            "name": item["name"],
            "title": item.get("title") or item["name"],
            "description": item.get("description", ""),
            "risk": item.get("risk", "medium"),
            "approval_required": bool(item.get("approval_required", True)),
            "roles": item.get("roles") or [],
            "params": item.get("params") or [],
            "enabled": bool(item.get("enabled", True)),
        })
    return out


def list_catalog(pack: PackConfig) -> list[dict[str, Any]]:
    return _catalog(pack)


def get_action(pack: PackConfig, name: str) -> dict[str, Any]:
    raw = (pack.routing or {}).get("actions") or []
    for item in raw:
        if isinstance(item, dict) and item.get("name") == name:
            return item
    raise KeyError(f"未配置写操作：{name}")


def _validate_params(action: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(params, dict):
        raise ValueError("params 必须是对象")
    schema = action.get("params") or []
    allowed = {p.get("name") for p in schema if p.get("name")}
    if allowed:
        unknown = [k for k in params if k not in allowed]
        if unknown:
            raise ValueError(f"存在未定义参数：{', '.join(unknown)}")
    out: dict[str, Any] = {}
    for p in schema:
        name = p.get("name")
        if not name:
            continue
        value = params.get(name)
        if value in (None, ""):
            if p.get("required"):
                raise ValueError(f"缺少必填参数：{name}")
            continue
        typ = p.get("type", "string")
        if typ == "number":
            try:
                value = float(value) if not isinstance(value, (int, float)) else value
            except (TypeError, ValueError):
                raise ValueError(f"参数 {name} 必须是数字")
        elif typ == "boolean":
            if isinstance(value, str):
                value = value.lower() in ("1", "true", "yes", "on")
            else:
                value = bool(value)
        elif typ == "string":
            value = str(value)
            max_len = int(p.get("max_length") or 2000)
            if len(value) > max_len:
                raise ValueError(f"参数 {name} 超过最大长度 {max_len}")
        out[name] = value
    return out


def _audit(action_name: str, request_id: str, status: str, role_id: str, detail: dict[str, Any]) -> None:
    with appdb.db() as conn:
        conn.execute(
            "INSERT INTO audit_logs(created_at, session_id, message_id, question, path, engine, sql, status, row_count, elapsed_ms, confidence, role_id, error, trace, tenant_id) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                appdb.now_iso(), "", request_id, f"action:{action_name}", "action", "action-gateway", "", status, 0, 0, 1.0,
                role_id, "", json.dumps(detail, ensure_ascii=False), tenant_mod.current_tenant(),
            ),
        )


def _row(conn, request_id: str, tid: str):
    return conn.execute("SELECT * FROM action_requests WHERE id = ? AND tenant_id = ?", (request_id, tid)).fetchone()


def _parse(row) -> dict[str, Any]:
    d = dict(row)
    for key, default in (("params_json", {}), ("result_json", {}), ("rollback_json", {})):
        d[key.replace("_json", "")] = appdb.json_loads(d.pop(key), default)
    return d


def list_requests(status: str | None = None, tenant_id: str | None = None) -> list[dict[str, Any]]:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    sql = "SELECT * FROM action_requests WHERE tenant_id = ?"
    args: list[Any] = [tid]
    if status:
        sql += " AND status = ?"
        args.append(status)
    sql += " ORDER BY created_at DESC LIMIT 200"
    with appdb.db() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [_parse(r) for r in rows]


def get_request(request_id: str, tenant_id: str | None = None) -> dict[str, Any]:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    with appdb.db() as conn:
        row = _row(conn, request_id, tid)
    if not row:
        raise KeyError("写操作申请不存在")
    return _parse(row)


def request_action(pack: PackConfig, name: str, params: dict[str, Any], reason: str, requester: str, role_id: str) -> dict[str, Any]:
    action = get_action(pack, name)
    if not action.get("enabled", True):
        raise ValueError("该写操作已停用")
    allowed_roles = action.get("roles") or []
    if allowed_roles and role_id not in allowed_roles:
        raise PermissionError(f"当前角色无权申请该操作：{role_id}")
    clean = _validate_params(action, params or {})
    rid = f"act-{uuid.uuid4().hex[:12]}"
    now = appdb.now_iso()
    tid = tenant_mod.current_tenant()
    with appdb.db() as conn:
        conn.execute(
            "INSERT INTO action_requests(id, tenant_id, action_name, pack_id, title, params_json, reason, requester, role_id, status, created_at, updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (rid, tid, name, pack.id, action.get("title") or name, json.dumps(clean, ensure_ascii=False), reason or "", requester or "", role_id or "", "pending", now, now),
        )
    _audit(name, rid, "pending", role_id, {"params": clean, "reason": reason, "requester": requester})
    return get_request(rid, tid)


def approve_request(request_id: str, approve: bool, approver: str, role_id: str, comment: str = "") -> dict[str, Any]:
    if not _is_admin(role_id):
        raise PermissionError(f"仅管理员可审批写操作：{role_id}")
    tid = tenant_mod.current_tenant()
    now = appdb.now_iso()
    with appdb.db() as conn:
        row = _row(conn, request_id, tid)
        if not row:
            raise KeyError("写操作申请不存在")
        if row["status"] != "pending":
            raise ValueError(f"当前状态不可审批：{row['status']}")
        status = "approved" if approve else "rejected"
        conn.execute(
            "UPDATE action_requests SET status = ?, approver = ?, comment = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (status, approver or "", comment or "", now, request_id, tid),
        )
    _audit(row["action_name"], request_id, status, role_id, {"approver": approver, "comment": comment})
    return get_request(request_id, tid)


def _run_handler(action: dict[str, Any], params: dict[str, Any], request_id: str, requester: str) -> dict[str, Any]:
    handler = str(action.get("handler") or "")
    if handler.startswith("mock://"):
        kind = handler[len("mock://"):].split("?", 1)[0]
        if kind == "notify_enterprise":
            return {"ok": True, "channel": "enterprise-notice", "message_id": f"msg-{uuid.uuid4().hex[:10]}", "delivered_to": params.get("enterprise"), "content": params.get("message", "")}
        if kind == "create_followup_task":
            return {"ok": True, "task_id": f"task-{uuid.uuid4().hex[:10]}", "status": "open", "enterprise": params.get("enterprise"), "title": params.get("title", "")}
        return {"ok": False, "error": f"未实现写操作处理器：{kind}"}
    if handler.startswith("http://") or handler.startswith("https://"):
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(
                    handler,
                    json={"action": action.get("name"), "params": params, "request_id": request_id, "requester": requester, "tenant_id": tenant_mod.current_tenant()},
                    headers={"X-Idempotency-Key": request_id, "X-Zhiwen-Action": str(action.get("name"))},
                )
                resp.raise_for_status()
                data = resp.json() if resp.content else {}
            return {"ok": True, "status_code": resp.status_code, "data": data}
        except Exception as exc:
            return {"ok": False, "error": f"写操作接口调用失败：{exc}"}
    return {"ok": False, "error": "未配置写操作处理器"}


def execute_request(request_id: str, role_id: str) -> dict[str, Any]:
    if not _is_admin(role_id):
        raise PermissionError(f"仅管理员可执行写操作：{role_id}")
    tid = tenant_mod.current_tenant()
    with appdb.db() as conn:
        row = _row(conn, request_id, tid)
    if not row:
        raise KeyError("写操作申请不存在")
    if row["status"] == "executed":
        return _parse(row)
    if row["status"] != "approved":
        raise ValueError(f"当前状态不可执行：{row['status']}")
    from . import pack as pack_mod

    pack_id = row["pack_id"] if "pack_id" in row.keys() and row["pack_id"] else pack_mod.active_pack_id(tid)
    pack = pack_mod.load_pack(pack_id, tenant_id=tid)
    action = get_action(pack, row["action_name"])
    params = appdb.json_loads(row["params_json"], {})
    result = _run_handler(action, params, request_id, row["requester"])
    now = appdb.now_iso()
    status = "executed" if result.get("ok") else "failed"
    with appdb.db() as conn:
        conn.execute(
            "UPDATE action_requests SET status = ?, result_json = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (status, json.dumps(result, ensure_ascii=False), now, request_id, tid),
        )
    _audit(row["action_name"], request_id, status, role_id, {"result": result})
    return get_request(request_id, tid)


def rollback_request(request_id: str, role_id: str) -> dict[str, Any]:
    if not _is_admin(role_id):
        raise PermissionError(f"仅管理员可回滚写操作：{role_id}")
    tid = tenant_mod.current_tenant()
    with appdb.db() as conn:
        row = _row(conn, request_id, tid)
    if not row:
        raise KeyError("写操作申请不存在")
    if row["status"] != "executed":
        raise ValueError(f"当前状态不可回滚：{row['status']}")
    from . import pack as pack_mod

    pack_id = row["pack_id"] if "pack_id" in row.keys() and row["pack_id"] else pack_mod.active_pack_id(tid)
    pack = pack_mod.load_pack(pack_id, tenant_id=tid)
    try:
        action = get_action(pack, row["action_name"])
    except KeyError:
        action = {}
    result = appdb.json_loads(row["result_json"], {})
    rollback_url = action.get("rollback_url")
    if rollback_url:
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.post(rollback_url, json={"request_id": request_id, "result": result, "params": appdb.json_loads(row["params_json"], {})}, headers={"X-Idempotency-Key": f"rb-{request_id}"})
                resp.raise_for_status()
                rb = {"ok": True, "rolled_back": True, "status_code": resp.status_code, "data": resp.json() if resp.content else {}}
        except Exception as exc:
            rb = {"ok": False, "rolled_back": False, "error": str(exc)}
    else:
        rb = {"ok": True, "rolled_back": True, "note": "已记录回滚审计；外部系统无回滚端点"}
    now = appdb.now_iso()
    status = "rolled_back" if rb.get("ok") else "executed"
    with appdb.db() as conn:
        conn.execute(
            "UPDATE action_requests SET status = ?, rollback_json = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
            (status, json.dumps(rb, ensure_ascii=False), now, request_id, tid),
        )
    _audit(row["action_name"], request_id, status, role_id, {"rollback": rb})
    return get_request(request_id, tid)
