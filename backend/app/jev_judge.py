# -*- coding: utf-8 -*-
"""Structured judgment layer inspired by Jev / TypeSafe System One architecture.

The architecture pattern learned from the open Jev cookbook and TypeSafe skill:

* State: evidence supplied by the application (text or structured JSON).
* Questions: typed questions with clear instructions (Noul / Score / Choice).
* Primitives: typed answers with probability-like confidence.
* Decisions in code: judgments are inputs to a truth table / policy written in
  code, so the action is visible, testable and auditable.

This module is an **offline local implementation** of that architecture. It does
not call the external Jev model or require an API key. It supports optional
deterministic ``checks`` for evidence-grounded judgments, plus a lexical fallback
for free-form state. The same contract can later be backed by a real model
adapter without changing the policy layer.
"""
from __future__ import annotations

import json
import re
import time
from typing import Any

ENGINE_NAME = "智问结构化判断层（Jev 架构启发 · 本地离线）"
PRIMITIVES = ("noul", "score", "choice")
RESERVED_PRIMITIVES = ("box",)


def _tokenize(text: str) -> set[str]:
    s = str(text or "").lower()
    words = set(re.findall(r"[a-z0-9_]{2,}", s))
    cjk = re.sub(r"[^\u4e00-\u9fff]+", "", s)
    grams = {cjk[i:i + 2] for i in range(len(cjk) - 1)}
    return words | grams


def _state_text(state: Any) -> str:
    try:
        return json.dumps(state, ensure_ascii=False, sort_keys=True)
    except Exception:
        return str(state)


def _overlap(query: str, text: str) -> float:
    q = _tokenize(query)
    if not q:
        return 0.0
    t = _tokenize(text)
    if not t:
        return 0.0
    return len(q & t) / len(q)


def _get_path(state: Any, path: str) -> Any:
    cur = state
    for part in str(path).split("."):
        if part == "":
            continue
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        elif isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except Exception:
                return None
        else:
            return None
    return cur


def _check(state: Any, spec: dict[str, Any]) -> bool:
    path = spec.get("path")
    actual = _get_path(state, path) if path else None
    op = str(spec.get("op") or "truthy").lower()
    expected = spec.get("value")
    try:
        if op == "truthy":
            return bool(actual)
        if op == "falsy":
            return not bool(actual)
        if op == "exists":
            return actual is not None
        if op == "eq":
            return actual == expected
        if op == "ne":
            return actual != expected
        if op == "gte":
            return actual is not None and float(actual) >= float(expected)
        if op == "gt":
            return actual is not None and float(actual) > float(expected)
        if op == "lte":
            return actual is not None and float(actual) <= float(expected)
        if op == "lt":
            return actual is not None and float(actual) < float(expected)
        if op == "in":
            return actual in (expected or [])
        if op == "contains":
            return str(expected) in str(actual or "")
        if op == "not_contains":
            return str(expected) not in str(actual or "")
        if op == "len_gte":
            return actual is not None and len(actual) >= int(expected)
        if op == "len_lte":
            return actual is not None and len(actual) <= int(expected)
    except Exception:
        return False
    return False


def _all_checks(state: Any, checks: list[dict[str, Any]] | None) -> tuple[bool, list[dict[str, Any]]]:
    checks = checks or []
    results = []
    ok = True
    for spec in checks:
        if not isinstance(spec, dict):
            continue
        passed = _check(state, spec)
        results.append({"path": spec.get("path"), "op": spec.get("op"), "passed": passed})
        if not passed:
            ok = False
    return ok, results


