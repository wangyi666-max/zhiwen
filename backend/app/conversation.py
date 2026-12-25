"""Conversational search layer: chitchat, compound questions, entity/knowledge/module
search, pronoun resolution and "why" diagnostics.

The deterministic planner answers "what is the number"; this module makes the
assistant behave like a general search engine: it understands the whole turn,
looks across every configured source (metrics, entities, APIs, knowledge,
modules) and returns a ranked set of result blocks instead of a single route.
"""
from __future__ import annotations

import copy
import re
import sqlite3
from datetime import date, timedelta
from typing import Any

from . import config, datasources, insights, planner, retrieval, sql_guard
from .pack import PackConfig

GREET_RE = re.compile(r"^(你好|您好|hi|hello|嗨|哈喽|在吗|早上好|上午好|下午好|晚上好|早安)[!！。.~～\s]*$", re.I)
THANKS_RE = re.compile(r"^(谢谢|感谢|多谢|好的|明白了|知道了|ok|okay|收到|辛苦了)[!！。.~～\s]*$", re.I)
CAP_RE = re.compile(r"你能做什么|你会什么|有什么功能|怎么用|能帮我做什么|支持什么|帮助|help|你是谁|你叫什么|介绍一下你|自我介绍|能干什么", re.I)
WHY_RE = re.compile(r"为什么|为何|原因|归因|怎么回事|怎么会|啥原因|什么导致|为啥")
NAV_RE = re.compile(r"哪里|怎么|如何|打开|进入|跳转|页面|入口|功能|在哪|去哪|查看|找到")
SEARCH_VERB_RE = re.compile(r"^(搜索|搜一下|搜搜|查一下|查查|查找|找一下|找找|帮我找|帮我查|看看|看一下|请问一下)")
STRONG_SPLIT_RE = re.compile(r"[，,；;。]?\s*(?:顺便|顺带|同时|以及|还有|另外|并且|然后|再帮我|再查|并帮我|并查)\s*(?:帮我|帮忙)?\s*(?:看看|查一下|查查|查|看|问)?")
LEAD_RE = re.compile(r"^(请问|请帮我|帮我|帮忙|我想知道|我想查|我想看|告诉我|查一下|查查|查询|查找|搜索|搜一下|搜搜|找一下|找找|看看|看一下|看下|打开|进入|显示|给我看|给我)\s*")
TAIL_RE = re.compile(r"(的档案|档案|的资料|资料|的信息|信息|的详情|详情|的情况|情况|是谁|是什么|在哪|在哪里|吗|呢|呀|啊|[？?。!！~～])+$")
_BASE_TOKEN_SPLIT = r"现在|今天|今年|去年|明年|目前|当前|实时|的|了|吗|呢|啊|呀|在哪|在哪里|哪里|是谁|是什么|什么|怎么样|怎么|如何|多少|几次|有哪些|查询|查一下|查查|看看|看一下|帮我|请问|一下|情况|档案|资料|信息|详情|数据|统计|分析|以及|\d{4}年|\d{1,2}月|\d{1,2}日|[，,；;。！!？?、\s]"
FOLLOWUP_START_RE = re.compile(r"^(那|那么|如果|换成|改成|只看|再按|再看|其中|继续|同样|它|他|她|这|该|按|和|与|及)")


def _routing(pack: PackConfig) -> dict:
    return pack.routing or {}


def _entities_cfg(pack: PackConfig) -> list[dict]:
    return list(_routing(pack).get("entities") or [])


def _knowledge_cfg(pack: PackConfig) -> list[dict]:
    return list(_routing(pack).get("knowledge") or [])


def _modules_cfg(pack: PackConfig) -> list[dict]:
    return list(_routing(pack).get("modules") or [])


def _pronoun_re(pack: PackConfig) -> re.Pattern:
    parts = ["它", "他", "她"]
    names: set[str] = set()
    for e in _entities_cfg(pack):
        if e.get("name"):
            names.add(e["name"])
        parts.extend(e.get("pronouns") or [])
    for d in pack.dimensions:
        if d.get("kind") == "entity" and d.get("name"):
            names.add(d["name"])
    for name in names:
        parts.extend([f"这个{name}", f"该{name}", f"这家{name}", f"这{name}"])
    return re.compile("|".join(re.escape(p) for p in sorted(set(parts), key=len, reverse=True)))


