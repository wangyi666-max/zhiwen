# -*- coding: utf-8 -*-
"""Code-owned truth tables and policy evaluation.

Judgments come from the readout; the action is selected here in code, with
explicit risk tiers and probability thresholds. No free-form model output
chooses an action.
"""
from __future__ import annotations

from typing import Any

from .primitives import answer_confidence, answer_probability, answer_value

ROUTE_POLICY: list[dict[str, Any]] = [
    {
        "id": "refuse_risk", "when": {"risk": {"gte": 1.5}}, "action": "refuse",
        "label": "边界拒答", "risk": "high",
        "note": "识别为交易、写操作或高风险请求；引擎只做只读检索、判断与决策。",
    },
    {
        "id": "refuse_intent", "when": {"intent": {"eq": "refuse", "min_probability": 0.45}}, "action": "refuse",
        "label": "边界拒答", "risk": "high",
        "note": "请求涉及交易、写操作或越界行为，交由业务系统人工办理。",
    },
    {
        "id": "route_ask_data", "when": {"intent": {"eq": "ask_data", "min_probability": 0.5}, "in_scope": {"gte": 0.5}, "specificity": {"gte": 1.0}},
        "action": "ask_data", "label": "智能问数", "risk": "low", "min_probability": 0.5,
        "note": "路由到问数 handler：语义层/受控 SQL 生成结果、图表与溯源。",
    },
    {
        "id": "route_documents", "when": {"intent": {"eq": "documents", "min_probability": 0.5}, "in_scope": {"gte": 0.5}, "specificity": {"gte": 1.0}},
        "action": "documents", "label": "文档检索", "risk": "low", "min_probability": 0.5,
        "note": "路由到文档 handler：检索上传文档、知识卡与 FAQ，返回原文链接。",
    },
    {
        "id": "route_search", "when": {"intent": {"eq": "search", "min_probability": 0.5}, "in_scope": {"gte": 0.5}, "specificity": {"gte": 1.0}},
        "action": "search", "label": "通用检索", "risk": "low", "min_probability": 0.5,
        "note": "路由到检索 handler：多引擎融合检索实体、指标、知识、接口与外部来源。",
    },
    {
        "id": "clarify_low_specificity", "when": {"specificity": {"lt": 1.0}, "in_scope": {"gte": 0.35}},
        "action": "clarify", "label": "需要澄清", "risk": "low",
        "note": "信息不足，先澄清目标与范围，不猜测执行。",
    },
    {
        "id": "clarify_uncertain", "when": {"in_scope": {"gte": 0.35}},
        "action": "clarify", "label": "需要澄清", "risk": "low",
        "note": "意图概率或置信度未过阈值，转澄清而不是猜测。",
    },
    {
        "id": "clarify_out_of_scope", "when": {}, "action": "clarify", "label": "超出范围 / 需要澄清", "risk": "low",
        "note": "不在可处理范围内，返回能力提示与示例。",
    },
]


def _cond_pass(answer: dict[str, Any] | None, cond: Any, rule: dict[str, Any]) -> tuple[bool, str]:
    if answer is None:
        return False, "missing answer"
    if not isinstance(cond, dict):
        cond = {"eq": cond}
    typ = answer.get("type")
    val = answer_value(answer)
    min_p = cond.get("min_probability", rule.get("min_probability"))
    if "eq" in cond:
        if val != cond["eq"]:
            return False, f"value={val} != {cond['eq']}"
        if typ == "choice":
            p = float((answer.get("probabilities") or {}).get(str(cond["eq"]), 0.0))
            if min_p is not None and p < float(min_p):
                return False, f"p({cond['eq']})={p:.3f} < {min_p}"
        return True, "ok"
    if "ne" in cond:
        return (val != cond["ne"]), f"value={val}"
    for op in ("gte", "gt", "lte", "lt"):
        if op in cond:
            try:
                num = float(val)
                target = float(cond[op])
            except Exception:
                return False, "not numeric"
            ok = {"gte": num >= target, "gt": num > target, "lte": num <= target, "lt": num < target}[op]
            if not ok:
                return False, f"{val} not {op} {target}"
    if "min_confidence" in cond:
        if answer_confidence(answer) < float(cond["min_confidence"]):
            return False, "confidence below threshold"
    return True, "ok"


def evaluate_rules(answers: dict[str, Any], rules: list[dict[str, Any]], *, first_match: bool = True) -> dict[str, Any]:
    evaluated: list[dict[str, Any]] = []
    matched: list[dict[str, Any]] = []
    for rule in rules or []:
        if not isinstance(rule, dict):
            continue
        when = rule.get("when") or {}
        ok = True
        reasons: dict[str, str] = {}
        for qid, cond in when.items():
            passed, why = _cond_pass((answers or {}).get(qid), cond, rule)
            reasons[qid] = why
            if not passed:
                ok = False
                break
        item = {"id": rule.get("id") or rule.get("action"), "action": rule.get("action"), "passed": ok, "reasons": reasons}
        evaluated.append(item)
        if ok:
            entry = {
                "id": rule.get("id") or rule.get("action"), "action": rule.get("action"),
                "label": rule.get("label") or rule.get("action"), "note": rule.get("note") or "",
                "risk": rule.get("risk") or "low", "rule": rule.get("id") or rule.get("action"),
            }
            if rule.get("desc"):
                entry["desc"] = rule["desc"]
            matched.append(entry)
            if first_match:
                break
    return {"matched": matched, "evaluated": evaluated, "first": matched[0] if matched else None}


def apply_policy(answers: dict[str, Any], rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """All matching rules (used by generic presets / legacy v3 judge)."""
    return evaluate_rules(answers, rules, first_match=False)["matched"]


def decide_route(answers: dict[str, Any]) -> dict[str, Any]:
    res = evaluate_rules(answers, ROUTE_POLICY, first_match=True)
    first = res["first"]
    intent = (answers or {}).get("intent") or {}
    risk = (answers or {}).get("risk") or {}
    risk_score = float(risk.get("score") or 0.0)
    probability = answer_probability(intent) if intent else 0.0
    confidence = answer_confidence(intent) if intent else 0.0
    threshold = 0.5
    risk_tier = "high" if risk_score >= 1.5 else ("medium" if risk_score >= 0.5 else "low")
    note = first["note"] if first else ""
    if first and first["action"] in ("search", "documents", "ask_data") and risk_tier == "medium":
        threshold = 0.65
        if probability < threshold:
            first = {
                "id": "clarify_medium_risk", "action": "clarify", "label": "需要澄清",
                "note": "涉及敏感信息且意图概率不足 0.65，先澄清并走权限校验。",
                "risk": "medium", "rule": "clarify_medium_risk",
            }
        else:
            note = note + " 涉及敏感信息：handler 按当前角色权限过滤结果。"
    elif first:
        threshold = float(first.get("min_probability", 0.5)) if first["action"] in ("search", "documents", "ask_data") else 0.5
    return {
        "action": first["action"] if first else "clarify",
        "label": first["label"] if first else "需要澄清",
        "rule": first.get("rule") if first else None,
        "note": note,
        "risk": risk_tier,
        "probability": round(probability, 4),
        "confidence": round(confidence, 4),
        "threshold": threshold,
        "evaluated": res["evaluated"],
        "all_matched": res["matched"],
    }
