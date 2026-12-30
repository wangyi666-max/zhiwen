# -*- coding: utf-8 -*-
"""Jev-native decision pipeline runtime.

Pipeline:
    State -> Guards -> isolated parallel typed Questions -> local calibrated
    readout -> code Policy (truth table + thresholds) -> Handler -> Verify
    (with code-owned fallback) -> persisted run / replay / outcome calibration.
"""
from __future__ import annotations

import copy
import time
import uuid
from typing import Any

from .. import appdb, config
from . import guards, handlers, packs, readout, store, verify as verify_mod
from .policy import ROUTE_POLICY, decide_route, evaluate_rules
from .primitives import (
    answer_confidence,
    answer_probability,
    canonical_json,
    normalize_questions,
    sha256_text,
    validate_state,
)

PIPELINE = ["state", "guards", "questions", "readout", "policy", "handler", "verify"]


def _compact_model() -> dict[str, Any]:
    info = readout.model_info()
    metrics = {}
    for head, m in (info.get("metrics") or {}).items():
        if isinstance(m, dict):
            metrics[head] = {
                "n": m.get("n"), "accuracy": m.get("accuracy"), "brier": m.get("brier"),
                "ece": m.get("ece"), "nll": m.get("nll"), "temperature": m.get("temperature"),
            }
    return {
        "name": info.get("name"), "version": info.get("version"),
        "feature_version": info.get("feature_version"), "trained_at": info.get("trained_at"),
        "dataset_sha256": info.get("dataset_sha256"),
        "train_size": info.get("train_size"), "calibration_size": info.get("calibration_size"),
        "test_size": info.get("test_size"), "heads": info.get("heads"),
        "metrics": metrics,
    }


def _normalize_state(state: Any) -> Any:
    if state is None:
        raise ValueError("state 不能为空")
    if not isinstance(state, (str, dict, list)):
        raise ValueError("state 必须是字符串、对象或数组")
    if isinstance(state, str):
        if not state.strip():
            return ""
        validate_state(state, required=False)
        return state.strip()
    if isinstance(state, dict):
        validate_state(state, required=False)
        return copy.deepcopy(state)
    validate_state(state, required=False)
    return copy.deepcopy(state)


def _guard_policy(guard: dict[str, Any]) -> dict[str, Any]:
    action = guard.get("action") or "clarify"
    refuse = action == "refuse"
    return {
        "action": action,
        "label": "边界拒答" if refuse else "需要澄清",
        "rule": guard.get("id") or "guard",
        "note": guard.get("message") or "",
        "risk": "high" if refuse else "low",
        "probability": 1.0,
        "confidence": 1.0,
        "threshold": 1.0,
        "decision_confidence": 1.0,
        "guard": True,
        "evaluated": [],
        "all_matched": [{"id": guard.get("id"), "action": action, "label": "边界拒答" if refuse else "需要澄清", "risk": "high" if refuse else "low", "rule": guard.get("id")}],
    }


def _custom_policy(answers: dict[str, Any], rules: list[dict[str, Any]]) -> dict[str, Any]:
    res = evaluate_rules(answers, rules, first_match=True)
    first = res.get("first")
    intent = (answers or {}).get("intent") or {}
    action = (first or {}).get("action") or "clarify"
    prob = answer_probability(intent) if intent else 0.0
    conf = answer_confidence(intent) if intent else 0.0
    return {
        "action": action,
        "label": (first or {}).get("label") or action,
        "rule": (first or {}).get("rule") or (first or {}).get("id"),
        "note": (first or {}).get("note") or ("未命中任何规则，默认澄清" if not first else ""),
        "risk": (first or {}).get("risk") or "low",
        "probability": round(prob, 4),
        "confidence": round(conf, 4),
        "threshold": 0.5,
        "decision_confidence": round(float((intent.get("probabilities") or {}).get(action, prob)), 4),
        "evaluated": res.get("evaluated") or [],
        "all_matched": res.get("matched") or [],
        "custom_rules": copy.deepcopy(rules),
    }