def _token_split_re(pack: PackConfig) -> re.Pattern:
    terms: set[str] = set()
    for d in pack.dimensions:
        terms.add(d.get("name", ""))
        terms.update(d.get("aliases") or [])
    for m in pack.metrics:
        terms.add(m.get("name", ""))
        terms.update(m.get("aliases") or [])
    for e in _entities_cfg(pack):
        terms.add(e.get("name", ""))
    for a in pack.apis:
        terms.add(a.get("name", ""))
        terms.update(a.get("aliases") or [])
    for mod in _modules_cfg(pack):
        terms.add(mod.get("name", ""))
        terms.update(mod.get("keywords") or [])
    for t in pack.terms:
        terms.add(t.get("name", ""))
        terms.update(t.get("aliases") or [])
    terms = sorted({t for t in terms if t and len(t) >= 2}, key=len, reverse=True)
    parts = [_BASE_TOKEN_SPLIT] + [re.escape(t) for t in terms]
    return re.compile("(?:" + "|".join(parts) + ")")


def _escape(v: Any) -> str:
    return str(v).replace("'", "''")


def _ident(name: str) -> str:
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name or ""):
        raise ValueError(f"invalid identifier: {name}")
    return name


def _open_ro(ds: dict) -> sqlite3.Connection:
    path = datasources.sqlite_path(ds)
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _clean_query(question: str) -> str:
    q = (question or "").strip()
    q = LEAD_RE.sub("", q)
    q = TAIL_RE.sub("", q)
    return q.strip(" ，,；;。！!？?~～")


def _entity_tokens(pack: PackConfig, question: str) -> list[str]:
    q = (question or "").strip()
    tokens: list[str] = []
    cleaned = _clean_query(q)
    if cleaned:
        tokens.append(cleaned)
    for chunk in _token_split_re(pack).split(cleaned):
        chunk = chunk.strip(" ，,；;。！!？?~～")
        if len(chunk) >= 2:
            tokens.append(chunk)
    seen: list[str] = []
    for t in sorted(tokens, key=len, reverse=True):
        if t and t not in seen:
            seen.append(t)
    return seen[:8]


def _dimension_values(pack: PackConfig) -> set[str]:
    vals: set[str] = set()
    for d in pack.dimensions:
        for v in d.get("values") or []:
            vals.add(str(v))
    return vals


# ---------------------------------------------------------------------------
# chitchat / capability
# ---------------------------------------------------------------------------

def capability_summary(pack: PackConfig) -> dict:
    routing = _routing(pack)
    examples = [e.get("q") for e in (routing.get("home_examples") or []) if e.get("q")]
    if not examples:
        examples = [e["question"] for e in pack.examples[:3]] + [f["question"] for f in pack.faqs[:2]]
    return {
        "pack": pack.name,
        "metrics": len(pack.metrics),
        "dimensions": len(pack.dimensions),
        "entities": [e.get("name") for e in _entities_cfg(pack)],
        "knowledge": len(_knowledge_cfg(pack)) + len(pack.faqs),
        "apis": len([a for a in pack.apis if a.get("enabled", True)]),
        "modules": [m.get("name") for m in _modules_cfg(pack)],
        "examples": examples[:4],
    }


def detect_chitchat(pack: PackConfig, question: str) -> dict | None:
    q = (question or "").strip()
    if not q:
        return None
    cap = capability_summary(pack)
    ent_names = "、".join(cap["entities"]) if cap["entities"] else "业务实体"
    if GREET_RE.match(q):
        return {
            "kind": "greeting",
            "insight": f"你好，我是智问。当前业务包是「{pack.name}」，我可以帮你查指标、查{ent_names}、问业务知识、调业务接口，也能带你找到功能入口。直接说你想查什么就行。",
            "followups": cap["examples"][:3],
            "capabilities": cap,
        }
    if THANKS_RE.match(q):
        return {"kind": "thanks", "insight": "不客气。还想查什么，直接说就行。", "followups": cap["examples"][:2], "capabilities": cap}
    if CAP_RE.search(q):
        mods = "、".join(cap["modules"]) if cap["modules"] else "功能页面"
        return {
            "kind": "capability",
            "insight": (
                f"我是智问，一个配置驱动的通用搜索与问数助手。当前业务包「{pack.name}」包含 {cap['metrics']} 个指标、"
                f"{cap['dimensions']} 个维度、{len(cap['entities'])} 类实体（{ent_names}）、{cap['knowledge']} 条知识、"
                f"{cap['apis']} 个业务接口和 {len(cap['modules'])} 个功能入口（{mods}）。你可以直接问指标、查实体、问知识、调接口，"
                "也可以一句话问多件事，或者接着上一轮用「它」「为什么」继续追问。"
            ),
            "followups": cap["examples"][:4],
            "capabilities": cap,
        }
    return None


