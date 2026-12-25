"""Query orchestration: route -> execute -> enrich -> persist."""
from __future__ import annotations

import json
import re
import time
import uuid
from datetime import date, timedelta
from typing import Any

from . import apis, appdb, conversation, datasources, insights, llm, pack as pack_mod, planner, retrieval, sql_guard, tenant as tenant_mod
from .pack import PackConfig


def _json(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, default=str)


def _get_session(session_id: str | None, pack_id: str, role_id: str, question: str) -> dict:
    tid = tenant_mod.current_tenant()
    with appdb.db() as conn:
        if session_id:
            row = conn.execute("SELECT * FROM sessions WHERE id = ? AND tenant_id = ?", (session_id, tid)).fetchone()
            if row:
                conn.execute("UPDATE sessions SET updated_at = ?, role_id = ? WHERE id = ?", (appdb.now_iso(), role_id, session_id))
                return dict(row)
        sid = uuid.uuid4().hex[:16]
        now = appdb.now_iso()
        title = question.strip()[:36] or "新会话"
        conn.execute("INSERT INTO sessions(id, title, pack_id, role_id, created_at, updated_at, tenant_id) VALUES(?,?,?,?,?,?,?)", (sid, title, pack_id, role_id, now, now, tid))
        return {"id": sid, "title": title, "pack_id": pack_id, "role_id": role_id, "created_at": now, "updated_at": now, "tenant_id": tid}


def _session_context(session_id: str) -> tuple[dict | None, list[dict], dict]:
    with appdb.db() as conn:
        rows = conn.execute("SELECT * FROM messages WHERE session_id = ? ORDER BY seq DESC LIMIT 4", (session_id,)).fetchall()
    msgs = [dict(r) for r in reversed(rows)]
    last_plan = None
    history: list[dict] = []
    last_entities: dict = {}
    for m in msgs:
        trace = appdb.json_loads(m.get("trace"), {})
        if trace.get("plan") and trace["plan"].get("base_table"):
            last_plan = trace["plan"]
        if trace.get("entities"):
            last_entities = trace["entities"]
        for b in trace.get("blocks") or []:
            bt = b.get("trace") or {}
            if bt.get("plan") and bt["plan"].get("base_table"):
                last_plan = bt["plan"]
            if bt.get("entities"):
                last_entities = bt["entities"]
        if m.get("sql"):
            history.append({"question": m["question"], "sql": m["sql"]})
    return last_plan, history, last_entities


def _next_seq(session_id: str) -> int:
    with appdb.db() as conn:
        row = conn.execute("SELECT COALESCE(MAX(seq), 0) AS m FROM messages WHERE session_id = ?", (session_id,)).fetchone()
    return int(row["m"]) + 1


def _persist_message(msg: dict) -> None:
    with appdb.db() as conn:
        conn.execute(
            "INSERT INTO messages(id, session_id, seq, question, path, sql, explanation, columns, rows, row_count, elapsed_ms, chart, insight, followups, engine, confidence, trace, result_type, status, error, created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                msg["id"], msg["session_id"], msg["seq"], msg["question"], msg["path"], msg.get("sql", ""), msg.get("explanation", ""),
                _json(msg.get("columns", [])), _json(msg.get("rows", [])), msg.get("row_count", 0), msg.get("elapsed_ms", 0),
                _json(msg.get("chart", {})), msg.get("insight", ""), _json(msg.get("followups", [])), msg.get("engine", "local"),
                msg.get("confidence", 0), _json(msg.get("trace", {})), msg.get("result_type", "table"), msg.get("status", "ok"),
                msg.get("error", ""), msg["created_at"],
            ),
        )
        conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (appdb.now_iso(), msg["session_id"]))


def _audit(msg: dict, role_id: str) -> None:
    with appdb.db() as conn:
        conn.execute(
            "INSERT INTO audit_logs(created_at, session_id, message_id, question, path, engine, sql, status, row_count, elapsed_ms, confidence, role_id, error, trace, tenant_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                msg["created_at"], msg["session_id"], msg["id"], msg["question"], msg.get("path", ""), msg.get("engine", ""),
                msg.get("sql", ""), msg.get("status", ""), msg.get("row_count", 0), msg.get("elapsed_ms", 0),
                msg.get("confidence", 0), role_id, msg.get("error", ""), _json({"decision": msg.get("trace", {}).get("decision"), "candidates": msg.get("trace", {}).get("candidates", [])}),
                tenant_mod.current_tenant(),
            ),
        )


def _log_gap(question: str, reason: str, path: str, confidence: float) -> None:
    tid = tenant_mod.current_tenant()
    with appdb.db() as conn:
        existing = conn.execute("SELECT id FROM gaps WHERE question = ? AND status = 'open' AND tenant_id = ?", (question, tid)).fetchone()
        if existing:
            return
        conn.execute("INSERT INTO gaps(question, reason, path, confidence, status, created_at, tenant_id) VALUES(?,?,?,?,?,?,?)", (question, reason, path, confidence, "open", appdb.now_iso(), tid))


def _metric_result(pack: PackConfig, ds: dict, plan: dict, role: dict, question: str, *, engine: str = "local", explanation: str = "") -> dict:
    sql = planner.compile_plan(pack, plan, role)
    res = sql_guard.execute_sql(ds, sql)
    columns, rows = res["columns"], res["rows"]
    if plan.get("share") and plan.get("dimensions") and plan.get("metrics"):
        m0 = pack.metric(plan["metrics"][0])
        if m0 and m0.get("format", "number") in ("integer", "number", "km"):
            columns, rows = insights.add_share_column(columns, rows, plan["metrics"])
    rows, masked_cols = insights.mask_rows(columns, rows, role)
    comparison = None
    if plan.get("time") and not plan.get("dimensions") and not plan.get("granularity") and len(plan.get("metrics") or []) == 1:
        comparison = _scalar_comparison(pack, ds, plan, role)
    insight = insights.build_insight(pack, plan, columns, rows, comparison=comparison)
    chart = insights.infer_chart(plan, columns, rows, "table")
    followups = insights.suggest_followups(pack, plan)
    return {
        "sql": res["sql"], "columns": columns, "rows": rows, "row_count": res["row_count"], "elapsed_ms": res["elapsed_ms"],
        "truncated": res.get("truncated", False), "insight": insight, "chart": chart, "followups": followups,
        "result_type": "table", "engine": engine, "explanation": explanation or planner.plan_summary(plan),
        "masked_columns": masked_cols, "comparison": comparison,
    }