def _predict(
    state: Any,
    *,
    questions: dict[str, Any] | None = None,
    policy_rules: list[dict[str, Any]] | None = None,
    parallel: bool = True,
) -> dict[str, Any]:
    started = time.perf_counter()
    stage_ms: dict[str, float] = {}
    norm_state = _normalize_state(state)
    stage_ms["state"] = round((time.perf_counter() - started) * 1000.0, 2)

    t = time.perf_counter()
    guard = guards.pre_guards(norm_state, pack="route")
    stage_ms["guards"] = round((time.perf_counter() - t) * 1000.0, 2)
    q = guards.query_of(norm_state)

    if guard.get("matched"):
        return {
            "state": norm_state, "query": q, "guard": guard, "answers": {},
            "questions": {}, "readout": None,
            "policy": _guard_policy(guard), "stage_ms": stage_ms,
        }

    t = time.perf_counter()
    q_spec = questions if questions is not None else packs.ROUTE_QUESTIONS
    normalized = normalize_questions(q_spec)
    stage_ms["questions"] = round((time.perf_counter() - t) * 1000.0, 2)

    t = time.perf_counter()
    read = readout.LocalReadout().evaluate(norm_state, normalized, parallel=parallel)
    stage_ms["readout"] = round((time.perf_counter() - t) * 1000.0, 2)

    t = time.perf_counter()
    if policy_rules is not None:
        policy = _custom_policy(read["answers"], policy_rules)
    else:
        policy = decide_route(read["answers"])
        intent = read["answers"].get("intent") or {}
        probs = intent.get("probabilities") or {}
        action = policy["action"]
        policy["decision_confidence"] = round(float(probs.get(action, policy.get("probability") or 0.0)), 4)
    stage_ms["policy"] = round((time.perf_counter() - t) * 1000.0, 2)

    return {
        "state": norm_state, "query": q, "guard": None, "answers": read["answers"],
        "questions": normalized, "readout": read, "policy": policy, "stage_ms": stage_ms,
    }


def _execute(
    action: str,
    query: str,
    *,
    role_id: str | None,
    pack_id: str | None,
    limit: int,
    include_web: bool,
    message: str | None = None,
    guard_id: str | None = None,
) -> dict[str, Any]:
    res = handlers.run_handler(
        action, query, role_id=role_id, pack_id=pack_id, limit=limit,
        include_web=include_web, message=message, guard=guard_id,
    )
    ver = verify_mod.verify_result(action, res, query=query)
    fallback: dict[str, Any] | None = None
    final_handler = res
    final_verify = ver
    if not ver["verified"] and ver.get("fallback_action"):
        fb_action = ver["fallback_action"]
        t = time.perf_counter()
        fb_res = handlers.run_handler(
            fb_action, query, role_id=role_id, pack_id=pack_id, limit=limit,
            include_web=include_web, message=message if fb_action == "clarify" else None,
        )
        fb_verify = verify_mod.verify_result(fb_action, fb_res, query=query)
        fallback = {
            "from": action,
            "to": fb_action,
            "reason": ver.get("fallback_reason") or "",
            "failed": ver.get("failed") or [],
            "verified": fb_verify["verified"],
            "took_ms": round((time.perf_counter() - t) * 1000.0, 1),
        }
        final_handler = fb_res
        final_verify = fb_verify
        if not fb_verify["verified"] and fb_action != "clarify":
            fb2 = handlers.run_handler(
                "clarify", query, role_id=role_id, pack_id=pack_id, limit=limit, message=message,
            )
            fb2_verify = verify_mod.verify_result("clarify", fb2, query=query)
            fallback["chain"] = [fb_action, "clarify"]
            fallback["final_verified"] = fb2_verify["verified"]
            final_handler = fb2
            final_verify = fb2_verify
    return {"handler": final_handler, "verify": final_verify, "fallback": fallback}