# ---------------------------------------------------------------------------
# compound questions
# ---------------------------------------------------------------------------

def _looks_independent(part: str, pack: PackConfig) -> bool:
    p = part.strip()
    if len(p) < 3 or FOLLOWUP_START_RE.match(p):
        return False
    q = p.lower()
    for m in pack.metrics:
        for a in [m["name"], *(m.get("aliases") or [])]:
            if a and a.lower() in q:
                return True
    for a in pack.apis:
        for k in [a.get("name", ""), *(a.get("aliases") or [])]:
            if k and k.lower() in q:
                return True
    for e in _entities_cfg(pack):
        if any(tok and tok.lower() in q for tok in _entity_tokens(pack, p)):
            return True
    for k in _knowledge_cfg(pack):
        if any(t and t in p for t in k.get("tags") or []):
            return True
    for m in _modules_cfg(pack):
        if any(k and k in p for k in [m.get("name", ""), *(m.get("keywords") or [])]):
            return True
    return bool(planner.plan_question(pack, p).get("metrics"))


def split_compound(question: str, pack: PackConfig) -> list[str] | None:
    q = (question or "").strip()
    if not q or len(q) < 6:
        return None
    parts = [p.strip(" ，,；;。") for p in STRONG_SPLIT_RE.split(q) if p and len(p.strip(" ，,；;。")) >= 2]
    if len(parts) >= 2:
        return parts
    if re.search(r"[，,；;]", q):
        raw = [p.strip() for p in re.split(r"[，,；;]", q) if p.strip()]
        if len(raw) >= 2 and all(_looks_independent(p, pack) for p in raw):
            return raw
    return None


# ---------------------------------------------------------------------------
# entity / knowledge / module search
# ---------------------------------------------------------------------------

def _lookup_value(ds: dict, table: str, key: str, value_col: str, key_val: Any) -> Any:
    try:
        conn = _open_ro(ds)
        try:
            t, k, v = _ident(table), _ident(key), _ident(value_col)
            r = conn.execute(f"SELECT {v} FROM {t} WHERE {k} = ?", (key_val,)).fetchone()
            return r[0] if r else None
        finally:
            conn.close()
    except Exception:
        return None


def _entity_allowed(pack: PackConfig, ds: dict, ent: dict, row: dict, role: dict | None) -> bool:
    if not role:
        return True
    rules = role.get("row_rules") or []
    if not rules:
        return True
    for rule in rules:
        col = rule.get("column_ref") or ""
        val = rule.get("value")
        key = col.split(".")[-1]
        resolved = row.get(key) if key in row else None
        if resolved is None:
            for lk in ent.get("lookups") or []:
                if lk.get("value") == key:
                    resolved = _lookup_value(ds, lk.get("table"), lk.get("key"), lk.get("value"), row.get(lk.get("column")))
                    break
        if resolved is None or str(resolved) != str(val):
            return False
    return True


