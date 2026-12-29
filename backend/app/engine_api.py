"""Business-agnostic decision engine facade.

The engine only retrieves, routes and decides. Business systems sit above it
and own workflows, pages and transactions; the engine returns links for the
host to open. This module deliberately does not require a business pack or a
business datasource.
"""
from __future__ import annotations

import time
from typing import Any

from . import catalog, config, conversation, pack as pack_mod, retrieval_engines

ENGINE_NAME = "智问决策引擎"
ENGINE_POSITIONING = "引擎只做检索、路由与决策；业务系统在上层，结果通过链接跳转。"


def _generic_pack() -> pack_mod.PackConfig:
    return pack_mod.PackConfig({"id": "engine-generic", "name": "通用引擎", "datasource_id": "ds-generic"})


def _transaction_pack() -> pack_mod.PackConfig:
    try:
        return pack_mod.active_pack()
    except Exception:
        return _generic_pack()


def manifest() -> dict[str, Any]:
    return {
        "name": ENGINE_NAME,
        "version": config.APP_VERSION,
        "business_agnostic": True,
        "positioning": ENGINE_POSITIONING,
        "principles": [
            "引擎不绑定业务 UI、业务库或行业词汇；业务差异通过配置包、文档与插件导入。",
            "引擎只做检索、路由、问数与分析；交易、审批、支付、下单等写操作明确拒答。",
            "结果统一带 link / link_type / action，由上层业务系统决定跳转或办理。",
            "没有业务包也能运行：文档、外部收录与互联网搜索即可提供通用检索。",
        ],
        "endpoints": [
            {"method": "GET", "path": "/api/engine/manifest", "desc": "引擎清单、输入输出契约与集成方式"},
            {"method": "POST", "path": "/api/engine/decide", "desc": "输入一句话，返回 search / refuse / empty 决策、结果与跳转链接"},
            {"method": "GET", "path": "/api/v3/manifest", "desc": "智问 3.0 契约：问 → 判 → 办 三层、端点与判断台预设"},
            {"method": "POST", "path": "/api/v3/judge", "desc": "判断台：State + Questions + 代码策略 → 类型化判断与动作"},
            {"method": "POST", "path": "/api/v3/decide", "desc": "决策引擎 v3 别名：返回 decision、results 与 links"},
            {"method": "GET", "path": "/api/engine/judge/manifest", "desc": "结构化判断层（Jev 架构启发）：契约、原语与决策在代码原则"},
            {"method": "POST", "path": "/api/engine/judge", "desc": "输入 state 与 questions，返回 Noul / Score / Choice 类型化回答与置信度"},
            {"method": "GET", "path": "/api/search/multi", "desc": "多引擎并行检索与融合排序"},
            {"method": "POST", "path": "/api/search", "desc": "只读多源检索，不执行交易或写操作"},
            {"method": "POST", "path": "/mcp", "desc": "只读 MCP：zhiwen_decide / zhiwen_search / zhiwen_ask 等工具"},
        ],
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "自然语言问题或关键词"},
                "role_id": {"type": "string", "description": "可选：角色 ID，用于行级/列级权限过滤"},
                "pack_id": {"type": "string", "description": "可选：只检索某个业务配置包；不传则检索全部收录"},
                "engines": {"type": "string", "description": "可选：逗号分隔的检索引擎 ID"},
                "limit": {"type": "integer", "description": "返回条数，默认 20，最大 100"},
                "include_web": {"type": "boolean", "description": "是否包含互联网搜索，默认 true"},
            },
            "required": ["query"],
        },
        "output_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "decision": {"type": "string", "enum": ["search", "refuse", "empty"]},
                "reason": {"type": "string"},
                "message": {"type": "string"},
                "total": {"type": "integer"},
                "results": {"type": "array", "items": {"type": "object"}},
                "links": {"type": "array", "items": {"type": "object"}},
                "suggestions": {"type": "array", "items": {"type": "object"}},
                "engine": {"type": "object"},
                "trace": {"type": "object"},
            },
        },
        "integration_modes": [
            {"name": "REST API", "desc": "业务系统后端直接调用 POST /api/engine/decide，拿到结果与链接后自行跳转。"},
            {"name": "MCP（只读）", "desc": "外部 AI 客户端通过 /mcp 调用 zhiwen_decide，不暴露交易或写操作。"},
            {"name": "iframe / 嵌入 SDK", "desc": "需要现成搜索界面时嵌入；不需要业务后台也可只嵌搜索框。"},
            {"name": "深链", "desc": "结果自带 link / link_type / action，业务系统按类型打开档案、问数、文档或外链。"},
        ],
        "no_business_ui_required": True,
        "business_layer": "业务系统在上层：调用引擎 API，拿到结果与链接后自行跳转/办理；引擎不执行交易或写操作。",
        "pillars": ["问", "判", "办"],
        "tagline": "问 → 判 → 办",
        "structured_judgment": {
            "pillar": "判",
            "inspiration": "Jev / TypeSafe System One 架构：State + Questions + 原语（Noul/Score/Choice）+ 判断在模型、决策在代码（真值表）",
            "mode": "offline-local",
            "primitives": ["noul", "score", "choice"],
            "principle": "判断层只给带概率/置信度的类型化判断；动作由代码里的真值表/策略决定，可测试、可审计、可人工复核。",
            "endpoints": ["/api/v3/judge", "/api/engine/judge/manifest", "/api/engine/judge"],
            "frontend": "/judge",
        },
    }


