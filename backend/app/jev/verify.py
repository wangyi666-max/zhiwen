# -*- coding: utf-8 -*-
"""Deterministic verification of handler output and fallback selection.

The readout and policy propose an action; the handler executes it; this module
checks whether the result actually answers the request. Failed checks trigger
a code-owned fallback chain instead of returning an empty or misleading reply.
"""
from __future__ import annotations

from typing import Any

FALLBACK_CHAIN: dict[str, list[str]] = {
    "ask_data": ["search", "clarify"],
    "documents": ["search", "clarify"],
    "search": ["clarify"],
    "clarify": [],
    "refuse": [],
}


def _check(cid: str, passed: bool, detail: str) -> dict[str, Any]:
    return {"id": cid, "passed": bool(passed), "detail": detail}


def verify_result(action: str, result: dict[str, Any], *, query: str = "") -> dict[str, Any]:
    res = result or {}
    data = res.get("data") or {}
    status = str(res.get("status") or "")
    checks: list[dict[str, Any]] = []

    checks.append(_check("handler_completed", status not in ("", "error"), f"status={status or 'missing'}"))

    if action == "ask_data":
        result_type = str(data.get("result_type") or "")
        has_answer = bool(data.get("insight") or data.get("rows"))
        checks.append(_check("has_answer", has_answer, "insight/rows 非空" if has_answer else "问数结果为空"))
        valid_type = result_type not in ("", "clarify", "chitchat", "refused", "text")
        checks.append(_check("result_type_valid", valid_type, f"result_type={result_type or 'none'}"))
        conf = float(data.get("confidence") or 0.0)
        checks.append(_check("confidence_ok", conf >= 0.4, f"confidence={conf:.3f} (>=0.4)"))
    elif action in ("search", "documents"):
        items = data.get("items") or []
        total = int(data.get("total") or 0)
        checks.append(_check("has_results", bool(items) and total > 0, f"total={total}, items={len(items)}"))
        with_source = [it for it in items if it.get("title") and (it.get("link") or it.get("snippet") or it.get("question"))]
        checks.append(_check("has_sources", bool(with_source), f"sourced_items={len(with_source)}"))
    elif action == "clarify":
        has_msg = bool(res.get("message"))
        checks.append(_check("clarify_message", has_msg, "澄清提示存在" if has_msg else "缺少澄清提示"))
    elif action == "refuse":
        has_msg = bool(res.get("message"))
        checks.append(_check("boundary_message", has_msg, "边界说明存在" if has_msg else "缺少边界说明"))
    else:
        checks.append(_check("known_action", False, f"unknown action={action}"))

    verified = all(c["passed"] for c in checks)
    fallback: str | None = None
    reason = ""
    if not verified:
        failed = [c["id"] for c in checks if not c["passed"]]
        reason = "未通过校验: " + ", ".join(failed)
        for candidate in FALLBACK_CHAIN.get(action, []):
            fallback = candidate
            break
    return {
        "verified": verified,
        "checks": checks,
        "failed": [c["id"] for c in checks if not c["passed"]],
        "fallback_action": fallback,
        "fallback_reason": reason,
        "final_action": action if verified else (fallback or action),
    }