def search_entities(pack: PackConfig, ds: dict, question: str, limit: int = 3, role: dict | None = None) -> list[dict]:
    cfg = _entities_cfg(pack)
    if not cfg:
        return []
    tokens = _entity_tokens(pack, question)
    if not tokens:
        return []
    hits: dict[str, dict] = {}
    try:
        conn = _open_ro(ds)
    except Exception:
        return []
    try:
        for ent in cfg:
            table = _ident(ent.get("table", ""))
            idc = _ident(ent.get("id_column", ""))
            lab = _ident(ent.get("label_column", ""))
            cols = [_ident(c) for c in (ent.get("search_columns") or [lab])]
            for tok in tokens:
                if len(tok) < 2:
                    continue
                where = " OR ".join(f"{c} LIKE ?" for c in cols)
                try:
                    rows = conn.execute(f"SELECT * FROM {table} WHERE {where} LIMIT ?", [f"%{tok}%"] * len(cols) + [limit]).fetchall()
                except sqlite3.Error:
                    continue
                for r in rows:
                    d = dict(r)
                    if not _entity_allowed(pack, ds, ent, d, role):
                        continue
                    label = str(d.get(lab, ""))
                    if label == tok:
                        score = 0.99
                    elif tok in label:
                        score = 0.94
                    elif len(label) >= 2 and label in tok:
                        score = 0.90
                    else:
                        score = 0.86
                    key = f"{ent.get('name')}:{d.get(idc)}"
                    prev = hits.get(key)
                    if prev is None or score > prev["score"]:
                        hits[key] = {"entity": ent, "row": d, "label": label, "id": d.get(idc), "score": score, "token": tok}
    finally:
        conn.close()
    out = sorted(hits.values(), key=lambda h: (-h["score"], len(h["label"])))
    return out[:limit]


def _entity_fields(pack: PackConfig, ds: dict, ent: dict, row: dict) -> list[dict]:
    fields: list[dict] = []
    for f in ent.get("display_columns") or []:
        col = f.get("column")
        if col in row and row[col] not in (None, ""):
            fields.append({"label": f.get("label", col), "value": row[col]})
    for lk in ent.get("lookups") or []:
        try:
            conn = _open_ro(ds)
            try:
                table = _ident(lk.get("table", ""))
                key = _ident(lk.get("key", ""))
                val = _ident(lk.get("value", ""))
                col = lk.get("column")
                r = conn.execute(f"SELECT {val} FROM {table} WHERE {key} = ?", (row.get(col),)).fetchone()
                if r and r[0] not in (None, ""):
                    fields.append({"label": lk.get("label", val), "value": r[0]})
            finally:
                conn.close()
        except Exception:
            continue
    return fields


def build_entity_block(pack: PackConfig, ds: dict, hit: dict) -> dict:
    ent = hit["entity"]
    row = hit["row"]
    label = hit["label"]
    fields = _entity_fields(pack, ds, ent, row)
    subtitle = " · ".join(str(f["value"]) for f in fields[:3])
    route = ""
    tpl = ent.get("detail_route") or ""
    if tpl:
        try:
            route = tpl.format(id=hit["id"])
        except (KeyError, IndexError):
            route = ""
    routing = _routing(pack)
    dm = routing.get("default_metric") or (pack.metrics[0]["name"] if pack.metrics else "")
    year = config.DATA_AS_OF.year
    followups: list[str] = []
    if dm:
        followups.append(f"它{year}年的{dm}")
        followups.append(f"它{year}年各月的{dm}趋势")
    m2 = next((m["name"] for m in pack.metrics if m["name"] != dm and m.get("format") in ("percent", "decimal")), None)
    if m2:
        followups.append(f"它{year}年的{m2}")
    if ent.get("followup_question"):
        followups.insert(0, ent["followup_question"])
    insight = f"找到{ent.get('name')}「{label}」" + (f"（{subtitle}）" if subtitle else "") + "。"
    return {
        "kind": "entity",
        "title": f"{ent.get('name')} · {label}",
        "result_type": "entity",
        "insight": insight,
        "columns": [], "rows": [], "row_count": 0, "chart": {}, "sql": "", "explanation": "",
        "followups": followups[:3],
        "status": "ok", "engine": "rule", "confidence": hit["score"], "elapsed_ms": 0, "score": hit["score"],
        "trace": {
            "entity": {
                "name": ent.get("name"), "id": hit["id"], "label": label, "subtitle": subtitle,
                "fields": fields, "route": route, "description": ent.get("description", ""),
            },
            "entities": _entity_context(pack, ent, label, hit["id"]),
        },
        "context": {"entity": f"{ent.get('name')}={label}"},
    }


def _entity_context(pack: PackConfig, ent: dict, label: str, entity_id: Any = None) -> dict:
    return {
        "matched": {ent.get("name"): {"id": entity_id, "label": label}},
        "primary": ent.get("name"),
    }


