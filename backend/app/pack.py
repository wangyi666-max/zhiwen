from __future__ import annotations

import json
import uuid
from typing import Any

from . import appdb, tenant as tenant_mod

DEFAULT_ROUTING = {
    "thresholds": {"route": 0.72, "clarify": 0.40},
    "weights": {"alias": 1.0, "rule": 1.0, "example": 0.75, "faq": 0.9, "llm": 1.0},
    "use_llm_when_low_confidence": True,
    "llm_insight": False,
    "path_priority": ["api", "faq", "metric", "example", "llm_sql"],
    "rules": [],
}


class PackConfig:
    def __init__(self, data: dict[str, Any]):
        self.id: str = data["id"]
        self.name: str = data["name"]
        self.version: str = data.get("version", "1.0.0")
        self.description: str = data.get("description", "")
        self.datasource_id: str = data["datasource_id"]
        self.is_builtin: bool = bool(data.get("is_builtin", False))
        self.metrics: list[dict] = data.get("metrics", [])
        self.dimensions: list[dict] = data.get("dimensions", [])
        self.joins: list[dict] = data.get("joins", [])
        self.terms: list[dict] = data.get("terms", [])
        self.tables: list[dict] = data.get("tables", [])
        self.columns: list[dict] = data.get("columns", [])
        self.examples: list[dict] = data.get("examples", [])
        self.apis: list[dict] = data.get("apis", [])
        self.faqs: list[dict] = data.get("faqs", [])
        self.roles: list[dict] = data.get("roles", [])
        routing = dict(DEFAULT_ROUTING)
        routing.update(data.get("routing") or {})
        for key in ("thresholds", "weights"):
            merged = dict(DEFAULT_ROUTING[key])
            merged.update(routing.get(key) or {})
            routing[key] = merged
        self.routing: dict = routing

    # ---- lookup helpers ----
    def metric(self, name: str) -> dict | None:
        return next((m for m in self.metrics if m["name"] == name), None)

    def role(self, role_id: str | None, *, strict: bool = False) -> dict:
        if role_id:
            for r in self.roles:
                if r["id"] == role_id:
                    return r
            if strict:
                raise ValueError(f"未知角色：{role_id}")
        for r in self.roles:
            if r["id"] == "province":
                return r
        if self.roles:
            return self.roles[0]
        return {"id": "default", "name": "默认角色", "row_rules": [], "col_rules": []}

    def metric_by_base(self, base_table: str) -> list[dict]:
        return [m for m in self.metrics if m["base_table"] == base_table]

    def base_tables(self) -> list[str]:
        seen: list[str] = []
        for m in self.metrics:
            if m["base_table"] not in seen:
                seen.append(m["base_table"])
        return seen