def decide(
    query: str,
    *,
    role_id: str | None = None,
    pack_id: str | None = None,
    engines: str | list[str] | None = None,
    limit: int = 20,
    include_web: bool = True,
) -> dict[str, Any]:
    q = (query or "").strip()
    if not q:
        raise ValueError("query 不能为空")
    started = time.perf_counter()
    tx = conversation.detect_transaction(_transaction_pack(), q)
    if tx:
        return {
            "query": q,
            "decision": "refuse",
            "reason": "out_of_scope",
            "message": f"我是检索与决策引擎，只负责信息检索、知识问答与指标分析，不执行订票、支付、下单、退款、审批等交易或写操作（识别到：{tx['matched']}）。",
            "total": 0,
            "results": [],
            "links": [],
            "engine": {"name": ENGINE_NAME, "version": config.APP_VERSION, "business_agnostic": True},
            "trace": {
                "decision": "refuse",
                "transaction": tx,
                "took_ms": round((time.perf_counter() - started) * 1000, 1),
                "business_pack_required": False,
            },
        }

    selected: str | list[str] | None = engines
    if include_web is False:
        if isinstance(engines, str):
            ids = [e.strip() for e in engines.split(",") if e.strip()]
        elif engines:
            ids = [str(e).strip() for e in engines if str(e).strip()]
        else:
            ids = [e["id"] for e in retrieval_engines.ENGINE_DEFS]
        selected = [e for e in ids if e != "web"]

    res = retrieval_engines.multi_search(
        q, engines=selected, pack_id=pack_id, role_id=role_id, limit=limit, record=True,
    )
    raw_results = res.get("results") or []
    if not raw_results:
        suggestions = catalog.suggest(q, role_id=role_id, limit=6).get("suggestions") or []
        return {
            "query": q,
            "decision": "empty",
            "reason": "no_match",
            "message": "没有找到匹配结果；可以换一个更短的关键词，或由业务系统补充文档/收录。",
            "total": 0,
            "results": [],
            "links": [],
            "suggestions": suggestions,
            "recovery": ["broaden_query", "search_online", "add_document_or_catalog"],
            "engine": {"name": ENGINE_NAME, "version": config.APP_VERSION, "business_agnostic": True},
            "trace": {
                "decision": "empty",
                "engines": res.get("engines") or [],
                "engine_stats": res.get("engine_stats") or {},
                "took_ms": res.get("took_ms"),
                "role_id": role_id or "",
                "pack_id": pack_id or "",
                "business_pack_required": False,
            },
        }

    items: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []
    for r in raw_results:
        item = {
            "id": r.get("id"),
            "kind": r.get("kind"),
            "kind_label": r.get("kind_label"),
            "title": r.get("title"),
            "snippet": r.get("snippet"),
            "link": r.get("link"),
            "link_type": r.get("link_type"),
            "action": r.get("action"),
            "source": r.get("scenario") or r.get("source") or "",
            "pack_id": r.get("pack_id"),
            "question": r.get("question"),
            "score": r.get("score"),
            "matched_engines": r.get("matched_engines") or [],
            "tags": r.get("tags") or [],
        }
        items.append(item)
        if item["link"]:
            links.append({
                "title": item["title"], "link": item["link"], "kind": item["kind"],
                "action": item["action"], "link_type": item["link_type"],
            })
    return {
        "query": q,
        "decision": "search",
        "reason": "matched",
        "message": f"找到 {len(items)} 条结果；点击链接跳转到业务系统、文档或外部来源。",
        "total": len(items),
        "results": items,
        "links": links,
        "groups": res.get("groups") or {},
        "engine": {"name": ENGINE_NAME, "version": config.APP_VERSION, "business_agnostic": True},
        "trace": {
            "decision": "search",
            "engines": res.get("engines") or [],
            "engine_stats": res.get("engine_stats") or {},
            "took_ms": res.get("took_ms"),
            "role_id": role_id or "",
            "pack_id": pack_id or "",
            "business_pack_required": False,
        },
    }