def search_knowledge(pack: PackConfig, question: str, limit: int = 2) -> list[dict]:
    docs: list[dict] = []
    for k in _knowledge_cfg(pack):
        docs.append({"id": k.get("id"), "title": k.get("title", ""), "content": k.get("content", ""), "tags": k.get("tags") or [], "source": k.get("source", "知识库")})
    for f in pack.faqs:
        docs.append({"id": f"faq-{f.get('id')}", "title": f.get("question", ""), "content": f.get("answer", ""), "tags": f.get("aliases") or [], "source": "知识问答"})
    q = question or ""
    scored: list[tuple[float, dict]] = []
    for d in docs:
        title_sim = retrieval.text_similarity(q, d["title"])
        tag_sim = max([retrieval.text_similarity(q, t) for t in d["tags"]] or [0.0])
        content_sim = retrieval.text_similarity(q, d["content"][:240])
        hits = [t for t in d["tags"] if t and t in q]
        score = max(title_sim, tag_sim * 0.95, content_sim * 0.8) + 0.08 * min(2, len(hits))
        if score >= 0.35:
            scored.append((min(1.0, score), d))
    scored.sort(key=lambda x: -x[0])
    out = []
    for score, d in scored[:limit]:
        out.append({
            "id": d["id"], "title": d["title"], "content": d["content"], "snippet": _snippet(d["content"], q),
            "source": d["source"], "score": round(score, 3),
        })
    return out


def _snippet(content: str, question: str) -> str:
    sentences = [s.strip() for s in re.split(r"[。；;\n]", content or "") if s.strip()]
    if not sentences:
        return (content or "")[:120]
    best = max(sentences, key=lambda s: retrieval.text_similarity(question, s))
    return best[:160]


def build_knowledge_block(hit: dict) -> dict:
    return {
        "kind": "knowledge",
        "title": hit["title"],
        "result_type": "knowledge",
        "insight": hit["snippet"],
        "columns": [], "rows": [], "row_count": 0, "chart": {}, "sql": "", "explanation": "",
        "followups": [], "status": "ok", "engine": "rule", "confidence": hit["score"], "elapsed_ms": 0, "score": hit["score"],
        "trace": {"knowledge": {"title": hit["title"], "content": hit["content"], "snippet": hit["snippet"], "source": hit["source"]}},
        "context": {},
    }


def search_modules(pack: PackConfig, question: str) -> list[dict]:
    q = question or ""
    out = []
    for m in _modules_cfg(pack):
        kws = [m.get("name", ""), *(m.get("keywords") or [])]
        hits = [k for k in kws if k and k in q]
        if not hits:
            continue
        longest = max(len(h) for h in hits)
        score = 0.60 + 0.12 * min(3, len(hits)) + (0.10 if longest >= 4 else 0.0)
        out.append({"module": m, "hits": hits, "score": round(min(0.98, score), 3)})
    return sorted(out, key=lambda x: -x["score"])


def build_module_block(hit: dict) -> dict:
    m = hit["module"]
    return {
        "kind": "module",
        "title": m.get("name", ""),
        "result_type": "module",
        "insight": m.get("description", ""),
        "columns": [], "rows": [], "row_count": 0, "chart": {}, "sql": "", "explanation": "",
        "followups": [], "status": "ok", "engine": "rule", "confidence": hit["score"], "elapsed_ms": 0, "score": hit["score"],
        "trace": {"module": {"name": m.get("name"), "route": m.get("route", ""), "description": m.get("description", "")}},
        "context": {},
    }


# ---------------------------------------------------------------------------
# context / pronoun resolution
# ---------------------------------------------------------------------------

