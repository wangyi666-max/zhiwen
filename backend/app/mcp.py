"""Minimal read-only MCP (Model Context Protocol) JSON-RPC server.

Exposes the generic search/ask engine as MCP tools so external AI clients can
use ZhiWen without embedding the UI. Tools are read-only: no transaction or
write actions are exposed.
"""
from __future__ import annotations

import json
from typing import Any

from . import config, engine, engine_api, pack as pack_mod

SERVER_INFO = {"name": "zhiwen", "version": config.APP_VERSION}
DEFAULT_PROTOCOL = "2025-06-18"

TOOLS = [
    {
        "name": "zhiwen_search",
        "description": "多源检索：返回实体、指标、知识、FAQ、功能入口、业务 API 等结果块；只读，不执行交易。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索问题或关键词"},
                "role_id": {"type": "string", "description": "角色 ID（行级/列级权限）"},
                "pack_id": {"type": "string", "description": "业务配置包 ID"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "zhiwen_ask",
        "description": "问数：语义层指标查询、受控 Text2SQL、API 工具、FAQ、归因与综合搜索；只读，不执行交易。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string", "description": "自然语言问题"},
                "role_id": {"type": "string", "description": "角色 ID"},
                "pack_id": {"type": "string", "description": "业务配置包 ID"},
            },
            "required": ["question"],
        },
    },
    {
        "name": "zhiwen_decide",
        "description": "决策引擎：输入一句话，返回 search / refuse / empty 决策、结果与跳转链接；不依赖业务 UI，不执行交易。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "自然语言问题或关键词"},
                "role_id": {"type": "string", "description": "角色 ID（行级/列级权限）"},
                "pack_id": {"type": "string", "description": "可选：只检索某个业务配置包"},
                "engines": {"type": "string", "description": "可选：逗号分隔的检索引擎 ID"},
                "limit": {"type": "integer", "description": "返回条数，默认 20"},
                "include_web": {"type": "boolean", "description": "是否包含互联网搜索，默认 true"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "zhiwen_list_metrics",
        "description": "列出当前业务配置包的指标口径（名称、别名、单位、说明）。",
        "inputSchema": {
            "type": "object",
            "properties": {"pack_id": {"type": "string", "description": "业务配置包 ID"}},
        },
    },
    {
        "name": "zhiwen_get_pack",
        "description": "读取业务配置包元信息、能力统计与角色列表。",
        "inputSchema": {
            "type": "object",
            "properties": {"pack_id": {"type": "string", "description": "业务配置包 ID"}},
        },
    },
]


def _result(req_id: Any, result: Any) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _error(req_id: Any, code: int, message: str) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def _text(payload: Any, is_error: bool = False) -> dict:
    text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _pack(pack_id: str | None):
    return pack_mod.load_pack(pack_id) if pack_id else pack_mod.active_pack()


def _tool_search(args: dict) -> dict:
    query = str(args.get("query") or "").strip()
    if not query:
        return _text("query 不能为空", True)
    msg = engine.ask(query, role_id=args.get("role_id"), pack_id=args.get("pack_id"), force="search", persist=False)
    blocks = msg.get("blocks") or (msg.get("trace") or {}).get("blocks") or []
    return _text({
        "query": query, "status": msg.get("status"), "total": len(blocks),
        "lead": msg.get("insight", ""), "blocks": blocks, "followups": msg.get("followups") or [],
    })


def _tool_ask(args: dict) -> dict:
    question = str(args.get("question") or "").strip()
    if not question:
        return _text("question 不能为空", True)
    msg = engine.ask(question, role_id=args.get("role_id"), pack_id=args.get("pack_id"), persist=False)
    return _text({
        "question": question, "status": msg.get("status"), "path": msg.get("path"), "engine": msg.get("engine"),
        "insight": msg.get("insight", ""), "columns": msg.get("columns", []), "rows": msg.get("rows", []),
        "row_count": msg.get("row_count", 0), "sql": msg.get("sql", ""), "followups": msg.get("followups") or [],
        "trace": {k: (msg.get("trace") or {}).get(k) for k in ("decision", "chosen", "transaction", "masked_columns", "repair_note", "llm_fallback") if (msg.get("trace") or {}).get(k) is not None},
    })


def _tool_decide(args: dict) -> dict:
    query = str(args.get("query") or "").strip()
    if not query:
        return _text("query 不能为空", True)
    return _text(engine_api.decide(
        query, role_id=args.get("role_id"), pack_id=args.get("pack_id"),
        engines=args.get("engines"), limit=int(args.get("limit") or 20),
        include_web=bool(args.get("include_web", True)),
    ))


def _tool_list_metrics(args: dict) -> dict:
    p = _pack(args.get("pack_id"))
    return _text({
        "pack": {"id": p.id, "name": p.name, "version": p.version},
        "metrics": [
            {"name": m.get("name"), "aliases": m.get("aliases") or [], "description": m.get("description", ""), "unit": m.get("unit", ""), "format": m.get("format", "number")}
            for m in p.metrics
        ],
    })


def _tool_get_pack(args: dict) -> dict:
    p = _pack(args.get("pack_id"))
    return _text({
        "id": p.id, "name": p.name, "version": p.version, "description": p.description,
        "counts": {
            "metrics": len(p.metrics), "dimensions": len(p.dimensions), "terms": len(p.terms),
            "examples": len(p.examples), "apis": len(p.apis), "faqs": len(p.faqs), "roles": len(p.roles),
        },
        "roles": [{"id": r.get("id"), "name": r.get("name"), "description": r.get("description", "")} for r in p.roles],
    })


TOOL_HANDLERS = {
    "zhiwen_search": _tool_search,
    "zhiwen_ask": _tool_ask,
    "zhiwen_decide": _tool_decide,
    "zhiwen_list_metrics": _tool_list_metrics,
    "zhiwen_get_pack": _tool_get_pack,
}


def handle_rpc(payload: Any) -> dict | None:
    if not isinstance(payload, dict):
        return _error(None, -32600, "Invalid Request")
    req_id = payload.get("id")
    method = payload.get("method")
    params = payload.get("params") or {}
    if not method:
        return _error(req_id, -32600, "Invalid Request")
    if req_id is None and str(method).startswith("notifications/"):
        return None
    if method == "initialize":
        version = params.get("protocolVersion") or DEFAULT_PROTOCOL
        return _result(req_id, {
            "protocolVersion": version,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": SERVER_INFO,
            "instructions": "智问 ZhiWen 只读搜索/问数引擎：可调用 zhiwen_decide / zhiwen_search / zhiwen_ask / zhiwen_list_metrics / zhiwen_get_pack；不执行交易或写操作。",
        })
    if method == "ping":
        return _result(req_id, {})
    if method == "tools/list":
        return _result(req_id, {"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        handler = TOOL_HANDLERS.get(name)
        if not handler:
            return _error(req_id, -32602, f"未知工具：{name}")
        try:
            return _result(req_id, handler(params.get("arguments") or {}))
        except KeyError as exc:
            return _result(req_id, _text(f"未找到配置包：{exc}", True))
        except Exception as exc:
            return _result(req_id, _text(f"工具执行失败：{exc}", True))
    return _error(req_id, -32601, f"未知方法：{method}")