def _scalar_comparison(pack: PackConfig, ds: dict, plan: dict, role: dict) -> dict | None:
    try:
        t = plan["time"]
        start = date.fromisoformat(t["start"])
        end = date.fromisoformat(t["end"])
        delta = end - start
        prev_start, prev_end = start - delta, start
        prev_plan = dict(plan)
        prev_plan["time"] = {"start": prev_start.isoformat(), "end": prev_end.isoformat(), "label": "上一周期"}
        prev_sql = planner.compile_plan(pack, prev_plan, role)
        prev_res = sql_guard.execute_sql(ds, prev_sql)
        cur_res = sql_guard.execute_sql(ds, planner.compile_plan(pack, plan, role))
        if not prev_res["rows"] or not cur_res["rows"]:
            return None
        cur_v, prev_v = cur_res["rows"][0][-1], prev_res["rows"][0][-1]
        if not isinstance(cur_v, (int, float)) or not isinstance(prev_v, (int, float)) or prev_v == 0:
            return None
        change = (cur_v - prev_v) / abs(prev_v) * 100
        label = "上年同期" if t["label"].endswith("年") else "上一周期"
        return {"prev_value": prev_v, "prev_label": label, "change_pct": round(change, 2)}
    except Exception:
        return None


def _llm_result(pack: PackConfig, ds: dict, question: str, history: list[dict], role: dict, plan: dict) -> dict:
    history_text = [f"上一轮问题：{h['question']}\n上一轮SQL：{h['sql'][:600]}" for h in history[-2:]]

    def _check_role(sql_text: str) -> None:
        for rule in role.get("row_rules") or []:
            val = rule.get("value")
            if val is not None and str(val) not in sql_text:
                raise llm.LLMError(f"生成的 SQL 未包含行级权限约束（{rule.get('label') or val}）")

    gen = llm.generate_sql(pack, ds, question, history_text, role)
    sql = gen["sql"]
    repair_note = ""
    _check_role(sql)
    try:
        res = sql_guard.execute_sql(ds, sql)
    except sql_guard.SqlGuardError as first_err:
        gen2 = llm.repair_sql(pack, ds, question, sql, str(first_err), role)
        sql = gen2["sql"]
        repair_note = f"首次 SQL 未通过校验/执行（{first_err}），已自动修复一次"
        _check_role(sql)
        res = sql_guard.execute_sql(ds, sql)
        gen = gen2
    columns, rows = res["columns"], res["rows"]
    rows, masked_cols = insights.mask_rows(columns, rows, role)
    chart = gen.get("chart") or {}
    if not isinstance(chart, dict) or chart.get("type") not in ("bar", "line", "pie", "table", "kpi"):
        chart = insights.infer_chart(plan if plan.get("metrics") else {}, columns, rows, "table")
    insight = ""
    if pack.routing.get("llm_insight"):
        insight = llm.generate_insight(question, columns, rows, sql) or ""
    if not insight:
        if plan.get("metrics") and plan.get("base_table"):
            insight = insights.build_insight(pack, plan, columns, rows)
        elif rows:
            insight = f"已通过大模型生成 SQL 并查询到 {len(rows)} 行结果，请结合表格与图表查看。"
        else:
            insight = "查询结果为空，可能是筛选条件较严格，可尝试调整问题表述。"
    followups = insights.suggest_followups(pack, plan) if plan.get("metrics") else []
    return {
        "sql": res["sql"], "columns": columns, "rows": rows, "row_count": res["row_count"], "elapsed_ms": res["elapsed_ms"],
        "truncated": res.get("truncated", False), "insight": insight, "chart": chart, "followups": followups,
        "result_type": "table", "engine": "llm", "explanation": gen.get("explanation") or "由大模型基于表结构、指标口径与示例生成 SQL，并经 SQL 护栏校验后执行",
        "masked_columns": masked_cols, "repair_note": repair_note,
    }


def _clarify_options(pack: PackConfig, routing: dict, llm_available: bool) -> list[dict]:
    options: list[dict] = []
    for c in routing.get("candidates") or []:
        if c["score"] < routing["thresholds"]["clarify"]:
            continue
        if c["path"] == "metric":
            plan = c.get("plan") or {}
            options.append({"label": "按语义层口径查询：" + planner.plan_summary(plan), "force": "metric", "score": c["score"]})
        elif c["path"] == "api":
            options.append({"label": f"调用业务接口「{c.get('api_name')}」", "force": "api", "score": c["score"]})
        elif c["path"] == "faq":
            options.append({"label": f"查看知识问答「{c.get('faq_question')}」", "force": "faq", "score": c["score"]})
        elif c["path"] == "example":
            options.append({"label": f"参考已验证示例「{c.get('example_question')}」", "force": "example", "score": c["score"]})
        elif c["path"] == "llm_sql" and llm_available:
            options.append({"label": "让大模型基于表结构生成 SQL 尝试回答", "force": "llm_sql", "score": c["score"]})
    return options[:4]


