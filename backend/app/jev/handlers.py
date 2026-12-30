# -*- coding: utf-8 -*-
"""Action handlers for the Jev-native decision pipeline.

Handlers are plain Python functions that reuse the existing retrieval, data
query and catalog layers. They never write business data; every response is
normalized into ``{action, status, message, data, took_ms}``.
"""
from __future__ import annotations

import time
from typing import Any

from . import packs

MAX_ITEMS = 50


def _elapsed(started: float) -> float:
    return round((time.perf_counter() - started) * 1000.0, 1)


def _format_item(it: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": it.get("id"),
        "kind": it.get("kind"),
        "kind_label": it.get("kind_label") or it.get("kind") or "",
        "title": it.get("title") or "",
        "snippet": it.get("snippet") or it.get("description") or "",
        "link": it.get("link") or "",
        "link_type": it.get("link_type") or "",
        "action": it.get("action") or "",
        "source": it.get("scenario") or it.get("source") or it.get("pack_id") or "",
        "question": it.get("question") or "",
        "score": it.get("score"),
        "matched_engines": it.get("matched_engines") or [],
        "tags": it.get("tags") or [],
    }


def _links(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for it in items:
        if it.get("link"):
            out.append({
                "title": it.get("title"), "link": it.get("link"), "kind": it.get("kind"),
                "action": it.get("action"), "link_type": it.get("link_type"),
            })
    return out


def _ask_data(query: str, *, role_id: str | None, pack_id: str | None, limit: int) -> dict[str, Any]:
    from .. import engine

    msg = engine.ask(query, role_id=role_id, pack_id=pack_id, persist=False)
    result_type = str(msg.get("result_type") or "")
    ok = msg.get("status") == "ok" and result_type not in ("clarify", "chitchat", "refused", "text")
    data = {
        "path": msg.get("path"),
        "engine": msg.get("engine"),
        "result_type": result_type,
        "insight": msg.get("insight") or "",
        "columns": msg.get("columns") or [],
        "rows": (msg.get("rows") or [])[:limit],
        "row_count": msg.get("row_count"),
        "chart": msg.get("chart") or {},
        "sql": msg.get("sql") or "",
        "explanation": msg.get("explanation") or "",
        "followups": msg.get("followups") or [],
        "confidence": msg.get("confidence"),
        "role_id": role_id or "",
        "pack_id": pack_id or "",
    }
    return {
        "action": "ask_data",
        "status": "ok" if ok else "empty",
        "message": msg.get("insight") or msg.get("error") or "暂时没有生成可验证的问数结果。",
        "data": data,
        "evidence": [{"type": "sql", "value": data["sql"]}] if data["sql"] else [{"type": "engine", "value": data["path"] or ""}],
    }


def _search(query: str, *, role_id: str | None, pack_id: str | None, limit: int, include_web: bool) -> dict[str, Any]:
    from .. import catalog, retrieval_engines

    engines = None
    if not include_web:
        engines = [e["id"] for e in retrieval_engines.ENGINE_DEFS if e["id"] != "web"]
    res = retrieval_engines.multi_search(
        query, engines=engines, pack_id=pack_id, role_id=role_id, limit=limit, record=True,
    )
    items = [_format_item(r) for r in (res.get("results") or [])[:limit]]
    total = int(res.get("total") or 0)
    suggestions = []
    if not items:
        suggestions = catalog.suggest(query, role_id=role_id, limit=6).get("suggestions") or []
    data = {
        "total": total,
        "groups": res.get("groups") or {},
        "engines": res.get("engines") or [],
        "engine_stats": res.get("engine_stats") or {},
        "items": items,
        "links": _links(items),
        "suggestions": suggestions,
        "took_ms": res.get("took_ms"),
        "role_id": role_id or "",
        "pack_id": pack_id or "",
        "include_web": include_web,
    }
    return {
        "action": "search",
        "status": "ok" if items else "empty",
        "message": f"找到 {total} 条结果。" if items else "没有找到直接匹配的结果。",
        "data": data,
        "evidence": [{"type": "multi_search", "engines": data["engines"]}],
    }


def _documents(query: str, *, role_id: str | None, pack_id: str | None, limit: int) -> dict[str, Any]:
    from .. import catalog

    res = catalog.search(query, kind="document", pack_id=pack_id, role_id=role_id, limit=limit, record=True)
    items = [_format_item(r) for r in (res.get("results") or [])[:limit]]
    total = int(res.get("total") or 0)
    if not items:
        wider = catalog.search(query, pack_id=pack_id, role_id=role_id, limit=max(limit * 3, 12), record=False)
        picked = [r for r in (wider.get("results") or []) if r.get("kind") in ("document", "faq", "knowledge")]
        items = [_format_item(r) for r in picked[:limit]]
        total = len(picked)
    suggestions = []
    if not items:
        suggestions = catalog.suggest(query, role_id=role_id, limit=6).get("suggestions") or []
    data = {
        "total": total,
        "items": items,
        "links": _links(items),
        "suggestions": suggestions,
        "took_ms": res.get("took_ms"),
        "role_id": role_id or "",
        "pack_id": pack_id or "",
    }
    return {
        "action": "documents",
        "status": "ok" if items else "empty",
        "message": f"找到 {total} 条文档/知识结果。" if items else "文档与知识库中没有找到直接匹配的内容。",
        "data": data,
        "evidence": [{"type": "catalog_search", "kind": "document/faq/knowledge"}],
    }


def _clarify(query: str, *, role_id: str | None, pack_id: str | None) -> dict[str, Any]:
    from .. import catalog

    suggestions = catalog.suggest(query, role_id=role_id, limit=6).get("suggestions") or [] if query else []
    examples = [{"query": c["query"], "title": c["title"]} for c in packs.EXAMPLE_CASES[:4]]
    data = {
        "suggestions": suggestions,
        "examples": examples,
        "capabilities": [h["label"] for h in packs.HANDLERS if h["action"] not in ("clarify", "refuse")],
        "role_id": role_id or "",
        "pack_id": pack_id or "",
    }
    msg = "需要更多信息才能给出可靠结果：请补充要查的对象、指标、时间范围或文档名称。"
    if not query:
        msg = "请先输入一句话或提供 state。"
    return {
        "action": "clarify",
        "status": "clarify",
        "message": msg,
        "data": data,
        "evidence": [{"type": "clarify", "suggestions": len(suggestions)}],
    }


def _refuse(message: str | None = None, *, guard: str | None = None) -> dict[str, Any]:
    data = {
        "reason": "out_of_scope",
        "guard": guard or "policy",
        "boundary": packs.BOUNDARIES[:2],
        "alternatives": ["改为只读查询：例如查指标、查制度、查电话或地址", "交易与写操作请到对应业务系统办理"],
    }
    return {
        "action": "refuse",
        "status": "refused",
        "message": message or "这是只读的检索、判断与决策系统，不执行交易、写操作或越权请求。",
        "data": data,
        "evidence": [{"type": "boundary", "guard": data["guard"]}],
    }


def run_handler(
    action: str,
    query: str,
    *,
    role_id: str | None = None,
    pack_id: str | None = None,
    limit: int = 8,
    include_web: bool = True,
    message: str | None = None,
    guard: str | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    limit = max(1, min(int(limit or 8), MAX_ITEMS))
    try:
        if action == "ask_data":
            res = _ask_data(query, role_id=role_id, pack_id=pack_id, limit=limit)
        elif action == "search":
            res = _search(query, role_id=role_id, pack_id=pack_id, limit=limit, include_web=include_web)
        elif action == "documents":
            res = _documents(query, role_id=role_id, pack_id=pack_id, limit=limit)
        elif action == "clarify":
            res = _clarify(query, role_id=role_id, pack_id=pack_id)
            if message:
                res["message"] = message
        elif action == "refuse":
            res = _refuse(message, guard=guard)
        else:
            res = {
                "action": action, "status": "error", "message": f"未知动作: {action}",
                "data": {}, "evidence": [],
            }
    except Exception as exc:  # handler failures are captured and verified
        res = {
            "action": action, "status": "error", "message": f"处理器执行失败: {exc}",
            "data": {}, "evidence": [], "error": type(exc).__name__,
        }
    res["handler"] = f"jev.handlers.{action}"
    res["took_ms"] = _elapsed(started)
    return res