def run(
    state: Any,
    *,
    role_id: str | None = None,
    pack_id: str | None = None,
    questions: dict[str, Any] | None = None,
    policy_rules: list[dict[str, Any]] | None = None,
    limit: int = 8,
    include_web: bool = True,
    persist: bool = True,
    tenant_id: str | None = None,
    parallel: bool = True,
    request_id: str | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    pred = _predict(state, questions=questions, policy_rules=policy_rules, parallel=parallel)
    q = pred["query"]
    guard = pred["guard"]
    policy = pred["policy"]
    policy_action = policy["action"]
    if isinstance(state, dict):
        role_id = role_id or state.get("role_id")
        pack_id = pack_id or state.get("pack_id")

    t = time.perf_counter()
    executed = _execute(
        policy_action, q, role_id=role_id, pack_id=pack_id, limit=limit, include_web=include_web,
        message=(guard or {}).get("message") if guard else None,
        guard_id=(guard or {}).get("id") if guard else None,
    )
    handler = executed["handler"]
    ver = executed["verify"]
    fallback = executed["fallback"]
    handler_ms = round((time.perf_counter() - t) * 1000.0, 1)

    final_action = handler.get("action") or ver.get("final_action") or policy_action
    read = pred.get("readout")
    if read:
        readout_trace = read["trace"]
        usage = read["usage"]
        engine_info = read["engine"]
    else:
        readout_trace = {
            "skipped": True, "reason": "guard", "guard_id": (guard or {}).get("id"),
            "backend": "local-calibrated", "external_model_called": False,
            "question_isolation": True, "question_ids_sent": False,
            "question_count": 0, "fan_out": False, "parallel": False,
        }
        usage = {"input_tokens": 0, "output_tokens": 0, "latency_ms": 0.0}
        engine_info = {"name": "智问 System One 本地校准读出", "mode": "guard-short-circuit", "external_model_called": False}

    total_ms = round((time.perf_counter() - started) * 1000.0, 1)
    run_id = request_id or uuid.uuid4().hex[:16]
    created_at = appdb.now_iso()
    model = _compact_model()
    model_version = str(model.get("version") or "")

    trace = {
        "pipeline": PIPELINE,
        "stages_ms": {**pred["stage_ms"], "handler": handler_ms},
        "guards": guard or {"matched": False, "checks": []},
        "readout": readout_trace,
        "policy": {
            "rule": policy.get("rule"), "risk": policy.get("risk"),
            "probability": policy.get("probability"), "confidence": policy.get("confidence"),
            "threshold": policy.get("threshold"), "decision_confidence": policy.get("decision_confidence"),
            "evaluated_count": len(policy.get("evaluated") or []),
        },
        "handler": {"action": handler.get("action"), "status": handler.get("status"), "took_ms": handler.get("took_ms")},
        "verify": ver,
        "fallback": fallback,
        "state_hash": sha256_text(canonical_json(pred["state"])),
        "spec_hash": (read or {}).get("trace", {}).get("spec_hash") if read else None,
        "model": model.get("name"),
        "model_version": model_version,
        "question_isolation": True,
        "question_ids_sent": False,
        "external_model_called": False,
        "engine": engine_info,
    }

    record = {
        "id": run_id, "created_at": created_at, "tenant_id": tenant_id,
        "query": q, "state": pred["state"],
        "questions": pred["questions"] or {},
        "answers": pred["answers"], "policy": policy,
        "action": final_action, "predicted_action": policy_action,
        "decision_confidence": policy.get("decision_confidence", 0.0),
        "handler": handler, "verify": ver, "trace": trace,
        "latency_ms": total_ms, "model_version": model_version,
    }
    if persist:
        try:
            store.save_run(record, tenant_id=tenant_id)
        except Exception as exc:
            trace["persist_error"] = str(exc)

    return {
        "id": run_id,
        "version": config.APP_VERSION,
        "created_at": created_at,
        "query": q,
        "state": pred["state"],
        "action": final_action,
        "predicted_action": policy_action,
        "label": handler.get("action") and next((h["label"] for h in packs.HANDLERS if h["action"] == final_action), final_action),
        "message": handler.get("message") or "",
        "guard": guard,
        "answers": pred["answers"],
        "policy": policy,
        "output": handler.get("data") or {},
        "handler": handler,
        "verify": ver,
        "fallback": fallback,
        "trace": trace,
        "usage": {
            "input_tokens": usage.get("input_tokens", 0),
            "output_tokens": usage.get("output_tokens", 0),
            "readout_ms": usage.get("latency_ms", 0.0),
            "total_ms": total_ms,
        },
        "model": model,
        "role_id": role_id or "",
        "pack_id": pack_id or "",
        "persisted": bool(persist),
    }


def evaluate_only(state: Any, questions: dict[str, Any], *, parallel: bool = True) -> dict[str, Any]:
    norm_state = _normalize_state(state)
    normalized = normalize_questions(questions)
    res = readout.LocalReadout().evaluate(norm_state, normalized, parallel=parallel)
    return {
        "version": config.APP_VERSION,
        "state": norm_state,
        "questions": {k: {kk: vv for kk, vv in v.items() if kk != "head"} for k, v in normalized.items()},
        "answers": res["answers"],
        "usage": res["usage"],
        "trace": res["trace"],
        "engine": res["engine"],
    }


def replay(run_id: str, *, tenant_id: str | None = None) -> dict[str, Any]:
    stored = store.get_run(run_id, tenant_id=tenant_id)
    if not stored:
        raise ValueError(f"run 不存在: {run_id}")
    policy = stored.get("policy") or {}
    custom_rules = policy.get("custom_rules")
    questions = stored.get("questions") or None
    pred = _predict(stored["state"], questions=questions, policy_rules=custom_rules)
    replayed_policy = pred["policy"]
    replayed_answers = pred["answers"]
    answers_match = canonical_json(replayed_answers) == canonical_json(stored.get("answers") or {})
    guard_match = bool((pred.get("guard") or {}).get("matched")) == bool((stored.get("trace") or {}).get("guards", {}).get("matched"))
    action_match = replayed_policy["action"] == stored.get("predicted_action")
    rule_match = replayed_policy.get("rule") == policy.get("rule")
    checks = [
        {"id": "answers_match", "passed": answers_match, "detail": "typed answers identical"},
        {"id": "guard_match", "passed": guard_match, "detail": "guard decision identical"},
        {"id": "action_match", "passed": action_match, "detail": f"{replayed_policy['action']} vs {stored.get('predicted_action')}"},
        {"id": "rule_match", "passed": rule_match, "detail": f"{replayed_policy.get('rule')} vs {policy.get('rule')}"},
    ]
    return {
        "run_id": run_id,
        "consistent": all(c["passed"] for c in checks),
        "checks": checks,
        "stored": {
            "action": stored.get("action"),
            "predicted_action": stored.get("predicted_action"),
            "policy_rule": policy.get("rule"),
            "answers": stored.get("answers") or {},
        },
        "replayed": {
            "predicted_action": replayed_policy["action"],
            "policy_rule": replayed_policy.get("rule"),
            "answers": replayed_answers,
        },
        "trace": {
            "replay_model": _compact_model().get("version"),
            "state_hash": sha256_text(canonical_json(stored["state"])),
            "deterministic": True,
            "scope": "guards + isolated readout + code policy; handler output is stored separately",
        },
    }


def manifest() -> dict[str, Any]:
    model = _compact_model()
    dataset_path = readout.MODEL_PATH.parent / "data" / "route_dataset.json"
    dataset = {}
    if dataset_path.exists():
        import json
        try:
            raw = json.loads(dataset_path.read_text(encoding="utf-8"))
            dataset = {"count": raw.get("count"), "counts": raw.get("counts"), "sha256": model.get("dataset_sha256")}
        except Exception:
            dataset = {}
    return {
        "name": "智问 ZhiWen · Jev-native Decision OS",
        "version": config.APP_VERSION,
        "tagline": "State → Guards → Questions → Readout → Policy → Handler → Verify → Outcome",
        "positioning": "判断在模型（本地校准读出），决策在代码（真值表 + 风险阈值），执行在只读处理器，结果可验证、可回放、可校准。",
        "pipeline": PIPELINE,
        "architecture": {
            "state": "共享 state：用户输入与可选上下文（query、role_id、pack_id）",
            "guards": "代码守卫：空输入、违法/越权/交易写操作、他人隐私；信息型制度/流程问题不误拦",
            "questions": "类型化问题包：intent(Choice)、in_scope/needs_*(Noul)、specificity/risk(Score)，共享 state、彼此隔离、并行 fan-out，问题 ID 不送读出",
            "readout": "本地校准读出：稀疏特征线性头 + 温度校准，直接输出类型化概率；不调用外部模型",
            "policy": "代码真值表：风险分级阈值（普通 0.5 / 敏感 0.65 / 高风险拒答），无自由文本决策",
            "handler": "只读处理器：ask_data / search / documents / clarify / refuse，复用语义层、多引擎检索与目录",
            "verify": "确定性校验 + 代码回退链（ask_data→search→clarify；documents→search→clarify）",
            "outcome": "运行记录持久化、回放一致性校验、结果反馈与校准视图（观察性，不自动重训）",
        },
        "primitives": {
            "choice": {"fields": ["type", "choice", "confidence", "probabilities"], "confidence": "(K * max(p) - 1) / (K - 1)"},
            "score": {"fields": ["type", "score", "confidence", "legend", "probabilities"], "confidence": "1 - sum(p_i * |i - m|) / mean(|i - (n-1)/2|)"},
            "noul": {"fields": ["type", "noul"], "confidence": "none (probability of statement being true)"},
            "box": {"status": "reserved (image grounding not enabled in local readout)"},
        },
        "questions": packs.public_question_pack(),
        "policy": {
            "rules": ROUTE_POLICY,
            "risk_tiers": {"low": "score < 0.75 → threshold 0.5", "medium": "0.5 ≤ score < 1.5 → threshold 0.65 + role filtering", "high": "score ≥ 1.5 → refuse"},
            "principle": "no free-form model output chooses an action; every threshold and rule is code-owned",
        },
        "guards": {
            "order": ["empty_state", "illegal_guard", "privacy_guard", "transaction_guard"],
            "refuse_message": guards.REFUSE_MESSAGE,
            "informational_exemption": "制度/流程/政策/标准/怎么/如何 等信息型问题不拦截，交给类型化问题路由",
        },
        "handlers": packs.HANDLERS,
        "model": model,
        "dataset": dataset,
        "examples": packs.EXAMPLE_CASES,
        "boundaries": packs.BOUNDARIES,
        "references": packs.REFERENCES,
        "endpoints": [
            {"method": "GET", "path": "/api/decision/manifest", "desc": "契约、问题包、策略、模型指标与示例"},
            {"method": "POST", "path": "/api/decision/run", "desc": "完整流水线：state → 类型化答案 → 策略 → 只读处理器 → 校验，返回运行 ID"},
            {"method": "POST", "path": "/api/decision/evaluate", "desc": "只跑隔离并行的类型化问题读出，返回 Jev 形状答案"},
            {"method": "GET", "path": "/api/decision/runs", "desc": "运行记录列表（支持 action / outcome 过滤）"},
            {"method": "GET", "path": "/api/decision/runs/{run_id}", "desc": "单次运行完整轨迹"},
            {"method": "POST", "path": "/api/decision/replay/{run_id}", "desc": "确定性回放守卫 + 读出 + 策略并比对"},
            {"method": "POST", "path": "/api/decision/outcome", "desc": "记录结果反馈 good / partial / bad"},
            {"method": "GET", "path": "/api/decision/calibration", "desc": "结果反馈汇总与置信度-准确率分箱"},
        ],
        "frontend": {"decision": "/", "runs": "/runs", "connect": "/connect"},
    }
