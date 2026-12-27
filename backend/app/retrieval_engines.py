"""Pluggable retrieval engines over the universal catalog.

The search frontend has one search box; behind it, multiple retrieval engines
can run in parallel and be fused into one ranked result list. Every engine is
declarative: it selects catalog kinds, applies a scoring strategy and carries a
fusion weight. New engines can be added without changing the frontend.
"""
from __future__ import annotations

import math
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from . import catalog, connections, online_search, search_ops

ALL_KINDS = list(catalog.KIND_ORDER)

ENGINE_DEFS: list[dict[str, Any]] = [
    {
        "id": "keyword", "name": "关键词检索", "weight": 1.0, "kinds": ALL_KINDS,
        "description": "标题、标签/别名、摘要加权匹配；中文停用词与纯数字过滤。",
    },
    {
        "id": "semantic", "name": "语义相似度", "weight": 0.8, "kinds": ALL_KINDS,
        "description": "本地字符 n-gram TF 余弦相似度，不依赖外部向量模型，可离线运行。",
    },
    {
        "id": "metric", "name": "指标/维度/问法", "weight": 1.1, "kinds": ["metric", "dimension", "example"],
        "description": "语义层指标、分组维度与已验证示例问法。",
    },
    {
        "id": "entity", "name": "实体档案", "weight": 1.1, "kinds": ["entity"],
        "description": "医院、学校、景区、门店、车辆、企业等实体类型与实体值。",
    },
    {
        "id": "knowledge", "name": "知识与文档", "weight": 1.0, "kinds": ["knowledge", "document", "faq"],
        "description": "业务口径、FAQ 与上传文档全文（TXT/MD/HTML/CSV/JSON/DOCX/PDF）。",
    },
    {
        "id": "api", "name": "业务接口", "weight": 1.0, "kinds": ["api"],
        "description": "业务 API 工具与深链跳转。",
    },
    {
        "id": "module", "name": "功能与场景", "weight": 0.9, "kinds": ["module", "submodule", "scenario"],
        "description": "功能入口、子模块与业务场景。",
    },
    {
        "id": "external", "name": "外部收录", "weight": 0.7, "kinds": ["external"],
        "description": "权威数据/政策来源与同行/开源参考链接。",
    },
    {
        "id": "web", "name": "互联网搜索", "weight": 1.2, "kinds": ["web"],
        "description": "实时联网检索：Wikipedia、GitHub、DuckDuckGo、SearXNG、Tavily、Brave、Serper；可选 LLM 改写与摘要。",
    },
]

ENGINE_BY_ID: dict[str, dict[str, Any]] = {e["id"]: e for e in ENGINE_DEFS}


def _ngrams(text: str) -> list[str]:
    clean = re.sub(r"\s+", "", str(text or "").lower())
    if not clean:
        return []
    if len(clean) == 1:
        return [clean]
    return [clean[i:i + 2] for i in range(len(clean) - 1)]


def _semantic_query(query: str) -> str:
    tokens = [t for t in catalog._tokens(query) if not any(ch.isdigit() for ch in t)]
    return " ".join(tokens) if tokens else str(query or "")


def _semantic_score(entry: dict[str, Any], query: str) -> float:
    q = Counter(_ngrams(_semantic_query(query)))
    if not q:
        return 0.0
    doc_text = " ".join([
        str(entry.get("title") or ""),
        " ".join(str(t) for t in (entry.get("tags") or [])),
        str(entry.get("snippet") or ""),
    ])
    d = Counter(_ngrams(doc_text))
    if not d:
        return 0.0
    dot = sum(q[k] * d.get(k, 0) for k in q)
    if dot <= 0:
        return 0.0
    q_norm = math.sqrt(sum(v * v for v in q.values()))
    d_norm = math.sqrt(sum(v * v for v in d.values()))
    if q_norm <= 0 or d_norm <= 0:
        return 0.0
    return dot / (q_norm * d_norm)