def _pack_json_from_db(conn, pack_row) -> dict[str, Any]:
    pack_id = pack_row["id"]

    def q(sql: str, *args):
        return [dict(r) for r in conn.execute(sql, args).fetchall()]

    metrics = []
    for m in q("SELECT * FROM pack_metrics WHERE pack_id = ? ORDER BY sort_no, id", pack_id):
        metrics.append({
            "id": m["id"], "name": m["name"], "aliases": appdb.json_loads(m["aliases"], []),
            "description": m["description"], "expression": m["expression"], "base_table": m["base_table"],
            "format": m["format"], "unit": m["unit"], "sort_no": m["sort_no"],
        })
    dimensions = []
    for d in q("SELECT * FROM pack_dimensions WHERE pack_id = ? ORDER BY sort_no, id", pack_id):
        dimensions.append({
            "id": d["id"], "name": d["name"], "aliases": appdb.json_loads(d["aliases"], []),
            "column_ref": d["column_ref"], "kind": d["kind"],
            "values": appdb.json_loads(d["values_json"], []),
            "value_aliases": appdb.json_loads(d["value_aliases_json"], {}),
            "description": d["description"], "sort_no": d["sort_no"],
        })
    joins = []
    for j in q("SELECT * FROM pack_joins WHERE pack_id = ? ORDER BY sort_no, id", pack_id):
        joins.append({
            "id": j["id"], "alias": j["alias"], "table_name": j["table_name"], "join_type": j["join_type"],
            "on_clause": j["on_clause"], "base_tables": appdb.json_loads(j["base_tables"], []), "sort_no": j["sort_no"],
        })
    terms = []
    for t in q("SELECT * FROM pack_terms WHERE pack_id = ? ORDER BY sort_no, id", pack_id):
        terms.append({
            "id": t["id"], "name": t["name"], "aliases": appdb.json_loads(t["aliases"], []),
            "description": t["description"], "apply_kind": t["apply_kind"], "apply_value": t["apply_value"],
            "sort_no": t["sort_no"],
        })
    tables = [dict(t) for t in q("SELECT table_name, description, aliases FROM pack_tables WHERE pack_id = ? ORDER BY id", pack_id)]
    for t in tables:
        t["aliases"] = appdb.json_loads(t["aliases"], [])
    columns = []
    for c in q("SELECT table_name, column_name, description, aliases FROM pack_columns WHERE pack_id = ? ORDER BY id", pack_id):
        columns.append({"table_name": c["table_name"], "column_name": c["column_name"], "description": c["description"], "aliases": appdb.json_loads(c["aliases"], [])})
    examples = []
    for e in q("SELECT * FROM pack_examples WHERE pack_id = ? ORDER BY id", pack_id):
        examples.append({"id": e["id"], "question": e["question"], "sql": e["sql"], "path": e["path"], "verified": bool(e["verified"]), "source": e["source"], "created_at": e["created_at"]})
    apis = []
    for a in q("SELECT * FROM pack_apis WHERE pack_id = ? ORDER BY sort_no, id", pack_id):
        apis.append({
            "id": a["id"], "name": a["name"], "aliases": appdb.json_loads(a["aliases"], []),
            "description": a["description"], "method": a["method"], "url": a["url"],
            "params": appdb.json_loads(a["params_json"], []),
            "response_fields": appdb.json_loads(a["response_fields_json"], []),
            "deep_link_template": a["deep_link_template"], "enabled": bool(a["enabled"]), "sort_no": a["sort_no"],
        })
    faqs = []
    for f in q("SELECT * FROM pack_faqs WHERE pack_id = ? ORDER BY sort_no, id", pack_id):
        faqs.append({"id": f["id"], "question": f["question"], "answer": f["answer"], "aliases": appdb.json_loads(f["aliases"], []), "sort_no": f["sort_no"]})
    routing = {}
    rr = conn.execute("SELECT config_json FROM pack_routing WHERE pack_id = ?", (pack_id,)).fetchone()
    if rr:
        routing = appdb.json_loads(rr["config_json"], {})
    roles = []
    for r in q("SELECT * FROM pack_roles WHERE pack_id = ? ORDER BY sort_no, id", pack_id):
        rid = r["id"].split(":", 1)[1] if ":" in r["id"] else r["id"]
        roles.append({
            "id": rid, "name": r["name"], "description": r["description"],
            "row_rules": appdb.json_loads(r["row_rules_json"], []),
            "col_rules": appdb.json_loads(r["col_rules_json"], []), "sort_no": r["sort_no"],
        })
    return {
        "id": pack_id, "name": pack_row["name"], "version": pack_row["version"],
        "description": pack_row["description"], "datasource_id": pack_row["datasource_id"],
        "is_builtin": bool(pack_row["is_builtin"]),
        "tenant_id": pack_row["tenant_id"] if "tenant_id" in pack_row.keys() else "default",
        "metrics": metrics, "dimensions": dimensions, "joins": joins, "terms": terms,
        "tables": tables, "columns": columns, "examples": examples, "apis": apis,
        "faqs": faqs, "routing": routing, "roles": roles,
    }


def _builtin_pack_ids(conn, tenant_id: str = tenant_mod.DEFAULT_TENANT) -> list[str]:
    rows = conn.execute(
        "SELECT id FROM packs WHERE tenant_id = ? AND is_builtin = 1 ORDER BY created_at, id",
        (tenant_id,),
    ).fetchall()
    return [r["id"] for r in rows]


def _resolve_pack_row(conn, pack_id: str, tid: str):
    row = conn.execute("SELECT * FROM packs WHERE id = ? AND tenant_id = ?", (pack_id, tid)).fetchone()
    if not row and tid != tenant_mod.DEFAULT_TENANT:
        row = conn.execute("SELECT * FROM packs WHERE id = ? AND tenant_id = ?", (f"t-{tid}-{pack_id}", tid)).fetchone()
    return row


