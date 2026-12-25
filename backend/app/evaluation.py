"""Benchmark runner: execution accuracy + routing accuracy."""
from __future__ import annotations

import json
import time
from typing import Any

from . import appdb, config, datasources, demo_apis, engine, pack as pack_mod, sql_guard, tenant as tenant_mod  # noqa: F401  (demo mock handlers)


def _norm_cell(v: Any) -> Any:
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return round(float(v), 2)
    if isinstance(v, str):
        s = v.strip()
        try:
            return round(float(s.replace(",", "")), 2)
        except ValueError:
            return s
    return v


def _cells_equal(a: Any, b: Any) -> bool:
    a, b = _norm_cell(a), _norm_cell(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) <= max(0.05, abs(b) * 0.005)
    return str(a) == str(b)


def compare_results(cols_a: list[str], rows_a: list[list], cols_b: list[str], rows_b: list[list]) -> tuple[bool, str]:
    if len(rows_a) != len(rows_b):
        return False, f"行数不一致：生成 {len(rows_a)} 行，期望 {len(rows_b)} 行"
    if not rows_a:
        return True, ""
    common = [c for c in cols_a if c in cols_b]
    if common:
        idx_a = [cols_a.index(c) for c in common]
        idx_b = [cols_b.index(c) for c in common]
        sa = sorted([[r[i] for i in idx_a] for r in rows_a], key=lambda r: [str(x) for x in r])
        sb = sorted([[r[i] for i in idx_b] for r in rows_b], key=lambda r: [str(x) for x in r])
        for ra, rb in zip(sa, sb):
            for x, y in zip(ra, rb):
                if not _cells_equal(x, y):
                    return False, f"列「{common[0]}」数值不一致：生成 {ra}，期望 {rb}"
        return True, ""
    if len(cols_a) != len(cols_b):
        return False, f"列数不一致：生成 {cols_a}，期望 {cols_b}"
    sa = sorted(rows_a, key=lambda r: [str(x) for x in r])
    sb = sorted(rows_b, key=lambda r: [str(x) for x in r])
    for ra, rb in zip(sa, sb):
        for x, y in zip(ra, rb):
            if not _cells_equal(x, y):
                return False, f"结果不一致：生成 {ra}，期望 {rb}"
    return True, ""