def context_from_entities(pack: PackConfig, entities: dict | None) -> dict | None:
    if not entities:
        return None
    cfg = _entities_cfg(pack)
    matched = entities.get("matched") or {}
    primary = entities.get("primary")
    order = ([primary] if primary in matched else []) + [n for n in matched if n != primary]
    for name in order:
        ent = next((e for e in cfg if e.get("name") == name), None)
        if ent and ent.get("filter_column_ref"):
            m = matched.get(name) or {}
            return {"label": m.get("label"), "entity": name, "filter_column_ref": ent.get("filter_column_ref")}
    for ent in cfg:
        for key in (ent.get("param_key"), ent.get("label_column")):
            if key and entities.get(key):
                return {"label": entities[key], "entity": ent.get("name"), "filter_column_ref": ent.get("filter_column_ref")}
    if entities.get("entity_label"):
        ent = next((e for e in cfg if e.get("name") == entities.get("entity_name")), None)
        if ent:
            return {"label": entities["entity_label"], "entity": ent.get("name"), "filter_column_ref": ent.get("filter_column_ref")}
    return None


def _safe_explicit_hit(hit: dict, question: str, pack: PackConfig) -> bool:
    tok = hit.get("token") or ""
    label = hit.get("label") or ""
    if label and len(label) >= 4 and label in question:
        return True
    if len(tok) >= 4 and tok not in _dimension_values(pack):
        return True
    return False


def apply_context(
    pack: PackConfig,
    ds: dict,
    question: str,
    plan: dict,
    last_plan: dict | None,
    ctx_entities: dict | None,
    entities: dict | None,
    role: dict | None = None,
) -> tuple[dict, dict | None]:
    routing = _routing(pack)
    target = context_from_entities(pack, ctx_entities)
    explicit = None
    if not target:
        hits = search_entities(pack, ds, question, limit=1, role=role)
        if hits and hits[0]["score"] >= 0.9 and _safe_explicit_hit(hits[0], question, pack):
            explicit = hits[0]
            target = {"label": explicit["label"], "entity": explicit["entity"].get("name"), "filter_column_ref": explicit["entity"].get("filter_column_ref")}
    pronoun_re = _pronoun_re(pack)
    pronoun = bool(pronoun_re.search(question))
    if not target or not target.get("filter_column_ref"):
        return plan, None
    if not pronoun and not explicit:
        return plan, None
    q_core = re.sub(r"呢|的|吗|？|\?|。|，|,", "", pronoun_re.sub("", question))
    if pronoun and last_plan and len(q_core) <= 2:
        plan = copy.deepcopy(last_plan)
    col = target["filter_column_ref"]
    label = target["label"]
    ctx_filter = {
        "sql": f"{col} = '{_escape(label)}'", "label": f"{target['entity']}={label}",
        "source": "context", "column_ref": col, "values": [label],
    }
    filters = list(plan.get("filters") or [])
    replaced = False
    for i, f in enumerate(filters):
        if f.get("column_ref") == col:
            if label in (f.get("values") or []) or f.get("sql") == ctx_filter["sql"]:
                replaced = True
                break
            filters[i] = ctx_filter
            replaced = True
            break
    if not replaced:
        filters.append(ctx_filter)
    plan["filters"] = filters
    if not plan.get("metrics") or not plan.get("base_table"):
        dm = routing.get("default_metric")
        m = pack.metric(dm) if dm else None
        if m:
            plan["metrics"] = [dm]
            plan["base_table"] = m["base_table"]
    if not plan.get("base_table") and plan.get("metrics"):
        m = pack.metric(plan["metrics"][0])
        if m:
            plan["base_table"] = m["base_table"]
    plan["confidence"] = max(float(plan.get("confidence", 0)), 0.85)
    plan["matched"] = list(plan.get("matched") or []) + [f"上下文:{target['entity']}={label}"]
    return plan, target


def context_from_plan(plan: dict | None, entity_label: str = "") -> dict:
    if not plan:
        return {"entity": entity_label} if entity_label else {}
    ctx: dict[str, Any] = {}
    if plan.get("time"):
        ctx["time"] = plan["time"].get("label", "")
    filters = [f.get("label", "") for f in plan.get("filters") or [] if f.get("label")]
    if filters:
        ctx["filters"] = filters
    if plan.get("metrics"):
        ctx["metrics"] = plan["metrics"]
    if plan.get("dimensions"):
        ctx["dimensions"] = plan["dimensions"]
    if plan.get("granularity"):
        ctx["granularity"] = plan["granularity"]
    if entity_label:
        ctx["entity"] = entity_label
    return ctx


# ---------------------------------------------------------------------------
# "why" diagnostics
# ---------------------------------------------------------------------------