def _metric_score(entry: dict[str, Any], query: str, tokens: list[str]) -> float:
    title = catalog._norm(entry.get("title"))
    q = catalog._norm(query)
    tags = [catalog._norm(t) for t in (entry.get("tags") or []) if t]
    score = 0.0
    if title and q:
        if title == q:
            score += 60
        elif title in q:
            score += 35
        elif q in title:
            score += 25
    for token in tokens:
        nt = catalog._norm(token)
        if not nt:
            continue
        if nt in title:
            score += 20
        elif any(nt in tag for tag in tags):
            score += 8
    if score > 0 and entry.get("kind") == "metric":
        score += 30
    return score


def _engine_score(engine_id: str, entry: dict[str, Any], query: str, tokens: list[str], extra_tokens: list[str] | None = None) -> float:
    if engine_id == "semantic":
        semantic_query = query + ((" " + " ".join(extra_tokens)) if extra_tokens else "")
        score = _semantic_score(entry, semantic_query) * 100.0
        return score if score >= 12.0 else 0.0
    if engine_id == "metric":
        return _metric_score(entry, query, tokens)
    base = catalog._score(entry, query, tokens)
    if engine_id == "keyword":
        return base
    if base <= 0:
        return 0.0
    if engine_id == "entity" and catalog._norm(entry.get("title")) == catalog._norm(query):
        base += 30
    if engine_id in ("knowledge", "api", "module", "external"):
        base += 4
    return base


def _resolve_engines(engines: str | list[str] | None) -> list[str]:
    if engines is None or engines == "" or engines == []:
        return [e["id"] for e in ENGINE_DEFS]
    if isinstance(engines, str):
        raw = [x.strip() for x in engines.split(",") if x.strip()]
    else:
        raw = [str(x).strip() for x in engines if str(x).strip()]
    if not raw:
        return [e["id"] for e in ENGINE_DEFS]
    out: list[str] = []
    for eid in raw:
        if eid not in ENGINE_BY_ID:
            raise ValueError(f"未知检索引擎：{eid}")
        if eid not in out:
            out.append(eid)
    return out


def list_engines(role_id: str | None = None) -> list[dict[str, Any]]:
    entries = catalog._get_entries(role_id)
    counts = Counter(str(e.get("kind") or "") for e in entries)
    out: list[dict[str, Any]] = []
    for defn in ENGINE_DEFS:
        eid = defn["id"]
        entries = sum(counts.get(k, 0) for k in defn["kinds"])
        status = "ready"
        extra: dict[str, Any] = {}
        if eid == "api":
            entries += len(connections.business_entries())
        if eid == "web":
            entries = 0
            status = "online" if online_search.enabled() else "offline"
            extra["providers"] = online_search.enabled_provider_ids()
        out.append({
            "id": eid,
            "name": defn["name"],
            "description": defn["description"],
            "weight": defn["weight"],
            "kinds": list(defn["kinds"]),
            "entries": entries,
            "status": status,
            **extra,
        })
    return out


def _run_engine(
    eid: str,
    entries: list[dict[str, Any]],
    query: str,
    tokens: list[str],
    kind: str | None,
    pack_id: str | None,
    extra_tokens: list[str] | None = None,
) -> tuple[str, list[tuple[dict[str, Any], float]], dict[str, Any]]:
    if eid == "web":
        if kind and kind != "web":
            return eid, [], {"providers": {}, "enabled": online_search.enabled()}
        hits, meta = online_search.search_web_hits(query, limit=8, timeout=6.0)
        return eid, hits, meta
    if eid == "api":
        entries = list(entries) + connections.business_entries()
    defn = ENGINE_BY_ID[eid]
    allowed_kinds = set(defn["kinds"])
    hits: list[tuple[dict[str, Any], float]] = []
    for entry in entries:
        if kind and entry.get("kind") != kind:
            continue
        if pack_id and entry.get("pack_id") != pack_id:
            continue
        if entry.get("kind") not in allowed_kinds:
            continue
        score = _engine_score(eid, entry, query, tokens, extra_tokens)
        if score <= 0:
            continue
        hits.append((entry, score))
    return eid, hits, {}