def _cross_pack_suggestion(pack: PackConfig, question: str) -> dict | None:
    """When the active business channel cannot answer, look for knowledge/module hits in other imported packs."""
    try:
        with appdb.db() as conn:
            rows = conn.execute("SELECT id, name, description FROM packs WHERE id != ? ORDER BY created_at", (pack.id,)).fetchall()
    except Exception:
        return None
    best: dict | None = None
    for r in rows:
        try:
            other = pack_mod.load_pack(r["id"])
        except Exception:
            continue
        hits: list[dict] = []
        for k in conversation.search_knowledge(other, question, limit=2):
            hits.append({"kind": "knowledge", "title": k["title"], "snippet": k["snippet"], "score": k["score"]})
        for m in conversation.search_modules(other, question):
            hits.append({"kind": "module", "title": m["module"].get("name", ""), "snippet": m["module"].get("description", ""), "score": m["score"]})
        try:
            other_ds = datasources.get_datasource(other.datasource_id)
            if other_ds:
                for h in conversation.search_entities(other, other_ds, question, limit=2, role=other.role(None)):
                    ent = h.get("entity") or {}
                    hits.append({"kind": "entity", "title": f"{ent.get('name', '实体')} · {h.get('label', '')}", "snippet": ent.get("description", ""), "score": h.get("score", 0)})
        except Exception:
            pass
        if not hits:
            continue
        hits.sort(key=lambda x: x.get("score", 0), reverse=True)
        top = hits[0]
        if top["score"] >= 0.70 and (best is None or top["score"] > best["score"]):
            best = {
                "pack_id": other.id, "pack_name": other.name, "pack_description": other.description,
                "hits": hits[:3], "score": top["score"],
            }
    return best


def _apply_cross_pack(msg: dict, trace: dict, pack: PackConfig, question: str, cross: dict) -> None:
    msg["status"] = "ok"
    msg["result_type"] = "search"
    msg["path"] = "search"
    msg["engine"] = "rule"
    msg["insight"] = f"当前业务频道「{pack.name}」未覆盖这个问题，但在「{cross['pack_name']}」中找到相关结果："
    msg["confidence"] = round(float(cross.get("score", 0.8)), 3)
    msg["followups"] = [f"切换到「{cross['pack_name']}」并提问"]
    trace["decision"] = "cross_pack"
    trace["search"] = {"mode": "cross_pack", "from_pack": pack.id, "to_pack": cross["pack_id"]}
    trace["pack"] = {"id": cross["pack_id"], "name": cross["pack_name"], "description": cross["pack_description"], "question": question, "hits": cross["hits"]}
    trace["blocks"] = [{
        "kind": "pack",
        "title": f"业务频道 · {cross['pack_name']}",
        "result_type": "pack",
        "insight": cross["pack_description"],
        "columns": [], "rows": [], "row_count": 0, "chart": {}, "sql": "", "explanation": "",
        "followups": [], "status": "ok", "engine": "rule", "confidence": cross["score"], "elapsed_ms": 0, "score": cross["score"],
        "trace": {"pack": {"id": cross["pack_id"], "name": cross["pack_name"], "description": cross["pack_description"], "question": question, "hits": cross["hits"]}},
        "context": {},
    }]


