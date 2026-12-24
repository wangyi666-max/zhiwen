"""Candidate generation, scoring and routing decision (the "decision engine").

Every answer provider (API tool, FAQ, semantic metric query, verified example,
LLM Text2SQL) contributes a scored candidate. Hard rules from the pack can
boost a path; thresholds decide ROUTE / CLARIFY / REFUSE. The full evidence is
returned so the UI and audit log can explain *why* a path was chosen.
"""
from __future__ import annotations

import re
from typing import Any

from . import apis, planner
from .pack import PackConfig


def _bigrams(text: str) -> set[str]:
    t = re.sub(r"[\s,.;:!?()\[\]\"'，。！？；：（）【】“”‘’、]", "", (text or "").lower())
    if len(t) < 2:
        return {t} if t else set()
    return {t[i : i + 2] for i in range(len(t) - 1)}


def text_similarity(a: str, b: str) -> float:
    ba, bb = _bigrams(a), _bigrams(b)
    if not ba or not bb:
        return 0.0
    inter = len(ba & bb)
    union = len(ba | bb)
    jaccard = inter / union if union else 0.0
    containment = inter / min(len(ba), len(bb))
    return round(0.5 * jaccard + 0.5 * containment, 4)


def _keyword_hits(question: str, keywords: list[str]) -> list[str]:
    q = (question or "").lower()
    return [k for k in keywords if k and k.lower() in q]


def build_candidates(
    pack: PackConfig,
    question: str,
    plan: dict,
    *,
    llm_available: bool,
    engine_mode: str,
    role: dict | None = None,
    entities: dict | None = None,
) -> dict[str, Any]:
    routing = pack.routing
    weights = routing.get("weights") or {}
    thresholds = routing.get("thresholds") or {}
    route_th = float(thresholds.get("route", 0.72))
    clarify_th = float(thresholds.get("clarify", 0.40))
    entities = entities or apis.extract_entities(pack, question)
    role = role or {"row_rules": [], "col_rules": []}
    candidates: list[dict[str, Any]] = []
    rules_hit: list[dict] = []
    definitional = bool(re.search(r"什么是|是什么|怎么算|如何计算|怎么计算|区别|口径|含义|定义|指什么", question))

    # ---- 1. API tools ----
    api_matches = apis.match_apis(pack, question, entities)
    for m in api_matches:
        candidates.append({
            "path": "api", "score": round(m["score"] * float(weights.get("alias", 1.0)), 3),
            "reason": f"命中 API「{m['api']['name']}」关键词：{'、'.join(m['hits'])}" + ("，参数已解析" if m["params_ready"] else "，缺少必要参数"),
            "api_id": m["api"]["id"], "api_name": m["api"]["name"], "params": m["params"], "params_ready": m["params_ready"],
        })

    # ---- 2. FAQ ----
    for faq in pack.faqs:
        best = text_similarity(question, faq["question"])
        alias_hit = _keyword_hits(question, faq.get("aliases") or [])
        if alias_hit:
            best = max(best, 0.88)
        if definitional and best >= 0.45:
            best = max(best, 0.96)
        if best >= 0.5:
            candidates.append({
                "path": "faq", "score": round(min(1.0, best) * float(weights.get("faq", 0.9)), 3),
                "reason": f"与知识问答「{faq['question']}」相似度 {best:.2f}", "faq_id": faq["id"], "faq_question": faq["question"],
            })

    # ---- 3. Semantic metric query (deterministic planner) ----
    metric_score = 0.0
    if plan.get("metrics") and plan.get("base_table"):
        metric_score = float(plan.get("confidence", 0.0))
    elif plan.get("detail") and plan.get("base_table"):
        metric_score = float(plan.get("confidence", 0.0))
    if metric_score > 0:
        if definitional:
            metric_score *= 0.5
        candidates.append({
            "path": "metric", "score": round(metric_score * float(weights.get("alias", 1.0)), 3),
            "reason": "语义层解析：" + planner.plan_summary(plan),
            "plan": plan,
        })

    # ---- 4. Verified examples (reuse SQL when question is very similar) ----
    # Restricted roles (row-level rules) never reuse raw example SQL: the example
    # was written for an unrestricted scope and would bypass row-level security.
    best_example = None
    best_sim = 0.0
    if not role.get("row_rules"):
        for ex in pack.examples:
            if not ex.get("verified"):
                continue
            sim = text_similarity(question, ex["question"])
            if sim > best_sim:
                best_sim, best_example = sim, ex
    if best_example and best_sim >= 0.62:
        score = (0.45 + 0.5 * best_sim) * float(weights.get("example", 0.75))
        candidates.append({
            "path": "example", "score": round(min(1.0, score), 3),
            "reason": f"与已验证示例「{best_example['question']}」相似度 {best_sim:.2f}",
            "example_id": best_example["id"], "example_question": best_example["question"], "sql": best_example["sql"],
        })

    # ---- 5. LLM Text2SQL ----
    if llm_available and engine_mode != "local":
        base = 0.80 if engine_mode == "llm" else 0.76
        if plan.get("metrics") or plan.get("detail") or plan.get("filters") or plan.get("dimensions"):
            base += 0.04
        candidates.append({
            "path": "llm_sql", "score": round(min(0.99, base) * float(weights.get("llm", 1.0)), 3),
            "reason": "大模型受控 Text2SQL（Schema + 指标口径 + 示例约束，经 SQL 护栏校验）",
        })

    # ---- 6. Hard rules from configuration ----
    for rule in routing.get("rules") or []:
        if not rule.get("enabled"):
            continue
        hits = _keyword_hits(question, rule.get("when_keywords") or [])
        if not hits:
            continue
        target = rule.get("when_path")
        rules_hit.append({"id": rule.get("id"), "name": rule.get("name"), "target": target, "hits": hits})
        matched_candidate = next((c for c in candidates if c["path"] == target), None)
        if matched_candidate is None and target == "api":
            # rule forces API: pick the first API whose params can be satisfied
            for m in api_matches:
                if m["params_ready"]:
                    matched_candidate = {
                        "path": "api", "score": 0.9, "reason": f"命中路由规则「{rule.get('name')}」",
                        "api_id": m["api"]["id"], "api_name": m["api"]["name"], "params": m["params"], "params_ready": True,
                    }
                    candidates.append(matched_candidate)
                    break
        if matched_candidate is not None:
            matched_candidate["score"] = round(max(matched_candidate["score"], 0.95), 3)
            matched_candidate["reason"] = f"命中路由规则「{rule.get('name')}」：" + matched_candidate["reason"]

    # ---- 7. Decision ----
    priority = routing.get("path_priority") or ["api", "faq", "metric", "example", "llm_sql"]
    candidates.sort(key=lambda c: (-c["score"], priority.index(c["path"]) if c["path"] in priority else 99))
    top = candidates[0] if candidates else None
    if top and top["score"] >= route_th:
        decision, chosen = "route", top["path"]
    elif top and top["score"] >= clarify_th:
        decision, chosen = "clarify", None
    else:
        decision, chosen = "refuse", None

    # API candidate without required params cannot be executed -> clarify
    if decision == "route" and chosen == "api" and top and not top.get("params_ready"):
        decision, chosen = "clarify", None

    return {
        "candidates": candidates,
        "decision": decision,
        "chosen": chosen,
        "thresholds": {"route": route_th, "clarify": clarify_th},
        "rules_hit": rules_hit,
        "entities": entities,
        "plan": plan,
    }