def multi_search(
    query: str,
    *,
    engines: str | list[str] | None = None,
    kind: str | None = None,
    pack_id: str | None = None,
    role_id: str | None = None,
    limit: int = 30,
    record: bool = True,
) -> dict[str, Any]:
    started = time.perf_counter()
    selected = _resolve_engines(engines)
    entries = catalog._get_entries(role_id)
    q = catalog._norm(query)
    if not q:
        return {
            "query": query, "engines": selected, "total": 0, "results": [],
            "engine_stats": {eid: {"matched": 0, "weight": ENGINE_BY_ID[eid]["weight"]} for eid in selected},
            "took_ms": round((time.perf_counter() - started) * 1000, 1),
        }
    extra_tokens = search_ops.expand_tokens(query)
    tokens = catalog._tokens(query) + [t for t in extra_tokens if t not in catalog._tokens(query)]
    fused: dict[str, dict[str, Any]] = {}
    engine_stats: dict[str, dict[str, Any]] = {}
    with ThreadPoolExecutor(max_workers=min(8, len(selected))) as pool:
        futures = [pool.submit(_run_engine, eid, entries, query, tokens, kind, pack_id, extra_tokens) for eid in selected]
        outcomes = [f.result() for f in futures]
    for eid, hits, meta in outcomes:
        defn = ENGINE_BY_ID[eid]
        for entry, score in hits:
            key = str(entry.get("id") or "")
            item = fused.get(key)
            if item is None:
                item = dict(entry)
                item["engine_scores"] = {}
                item["matched_engines"] = []
                item["score"] = 0.0
                fused[key] = item
            item["engine_scores"][eid] = round(score, 2)
            if eid not in item["matched_engines"]:
                item["matched_engines"].append(eid)
            item["score"] += score * float(defn["weight"])
        engine_stats[eid] = {"matched": len(hits), "weight": defn["weight"], **meta}
    results = sorted(
        fused.values(),
        key=lambda x: (
            -float(x.get("score") or 0),
            catalog.KIND_ORDER.index(x["kind"]) if x.get("kind") in catalog.KIND_ORDER else 99,
            str(x.get("title") or ""),
        ),
    )
    deduped: list[dict[str, Any]] = []
    seen_docs: set[str] = set()
    for item in results:
        if item.get("kind") == "document":
            did = str((item.get("meta") or {}).get("document_id") or "")
            if did and did in seen_docs:
                continue
            if did:
                seen_docs.add(did)
        deduped.append(item)
    results = deduped
    pins = catalog._pin_entries(query, kind, pack_id)
    if pins:
        pin_links = {str(p.get("link") or "") for p in pins}
        pin_titles = {catalog._norm(p.get("title")) for p in pins}
        results = [r for r in results if not (str(r.get("link") or "") in pin_links or catalog._norm(r.get("title")) in pin_titles)]
        results = [dict(p) for p in pins] + results
    groups: dict[str, int] = {}
    for item in results:
        item["score"] = round(float(item.get("score") or 0), 2)
        if item.get("kind") == "metric" and item.get("title") and item["title"] in query and any(k in query for k in ("各", "按", "每")):
            item["question"] = query.strip()
        catalog._document_link(item, query)
        k = str(item.get("kind") or "")
        groups[k] = groups.get(k, 0) + 1
    limit = max(1, min(int(limit or 30), 100))
    took_ms = round((time.perf_counter() - started) * 1000, 1)
    if record:
        search_ops.record_search(query, kind=kind or "", engine=",".join(selected), result_count=len(results), took_ms=took_ms, role_id=role_id or "")
    return {
        "query": query,
        "engines": selected,
        "total": len(results),
        "results": results[:limit],
        "groups": groups,
        "engine_stats": engine_stats,
        "took_ms": took_ms,
    }