def _finalize(msg: dict, trace: dict, t0: float, *, persist: bool, role: dict, gap_reason: str = "", session: dict | None = None) -> dict:
    msg["elapsed_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    trace["elapsed_ms"] = msg["elapsed_ms"]
    msg["trace"] = trace
    if session is not None:
        msg["session_title"] = session.get("title", "")
    if persist:
        _persist_message(msg)
        _audit(msg, role["id"])
        if gap_reason:
            _log_gap(msg["question"], gap_reason, msg.get("path", ""), msg.get("confidence", 0))
    return msg


def _blank_msg(question: str, session: dict, role: dict, plan: dict | None = None, confidence: float | None = None) -> dict:
    conf = confidence if confidence is not None else float((plan or {}).get("confidence", 0))
    return {
        "id": uuid.uuid4().hex[:16], "session_id": session["id"], "seq": _next_seq(session["id"]),
        "question": question, "path": "", "sql": "", "explanation": "", "columns": [], "rows": [],
        "row_count": 0, "elapsed_ms": 0, "chart": {}, "insight": "", "followups": [], "engine": "local",
        "confidence": round(conf, 3), "trace": {}, "result_type": "text", "status": "ok", "error": "",
        "created_at": appdb.now_iso(), "role_id": role["id"],
    }


def _to_block(m: dict) -> dict:
    tr = m.get("trace") or {}
    keep = ("api", "faq", "entity", "knowledge", "module", "plan", "entities", "masked_columns", "comparison", "options", "context")
    return {
        "kind": m.get("path") or m.get("result_type") or "text",
        "title": m.get("question", ""),
        "result_type": m.get("result_type", "text"),
        "insight": m.get("insight", ""),
        "columns": m.get("columns", []), "rows": m.get("rows", []), "row_count": m.get("row_count", 0),
        "chart": m.get("chart", {}), "sql": m.get("sql", ""), "explanation": m.get("explanation", ""),
        "followups": m.get("followups", []), "status": m.get("status", "ok"), "engine": m.get("engine", "local"),
        "confidence": m.get("confidence", 0), "elapsed_ms": m.get("elapsed_ms", 0),
        "trace": {k: tr[k] for k in keep if k in tr},
        "score": m.get("confidence", 0),
    }


def _merge_followups(msgs: list[dict], limit: int = 4) -> list[str]:
    out: list[str] = []
    for m in msgs:
        for f in m.get("followups") or []:
            if f and f not in out:
                out.append(f)
    return out[:limit]


def _context_from_blocks(blocks: list[dict]) -> dict:
    for b in reversed(blocks):
        if b.get("context"):
            return b["context"]
        tr = b.get("trace") or {}
        if tr.get("plan"):
            return conversation.context_from_plan(tr["plan"])
        if tr.get("entity"):
            return {"entity": f"{tr['entity'].get('name')}={tr['entity'].get('label')}"}
    return {}


def _is_bare_keyword(pack: PackConfig, question: str, plan: dict) -> bool:
    core = (question or "").strip(" ？?。!！~～")
    if not core or len(core) > 12:
        return False
    if plan.get("time") or plan.get("dimensions") or plan.get("granularity") or plan.get("detail") or plan.get("top_n"):
        return False
    for t in pack.terms:
        for a in [t["name"], *(t.get("aliases") or [])]:
            if a and core == a:
                return True
    for k in conversation._knowledge_cfg(pack):
        if core == k.get("title") or core in (k.get("tags") or []):
            return True
    return False


def _has_metric_alias(pack: PackConfig, question: str) -> bool:
    q = (question or "").lower()
    for m in pack.metrics:
        for a in [m["name"], *(m.get("aliases") or [])]:
            if a and a.lower() in q:
                return True
    return False


def _should_search(pack: PackConfig, question: str, plan: dict, routing: dict, entities: dict, ds: dict, role: dict | None = None) -> bool:
    q = question or ""
    route_th = float((routing.get("thresholds") or {}).get("route", 0.72))
    api_cands = [c for c in routing.get("candidates") or [] if c["path"] == "api" and c.get("params_ready")]
    if api_cands and max(c["score"] for c in api_cands) >= route_th:
        return False
    faq_cands = [c for c in routing.get("candidates") or [] if c["path"] == "faq"]
    if faq_cands and max(c["score"] for c in faq_cands) >= route_th:
        return False
    if _is_bare_keyword(pack, q, plan):
        return True
    ent_hits = conversation.search_entities(pack, ds, q, limit=2, role=role)
    kn_hits = conversation.search_knowledge(pack, q, limit=2)
    mod_hits = conversation.search_modules(pack, q)
    if ent_hits and ent_hits[0]["score"] >= 0.95 and not _has_metric_alias(pack, q) and not (
        plan.get("time") or plan.get("dimensions") or plan.get("granularity") or plan.get("detail") or plan.get("top_n")
    ):
        return True
    has_metric = bool(plan.get("metrics") and plan.get("base_table"))
    strong_metric = has_metric and float(plan.get("confidence", 0)) >= 0.85 and bool(
        plan.get("time") or plan.get("dimensions") or plan.get("filters") or plan.get("detail") or plan.get("granularity")
    )
    if strong_metric and not conversation.SEARCH_VERB_RE.match(q):
        return False
    if conversation.SEARCH_VERB_RE.match(q) and (ent_hits or kn_hits or mod_hits):
        return True
    if ent_hits and ent_hits[0]["score"] >= 0.9 and not (plan.get("time") or plan.get("dimensions") or plan.get("filters") or plan.get("granularity") or plan.get("detail")):
        return True
    if kn_hits and kn_hits[0]["score"] >= 0.75 and not (plan.get("time") or plan.get("dimensions") or plan.get("filters") or plan.get("granularity") or plan.get("detail")):
        return True
    if mod_hits and mod_hits[0]["score"] >= 0.8 and conversation.NAV_RE.search(q):
        return True
    if routing.get("decision") in ("clarify", "refuse") and (ent_hits or kn_hits or mod_hits):
        return True
    return False


def _build_search_blocks(pack: PackConfig, ds: dict, question: str, plan: dict, routing: dict, role: dict, entities: dict) -> list[dict]:
    blocks: list[dict] = []
    for h in conversation.search_entities(pack, ds, question, limit=2, role=role):
        blocks.append(conversation.build_entity_block(pack, ds, h))
    api_cands = sorted([c for c in routing.get("candidates") or [] if c["path"] == "api" and c.get("params_ready")], key=lambda c: c["score"], reverse=True)
    if api_cands and api_cands[0]["score"] >= 0.6:
        cand = api_cands[0]
        api = next((a for a in pack.apis if a["id"] == cand.get("api_id")), None)
        if api:
            result = apis.invoke_api(pack, api, cand.get("params") or {}, ds)
            if result.get("ok"):
                allowed, _ = apis.check_api_permission(role, result["data"])
                if allowed:
                    fields = result["fields"]
                    rows = [[f["label"], f["value"]] for f in fields]
                    src = result["data"].get("source")
                    blocks.append({
                        "kind": "api", "title": api["name"], "result_type": "api",
                        "insight": f"已通过业务接口「{api['name']}」获取到数据" + (f"（来源：{src}）" if src else "") + "。",
                        "columns": ["字段", "值"], "rows": rows, "row_count": len(rows), "chart": {}, "sql": "",
                        "explanation": f"调用业务接口「{api['name']}」：{api.get('description', '')}",
                        "followups": [], "status": "ok", "engine": "api", "confidence": cand["score"], "elapsed_ms": 0, "score": cand["score"],
                        "trace": {"api": {"name": api["name"], "params": cand.get("params"), "deep_link": result.get("deep_link", ""), "data": result["data"], "fields": fields}, "entities": {k: v for k, v in entities.items() if v}},
                        "context": {"entity": apis.api_context_label(pack, api, result["data"])},
                    })
    if plan.get("metrics") and plan.get("base_table") and float(plan.get("confidence", 0)) >= 0.5:
        res = _metric_result(pack, ds, plan, role, question)
        blocks.append({
            "kind": "metric", "title": "指标查询 · " + "、".join(plan.get("metrics") or []), "result_type": "table",
            "insight": res["insight"], "columns": res["columns"], "rows": res["rows"], "row_count": res["row_count"],
            "chart": res["chart"], "sql": res["sql"], "explanation": res["explanation"], "followups": res["followups"],
            "status": "ok", "engine": "local", "confidence": plan.get("confidence", 0), "elapsed_ms": res["elapsed_ms"], "score": plan.get("confidence", 0),
            "trace": {"plan": plan, "masked_columns": res.get("masked_columns") or [], "comparison": res.get("comparison")},
            "context": conversation.context_from_plan(plan),
        })
    kn_hits = conversation.search_knowledge(pack, question, limit=2)
    if any(not str(h.get("id", "")).startswith("faq-") and h.get("score", 0) >= 0.75 for h in kn_hits):
        kn_hits = [h for h in kn_hits if not str(h.get("id", "")).startswith("faq-")]
    faq_cands = sorted([c for c in routing.get("candidates") or [] if c["path"] == "faq"], key=lambda c: c["score"], reverse=True)
    if faq_cands and faq_cands[0]["score"] >= 0.6 and not (kn_hits and kn_hits[0]["score"] >= 0.75):
        cand = faq_cands[0]
        faq = next((f for f in pack.faqs if f["id"] == cand.get("faq_id")), None)
        if faq:
            blocks.append({
                "kind": "faq", "title": faq["question"], "result_type": "faq", "insight": faq["answer"],
                "columns": [], "rows": [], "row_count": 0, "chart": {}, "sql": "", "explanation": f"命中知识问答「{faq['question']}」",
                "followups": [], "status": "ok", "engine": "faq", "confidence": cand["score"], "elapsed_ms": 0, "score": cand["score"],
                "trace": {"faq": {"question": faq["question"], "answer": faq["answer"]}}, "context": {},
            })
    for h in kn_hits:
        if any(b["result_type"] == "faq" and b["title"] == h["title"] for b in blocks):
            continue
        blocks.append(conversation.build_knowledge_block(h))
    for h in conversation.search_modules(pack, question)[:2]:
        blocks.append(conversation.build_module_block(h))
    seen: set[tuple] = set()
    out: list[dict] = []
    for b in blocks:
        key = (b.get("result_type"), b.get("title"))
        if key in seen:
            continue
        seen.add(key)
        out.append(b)
    return out[:5]


def _search_lead(blocks: list[dict]) -> str:
    labels = {"entity": "实体", "api": "业务接口", "metric": "指标", "faq": "知识问答", "knowledge": "知识", "module": "功能入口"}
    counts: dict[str, int] = {}
    for b in blocks:
        k = b.get("kind") or b.get("result_type") or "结果"
        counts[k] = counts.get(k, 0) + 1
    parts = [f"{labels.get(k, k)} {v}" for k, v in counts.items()]
    return f"为你找到 {len(blocks)} 条相关结果（{'、'.join(parts)}）："


def _search_followups(pack: PackConfig, plan: dict, blocks: list[dict]) -> list[str]:
    out: list[str] = []
    for b in blocks:
        for f in b.get("followups") or []:
            if f and f not in out:
                out.append(f)
    if not out and plan.get("metrics"):
        out = insights.suggest_followups(pack, plan)
    if not out:
        out = [e.get("q") for e in (pack.routing.get("home_examples") or []) if e.get("q")][:3]
    return out[:4]


def ask(
    question: str,
    *,
    session_id: str | None = None,
    role_id: str | None = None,
    force: str | None = None,
    pack_id: str | None = None,
    persist: bool = True,
    _allow_compound: bool = True,
    _context_entities: dict | None = None,
) -> dict:
    question = (question or "").strip()
    if not question:
        raise ValueError("问题不能为空")
    t0 = time.perf_counter()
    pack = pack_mod.load_pack(pack_id) if pack_id else pack_mod.active_pack()
    ds = datasources.get_datasource(pack.datasource_id)
    if not ds:
        raise ValueError("当前配置包绑定的数据源不存在")
    role = pack.role(role_id or "province", strict=bool(role_id))
    if persist:
        session = _get_session(session_id, pack.id, role["id"], question)
        last_plan, history, last_entities = _session_context(session["id"])
    else:
        session = {"id": "eval", "title": "评测"}
        last_plan, history, last_entities = None, [], {}
    llm_settings = llm.get_llm_settings()
    llm_available = bool(llm_settings["available"] and llm_settings["mode"] != "local")
    entities = apis.extract_entities(pack, question, ds)
    ctx_entities = _context_entities or last_entities or {}
    entities = apis.merge_entities(pack, entities, ctx_entities)
    role_trace = {"id": role["id"], "name": role["name"]}
    base_thresholds = {"route": 0.72, "clarify": 0.4}

    # 1) chitchat / capability
    if not force:
        chat = conversation.detect_chitchat(pack, question)
        if chat:
            msg = _blank_msg(question, session, role, confidence=1.0)
            msg.update({"path": "chitchat", "engine": "rule", "result_type": "chitchat", "insight": chat["insight"], "followups": chat["followups"]})
            trace = {
                "decision": "chitchat", "chosen": "chitchat", "candidates": [], "thresholds": base_thresholds, "rules_hit": [],
                "plan": {}, "entities": {k: v for k, v in entities.items() if v}, "capabilities": chat.get("capabilities"),
                "role": role_trace, "context": {},
            }
            return _finalize(msg, trace, t0, persist=persist, role=role, session=session)

    # 2) compound questions
    if _allow_compound and not force:
        parts = conversation.split_compound(question, pack)
        if parts:
            sub_msgs: list[dict] = []
            ctx = ctx_entities
            for part in parts:
                sub = ask(part, role_id=role_id, pack_id=pack.id, persist=False, _allow_compound=False, _context_entities=ctx)
                sub_msgs.append(sub)
                if sub.get("trace", {}).get("entities"):
                    ctx = sub["trace"]["entities"]
            ok_subs = [s for s in sub_msgs if s.get("status") == "ok" and s.get("result_type") not in ("clarify", "refused", "text")]
            if len(ok_subs) >= 2:
                blocks = [_to_block(s) for s in sub_msgs]
                msg = _blank_msg(question, session, role, confidence=round(sum(float(s.get("confidence", 0)) for s in sub_msgs) / len(sub_msgs), 3))
                msg.update({
                    "path": "multi", "engine": "local", "result_type": "multi",
                    "insight": f"我把你的问题拆成了 {len(sub_msgs)} 件事，分别回答如下：",
                    "followups": _merge_followups(sub_msgs),
                })
                trace = {
                    "decision": "compound", "chosen": "multi", "candidates": [], "thresholds": base_thresholds, "rules_hit": [],
                    "plan": {}, "entities": {k: v for k, v in entities.items() if v}, "blocks": blocks,
                    "role": role_trace, "context": _context_from_blocks(blocks),
                }
                return _finalize(msg, trace, t0, persist=persist, role=role, session=session)

    plan = planner.plan_question(pack, question, last_plan)
    plan, ctx_used = conversation.apply_context(pack, ds, question, plan, last_plan, ctx_entities, entities, role=role)
    ctx_label = f"{ctx_used['entity']}={ctx_used['label']}" if ctx_used else ""

    # 3) "why" diagnostics
    if not force and conversation.is_why_question(question):
        base_plan = plan if (plan.get("metrics") and (plan.get("time") or plan.get("dimensions") or plan.get("filters"))) else (last_plan or plan)
        if base_plan and base_plan.get("metrics"):
            diag = conversation.diagnose(pack, ds, base_plan, role)
            if diag:
                msg = _blank_msg(question, session, role, confidence=0.9)
                msg.update({"path": "analysis", "engine": "local", "result_type": "analysis", "insight": diag["insight"], "followups": insights.suggest_followups(pack, base_plan)})
                trace = {
                    "decision": "analysis", "chosen": "analysis", "candidates": [], "thresholds": base_thresholds, "rules_hit": [],
                    "plan": base_plan, "entities": {k: v for k, v in entities.items() if v}, "blocks": diag["blocks"],
                    "analysis": diag["analysis"], "role": role_trace, "context": conversation.context_from_plan(base_plan, ctx_label),
                }
                return _finalize(msg, trace, t0, persist=persist, role=role, session=session)
        msg = _blank_msg(question, session, role, confidence=0.6)
        examples = [e.get("q") for e in (pack.routing.get("home_examples") or []) if e.get("q")]
        example = examples[0] if examples else "某个指标"
        default_metric = pack.routing.get("default_metric") or (pack.metrics[0]["name"] if pack.metrics else "指标")
        msg.update({
            "path": "chitchat", "engine": "rule", "result_type": "chitchat",
            "insight": f"你想分析哪个指标变化的原因？可以先问我一个指标问题（例如「{example}」），再接着问「为什么下降」；也可以直接问「为什么{default_metric}变化」。",
            "followups": examples[:3],
        })
        trace = {
            "decision": "chitchat", "chosen": "chitchat", "candidates": [], "thresholds": base_thresholds, "rules_hit": [],
            "plan": plan, "entities": {k: v for k, v in entities.items() if v}, "role": role_trace, "context": {},
        }
        return _finalize(msg, trace, t0, persist=persist, role=role, session=session)

    routing = retrieval.build_candidates(pack, question, plan, llm_available=llm_available, engine_mode=llm_settings["mode"], role=role, entities=entities)
    decision = routing["decision"]
    chosen = routing["chosen"]

    # 3.6) search/QA boundary: never execute transactions or write actions
    tx = conversation.detect_transaction(pack, question)
    if tx:
        strong_local = any(
            c.get("path") in ("metric", "faq", "api", "example") and c.get("score", 0) >= routing["thresholds"]["route"]
            for c in routing.get("candidates") or []
        )
        if not strong_local:
            msg = _blank_msg(question, session, role, confidence=0.0)
            msg.update({
                "path": "refuse", "engine": "rule", "result_type": "refused", "status": "refused",
                "insight": f"我是搜索与问数引擎，只负责信息检索、指标查询、知识问答与分析，不执行订票、支付、下单、退款、审批等交易或写操作（识别到：{tx['matched']}）。你可以问我业务数据、指标口径、实体档案或功能入口。",
            })
            trace = {
                "decision": "out_of_scope", "chosen": "refuse", "candidates": routing["candidates"], "thresholds": routing["thresholds"],
                "rules_hit": routing["rules_hit"], "plan": plan, "entities": {k: v for k, v in entities.items() if v},
                "transaction": tx, "role": role_trace, "context": {},
            }
            return _finalize(msg, trace, t0, persist=persist, role=role, gap_reason="transaction", session=session)

    # 3.5) explicit search-only mode (POST /api/search or force="search")
    if force == "search":
        blocks = _build_search_blocks(pack, ds, question, plan, routing, role, entities)
        if not blocks:
            cross = _cross_pack_suggestion(pack, question)
            if cross:
                msg = _blank_msg(question, session, role, confidence=round(float(cross.get("score", 0.8)), 3))
                trace = {
                    "decision": "search", "chosen": "search", "candidates": routing["candidates"], "thresholds": routing["thresholds"],
                    "rules_hit": routing["rules_hit"], "plan": plan, "entities": {k: v for k, v in entities.items() if v},
                    "role": role_trace, "context": {},
                }
                _apply_cross_pack(msg, trace, pack, question, cross)
                msg["blocks"] = trace["blocks"]
                return _finalize(msg, trace, t0, persist=persist, role=role, session=session)
        msg = _blank_msg(question, session, role, confidence=max([float(b.get("score", 0)) for b in blocks], default=0.0))
        msg.update({
            "path": "search", "engine": "rule", "result_type": "search",
            "insight": _search_lead(blocks) if blocks else "没有找到相关结果，请尝试更具体的关键词或切换业务频道。",
            "followups": _search_followups(pack, plan, blocks),
        })
        msg["blocks"] = blocks
        trace = {
            "decision": "search", "chosen": "search", "candidates": routing["candidates"], "thresholds": routing["thresholds"],
            "rules_hit": routing["rules_hit"], "plan": plan, "entities": {k: v for k, v in entities.items() if v},
            "blocks": blocks, "search": {"query": question, "total": len(blocks), "forced": True}, "role": role_trace,
            "context": _context_from_blocks(blocks),
        }
        return _finalize(msg, trace, t0, persist=persist, role=role, session=session)

    if force:
        if force == "llm_sql" and not llm_available:
            force = None
        if force:
            decision, chosen = "route", force

    # 4) general search mode (multi-source results)
    if not force and _should_search(pack, question, plan, routing, entities, ds, role=role):
        blocks = _build_search_blocks(pack, ds, question, plan, routing, role, entities)
        if blocks:
            msg = _blank_msg(question, session, role, confidence=max(float(b.get("score", 0)) for b in blocks))
            msg.update({
                "path": "search", "engine": "rule", "result_type": "search",
                "insight": _search_lead(blocks), "followups": _search_followups(pack, plan, blocks),
            })
            msg["blocks"] = blocks
            trace = {
                "decision": "search", "chosen": "search", "candidates": routing["candidates"], "thresholds": routing["thresholds"],
                "rules_hit": routing["rules_hit"], "plan": plan, "entities": {k: v for k, v in entities.items() if v},
                "blocks": blocks, "search": {"query": question, "total": len(blocks)}, "role": role_trace,
                "context": _context_from_blocks(blocks),
            }
            return _finalize(msg, trace, t0, persist=persist, role=role, session=session)

    msg = _blank_msg(question, session, role, plan)
    msg["path"] = chosen or ""
    trace: dict[str, Any] = {
        "decision": decision, "chosen": chosen, "candidates": routing["candidates"], "thresholds": routing["thresholds"],
        "rules_hit": routing["rules_hit"], "plan": plan, "entities": {k: v for k, v in entities.items() if v},
        "llm_available": llm_available, "engine_mode": llm_settings["mode"], "role": role_trace,
        "context": conversation.context_from_plan(plan, ctx_label),
    }
    gap_reason = ""
    cross_done = False
    definitional = bool(re.search(r"什么是|是什么|怎么算|如何计算|怎么计算|区别|口径|含义|定义|指什么", question))
    short_query = len(question.strip()) <= 8 and not plan.get("metrics") and not plan.get("dimensions") and not plan.get("time") and not plan.get("filters")
    if decision == "route" and chosen == "llm_sql" and (definitional or short_query):
        strong_local = any(c["path"] in ("metric", "faq", "api", "example") and c["score"] >= routing["thresholds"]["route"] for c in routing["candidates"])
        if not strong_local:
            cross = _cross_pack_suggestion(pack, question)
            if cross:
                _apply_cross_pack(msg, trace, pack, question, cross)
                gap_reason = None
                cross_done = True

    try:
        if cross_done:
            pass
        elif decision == "route" and chosen == "api":
            api_cands = sorted([c for c in routing["candidates"] if c["path"] == "api"], key=lambda c: c["score"], reverse=True)
            cand = api_cands[0] if api_cands else None
            if cand is None:
                for m in apis.match_apis(pack, question, entities):
                    if m["params_ready"]:
                        cand = {"api_id": m["api"]["id"], "params": m["params"]}
                        break
            api = next((a for a in pack.apis if cand and a["id"] == cand.get("api_id")), None)
            if not api:
                raise RuntimeError("未找到匹配的业务接口")
            result = apis.invoke_api(pack, api, cand.get("params") or {}, ds)
            msg["engine"] = "api"
            msg["path"] = "api"
            msg["explanation"] = f"调用业务接口「{api['name']}」：{api.get('description', '')}"
            if not result.get("ok"):
                msg["status"] = "error"
                msg["error"] = result.get("error", "接口调用失败")
                msg["insight"] = f"业务接口「{api['name']}」调用未成功：{msg['error']}"
                msg["result_type"] = "text"
            else:
                allowed, deny_msg = apis.check_api_permission(role, result["data"])
                if not allowed:
                    msg["status"] = "refused"
                    msg["insight"] = deny_msg
                    msg["result_type"] = "refused"
                    gap_reason = "permission"
                else:
                    fields = result["fields"]
                    msg["columns"] = ["字段", "值"]
                    msg["rows"] = [[f["label"], f["value"]] for f in fields]
                    msg["row_count"] = len(fields)
                    msg["result_type"] = "api"
                    src = result["data"].get("source")
                    msg["insight"] = f"已通过业务接口「{api['name']}」获取到数据" + (f"（来源：{src}）" if src else "") + "。"
                    trace["api"] = {"name": api["name"], "params": cand.get("params"), "deep_link": result.get("deep_link", ""), "data": result["data"], "fields": fields}
                    msg["followups"] = []
        elif decision == "route" and chosen == "faq":
            cand = next((c for c in routing["candidates"] if c["path"] == "faq"), None)
            faq = next((f for f in pack.faqs if cand and f["id"] == cand.get("faq_id")), None)
            if not faq:
                raise RuntimeError("未找到匹配的知识问答")
            msg["engine"] = "faq"
            msg["path"] = "faq"
            msg["result_type"] = "faq"
            msg["insight"] = faq["answer"]
            msg["explanation"] = f"命中知识问答「{faq['question']}」"
            trace["faq"] = {"question": faq["question"], "answer": faq["answer"]}
        elif decision == "route" and chosen == "metric":
            res = _metric_result(pack, ds, plan, role, question)
            msg.update({k: res[k] for k in ("sql", "columns", "rows", "row_count", "elapsed_ms", "chart", "insight", "followups", "result_type", "engine", "explanation")})
            msg["confidence"] = plan.get("confidence", 0)
            if res.get("masked_columns"):
                trace["masked_columns"] = res["masked_columns"]
            if res.get("comparison"):
                trace["comparison"] = res["comparison"]
        elif decision == "route" and chosen == "example":
            if role.get("row_rules"):
                if plan.get("metrics") and plan.get("base_table"):
                    res = _metric_result(pack, ds, plan, role, question)
                    msg.update({k: res[k] for k in ("sql", "columns", "rows", "row_count", "elapsed_ms", "chart", "insight", "followups", "result_type", "engine", "explanation")})
                    msg["engine"] = "local"
                    trace["example_blocked"] = "当前角色启用了行级权限，示例复用已切换为语义层查询（自动注入行级规则）"
                else:
                    raise RuntimeError("当前角色启用了行级权限，无法直接复用示例 SQL，请换一种更具体的问法")
            else:
                cand = next((c for c in routing["candidates"] if c["path"] == "example"), None)
                ex = next((e for e in pack.examples if cand and e["id"] == cand.get("example_id")), None)
                if not ex:
                    raise RuntimeError("未找到匹配的示例")
                res = sql_guard.execute_sql(ds, ex["sql"])
                rows, masked_cols = insights.mask_rows(res["columns"], res["rows"], role)
                msg.update({
                    "sql": res["sql"], "columns": res["columns"], "rows": rows, "row_count": res["row_count"], "elapsed_ms": res["elapsed_ms"],
                    "chart": insights.infer_chart(plan, res["columns"], rows, "table"), "insight": f"已复用已验证示例「{ex['question']}」的 SQL 口径完成查询，共返回 {res['row_count']} 行结果。",
                    "followups": insights.suggest_followups(pack, plan) if plan.get("metrics") else [], "result_type": "table", "engine": "example",
                    "explanation": f"复用已验证示例：{ex['question']}",
                })
                if masked_cols:
                    trace["masked_columns"] = masked_cols
        elif decision == "route" and chosen == "llm_sql":
            try:
                res = _llm_result(pack, ds, question, history, role, plan)
                msg.update({k: res[k] for k in ("sql", "columns", "rows", "row_count", "elapsed_ms", "chart", "insight", "followups", "result_type", "engine", "explanation")})
                msg["confidence"] = round(float(plan.get("confidence", 0.6)) * 0.5 + 0.45, 3)
                if res.get("repair_note"):
                    trace["repair_note"] = res["repair_note"]
                if res.get("masked_columns"):
                    trace["masked_columns"] = res["masked_columns"]
            except llm.LLMRefusal as exc:
                cross = _cross_pack_suggestion(pack, question)
                if cross:
                    _apply_cross_pack(msg, trace, pack, question, cross)
                    gap_reason = None
                else:
                    msg["status"] = "refused"
                    msg["result_type"] = "refused"
                    msg["path"] = "refuse"
                    msg["engine"] = "llm"
                    msg["insight"] = f"抱歉，我暂时无法回答这个问题：{str(exc).rstrip('。.;；')}。该问题已记录到「能力缺口」，管理员补充指标、术语或示例后即可支持。"
                    gap_reason = "refuse"
            except (llm.LLMError, sql_guard.SqlGuardError) as exc:
                if plan.get("metrics") and plan.get("base_table") and plan.get("confidence", 0) >= routing["thresholds"]["clarify"]:
                    res = _metric_result(pack, ds, plan, role, question)
                    msg.update({k: res[k] for k in ("sql", "columns", "rows", "row_count", "elapsed_ms", "chart", "insight", "followups", "result_type", "engine", "explanation")})
                    msg["engine"] = "local"
                    trace["llm_fallback"] = f"大模型路径失败（{exc}），已回退到语义层确定性查询"
                else:
                    cross = _cross_pack_suggestion(pack, question)
                    if cross:
                        _apply_cross_pack(msg, trace, pack, question, cross)
                        gap_reason = None
                    else:
                        msg["status"] = "error"
                        msg["error"] = str(exc)
                        msg["insight"] = f"大模型生成 SQL 失败：{exc}。已记录该问题，可稍后重试或在管理后台补充示例/术语。"
                        msg["result_type"] = "text"
                        gap_reason = "llm_error"
        elif decision == "clarify":
            msg["status"] = "clarify"
            msg["result_type"] = "clarify"
            msg["path"] = "clarify"
            msg["engine"] = "rule"
            msg["insight"] = "我还不确定你想查什么。请确认下面的理解，或换一种更具体的问法（说明指标、时间范围和分组维度）："
            trace["options"] = _clarify_options(pack, routing, llm_available)
            gap_reason = "clarify"
            if not trace["options"]:
                cross = _cross_pack_suggestion(pack, question)
                if cross:
                    _apply_cross_pack(msg, trace, pack, question, cross)
                    gap_reason = None
        else:
            cross = _cross_pack_suggestion(pack, question)
            if cross:
                _apply_cross_pack(msg, trace, pack, question, cross)
                gap_reason = None
            else:
                msg["status"] = "refused"
                msg["result_type"] = "refused"
                msg["path"] = "refuse"
                msg["engine"] = "rule"
                msg["insight"] = "抱歉，我暂时无法回答这个问题：它超出了当前配置包覆盖的业务范围，或表述过于模糊。该问题已记录到「能力缺口」，管理员补充指标、术语或示例后即可支持。"
                gap_reason = "refuse"
    except sql_guard.SqlGuardError as exc:
        msg["status"] = "error"
        msg["error"] = str(exc)
        msg["insight"] = f"查询执行失败：{exc}"
        msg["result_type"] = "text"
        gap_reason = "sql_error"
    except Exception as exc:  # pragma: no cover
        msg["status"] = "error"
        msg["error"] = str(exc)
        msg["insight"] = f"处理失败：{exc}"
        msg["result_type"] = "text"
        gap_reason = "error"

    if decision == "route" and chosen in ("api", "faq", "example"):
        path_scores = [c["score"] for c in routing["candidates"] if c["path"] == chosen]
        if path_scores:
            msg["confidence"] = round(max(path_scores), 3)
    return _finalize(msg, trace, t0, persist=persist, role=role, gap_reason=gap_reason, session=session)


def add_feedback(message_id: str, rating: int, comment: str = "", corrected_sql: str | None = None) -> dict:
    tid = tenant_mod.current_tenant()
    with appdb.db() as conn:
        row = conn.execute(
            "SELECT m.* FROM messages m JOIN sessions s ON s.id = m.session_id WHERE m.id = ? AND s.tenant_id = ?",
            (message_id, tid),
        ).fetchone()
    if not row:
        raise KeyError("message not found")
    msg = dict(row)
    example_added = False
    if corrected_sql:
        corrected_sql = corrected_sql.strip()
        if corrected_sql:
            pack = pack_mod.active_pack()
            ds = datasources.get_datasource(pack.datasource_id)
            res = sql_guard.execute_sql(ds, corrected_sql)
            with appdb.db() as conn:
                conn.execute(
                    "INSERT INTO pack_examples(pack_id, question, sql, path, verified, source, created_at) VALUES(?,?,?,?,?,?,?)",
                    (pack.id, msg["question"], res["sql"], "sql", 1, "feedback", appdb.now_iso()),
                )
                conn.execute("UPDATE gaps SET status = 'converted' WHERE question = ? AND status = 'open' AND tenant_id = ?", (msg["question"], tid))
            example_added = True
    with appdb.db() as conn:
        conn.execute("INSERT INTO feedback(message_id, rating, comment, created_at, tenant_id) VALUES(?,?,?,?,?)", (message_id, int(rating), comment or "", appdb.now_iso(), tid))
        if int(rating) > 0:
            conn.execute("UPDATE gaps SET status = 'converted' WHERE question = ? AND status = 'open' AND tenant_id = ?", (msg["question"], tid))
    return {"ok": True, "example_added": example_added}