DEFAULT_TRANSACTION_KEYWORDS = [
    "订机票", "买机票", "订火车票", "买火车票", "订票", "买票", "订酒店", "预订酒店",
    "提交申请", "取消申请", "申请退款", "发起支付", "预约挂号", "办理业务", "审批通过",
    "删除数据", "修改数据", "帮我订", "帮我买", "帮我付", "帮我退", "帮我改", "帮我取消",
    "帮我提交", "帮我审批", "帮我转账", "帮我充值", "帮我下单", "帮我预约",
]
TRANSACTION_PATTERNS = [
    re.compile(r"(帮我|请帮我|给我|我要|我想|能不能|可以|麻烦).{0,8}(订|预订|买|购买|支付|付款|退款|退票|改签|下单|提交|取消|预约|挂号|转账|充值|提现|发货|退货|审批|删除|修改|新增|创建|办理)"),
    re.compile(r"(订|预订|购买|支付|付款|退款|退票|改签|下单|提交|取消|预约|挂号|转账|充值|提现|发货|退货|审批|删除|修改|新增|创建|办理).{0,8}(机票|火车票|车票|酒店|房间|款|账|费|票|号|审批|数据|记录|账户|余额)"),
]


def detect_transaction(pack: PackConfig, question: str) -> dict | None:
    """Detect transaction/action requests that a search & QA engine must not execute.

    A question that matches a configured metric, FAQ, API or knowledge title is
    treated as an information request, not a transaction.
    """
    q = (question or "").strip()
    if not q:
        return None
    ql = q.lower()
    for m in pack.metrics:
        for a in [m.get("name", ""), *(m.get("aliases") or [])]:
            if a and a.lower() in ql:
                return None
    for f in pack.faqs:
        for a in [f.get("question", ""), *(f.get("aliases") or [])]:
            if a and a.lower() in ql:
                return None
    for api in pack.apis:
        for a in [api.get("name", ""), *(api.get("aliases") or [])]:
            if a and a.lower() in ql:
                return None
    for k in _knowledge_cfg(pack):
        for t in [k.get("title", ""), *(k.get("tags") or [])]:
            if t and t.lower() in ql:
                return None
    keywords = _routing(pack).get("transaction_keywords") or DEFAULT_TRANSACTION_KEYWORDS
    for kw in keywords:
        if kw and kw.lower() in ql:
            return {"matched": kw, "kind": "transaction"}
    for pat in TRANSACTION_PATTERNS:
        m = pat.search(q)
        if m:
            return {"matched": m.group(0), "kind": "transaction"}
    return None


def is_why_question(question: str) -> bool:
    return bool(WHY_RE.search(question or ""))


