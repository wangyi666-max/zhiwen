# -*- coding: utf-8 -*-
"""Local calibrated System One readout.

The readout answers each typed question independently from the same shared
state. Trained heads (intent / scope / needs / specificity / risk) use sparse
linear logits + temperature scaling; arbitrary custom questions use structured
``checks`` when supplied, otherwise a semantic overlap readout. No external
model or API key is called.
"""
from __future__ import annotations

import copy
import json
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import features as feat
from .primitives import (
    answer_probability,
    build_choice_answer,
    build_noul_answer,
    build_score_answer,
    canonical_json,
    normalize_questions,
    sha256_text,
    sigmoid,
    softmax,
    state_text,
)

MODEL_PATH = Path(__file__).resolve().parent / "model.json"
MODEL_NAME = "zhiwen-systemone-local"


@lru_cache(maxsize=2)
def _load_model(path: str = str(MODEL_PATH)) -> dict[str, Any]:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"readout model not found: {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def model_info() -> dict[str, Any]:
    m = _load_model()
    return {
        "name": m.get("name", MODEL_NAME),
        "version": m.get("version", "1.0.0"),
        "feature_version": m.get("feature_version", 1),
        "trained_at": m.get("trained_at"),
        "dataset_sha256": m.get("dataset_sha256"),
        "train_size": m.get("train_size"),
        "calibration_size": m.get("calibration_size"),
        "test_size": m.get("test_size"),
        "heads": list((m.get("heads") or {}).keys()),
        "temperature": {k: v.get("temperature") for k, v in (m.get("heads") or {}).items()},
        "metrics": m.get("metrics", {}),
        "reliability": m.get("reliability", {}),
    }


def _dot(weights: dict[str, float], feats: dict[str, float]) -> float:
    return sum(float(weights.get(k, 0.0)) * v for k, v in feats.items())