def load_pack(pack_id: str, tenant_id: str | None = None) -> PackConfig:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    with appdb.db() as conn:
        row = _resolve_pack_row(conn, pack_id, tid)
        if not row:
            raise KeyError(f"pack not found: {pack_id}")
        data = _pack_json_from_db(conn, row)
    return PackConfig(data)


def active_pack_id(tenant_id: str | None = None) -> str:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    pid = appdb.get_tenant_setting("active_pack_id", tenant_id=tid)
    if pid:
        with appdb.db() as conn:
            if conn.execute("SELECT 1 FROM packs WHERE id = ? AND tenant_id = ?", (pid, tid)).fetchone():
                return pid
    if tid != tenant_mod.DEFAULT_TENANT:
        ensure_tenant(tid)
        pid = appdb.get_tenant_setting("active_pack_id", tenant_id=tid)
        if pid:
            return pid
    with appdb.db() as conn:
        row = conn.execute("SELECT id FROM packs WHERE tenant_id = ? ORDER BY created_at LIMIT 1", (tid,)).fetchone()
    if not row:
        raise KeyError("no pack available")
    return row["id"]


def active_pack(tenant_id: str | None = None) -> PackConfig:
    return load_pack(active_pack_id(tenant_id), tenant_id=tenant_id)


def export_pack(pack_id: str, tenant_id: str | None = None) -> dict[str, Any]:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    with appdb.db() as conn:
        row = _resolve_pack_row(conn, pack_id, tid)
        if not row:
            raise KeyError(f"pack not found: {pack_id}")
        data = _pack_json_from_db(conn, row)
    data["meta"] = {"name": data["name"], "version": data["version"], "description": data["description"], "exported_from": "zhiwen"}
    return data


def ensure_tenant(tenant_id: str, name: str | None = None) -> None:
    tid = tenant_mod.normalize_tenant(tenant_id)
    if tid == tenant_mod.DEFAULT_TENANT:
        return
    with appdb.db() as conn:
        conn.execute("INSERT OR IGNORE INTO tenants(id, name, created_at) VALUES(?,?,?)", (tid, name or tid, appdb.now_iso()))
        existing = {r["id"] for r in conn.execute("SELECT id FROM packs WHERE tenant_id = ?", (tid,)).fetchall()}
        builtin_ids = _builtin_pack_ids(conn)
    for base in builtin_ids:
        clone = f"t-{tid}-{base}"
        if clone in existing:
            continue
        try:
            data = export_pack(base, tenant_id=tenant_mod.DEFAULT_TENANT)
        except KeyError:
            continue
        data["id"] = clone
        data["is_builtin"] = False
        insert_pack(data, pack_id=clone, tenant_id=tid)
        snapshot_pack(clone, f"租户 {tid} 初始化克隆", tenant_id=tid)
        with appdb.db() as conn:
            rows = conn.execute("SELECT * FROM eval_cases WHERE pack_id = ?", (base,)).fetchall()
            for r in rows:
                conn.execute("INSERT INTO eval_cases(pack_id, question, expected_sql, expected_path, category, difficulty, tenant_id) VALUES(?,?,?,?,?,?,?)", (clone, r["question"], r["expected_sql"], r["expected_path"], r["category"], r["difficulty"], tid))
        if base == "pack-demo":
            appdb.set_tenant_setting("active_pack_id", clone, tenant_id=tid)


def _strip_ids(items: list[dict], keep: tuple[str, ...] = ()) -> list[dict]:
    out = []
    for it in items or []:
        out.append({k: v for k, v in it.items() if k not in ("id", "created_at") or k in keep})
    return out


