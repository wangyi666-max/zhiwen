"""OpenAI-compatible LLM gateway (optional).

The platform is fully functional without an LLM; when one is configured it is
used for constrained Text2SQL (schema + metrics + examples + guardrails) and
optionally for polishing result insights.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any

import httpx

from . import appdb, config, datasources
from .pack import PackConfig
from .retrieval import text_similarity


class LLMError(Exception):
    pass


class LLMRefusal(LLMError):
    """The model deliberately declined to write SQL (out of scope / no suitable table)."""


def get_llm_settings() -> dict[str, Any]:
    s = appdb.get_all_settings()
    base_url = (s.get("llm_base_url") or config.DEFAULT_LLM_BASE_URL or "").strip()
    api_key = (s.get("llm_api_key") or config.ENV_LLM_API_KEY or "").strip()
    model = (s.get("llm_model") or config.DEFAULT_LLM_MODEL or "").strip()
    mode = (s.get("engine_mode") or config.DEFAULT_ENGINE_MODE).strip()
    return {
        "base_url": base_url,
        "api_key": api_key,
        "model": model,
        "mode": mode,
        "available": bool(api_key and base_url and model),
    }


def public_settings() -> dict[str, Any]:
    s = get_llm_settings()
    key = s["api_key"]
    masked = ""
    if key:
        masked = key[:3] + "****" + key[-4:] if len(key) > 8 else "****"
    return {
        "base_url": s["base_url"], "model": s["model"], "mode": s["mode"],
        "available": s["available"], "api_key_masked": masked, "api_key_set": bool(key),
        "env_api_key": bool(config.ENV_LLM_API_KEY),
    }


def _endpoint(base_url: str) -> str:
    b = base_url.rstrip("/")
    if b.endswith("/chat/completions"):
        return b
    if b.endswith("/v1") or b.endswith("/v1beta") or "/compatible-mode/v1" in b:
        return b + "/chat/completions"
    return b + "/v1/chat/completions"


def chat(messages: list[dict], *, temperature: float = 0.0, max_tokens: int = 1500, timeout: float | None = None) -> str:
    s = get_llm_settings()
    if not s["available"]:
        raise LLMError("尚未配置大模型（请在管理后台 → 模型设置中填写 Base URL、API Key 与模型名）")
    url = _endpoint(s["base_url"])
    payload = {"model": s["model"], "messages": messages, "temperature": temperature, "max_tokens": max_tokens, "stream": False}
    try:
        with httpx.Client(timeout=timeout or config.LLM_TIMEOUT_SECONDS) as client:
            resp = client.post(url, json=payload, headers={"Authorization": f"Bearer {s['api_key']}", "Content-Type": "application/json"})
    except httpx.TimeoutException as exc:
        raise LLMError("大模型请求超时，请检查网络或 Base URL") from exc
    except httpx.HTTPError as exc:
        raise LLMError(f"无法连接大模型服务：{exc}") from exc
    if resp.status_code >= 400:
        detail = resp.text[:300]
        if resp.status_code in (401, 403):
            raise LLMError("大模型鉴权失败（401/403），请检查 API Key")
        raise LLMError(f"大模型返回错误 {resp.status_code}：{detail}")
    try:
        data = resp.json()
        return data["choices"][0]["message"]["content"] or ""
    except Exception as exc:
        raise LLMError(f"无法解析大模型响应：{exc}") from exc


def _extract_json(text: str) -> dict:
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?\s*", "", t)
    t = re.sub(r"\s*```$", "", t)
    try:
        return json.loads(t)
    except Exception:
        pass
    start = t.find("{")
    end = t.rfind("}")
    if start >= 0 and end > start:
        try:
            return json.loads(t[start : end + 1])
        except Exception:
            pass
    raise LLMError("大模型没有返回合法的 JSON")


def build_schema_text(pack: PackConfig, ds: dict) -> str:
    try:
        tables = datasources.introspect(ds)
    except Exception:
        tables = []
    table_notes = {t["table_name"]: t for t in pack.tables}
    col_notes = {(c["table_name"], c["column_name"]): c for c in pack.columns}
    lines: list[str] = []
    for t in tables:
        name = t["table_name"]
        note = table_notes.get(name)
        desc = note["description"] if note else ""
        lines.append(f"表 {name}（{t['row_count']} 行）{('：' + desc) if desc else ''}")
        col_parts = []
        for c in t["columns"]:
            cn = col_notes.get((name, c["name"]))
            extra = f" -- {cn['description']}" if cn and cn.get("description") else ""
            samples = ""
            if c.get("sample_values") and len(c["sample_values"]) <= 8:
                sv = ", ".join(str(x) for x in c["sample_values"][:5])
                samples = f" 例:{sv}"
            col_parts.append(f"  {c['name']} {c['type']}{extra}{samples}")
        lines.extend(col_parts)
    joins = [j for j in pack.joins]
    if joins:
        lines.append("表关联（请使用以下别名与关联条件）：")
        for j in joins:
            bases = "、".join(j.get("base_tables") or []) or "所有事实表"
            lines.append(f"  {j['join_type']} {j['table_name']} {j['alias']} ON {j['on_clause']}（适用基表：{bases}）")
    return "\n".join(lines)


def build_metrics_text(pack: PackConfig) -> str:
    lines = []
    for m in pack.metrics:
        aliases = "、".join(m.get("aliases") or [])
        lines.append(f"- {m['name']}（别名：{aliases}）：{m.get('description', '')}；SQL 片段：{m['expression']}；基表：{m['base_table']}；单位：{m.get('unit', '')}")
    return "\n".join(lines)


def build_terms_text(pack: PackConfig) -> str:
    lines = []
    for t in pack.terms:
        if t.get("apply_kind") == "filter":
            lines.append(f"- {t['name']}（别名：{'、'.join(t.get('aliases') or [])}）：{t.get('description', '')}；筛选条件：{t['apply_value']}")
        elif t.get("apply_kind") == "time":
            lines.append(f"- {t['name']}（别名：{'、'.join(t.get('aliases') or [])}）：{t.get('description', '')}；时间口径：{t['apply_value']}")
        else:
            lines.append(f"- {t['name']}：{t.get('description', '')}")
    return "\n".join(lines)


def build_examples_text(pack: PackConfig, question: str, k: int = 5) -> str:
    scored = sorted(pack.examples, key=lambda e: text_similarity(question, e["question"]), reverse=True)[:k]
    lines = []
    for e in scored:
        lines.append(f"问题：{e['question']}\nSQL：{e['sql']}")
    return "\n\n".join(lines)


def _role_text(role: dict | None) -> str:
    if not role:
        return ""
    rules = []
    for r in role.get("row_rules") or []:
        rules.append(f"必须在 WHERE 中加入 {r['column_ref']} = '{r['value']}'")
    for c in role.get("col_rules") or []:
        rules.append(f"列 {c.get('column')} 需要脱敏（{c.get('action')}）")
    if not rules:
        return ""
    return "当前用户角色：" + role.get("name", "") + "。权限约束：" + "；".join(rules) + "。"


def build_sql_messages(pack: PackConfig, ds: dict, question: str, history: list[dict] | None = None, role: dict | None = None) -> list[dict]:
    routing = pack.routing
    time_cols = routing.get("time_columns") or {}
    time_rules = []
    for base, tc in time_cols.items():
        if tc.get("type") == "month":
            time_rules.append(f"{base} 的时间列是 {tc['column']}（格式 YYYY-MM，筛选写法：{tc['column']} >= '2026-01' AND {tc['column']} <= '2026-11'）")
        else:
            time_rules.append(f"{base} 的时间列是 {tc['column']}（格式 YYYY-MM-DD HH:MM:SS，筛选写法：{tc['column']} >= '2026-01-01' AND {tc['column']} < '2027-01-01'）")
    system = (
        "你是企业级数据分析师，负责把中文业务问题转换成准确、可执行的 SQLite 查询。\n"
        "硬性规则：\n"
        "1. 只输出一条只读 SELECT（可使用 WITH），禁止任何 DDL/DML/PRAGMA/ATTACH。\n"
        "2. 只能使用下方列出的表和字段，禁止编造字段；字段含义以注释为准。\n"
        "3. 优先使用「指标口径」中给定的 SQL 片段，保持业务口径一致。\n"
        "4. 输出列请使用中文别名（AS \"中文名\"），时间趋势按时间升序，排行类按指标降序并加 LIMIT。\n"
        "5. 明细类问题返回必要字段并 ORDER BY 时间 DESC LIMIT 20~50；聚合查询不需要 LIMIT 时请加 LIMIT 200。\n"
        "6. 若问题涉及实时位置、企业档案等业务系统数据，不要编造，返回 sql 为空字符串并在 explanation 说明。\n"
        "7. 只输出一个 JSON 对象，不要输出 Markdown 代码块，格式："
        "{\"sql\": \"...\", \"explanation\": \"一句话说明查询口径\", \"confidence\": 0.0~1.0, \"chart\": {\"type\": \"bar|line|pie|table\", \"x\": \"X轴列名\", \"y\": [\"指标列名\"]}}\n"
    )
    user = (
        f"【数据库结构】\n{build_schema_text(pack, ds)}\n\n"
        f"【指标口径】\n{build_metrics_text(pack)}\n\n"
        f"【业务术语与规则】\n{build_terms_text(pack)}\n\n"
        f"【时间字段规则】\n" + "\n".join(time_rules) + "\n\n"
        f"【参考示例】\n{build_examples_text(pack, question)}\n\n"
        + (_role_text(role) + "\n\n" if _role_text(role) else "")
        + (f"【多轮对话上下文】\n{history[-1]}\n\n" if history else "")
        + f"【用户问题】\n{question}\n\n请输出 JSON："
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def generate_sql(pack: PackConfig, ds: dict, question: str, history: list[dict] | None = None, role: dict | None = None) -> dict[str, Any]:
    messages = build_sql_messages(pack, ds, question, history, role)
    content = chat(messages, temperature=0.0, max_tokens=1400)
    data = _extract_json(content)
    sql = (data.get("sql") or "").strip()
    if not sql:
        raise LLMRefusal(data.get("explanation") or "大模型未能生成 SQL")
    return {
        "sql": sql,
        "explanation": data.get("explanation") or "",
        "confidence": float(data.get("confidence") or 0.75),
        "chart": data.get("chart") or {},
    }


def repair_sql(pack: PackConfig, ds: dict, question: str, bad_sql: str, error: str, role: dict | None = None) -> dict[str, Any]:
    messages = build_sql_messages(pack, ds, question, None, role)
    messages.append({"role": "assistant", "content": json.dumps({"sql": bad_sql}, ensure_ascii=False)})
    messages.append({"role": "user", "content": f"上面的 SQL 执行失败，错误信息：{error}。请修正后重新输出同样格式的 JSON。"})
    content = chat(messages, temperature=0.0, max_tokens=1400)
    data = _extract_json(content)
    sql = (data.get("sql") or "").strip()
    if not sql:
        raise LLMError("大模型修复 SQL 失败")
    return {"sql": sql, "explanation": data.get("explanation") or "", "confidence": float(data.get("confidence") or 0.7), "chart": data.get("chart") or {}}


def generate_insight(question: str, columns: list[str], rows: list[list], sql: str) -> str | None:
    sample = rows[:20]
    prompt = (
        "请基于以下查询结果，用 1-3 句简洁的中文给出结论。要求：只能使用结果中出现的数字，不得编造；"
        "指出最大值/最小值/趋势或占比等关键信息；不要输出 SQL 或 Markdown 表格。\n"
        f"问题：{question}\n列：{columns}\n数据（最多20行）：{json.dumps(sample, ensure_ascii=False)}\nSQL：{sql}"
    )
    try:
        text = chat([{"role": "user", "content": prompt}], temperature=0.2, max_tokens=300)
        return text.strip() or None
    except LLMError:
        return None


def test_connection() -> dict[str, Any]:
    start = time.perf_counter()
    try:
        reply = chat([{"role": "user", "content": "请只回复四个字：连接成功"}], temperature=0, max_tokens=20, timeout=60)
        return {"ok": True, "latency_ms": round((time.perf_counter() - start) * 1000, 1), "reply": reply.strip()[:60], "model": get_llm_settings()["model"]}
    except LLMError as exc:
        return {"ok": False, "error": str(exc), "latency_ms": round((time.perf_counter() - start) * 1000, 1)}
