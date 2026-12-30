# -*- coding: utf-8 -*-
"""Typed primitives, validation and official confidence formulas.

Contract follows the public TypeSafe / Jev docs:
* Choice: choice, probabilities, confidence; confidence = (K*max(p) - 1) / (K - 1)
* Score: score (expected level), legend, probabilities, confidence (MAD formula)
* Noul: noul (probability that the statement is true); no confidence field.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from typing import Any

PRIMITIVES = ("choice", "score", "noul")
RESERVED_PRIMITIVES = ("box",)
MAX_STATE_CHARS = 64_000


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def validate_state(state: Any, *, required: bool = True) -> Any:
    if state is None:
        if required:
            raise ValueError("state 不能为空")
        return None
    if not isinstance(state, (str, dict, list)):
        raise ValueError("state 必须是字符串、对象或数组")
    if isinstance(state, str) and not state.strip():
        if required:
            raise ValueError("state 不能为空")
    if len(canonical_json(state)) > MAX_STATE_CHARS:
        raise ValueError("state 过长（上限 64000 字符）")
    return copy.deepcopy(state)


def state_text(state: Any) -> str:
    if isinstance(state, str):
        return state
    if isinstance(state, dict):
        parts: list[str] = []
        def walk(v: Any) -> None:
            if isinstance(v, dict):
                for k, x in v.items():
                    parts.append(str(k))
                    walk(x)
            elif isinstance(v, list):
                for x in v:
                    walk(x)
            elif v is not None:
                parts.append(str(v))
        walk(state)
        return " ".join(parts)
    if isinstance(state, list):
        return " ".join(state_text(x) for x in state)
    return str(state)


def text_of(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (dict, list)):
        return canonical_json(value)
    return str(value)


def normalize_question(qid: str, q: Any) -> dict[str, Any]:
    qid = str(qid or "").strip()
    if not qid:
        raise ValueError("question id 不能为空")
    if not isinstance(q, dict):
        raise ValueError(f"question {qid} 必须是对象")
    typ = str(q.get("type") or "").strip().lower()
    if typ in RESERVED_PRIMITIVES:
        raise ValueError(f"question {qid} 使用保留原语 {typ}（当前本地 readout 未启用图像 Box）")
    if typ not in PRIMITIVES:
        raise ValueError(f"question {qid} 的 type 必须是 noul / score / choice 之一")
    instructions = q.get("instructions")
    if instructions is None or (isinstance(instructions, str) and not instructions.strip()):
        raise ValueError(f"question {qid} 缺少 instructions")
    item: dict[str, Any] = {"type": typ, "instructions": instructions}
    if typ == "choice":
        raw = q.get("criteria") if q.get("criteria") is not None else q.get("choices")
        choices: dict[str, str] = {}
        if isinstance(raw, dict):
            for k, v in raw.items():
                key = str(k).strip()
                if not key:
                    raise ValueError(f"choice 题 {qid} 的选项名不能为空")
                choices[key] = text_of(v)
        elif isinstance(raw, list):
            for v in raw:
                key = str(v).strip()
                if not key:
                    raise ValueError(f"choice 题 {qid} 的选项名不能为空")
                choices.setdefault(key, "")
        else:
            raise ValueError(f"choice 题 {qid} 需要 criteria 对象或 choices 数组")
        if len(choices) < 2:
            raise ValueError(f"choice 题 {qid} 至少需要 2 个选项")
        if len(choices) > 255:
            raise ValueError(f"choice 题 {qid} 选项过多（上限 255）")
        item["choices"] = choices
    elif typ == "score":
        raw = q.get("criteria")
        if not isinstance(raw, list) or len(raw) < 2:
            raise ValueError(f"score 题 {qid} 需要至少 2 个 criteria")
        if len(raw) > 10:
            raise ValueError(f"score 题 {qid} 档位过多（上限 10）")
        item["criteria"] = [text_of(c) for c in raw]
    else:
        crit = q.get("criteria")
        if isinstance(crit, dict):
            item["criteria"] = {str(k): text_of(v) for k, v in crit.items()}
    for key in ("checks", "evidence_paths"):
        if isinstance(q.get(key), list):
            item[key] = copy.deepcopy(q[key])
    if isinstance(q.get("head"), str) and q["head"].strip():
        item["head"] = q["head"].strip()
    if isinstance(q.get("meta"), dict):
        item["meta"] = copy.deepcopy(q["meta"])
    return item


def normalize_questions(questions: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(questions, dict) or not questions:
        raise ValueError("questions 不能为空，且必须是 {id: question} 对象")
    return {str(k): normalize_question(str(k), v) for k, v in questions.items()}


def question_public_spec(spec: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {"type": spec["type"], "instructions": spec.get("instructions")}
    if spec["type"] == "choice":
        out["criteria"] = spec.get("choices", {})
    elif spec["type"] == "score":
        out["criteria"] = spec.get("criteria", [])
    elif spec["type"] == "noul" and spec.get("criteria"):
        out["criteria"] = spec["criteria"]
    return out


def sigmoid(x: float) -> float:
    if x >= 0:
        z = math.exp(-min(x, 60.0))
        return 1.0 / (1.0 + z)
    z = math.exp(max(x, -60.0))
    return z / (1.0 + z)


def softmax(logits: list[float]) -> list[float]:
    if not logits:
        return []
    m = max(logits)
    exps = [math.exp(max(-60.0, min(60.0, x - m))) for x in logits]
    total = sum(exps) or 1.0
    raw = [x / total for x in exps]
    rounded = [round(x, 6) for x in raw]
    diff = round(1.0 - sum(rounded), 6)
    if diff and rounded:
        idx = max(range(len(raw)), key=lambda i: raw[i])
        rounded[idx] = round(rounded[idx] + diff, 6)
    return rounded


def choice_confidence(probs: list[float]) -> float:
    k = len(probs)
    if k <= 1:
        return 1.0
    p = max(probs) if probs else 0.0
    return round(max(0.0, min(1.0, (k * p - 1.0) / (k - 1.0))), 4)


def score_confidence(probs: list[float]) -> float:
    n = len(probs)
    if n <= 1:
        return 1.0
    m = max(range(n), key=lambda i: probs[i])
    spread = sum(p * abs(i - m) for i, p in enumerate(probs))
    even = sum(abs(i - (n - 1) / 2.0) for i in range(n)) / n
    if even <= 0:
        return 1.0
    return round(max(0.0, min(1.0, 1.0 - spread / even)), 4)


def build_choice_answer(choices: dict[str, str], probs: list[float]) -> dict[str, Any]:
    keys = list(choices.keys())
    pmap = {k: round(float(p), 6) for k, p in zip(keys, probs)}
    # normalize after rounding
    total = sum(pmap.values()) or 1.0
    if abs(total - 1.0) > 1e-6:
        pmap = {k: round(v / total, 6) for k, v in pmap.items()}
        diff = round(1.0 - sum(pmap.values()), 6)
        if diff:
            best = max(keys, key=lambda k: pmap[k])
            pmap[best] = round(pmap[best] + diff, 6)
    choice = max(keys, key=lambda k: pmap[k])
    return {
        "type": "choice",
        "choice": choice,
        "confidence": choice_confidence([pmap[k] for k in keys]),
        "probabilities": pmap,
    }


def build_score_answer(criteria: list[str], probs: list[float]) -> dict[str, Any]:
    legend = {str(i): desc for i, desc in enumerate(criteria)}
    pmap = {str(i): round(float(p), 6) for i, p in enumerate(probs)}
    total = sum(pmap.values()) or 1.0
    if abs(total - 1.0) > 1e-6:
        pmap = {k: round(v / total, 6) for k, v in pmap.items()}
        diff = round(1.0 - sum(pmap.values()), 6)
        if diff:
            best = max(pmap, key=lambda k: pmap[k])
            pmap[best] = round(pmap[best] + diff, 6)
    vals = [pmap[str(i)] for i in range(len(criteria))]
    score = round(sum(i * p for i, p in enumerate(vals)), 4)
    return {
        "type": "score",
        "score": score,
        "confidence": score_confidence(vals),
        "legend": legend,
        "probabilities": pmap,
    }


def build_noul_answer(p: float) -> dict[str, Any]:
    return {"type": "noul", "noul": round(max(0.0, min(1.0, float(p))), 6)}


def answer_value(answer: dict[str, Any]) -> Any:
    typ = answer.get("type")
    if typ == "noul":
        return answer.get("noul")
    if typ == "score":
        return answer.get("score")
    if typ == "choice":
        return answer.get("choice")
    return None


def answer_probability(answer: dict[str, Any]) -> float:
    typ = answer.get("type")
    if typ == "noul":
        return float(answer.get("noul") or 0.0)
    if typ == "score":
        probs = answer.get("probabilities") or {}
        return max([float(v) for v in probs.values()] or [0.0])
    if typ == "choice":
        probs = answer.get("probabilities") or {}
        choice = answer.get("choice")
        return float(probs.get(choice, 0.0))
    return 0.0


def answer_confidence(answer: dict[str, Any]) -> float:
    typ = answer.get("type")
    if typ == "noul":
        p = float(answer.get("noul") or 0.0)
        return round(abs(p - 0.5) * 2.0, 4)
    return float(answer.get("confidence") or 0.0)