def validate_questions(questions: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if not isinstance(questions, dict) or not questions:
        raise ValueError("questions 不能为空，且必须是 {id: question} 对象")
    out: dict[str, dict[str, Any]] = {}
    for raw_id, q in questions.items():
        qid = str(raw_id).strip()
        if not qid:
            raise ValueError("question id 不能为空")
        if not isinstance(q, dict):
            raise ValueError("question %s 必须是对象" % qid)
        typ = str(q.get("type") or "").strip().lower()
        if typ in RESERVED_PRIMITIVES:
            raise ValueError("question %s 使用保留原语 %s（当前本地引擎未启用图像 Box）" % (qid, typ))
        if typ not in PRIMITIVES:
            raise ValueError("question %s 的 type 必须是 noul / score / choice 之一" % qid)
        instructions = str(q.get("instructions") or "").strip()
        if not instructions:
            raise ValueError("question %s 缺少 instructions" % qid)
        item: dict[str, Any] = {"type": typ, "instructions": instructions}
        if typ == "score":
            criteria = q.get("criteria")
            if not isinstance(criteria, list) or len(criteria) < 2:
                raise ValueError("score 题 %s 需要至少 2 个 criteria" % qid)
            item["criteria"] = [str(c) for c in criteria]
        if typ == "choice":
            choices = q.get("choices")
            if not isinstance(choices, list) or len(choices) < 2:
                raise ValueError("choice 题 %s 需要至少 2 个 choices" % qid)
            item["choices"] = [str(c) for c in choices]
        if "checks" in q and isinstance(q["checks"], list):
            item["checks"] = q["checks"]
        if "evidence_paths" in q and isinstance(q["evidence_paths"], list):
            item["evidence_paths"] = [str(p) for p in q["evidence_paths"]]
        out[qid] = item
    return out


def _softmax(values: list[float]) -> list[float]:
    if not values:
        return []
    m = max(values)
    exps = [pow(2.718281828, v - m) for v in values]
    total = sum(exps) or 1.0
    return [round(x / total, 4) for x in exps]


def _evidence_text(state: Any, question: dict[str, Any]) -> str:
    paths = question.get("evidence_paths") or []
    if paths:
        parts = []
        for p in paths:
            val = _get_path(state, p)
            parts.append(val if isinstance(val, str) else json.dumps(val, ensure_ascii=False, default=str))
        return "\n".join(parts)
    return _state_text(state)


def _answer_noul(state: Any, question: dict[str, Any]) -> dict[str, Any]:
    checks = question.get("checks")
    if isinstance(checks, list) and checks:
        ok, trace = _all_checks(state, checks)
        prob = 0.96 if ok else 0.12
        return {"type": "noul", "noul": prob, "confidence": round(abs(prob - 0.5) * 2, 4), "trace": {"mode": "checks", "checks": trace}}
    overlap = _overlap(question["instructions"], _evidence_text(state, question))
    prob = round(min(0.95, max(0.05, 0.1 + overlap * 0.9)), 4)
    return {"type": "noul", "noul": prob, "confidence": round(abs(prob - 0.5) * 2, 4), "trace": {"mode": "lexical", "overlap": round(overlap, 4)}}


def _answer_score(state: Any, question: dict[str, Any]) -> dict[str, Any]:
    criteria = question["criteria"]
    checks = question.get("checks")
    if isinstance(checks, list) and checks:
        for spec in sorted(checks, key=lambda x: int(x.get("level", 0)), reverse=True):
            if not isinstance(spec, dict):
                continue
            ok, trace = _all_checks(state, spec.get("checks") or [])
            if ok:
                level = max(0, min(len(criteria) - 1, int(spec.get("level", 0))))
                probs = [0.02] * len(criteria)
                probs[level] = 1.0 - 0.02 * (len(criteria) - 1)
                return {"type": "score", "score": level, "probabilities": [round(p, 4) for p in probs], "confidence": 0.92, "trace": {"mode": "checks", "level": level, "checks": trace}}
        probs = [1.0] + [0.0] * (len(criteria) - 1)
        return {"type": "score", "score": 0, "probabilities": probs, "confidence": 0.8, "trace": {"mode": "checks", "level": 0}}
    text = _evidence_text(state, question)
    sims = [_overlap(c, text) for c in criteria]
    probs = _softmax([s * 6 for s in sims])
    level = max(range(len(probs)), key=lambda i: probs[i])
    return {"type": "score", "score": level, "probabilities": probs, "confidence": round(max(probs), 4), "trace": {"mode": "lexical", "overlap": [round(s, 4) for s in sims]}}


def _answer_choice(state: Any, question: dict[str, Any]) -> dict[str, Any]:
    choices = question["choices"]
    checks = question.get("checks")
    if isinstance(checks, list) and checks:
        for spec in checks:
            if not isinstance(spec, dict):
                continue
            ok, trace = _all_checks(state, spec.get("checks") or [])
            if ok:
                choice = str(spec.get("choice"))
                if choice in choices:
                    probs = {c: (0.9 if c == choice else round(0.1 / max(1, len(choices) - 1), 4)) for c in choices}
                    return {"type": "choice", "choice": choice, "probabilities": probs, "confidence": 0.9, "trace": {"mode": "checks", "checks": trace}}
        probs = {c: round(1.0 / len(choices), 4) for c in choices}
        return {"type": "choice", "choice": choices[0], "probabilities": probs, "confidence": round(1.0 / len(choices), 4), "trace": {"mode": "checks", "fallback": True}}
    text = _evidence_text(state, question)
    sims = [_overlap(c, text) for c in choices]
    probs = _softmax([s * 6 for s in sims])
    best = max(range(len(choices)), key=lambda i: probs[i])
    return {"type": "choice", "choice": choices[best], "probabilities": {c: probs[i] for i, c in enumerate(choices)}, "confidence": round(max(probs), 4), "trace": {"mode": "lexical", "overlap": [round(s, 4) for s in sims]}}


def evaluate(state: Any, questions: dict[str, Any]) -> dict[str, Any]:
    started = time.perf_counter()
    normalized = validate_questions(questions)
    answers: dict[str, Any] = {}
    for qid, q in normalized.items():
        if q["type"] == "noul":
            answers[qid] = _answer_noul(state, q)
        elif q["type"] == "score":
            answers[qid] = _answer_score(state, q)
        else:
            answers[qid] = _answer_choice(state, q)
    return {
        "answers": answers,
        "engine": {
            "name": ENGINE_NAME,
            "mode": "offline-local",
            "external_model_called": False,
            "architecture": "State + Questions + Noul/Score/Choice + Decisions in code (Jev-inspired)",
        },
        "trace": {
            "question_count": len(normalized),
            "state_keys": sorted(state.keys()) if isinstance(state, dict) else [],
            "took_ms": round((time.perf_counter() - started) * 1000, 2),
        },
    }


def manifest() -> dict[str, Any]:
    return {
        "name": ENGINE_NAME,
        "mode": "offline-local",
        "inspiration": "Jev / TypeSafe System One：State + Questions + 原语（Noul/Score/Choice）+ 判断在模型、决策在代码（真值表）",
        "principles": [
            "State 是证据，不是结论；只放问题需要的材料。",
            "Questions 把要判断的语义写清楚，每个问题独立作答。",
            "Noul 返回 0–1 的“是”的概率；Score 返回有序档位与概率；Choice 返回选项与概率。",
            "判断层只给判断，动作由代码里的真值表/策略决定，便于测试、审计与人工复核。",
            "本地离线实现支持 checks 证据校验与词面回退；不调用外部模型、不需要 Key。",
        ],
        "primitives": {
            "noul": "是非概率（0–1）",
            "score": "有序档位（0..n-1）与概率",
            "choice": "候选选项与概率",
            "box": "保留：图像定位（本地离线未启用）",
        },
        "endpoints": [
            {"method": "GET", "path": "/api/engine/judge/manifest", "desc": "结构化判断层的契约、原语与架构说明"},
            {"method": "POST", "path": "/api/engine/judge", "desc": "输入 state 与 questions，返回带概率/置信度的类型化回答"},
        ],
        "input_schema": {
            "type": "object",
            "properties": {
                "state": {"type": "object", "description": "证据（文本或结构化 JSON）"},
                "questions": {"type": "object", "description": "{id: {type: noul|score|choice, instructions, criteria?, choices?, checks?, evidence_paths?}}"},
            },
            "required": ["state", "questions"],
        },
        "policy_rule_example": {
            "when": {"docs_concise": {"gte": 0.5}},
            "action": "keep_docs_concise",
            "note": "判断值来自判断层，动作规则保留在代码中",
        },
    }


def apply_policy(answers: dict[str, Any], rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Evaluate truth-table style rules in code against typed judgments."""
    def value_of(qid: str) -> Any:
        a = (answers or {}).get(qid) or {}
        typ = a.get("type")
        if typ == "noul":
            return a.get("noul")
        if typ == "score":
            return a.get("score")
        if typ == "choice":
            return a.get("choice")
        return None

    matched: list[dict[str, Any]] = []
    for rule in rules or []:
        if not isinstance(rule, dict):
            continue
        when = rule.get("when") or {}
        ok = True
        for qid, cond in when.items():
            val = value_of(qid)
            if not isinstance(cond, dict):
                cond = {"eq": cond}
            if "gte" in cond and not (isinstance(val, (int, float)) and val >= float(cond["gte"])):
                ok = False
            if "gt" in cond and not (isinstance(val, (int, float)) and val > float(cond["gt"])):
                ok = False
            if "lte" in cond and not (isinstance(val, (int, float)) and val <= float(cond["lte"])):
                ok = False
            if "lt" in cond and not (isinstance(val, (int, float)) and val < float(cond["lt"])):
                ok = False
            if "eq" in cond and val != cond["eq"]:
                ok = False
            if "ne" in cond and val == cond["ne"]:
                ok = False
            if not ok:
                break
        if ok:
            item = {"id": rule.get("id") or rule.get("action"), "action": rule.get("action"), "note": rule.get("note") or ""}
            if rule.get("label"):
                item["label"] = rule.get("label")
            if rule.get("desc"):
                item["desc"] = rule.get("desc")
            matched.append(item)
    return matched