def diagnose(pack: PackConfig, ds: dict, plan: dict, role: dict) -> dict | None:
    routing = _routing(pack)
    metrics = plan.get("metrics") or []
    metric_name = metrics[0] if metrics else routing.get("default_metric")
    metric = pack.metric(metric_name) if metric_name else None
    if not metric:
        return None
    base_table = metric["base_table"]
    cur_time = plan.get("time")
    if cur_time:
        start = date.fromisoformat(cur_time["start"])
        end = date.fromisoformat(cur_time["end"])
        delta = end - start
        prev_time = {
            "start": (start - delta).isoformat(), "end": start.isoformat(),
            "label": "上年同期" if str(cur_time.get("label", "")).endswith("年") else "上一周期",
        }
        cur_label = cur_time.get("label", "本期")
    else:
        y = config.DATA_AS_OF.year
        cur_time = {"start": f"{y}-01-01", "end": f"{y + 1}-01-01", "label": f"{y}年"}
        prev_time = {"start": f"{y - 1}-01-01", "end": f"{y}-01-01", "label": f"{y - 1}年"}
        cur_label = cur_time["label"]
    dims_cfg = routing.get("diagnose_dimensions") or [d["name"] for d in pack.dimensions if d.get("kind") != "entity"][:2]
    dims = [d for d in dims_cfg if any(x["name"] == d for x in pack.dimensions)][:2]
    if not dims:
        return None

    def run(dim: str, t: dict) -> tuple[dict, str]:
        p = copy.deepcopy(plan)
        p.update({
            "metrics": [metric_name], "base_table": base_table, "dimensions": [dim], "granularity": None,
            "top_n": None, "order": "desc", "share": False, "detail": False, "time": t,
        })
        sql = planner.compile_plan(pack, p, role)
        return sql_guard.execute_sql(ds, sql), sql

    blocks: list[dict] = []
    summary_parts: list[str] = []
    total_cur: float | None = None
    total_prev: float | None = None
    for dim in dims:
        cur_res, cur_sql = run(dim, cur_time)
        prev_res, _ = run(dim, prev_time)
        cur_map = {str(r[0]): float(r[1]) for r in cur_res["rows"] if isinstance(r[1], (int, float))}
        prev_map = {str(r[0]): float(r[1]) for r in prev_res["rows"] if isinstance(r[1], (int, float))}
        keys = set(cur_map) | set(prev_map)
        total_c = sum(cur_map.values())
        total_p = sum(prev_map.values())
        if total_cur is None:
            total_cur, total_prev = total_c, total_p
        total_delta = total_c - total_p
        is_int = metric.get("format") == "integer"
        rows: list[list] = []
        for k in keys:
            c = cur_map.get(k, 0.0)
            pv = prev_map.get(k, 0.0)
            d = c - pv
            contrib = (d / total_delta * 100) if total_delta else 0.0
            if is_int:
                rows.append([k, int(round(c)), int(round(pv)), int(round(d)), round(contrib, 1)])
            else:
                rows.append([k, round(c, 2), round(pv, 2), round(d, 2), round(contrib, 1)])
        direction = 1 if total_delta >= 0 else -1
        rows.sort(key=lambda r: r[3] * direction, reverse=True)
        rows = rows[:6]
        cols = [dim, f"{metric_name}（{cur_label}）", f"{metric_name}（{prev_time['label']}）", "变化", "贡献率(%)"]
        masked_rows, _ = insights.mask_rows(cols, rows, role)
        top = masked_rows[0] if masked_rows else None
        block_insight = ""
        if top:
            delta_text = f"{top[3]:+,.0f}" if is_int else f"{top[3]:+,.2f}"
            block_insight = f"按{dim}看，{top[0]}变化最大（{delta_text}，贡献 {top[4]:.1f}%）。"
            summary_parts.append(f"从{dim}看，{top[0]}变化最大（{delta_text}，贡献 {top[4]:.1f}%）")
        blocks.append({
            "kind": "analysis", "title": f"按{dim}拆解", "result_type": "table",
            "insight": block_insight, "columns": cols, "rows": masked_rows,
            "chart": {"type": "bar", "x": dim, "y": ["变化"], "horizontal": len(masked_rows) > 6},
            "sql": cur_sql, "explanation": f"按「{dim}」对比 {cur_label} 与 {prev_time['label']} 的「{metric_name}」，计算变化与贡献率。",
            "row_count": len(masked_rows), "followups": [], "status": "ok", "engine": "local",
            "confidence": 0.9, "elapsed_ms": 0, "score": 0.9,
            "trace": {"plan": {**plan, "metrics": [metric_name], "base_table": base_table, "dimensions": [dim], "time": cur_time}},
        })
    if total_cur is None or total_prev is None:
        return None
    change = ((total_cur - total_prev) / total_prev * 100) if total_prev else None
    fmt = lambda v: insights.fmt_value(v, metric.get("format", "number"), metric.get("unit", ""))
    if change is None:
        head = f"与{prev_time['label']}相比，{metric_name}从 {fmt(total_prev)}变为 {fmt(total_cur)}。"
    else:
        word = "增长" if change > 0 else ("下降" if change < 0 else "持平")
        head = f"与{prev_time['label']}相比，{metric_name}从 {fmt(total_prev)}变为 {fmt(total_cur)}（{word} {abs(change):.1f}%）。"
    if abs(total_cur - total_prev) < 1e-9:
        head += "整体持平，但内部结构有变化："
    insight = head + "；".join(summary_parts) + "。"
    return {
        "insight": insight,
        "blocks": blocks,
        "analysis": {
            "metric": metric_name, "cur_total": round(total_cur, 2), "prev_total": round(total_prev, 2),
            "change_pct": round(change, 2) if change is not None else None, "cur_label": cur_label, "prev_label": prev_time["label"],
        },
    }