def insert_pack(data: dict[str, Any], pack_id: str | None = None, version: str | None = None, is_builtin: bool = False, tenant_id: str | None = None) -> str:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    meta = data.get("meta") or {}
    pack_id = pack_id or data.get("id") or f"pack-{uuid.uuid4().hex[:8]}"
    name = data.get("name") or meta.get("name") or "未命名配置包"
    version = version or data.get("version") or meta.get("version") or "1.0.0"
    description = data.get("description") if data.get("description") is not None else meta.get("description", "")
    datasource_id = data.get("datasource_id") or appdb.get_setting("demo_datasource_id") or "ds-demo"
    now = appdb.now_iso()
    with appdb.db() as conn:
        existing = conn.execute("SELECT id FROM packs WHERE id = ?", (pack_id,)).fetchone()
        if existing:
            pack_id = f"{pack_id.split('-v')[0]}-{uuid.uuid4().hex[:6]}"
        conn.execute(
            "INSERT INTO packs(id, name, version, description, datasource_id, is_builtin, created_at, updated_at, tenant_id) VALUES(?,?,?,?,?,?,?,?,?)",
            (pack_id, name, version, description, datasource_id, 1 if is_builtin else 0, now, now, tid),
        )
        for i, m in enumerate(data.get("metrics") or []):
            conn.execute(
                "INSERT INTO pack_metrics(pack_id, name, aliases, description, expression, base_table, format, unit, sort_no) VALUES(?,?,?,?,?,?,?,?,?)",
                (pack_id, m.get("name", ""), json.dumps(m.get("aliases") or [], ensure_ascii=False), m.get("description", ""),
                 m.get("expression", ""), m.get("base_table", ""), m.get("format", "number"), m.get("unit", ""), m.get("sort_no", i)),
            )
        for i, d in enumerate(data.get("dimensions") or []):
            conn.execute(
                "INSERT INTO pack_dimensions(pack_id, name, aliases, column_ref, kind, values_json, value_aliases_json, description, sort_no) VALUES(?,?,?,?,?,?,?,?,?)",
                (pack_id, d.get("name", ""), json.dumps(d.get("aliases") or [], ensure_ascii=False), d.get("column_ref", ""), d.get("kind", "category"),
                 json.dumps(d.get("values") or [], ensure_ascii=False), json.dumps(d.get("value_aliases") or {}, ensure_ascii=False),
                 d.get("description", ""), d.get("sort_no", i)),
            )
        for i, j in enumerate(data.get("joins") or []):
            conn.execute(
                "INSERT INTO pack_joins(pack_id, alias, table_name, join_type, on_clause, base_tables, sort_no) VALUES(?,?,?,?,?,?,?)",
                (pack_id, j.get("alias", ""), j.get("table_name", ""), j.get("join_type", "LEFT JOIN"), j.get("on_clause", ""),
                 json.dumps(j.get("base_tables") or [], ensure_ascii=False), j.get("sort_no", i)),
            )
        for i, t in enumerate(data.get("terms") or []):
            conn.execute(
                "INSERT INTO pack_terms(pack_id, name, aliases, description, apply_kind, apply_value, sort_no) VALUES(?,?,?,?,?,?,?)",
                (pack_id, t.get("name", ""), json.dumps(t.get("aliases") or [], ensure_ascii=False), t.get("description", ""),
                 t.get("apply_kind", "none"), t.get("apply_value", ""), t.get("sort_no", i)),
            )
        for t in data.get("tables") or []:
            conn.execute(
                "INSERT INTO pack_tables(pack_id, table_name, description, aliases) VALUES(?,?,?,?)",
                (pack_id, t.get("table_name", ""), t.get("description", ""), json.dumps(t.get("aliases") or [], ensure_ascii=False)),
            )
        for c in data.get("columns") or []:
            conn.execute(
                "INSERT INTO pack_columns(pack_id, table_name, column_name, description, aliases) VALUES(?,?,?,?,?)",
                (pack_id, c.get("table_name", ""), c.get("column_name", ""), c.get("description", ""), json.dumps(c.get("aliases") or [], ensure_ascii=False)),
            )
        for e in data.get("examples") or []:
            conn.execute(
                "INSERT INTO pack_examples(pack_id, question, sql, path, verified, source, created_at) VALUES(?,?,?,?,?,?,?)",
                (pack_id, e.get("question", ""), e.get("sql", ""), e.get("path", "sql"), 1 if e.get("verified", True) else 0, e.get("source", "manual"), now),
            )
        for i, a in enumerate(data.get("apis") or []):
            conn.execute(
                "INSERT INTO pack_apis(pack_id, name, aliases, description, method, url, params_json, response_fields_json, deep_link_template, enabled, sort_no) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (pack_id, a.get("name", ""), json.dumps(a.get("aliases") or [], ensure_ascii=False), a.get("description", ""),
                 a.get("method", "GET"), a.get("url", ""), json.dumps(a.get("params") or [], ensure_ascii=False),
                 json.dumps(a.get("response_fields") or [], ensure_ascii=False), a.get("deep_link_template", ""),
                 1 if a.get("enabled", True) else 0, a.get("sort_no", i)),
            )
        for i, f in enumerate(data.get("faqs") or []):
            conn.execute(
                "INSERT INTO pack_faqs(pack_id, question, answer, aliases, sort_no) VALUES(?,?,?,?,?)",
                (pack_id, f.get("question", ""), f.get("answer", ""), json.dumps(f.get("aliases") or [], ensure_ascii=False), f.get("sort_no", i)),
            )
        conn.execute(
            "INSERT INTO pack_routing(pack_id, config_json) VALUES(?, ?) ON CONFLICT(pack_id) DO UPDATE SET config_json = excluded.config_json",
            (pack_id, json.dumps(data.get("routing") or {}, ensure_ascii=False)),
        )
        for i, r in enumerate(data.get("roles") or []):
            conn.execute(
                "INSERT INTO pack_roles(id, pack_id, name, description, row_rules_json, col_rules_json, sort_no) VALUES(?,?,?,?,?,?,?)",
                (f"{pack_id}:{r.get('id', uuid.uuid4().hex[:6])}", pack_id, r.get("name", ""), r.get("description", ""),
                 json.dumps(r.get("row_rules") or [], ensure_ascii=False), json.dumps(r.get("col_rules") or [], ensure_ascii=False), r.get("sort_no", i)),
            )
    return pack_id