def run_eval(mode: str | None = None, pack_id: str | None = None) -> dict:
    if not config.APP_DB_PATH.exists():
        from . import seed_app
        seed_app.seed_app()
    appdb.init_db()
    pack = pack_mod.load_pack(pack_id) if pack_id else pack_mod.active_pack()
    ds = datasources.get_datasource(pack.datasource_id)
    default_role = pack.role(None)["id"]
    with appdb.db() as conn:
        cases = [dict(r) for r in conn.execute("SELECT * FROM eval_cases WHERE pack_id = ? ORDER BY id", (pack.id,)).fetchall()]
    prev_mode = appdb.get_setting("engine_mode", "auto")
    if mode:
        appdb.set_setting("engine_mode", mode)
    try:
        details: list[dict] = []
        passed = 0
        routing_ok = 0
        t0 = time.perf_counter()
        for case in cases:
            started = time.perf_counter()
            expected_path = case.get("expected_path") or "metric"
            detail: dict[str, Any] = {
                "id": case["id"], "question": case["question"], "category": case.get("category", ""), "difficulty": case.get("difficulty", ""),
                "expected_path": expected_path, "expected_sql": case.get("expected_sql", ""), "passed": False, "routing_ok": False,
                "actual_path": "", "generated_sql": "", "error": "", "row_count": 0,
            }
            try:
                msg = engine.ask(case["question"], role_id=default_role, pack_id=pack.id, persist=False)
                detail["actual_path"] = msg.get("path", "")
                detail["generated_sql"] = msg.get("sql", "")
                detail["row_count"] = msg.get("row_count", 0)
                detail["engine"] = msg.get("engine", "")
                detail["routing_ok"] = detail["actual_path"] == expected_path
                if detail["routing_ok"]:
                    routing_ok += 1
                if expected_path in ("api", "faq"):
                    ok = msg.get("status") == "ok" and detail["actual_path"] == expected_path
                    if not ok:
                        detail["error"] = msg.get("error") or f"路由到 {detail['actual_path']}，期望 {expected_path}"
                    detail["passed"] = ok
                else:
                    if msg.get("status") != "ok":
                        detail["error"] = msg.get("error") or msg.get("insight", "")[:120]
                    else:
                        expected = sql_guard.execute_sql(ds, case["expected_sql"])
                        ok, reason = compare_results(msg.get("columns", []), msg.get("rows", []), expected["columns"], expected["rows"])
                        detail["passed"] = ok
                        detail["error"] = reason
            except Exception as exc:  # pragma: no cover
                detail["error"] = str(exc)
            if detail["passed"]:
                passed += 1
            detail["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
            details.append(detail)
    finally:
        if mode:
            appdb.set_setting("engine_mode", prev_mode)
    total = len(cases)
    summary = {
        "created_at": appdb.now_iso(),
        "engine": "auto" if not mode else mode,
        "mode": mode or appdb.get_setting("engine_mode", "auto"),
        "pack_id": pack.id,
        "total": total,
        "passed": passed,
        "accuracy": round(passed / total * 100, 2) if total else 0.0,
        "routing_accuracy": round(routing_ok / total * 100, 2) if total else 0.0,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
        "details": details,
    }
    with appdb.db() as conn:
        cur = conn.execute(
            "INSERT INTO eval_runs(created_at, engine, mode, pack_id, total, passed, accuracy, routing_accuracy, details, tenant_id) VALUES(?,?,?,?,?,?,?,?,?,?)",
            (summary["created_at"], summary["engine"], summary["mode"], pack.id, total, passed, summary["accuracy"], summary["routing_accuracy"], json.dumps(details, ensure_ascii=False), tenant_mod.current_tenant()),
        )
        summary["id"] = int(cur.lastrowid)
    return summary


def last_eval_run(pack_id: str | None = None) -> dict | None:
    tid = tenant_mod.current_tenant()
    with appdb.db() as conn:
        if pack_id:
            row = conn.execute("SELECT * FROM eval_runs WHERE pack_id = ? AND tenant_id = ? ORDER BY id DESC LIMIT 1", (pack_id, tid)).fetchone()
        else:
            row = conn.execute("SELECT * FROM eval_runs WHERE tenant_id = ? ORDER BY id DESC LIMIT 1", (tid,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["details"] = appdb.json_loads(d.get("details"), [])
    return d


def eval_history(limit: int = 10, pack_id: str | None = None) -> list[dict]:
    tid = tenant_mod.current_tenant()
    with appdb.db() as conn:
        if pack_id:
            rows = conn.execute("SELECT id, created_at, engine, mode, pack_id, total, passed, accuracy, routing_accuracy FROM eval_runs WHERE pack_id = ? AND tenant_id = ? ORDER BY id DESC LIMIT ?", (pack_id, tid, limit)).fetchall()
        else:
            rows = conn.execute("SELECT id, created_at, engine, mode, pack_id, total, passed, accuracy, routing_accuracy FROM eval_runs WHERE tenant_id = ? ORDER BY id DESC LIMIT ?", (tid, limit)).fetchall()
    return [dict(r) for r in rows]


def run_search_eval(pack_id: str | None = None) -> dict:
    """Search/QA boundary benchmark: entity, knowledge, module, cross-pack, role, transaction."""
    appdb.init_db()
    if pack_id:
        pack_mod.load_pack(pack_id)
    path = config.SEARCH_BENCHMARK_PATH
    cases = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    details: list[dict] = []
    passed = 0
    t0 = time.perf_counter()
    for case in cases:
        started = time.perf_counter()
        question = case.get("question", "")
        expected_path = case.get("expected_path", "search")
        detail: dict[str, Any] = {
            "question": question, "expected_path": expected_path, "expected_kinds": case.get("expected_kinds") or [],
            "forbidden_kinds": case.get("forbidden_kinds") or [], "passed": False, "actual_path": "", "status": "",
            "decision": "", "kinds": [], "error": "",
        }
        try:
            force = "search" if case.get("force_search", True) else None
            msg = engine.ask(
                question,
                role_id=case.get("role_id", "province"),
                pack_id=case.get("pack_id") or pack_id,
                force=force,
                persist=False,
            )
            detail["actual_path"] = msg.get("path", "")
            detail["status"] = msg.get("status", "")
            detail["decision"] = (msg.get("trace") or {}).get("decision", "")
            blocks = msg.get("blocks") or (msg.get("trace") or {}).get("blocks") or []
            kinds = [b.get("kind") for b in blocks]
            detail["kinds"] = kinds
            ok = detail["actual_path"] == expected_path
            if case.get("expected_status"):
                ok = ok and detail["status"] == case["expected_status"]
            if case.get("expected_decision"):
                ok = ok and detail["decision"] == case["expected_decision"]
            for k in detail["expected_kinds"]:
                if k not in kinds:
                    ok = False
                    detail["error"] = f"缺少结果块：{k}"
            for k in detail["forbidden_kinds"]:
                if k in kinds:
                    ok = False
                    detail["error"] = f"出现禁止结果块：{k}"
            detail["passed"] = ok
        except Exception as exc:  # pragma: no cover
            detail["error"] = str(exc)
        if detail["passed"]:
            passed += 1
        detail["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 1)
        details.append(detail)
    total = len(cases)
    summary = {
        "created_at": appdb.now_iso(),
        "total": total,
        "passed": passed,
        "accuracy": round(passed / total * 100, 2) if total else 0.0,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
        "details": details,
    }
    with appdb.db() as conn:
        cur = conn.execute(
            "INSERT INTO search_eval_runs(created_at, total, passed, accuracy, details, tenant_id) VALUES(?,?,?,?,?,?)",
            (summary["created_at"], total, passed, summary["accuracy"], json.dumps(details, ensure_ascii=False), tenant_mod.current_tenant()),
        )
        summary["id"] = int(cur.lastrowid)
    return summary


def last_search_eval_run() -> dict | None:
    with appdb.db() as conn:
        row = conn.execute("SELECT * FROM search_eval_runs WHERE tenant_id = ? ORDER BY id DESC LIMIT 1", (tenant_mod.current_tenant(),)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["details"] = appdb.json_loads(d.get("details"), [])
    return d