class LocalReadout:
    def __init__(self, model: dict[str, Any] | None = None):
        self.model = model or _load_model()
        self.idf: dict[str, float] = self.model.get("idf") or {}
        self.heads: dict[str, Any] = self.model.get("heads") or {}

    # -- trained heads -------------------------------------------------
    def _trained_head_answer(self, state: Any, spec: dict[str, Any], head_name: str) -> dict[str, Any] | None:
        head = self.heads.get(head_name)
        if not head:
            return None
        feats = feat.state_features(state)
        temp = float(head.get("temperature") or 1.0)
        typ = spec["type"]
        if head.get("type") != typ:
            return None
        if typ == "noul":
            logit = float(head.get("bias", 0.0)) + _dot(head.get("weights") or {}, feats)
            return build_noul_answer(sigmoid(logit / temp))
        classes = [str(c) for c in (head.get("classes") or head.get("levels") or [])]
        if typ == "choice":
            keys = list(spec["choices"].keys())
            if set(keys) != set(classes):
                return None
            logits = []
            for c in classes:
                logits.append(float((head.get("bias") or {}).get(c, 0.0)) + _dot((head.get("weights") or {}).get(c) or {}, feats))
            probs = softmax([x / temp for x in logits])
            pmap = dict(zip(classes, probs))
            ordered = [pmap[k] for k in keys]
            return build_choice_answer(spec["choices"], ordered)
        if typ == "score":
            if len(spec["criteria"]) != len(classes):
                return None
            logits = []
            for c in classes:
                logits.append(float((head.get("bias") or {}).get(c, 0.0)) + _dot((head.get("weights") or {}).get(c) or {}, feats))
            probs = softmax([x / temp for x in logits])
            return build_score_answer(spec["criteria"], probs)
        return None

    # -- deterministic checks readout ---------------------------------
    def _checks_answer(self, state: Any, spec: dict[str, Any]) -> dict[str, Any] | None:
        checks = spec.get("checks")
        if not isinstance(checks, list) or not checks:
            return None
        typ = spec["type"]
        if typ == "noul":
            passed, failed, trace = feat.eval_checks(state, checks)
            p = sigmoid(2.2 * (passed - failed))
            ans = build_noul_answer(p)
            ans["_trace"] = {"mode": "checks", "checks": trace}
            return ans
        if typ == "choice":
            keys = list(spec["choices"].keys())
            choice_specs: dict[str, list[dict[str, Any]]] = {}
            for item in checks:
                if isinstance(item, dict) and item.get("choice") in keys and isinstance(item.get("checks"), list):
                    choice_specs[str(item["choice"])] = item["checks"]
            if not choice_specs:
                return None
            logits = []
            traces = {}
            for key in keys:
                sub = choice_specs.get(key)
                if sub:
                    passed, failed, tr = feat.eval_checks(state, sub)
                    logits.append(2.2 * (passed - failed))
                    traces[key] = tr
                else:
                    logits.append(0.0)
            ans = build_choice_answer(spec["choices"], softmax(logits))
            ans["_trace"] = {"mode": "checks", "checks": traces}
            return ans
        if typ == "score":
            levels = len(spec["criteria"])
            level_specs: dict[int, list[dict[str, Any]]] = {}
            for item in checks:
                if isinstance(item, dict) and item.get("level") is not None and isinstance(item.get("checks"), list):
                    try:
                        level_specs[int(item["level"])] = item["checks"]
                    except Exception:
                        continue
            if not level_specs:
                return None
            logits = []
            traces = {}
            for i in range(levels):
                sub = level_specs.get(i)
                if sub:
                    passed, failed, tr = feat.eval_checks(state, sub)
                    logits.append(2.2 * (passed - failed))
                    traces[str(i)] = tr
                else:
                    logits.append(0.0)
            ans = build_score_answer(spec["criteria"], softmax(logits))
            ans["_trace"] = {"mode": "checks", "checks": traces}
            return ans
        return None

    # -- semantic readout for arbitrary free-form questions -----------
    def _semantic_answer(self, state: Any, spec: dict[str, Any]) -> dict[str, Any]:
        stext = state_text(state)
        instr = feat.state_text(spec.get("instructions"))
        typ = spec["type"]
        if typ == "noul":
            criteria = spec.get("criteria") or {}
            true_text = criteria.get("true", criteria.get("yes", "")) if isinstance(criteria, dict) else ""
            false_text = criteria.get("false", criteria.get("no", "")) if isinstance(criteria, dict) else ""
            overlap = feat.semantic_overlap(stext, instr, self.idf)
            t_ov = feat.semantic_overlap(stext, true_text, self.idf) if true_text else 0.0
            f_ov = feat.semantic_overlap(stext, false_text, self.idf) if false_text else 0.0
            score = 0.75 * overlap + 0.35 * t_ov - 0.35 * f_ov
            p = sigmoid((score - 0.18) * 5.0)
            ans = build_noul_answer(p)
            ans["_trace"] = {"mode": "semantic", "overlap": round(overlap, 4)}
            return ans
        if typ == "choice":
            keys = list(spec["choices"].keys())
            scores = []
            for key in keys:
                text = key + " " + str(spec["choices"].get(key) or "")
                sim = 0.8 * feat.semantic_overlap(stext, text, self.idf) + 0.2 * feat.semantic_overlap(instr, text, self.idf)
                scores.append(sim)
            ans = build_choice_answer(spec["choices"], softmax([s * 5.0 for s in scores]))
            ans["_trace"] = {"mode": "semantic", "overlap": [round(s, 4) for s in scores]}
            return ans
        criteria = spec["criteria"]
        scores = []
        for c in criteria:
            sim = 0.8 * feat.semantic_overlap(stext, c, self.idf) + 0.2 * feat.semantic_overlap(instr, c, self.idf)
            scores.append(sim)
        ans = build_score_answer(criteria, softmax([s * 5.0 for s in scores]))
        ans["_trace"] = {"mode": "semantic", "overlap": [round(s, 4) for s in scores]}
        return ans

    def answer_one(self, state: Any, spec: dict[str, Any]) -> dict[str, Any]:
        head = spec.get("head")
        ans = None
        if head:
            ans = self._trained_head_answer(state, spec, str(head))
        if ans is None:
            ans = self._checks_answer(state, spec)
        if ans is None:
            ans = self._semantic_answer(state, spec)
        return ans

    def evaluate(self, state: Any, questions: dict[str, Any], *, parallel: bool = True) -> dict[str, Any]:
        started = time.perf_counter()
        normalized = normalize_questions(questions)
        state_snapshot = copy.deepcopy(state)
        qids = list(normalized.keys())
        # Isolation: each question receives the shared state plus only its own spec.
        payloads = [(qid, copy.deepcopy(state_snapshot), copy.deepcopy(normalized[qid])) for qid in qids]
        results: dict[str, dict[str, Any]] = {}
        if parallel and len(payloads) > 1:
            with ThreadPoolExecutor(max_workers=min(4, len(payloads))) as pool:
                futs = {qid: pool.submit(self.answer_one, st, spec) for qid, st, spec in payloads}
                for qid in qids:
                    results[qid] = futs[qid].result()
        else:
            for qid, st, spec in payloads:
                results[qid] = self.answer_one(st, spec)
        traces: dict[str, Any] = {}
        answers: dict[str, Any] = {}
        for qid in qids:
            ans = results[qid]
            tr = ans.pop("_trace", {})
            traces[qid] = tr
            answers[qid] = ans
        elapsed = round((time.perf_counter() - started) * 1000.0, 2)
        input_tokens = len(feat.tokenize(state_text(state))) + sum(len(feat.tokenize(feat.state_text(spec.get("instructions")))) for spec in normalized.values())
        output_tokens = len(feat.tokenize(canonical_json(answers)))
        state_hash = sha256_text(canonical_json(state))
        spec_hash = sha256_text(canonical_json({k: {kk: vv for kk, vv in v.items() if kk != "head"} for k, v in normalized.items()}))
        return {
            "answers": answers,
            "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens, "latency_ms": elapsed},
            "trace": {
                "backend": "local-calibrated",
                "model": self.model.get("name", MODEL_NAME),
                "model_version": self.model.get("version", "1.0.0"),
                "external_model_called": False,
                "question_count": len(qids),
                "fan_out": True,
                "parallel": bool(parallel and len(payloads) > 1),
                "question_isolation": True,
                "question_ids_sent": False,
                "state_hash": state_hash,
                "spec_hash": spec_hash,
                "per_question": traces,
            },
            "engine": {
                "name": "智问 System One 本地校准读出",
                "mode": "local-calibrated",
                "model": self.model.get("name", MODEL_NAME),
                "version": self.model.get("version", "1.0.0"),
                "external_model_called": False,
                "architecture": "State + Questions -> calibrated probabilities -> code policy",
            },
        }


def evaluate(state: Any, questions: dict[str, Any]) -> dict[str, Any]:
    return LocalReadout().evaluate(state, questions)