def validate_pack(data: dict[str, Any], known_tables: set[str] | None = None) -> dict[str, list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    metrics = data.get("metrics") or []
    dims = data.get("dimensions") or []
    joins = data.get("joins") or []
    if not metrics:
        errors.append("配置包至少需要 1 个指标（metrics）")
    if not dims:
        warnings.append("配置包没有任何维度（dimensions），只能回答整体汇总类问题")
    bases = {m.get("base_table") for m in metrics if m.get("base_table")}
    for m in metrics:
        if not m.get("name") or not m.get("expression"):
            errors.append(f"指标缺少 name 或 expression：{m.get('name') or m}")
        if m.get("base_table") and m.get("base_table") not in bases:
            errors.append(f"指标 {m.get('name')} 的 base_table 未定义")
    aliases_seen: dict[str, str] = {}
    for m in metrics:
        for a in [m.get("name", ""), *(m.get("aliases") or [])]:
            if not a:
                continue
            if a in aliases_seen and aliases_seen[a] != m.get("name"):
                warnings.append(f"别名「{a}」同时被指标「{aliases_seen[a]}」和「{m.get('name')}」使用，可能产生歧义")
            aliases_seen[a] = m.get("name", "")
    for d in dims:
        if not d.get("name") or not d.get("column_ref"):
            errors.append(f"维度缺少 name 或 column_ref：{d.get('name') or d}")
        elif "." not in d.get("column_ref", ""):
            errors.append(f"维度 {d.get('name')} 的 column_ref 应形如 表别名.字段，例如 r.region_name")
    for t in data.get("terms") or []:
        if t.get("apply_kind") not in ("none", "time", "filter"):
            errors.append(f"术语 {t.get('name')} 的 apply_kind 只能是 none/time/filter")
        if t.get("apply_kind") == "filter" and not t.get("apply_value"):
            errors.append(f"术语 {t.get('name')} 为 filter 类型但未填写 apply_value")
    for api in data.get("apis") or []:
        if not api.get("url"):
            errors.append(f"API {api.get('name')} 缺少 url")
    if known_tables:
        referenced = set()
        for m in metrics:
            if m.get("base_table"):
                referenced.add(m["base_table"])
        for j in joins:
            if j.get("table_name"):
                referenced.add(j["table_name"])
        unknown = sorted(t for t in referenced if t not in known_tables)
        if unknown:
            errors.append(f"以下表在数据源中不存在：{', '.join(unknown)}")
    return {"errors": errors, "warnings": warnings}


def snapshot_pack(pack_id: str, note: str = "", tenant_id: str | None = None) -> int:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    data = export_pack(pack_id, tenant_id=tid)
    now = appdb.now_iso()
    with appdb.db() as conn:
        row = conn.execute("SELECT version FROM packs WHERE id = ? AND tenant_id = ?", (pack_id, tid)).fetchone()
        version = row["version"] if row else data.get("version", "1.0.0")
        cur = conn.execute(
            "INSERT INTO pack_versions(pack_id, version, note, snapshot_json, created_at) VALUES(?,?,?,?,?)",
            (pack_id, version, note, json.dumps(data, ensure_ascii=False), now),
        )
        return int(cur.lastrowid)


def list_snapshots(pack_id: str, tenant_id: str | None = None) -> list[dict]:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    with appdb.db() as conn:
        if not conn.execute("SELECT 1 FROM packs WHERE id = ? AND tenant_id = ?", (pack_id, tid)).fetchone():
            raise KeyError(f"pack not found: {pack_id}")
        rows = conn.execute(
            "SELECT id, pack_id, version, note, created_at, length(snapshot_json) AS size FROM pack_versions WHERE pack_id = ? ORDER BY id DESC",
            (pack_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def restore_snapshot(pack_id: str, version_id: int, tenant_id: str | None = None) -> None:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    with appdb.db() as conn:
        row = conn.execute("SELECT snapshot_json FROM pack_versions WHERE id = ? AND pack_id = ?", (version_id, pack_id)).fetchone()
        if not row:
            raise KeyError("snapshot not found")
        p = conn.execute("SELECT * FROM packs WHERE id = ? AND tenant_id = ?", (pack_id, tid)).fetchone()
        if not p:
            raise KeyError(f"pack not found: {pack_id}")
        data = json.loads(row["snapshot_json"])
        data["id"] = pack_id
        data["name"] = p["name"]
        data["version"] = p["version"]
        data["datasource_id"] = p["datasource_id"]
        data["is_builtin"] = bool(p["is_builtin"])
        _replace_pack_rows(conn, pack_id, data)
        conn.execute("UPDATE packs SET updated_at = ? WHERE id = ?", (appdb.now_iso(), pack_id))


def replace_pack(pack_id: str, data: dict[str, Any], tenant_id: str | None = None) -> None:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    with appdb.db() as conn:
        if not conn.execute("SELECT 1 FROM packs WHERE id = ? AND tenant_id = ?", (pack_id, tid)).fetchone():
            raise KeyError(f"pack not found: {pack_id}")
        data = dict(data)
        data["id"] = pack_id
        _replace_pack_rows(conn, pack_id, data)
        conn.execute(
            "UPDATE packs SET name = ?, version = ?, description = ?, updated_at = ? WHERE id = ?",
            (data.get("name", ""), data.get("version", "1.0.0"), data.get("description", ""), appdb.now_iso(), pack_id),
        )


def _replace_pack_rows(conn, pack_id: str, data: dict[str, Any]) -> None:
    for table in ("pack_metrics", "pack_dimensions", "pack_joins", "pack_terms", "pack_tables", "pack_columns", "pack_examples", "pack_apis", "pack_faqs", "pack_roles"):
        conn.execute(f"DELETE FROM {table} WHERE pack_id = ?", (pack_id,))
    now = appdb.now_iso()
    for i, m in enumerate(data.get("metrics") or []):
        conn.execute(
            "INSERT INTO pack_metrics(pack_id, name, aliases, description, expression, base_table, format, unit, sort_no) VALUES(?,?,?,?,?,?,?,?,?)",
            (pack_id, m.get("name", ""), json.dumps(m.get("aliases") or [], ensure_ascii=False), m.get("description", ""),
             m.get("expression", ""), m.get("base_table", ""), m.get("format", "number"), m.get("unit", ""), m.get("sort_no", i)),
        )
    for i, d in enumerate(data.get("dimensions") or []):
        conn.execute(
            "INSERT INTO pack_dimensions(pack_id, name, aliases, column_ref, kind, values_json, value_aliases_json, description, sort_no) VALUES(?,?,?,?,?,?,?,?,?)",
            (pack_id, d.get("name", ""), json.dumps(d.get("aliases") or [], ensure_ascii=False), d.get("column_ref", ""), d.get("kind", "category"),
             json.dumps(d.get("values") or [], ensure_ascii=False), json.dumps(d.get("value_aliases") or {}, ensure_ascii=False),
             d.get("description", ""), d.get("sort_no", i)),
        )
    for i, j in enumerate(data.get("joins") or []):
        conn.execute(
            "INSERT INTO pack_joins(pack_id, alias, table_name, join_type, on_clause, base_tables, sort_no) VALUES(?,?,?,?,?,?,?)",
            (pack_id, j.get("alias", ""), j.get("table_name", ""), j.get("join_type", "LEFT JOIN"), j.get("on_clause", ""),
             json.dumps(j.get("base_tables") or [], ensure_ascii=False), j.get("sort_no", i)),
        )
    for i, t in enumerate(data.get("terms") or []):
        conn.execute(
            "INSERT INTO pack_terms(pack_id, name, aliases, description, apply_kind, apply_value, sort_no) VALUES(?,?,?,?,?,?,?)",
            (pack_id, t.get("name", ""), json.dumps(t.get("aliases") or [], ensure_ascii=False), t.get("description", ""),
             t.get("apply_kind", "none"), t.get("apply_value", ""), t.get("sort_no", i)),
        )
    for t in data.get("tables") or []:
        conn.execute(
            "INSERT INTO pack_tables(pack_id, table_name, description, aliases) VALUES(?,?,?,?)",
            (pack_id, t.get("table_name", ""), t.get("description", ""), json.dumps(t.get("aliases") or [], ensure_ascii=False)),
        )
    for c in data.get("columns") or []:
        conn.execute(
            "INSERT INTO pack_columns(pack_id, table_name, column_name, description, aliases) VALUES(?,?,?,?,?)",
            (pack_id, c.get("table_name", ""), c.get("column_name", ""), c.get("description", ""), json.dumps(c.get("aliases") or [], ensure_ascii=False)),
        )
    for e in data.get("examples") or []:
        conn.execute(
            "INSERT INTO pack_examples(pack_id, question, sql, path, verified, source, created_at) VALUES(?,?,?,?,?,?,?)",
            (pack_id, e.get("question", ""), e.get("sql", ""), e.get("path", "sql"), 1 if e.get("verified", True) else 0, e.get("source", "manual"), now),
        )
    for i, a in enumerate(data.get("apis") or []):
        conn.execute(
            "INSERT INTO pack_apis(pack_id, name, aliases, description, method, url, params_json, response_fields_json, deep_link_template, enabled, sort_no) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
            (pack_id, a.get("name", ""), json.dumps(a.get("aliases") or [], ensure_ascii=False), a.get("description", ""),
             a.get("method", "GET"), a.get("url", ""), json.dumps(a.get("params") or [], ensure_ascii=False),
             json.dumps(a.get("response_fields") or [], ensure_ascii=False), a.get("deep_link_template", ""),
             1 if a.get("enabled", True) else 0, a.get("sort_no", i)),
        )
    for i, f in enumerate(data.get("faqs") or []):
        conn.execute(
            "INSERT INTO pack_faqs(pack_id, question, answer, aliases, sort_no) VALUES(?,?,?,?,?)",
            (pack_id, f.get("question", ""), f.get("answer", ""), json.dumps(f.get("aliases") or [], ensure_ascii=False), f.get("sort_no", i)),
        )
    conn.execute(
        "INSERT INTO pack_routing(pack_id, config_json) VALUES(?, ?) ON CONFLICT(pack_id) DO UPDATE SET config_json = excluded.config_json",
        (pack_id, json.dumps(data.get("routing") or {}, ensure_ascii=False)),
    )
    for i, r in enumerate(data.get("roles") or []):
        conn.execute(
            "INSERT INTO pack_roles(id, pack_id, name, description, row_rules_json, col_rules_json, sort_no) VALUES(?,?,?,?,?,?,?)",
            (f"{pack_id}:{r.get('id', uuid.uuid4().hex[:6])}", pack_id, r.get("name", ""), r.get("description", ""),
             json.dumps(r.get("row_rules") or [], ensure_ascii=False), json.dumps(r.get("col_rules") or [], ensure_ascii=False), r.get("sort_no", i)),
        )
