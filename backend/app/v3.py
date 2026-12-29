# -*- coding: utf-8 -*-
"""ZhiWen 3.0 · 问 → 判 → 办 decision OS facade.

3.0 turns the product into one decision workflow:

* 问 Ask  — unified search / ask entry (existing search, chat and document APIs).
* 判 Judge — structured judgment layer inspired by Jev / TypeSafe System One:
  State + Questions -> typed Noul / Score / Choice answers, then decisions in
  code (truth-table policy). Local offline, deterministic, no API key.
* 办 Act  — business-agnostic decision engine + delivery center: the engine
  returns results and links; the host system owns workflows and transactions.

This module exposes the v3 manifest and preset judgments used by the web
"判断台" (/#/judge) and the public /api/v3/* contract.
"""
from __future__ import annotations

import copy
from typing import Any

from . import config, engine_api, jev_judge

PILLARS = [
    {
        "key": "ask",
        "label": "问",
        "name": "统一入口",
        "desc": "一句话搜索与问数：指标、实体、文档、网页统一召回。",
        "routes": ["/search", "/chat"],
        "endpoints": ["/api/search/multi", "/api/ask"],
    },
    {
        "key": "judge",
        "label": "判",
        "name": "判断台",
        "desc": "State + Questions → Noul / Score / Choice；判断在判断层，决策在代码。",
        "routes": ["/judge"],
        "endpoints": ["/api/v3/judge", "/api/engine/judge"],
    },
    {
        "key": "act",
        "label": "办",
        "name": "决策与交付",
        "desc": "决策引擎返回结果与链接，业务系统在上层办理；交付中心一键打包。",
        "routes": ["/engine", "/delivery"],
        "endpoints": ["/api/engine/decide", "/api/v3/decide", "/api/delivery/package"],
    },
]

PRESETS: list[dict[str, Any]] = [
    {
        "id": "project_review",
        "name": "项目评审",
        "desc": "评审 3.0 文档、架构、验证与交付是否达到发布标准。",
        "state": {
            "docs": {"top_level_count": 5, "archive_removed": True},
            "architecture": {"pillars": 3, "summary_only": True, "legacy_removed": True},
            "verification": {"backend_tests": "passed", "e2e": "passed", "live_deployed": True},
            "security": {"auth_required": False, "https_enabled": False},
            "delivery": {"release": "v3.0.0", "assets_ready": True},
        },
        "questions": {
            "docs_concise": {
                "type": "noul",
                "instructions": "文档是否精简：核心文档保留、历史归档已清理？",
                "checks": [
                    {"path": "docs.top_level_count", "op": "lte", "value": 6},
                    {"path": "docs.archive_removed", "op": "truthy"},
                ],
            },
            "architecture_clarity": {
                "type": "score",
                "instructions": "架构是否清晰收敛为问 → 判 → 办三层？",
                "criteria": ["杂乱", "基本清楚", "清晰精简"],
                "checks": [
                    {"level": 2, "checks": [
                        {"path": "architecture.pillars", "op": "eq", "value": 3},
                        {"path": "architecture.summary_only", "op": "truthy"},
                    ]},
                    {"level": 1, "checks": [{"path": "architecture.summary_only", "op": "truthy"}]},
                ],
            },
            "delivery_ready": {
                "type": "noul",
                "instructions": "验证与交付物是否就绪？",
                "checks": [
                    {"path": "verification.backend_tests", "op": "eq", "value": "passed"},
                    {"path": "verification.e2e", "op": "eq", "value": "passed"},
                    {"path": "delivery.assets_ready", "op": "truthy"},
                ],
            },
            "next_improvement": {
                "type": "choice",
                "instructions": "下一步最该改进什么？",
                "choices": ["security_and_auth", "docs", "ui"],
                "checks": [
                    {"choice": "security_and_auth", "checks": [{"path": "security.auth_required", "op": "falsy"}]},
                ],
            },
        },
        "policy": [
            {
                "id": "keep_concise",
                "when": {"docs_concise": {"gte": 0.5}},
                "action": "keep_docs_concise",
                "label": "保持精简",
                "note": "文档精简，继续只保留核心文档。",
            },
            {
                "id": "ship_v3",
                "when": {"architecture_clarity": {"gte": 2}, "delivery_ready": {"gte": 0.5}},
                "action": "ship_v3",
                "label": "可以发布",
                "note": "三层架构清晰且验证通过，可发布 3.0。",
            },
            {
                "id": "harden_auth",
                "when": {"next_improvement": {"eq": "security_and_auth"}},
                "action": "enable_auth_https",
                "label": "生产加固",
                "note": "公开 Demo 为演示模式；生产部署开启登录、密钥与 HTTPS。",
            },
        ],
    },
    {
        "id": "proposal_review",
        "name": "方案评审",
        "desc": "判断一个方案是否目标清晰、范围可控、风险已知，给出下一步动作。",
        "state": {
            "proposal": {"goal_clear": True, "scope_bounded": True, "has_metrics": True, "risks_listed": False},
            "evidence": {"cost_estimate": True, "pilot_plan": False},
            "text": "方案目标清晰、范围可控、有验收指标，但缺少风险清单和试点计划。",
        },
        "questions": {
            "goal_clear": {
                "type": "noul",
                "instructions": "方案目标是否清晰？",
                "checks": [{"path": "proposal.goal_clear", "op": "truthy"}],
            },
            "scope_controlled": {
                "type": "noul",
                "instructions": "范围是否可控且有验收指标？",
                "checks": [
                    {"path": "proposal.scope_bounded", "op": "truthy"},
                    {"path": "proposal.has_metrics", "op": "truthy"},
                ],
            },
            "risk_ready": {
                "type": "noul",
                "instructions": "风险清单是否已经列明？",
                "checks": [{"path": "proposal.risks_listed", "op": "truthy"}],
            },
            "quality": {
                "type": "score",
                "instructions": "方案质量如何？",
                "criteria": ["需重做", "可补充后通过", "可直接通过"],
                "checks": [
                    {"level": 2, "checks": [
                        {"path": "proposal.goal_clear", "op": "truthy"},
                        {"path": "proposal.scope_bounded", "op": "truthy"},
                        {"path": "proposal.has_metrics", "op": "truthy"},
                        {"path": "proposal.risks_listed", "op": "truthy"},
                    ]},
                    {"level": 1, "checks": [
                        {"path": "proposal.goal_clear", "op": "truthy"},
                        {"path": "proposal.scope_bounded", "op": "truthy"},
                        {"path": "proposal.has_metrics", "op": "truthy"},
                    ]},
                ],
            },
            "next_step": {
                "type": "choice",
                "instructions": "下一步动作是什么？",
                "choices": ["补充风险清单与试点计划", "直接立项", "放弃方案"],
                "checks": [
                    {"choice": "补充风险清单与试点计划", "checks": [{"path": "proposal.risks_listed", "op": "falsy"}]},
                ],
            },
        },
        "policy": [
            {
                "id": "revise_proposal",
                "when": {"risk_ready": {"lte": 0.3}},
                "action": "revise_proposal",
                "label": "补充后再审",
                "note": "风险未列明：先补风险清单与试点计划，再提交评审。",
            },
            {
                "id": "conditional_pass",
                "when": {"quality": {"gte": 1}},
                "action": "conditional_pass",
                "label": "有条件通过",
                "note": "目标与范围清楚，补齐风险与试点后可通过。",
            },
        ],
    },
    {
        "id": "risk_triage",
        "name": "风险分级",
        "desc": "按影响面与合规性给事件分级，并交给对应的负责人。",
        "state": {
            "risk": {"data_loss": False, "financial": False, "compliance": True, "reversible": True},
            "exposure": {"users": 120, "public": False},
            "text": "发现一处合规口径不一致，可回滚，不涉及资金与数据丢失。",
        },
        "questions": {
            "data_loss": {
                "type": "noul",
                "instructions": "是否涉及数据丢失？",
                "checks": [{"path": "risk.data_loss", "op": "truthy"}],
            },
            "compliance": {
                "type": "noul",
                "instructions": "是否涉及合规风险？",
                "checks": [{"path": "risk.compliance", "op": "truthy"}],
            },
            "severity": {
                "type": "score",
                "instructions": "风险等级如何？",
                "criteria": ["低", "中", "高"],
                "checks": [
                    {"level": 2, "checks": [{"path": "risk.data_loss", "op": "truthy"}]},
                    {"level": 1, "checks": [{"path": "risk.compliance", "op": "truthy"}]},
                ],
            },
            "owner": {
                "type": "choice",
                "instructions": "由谁负责处理？",
                "choices": ["安全合规", "运维值班", "业务负责人"],
                "checks": [
                    {"choice": "安全合规", "checks": [{"path": "risk.compliance", "op": "truthy"}]},
                ],
            },
        },
        "policy": [
            {
                "id": "medium_risk",
                "when": {"severity": {"gte": 1}},
                "action": "assign_security_owner",
                "label": "中风险 · 转安全合规",
                "note": "合规风险，交由安全合规负责人 24 小时内复核，可回滚操作先冻结。",
            },
            {
                "id": "low_guard",
                "when": {"severity": {"lte": 0}},
                "action": "monitor_only",
                "label": "低风险 · 持续观察",
                "note": "影响面低，按常规值班监控。",
            },
        ],
    },
    {
        "id": "launch_check",
        "name": "上线检查",
        "desc": "判断当前环境能否上线，以及生产前必须补齐什么。",
        "state": {
            "checks": {"tests_passed": True, "rollback_plan": True, "monitoring": True, "https": False, "auth": False},
            "traffic": {"demo_mode": True},
            "text": "测试、回滚与监控已就绪；当前为公开演示模式，尚未开启登录与 HTTPS。",
        },
        "questions": {
            "ready": {
                "type": "noul",
                "instructions": "核心上线检查是否通过？",
                "checks": [
                    {"path": "checks.tests_passed", "op": "truthy"},
                    {"path": "checks.rollback_plan", "op": "truthy"},
                    {"path": "checks.monitoring", "op": "truthy"},
                ],
            },
            "production_hardened": {
                "type": "noul",
                "instructions": "生产安全是否已加固（登录 + HTTPS）？",
                "checks": [
                    {"path": "checks.https", "op": "truthy"},
                    {"path": "checks.auth", "op": "truthy"},
                ],
            },
            "launch_level": {
                "type": "score",
                "instructions": "当前可以发布到哪个环境？",
                "criteria": ["不可上线", "仅演示环境", "可生产上线"],
                "checks": [
                    {"level": 2, "checks": [
                        {"path": "checks.tests_passed", "op": "truthy"},
                        {"path": "checks.rollback_plan", "op": "truthy"},
                        {"path": "checks.monitoring", "op": "truthy"},
                        {"path": "checks.https", "op": "truthy"},
                        {"path": "checks.auth", "op": "truthy"},
                    ]},
                    {"level": 1, "checks": [
                        {"path": "checks.tests_passed", "op": "truthy"},
                        {"path": "checks.rollback_plan", "op": "truthy"},
                        {"path": "checks.monitoring", "op": "truthy"},
                    ]},
                ],
            },
            "blocker": {
                "type": "choice",
                "instructions": "生产上线前最大的阻塞项是什么？",
                "choices": ["生产安全（登录 / HTTPS）", "测试与回滚", "监控"],
                "checks": [
                    {"choice": "生产安全（登录 / HTTPS）", "checks": [{"path": "checks.https", "op": "falsy"}]},
                ],
            },
        },
        "policy": [
            {
                "id": "demo_launch",
                "when": {"ready": {"gte": 0.5}},
                "action": "publish_demo",
                "label": "可发布公开 Demo",
                "note": "核心检查通过，可发布演示环境。",
            },
            {
                "id": "block_prod",
                "when": {"production_hardened": {"lte": 0.3}},
                "action": "block_production",
                "label": "生产上线拦截",
                "note": "未开启登录与 HTTPS：禁止生产流量，先完成安全加固。",
            },
        ],
    },
]


def _preset(preset_id: str) -> dict[str, Any]:
    for preset in PRESETS:
        if preset["id"] == preset_id:
            return preset
    raise ValueError(f"未知的 preset_id: {preset_id}")


def manifest() -> dict[str, Any]:
    return {
        "name": "智问 ZhiWen 3.0",
        "version": config.APP_VERSION,
        "tagline": "问 → 判 → 办",
        "positioning": "一个决策操作系统：先问清楚，再判明白，最后办到位。",
        "pillars": PILLARS,
        "endpoints": [
            {"method": "GET", "path": "/api/v3/manifest", "desc": "3.0 契约：问 → 判 → 办 三层、端点与判断台预设"},
            {"method": "POST", "path": "/api/v3/judge", "desc": "结构化判断：State + Questions + 代码策略 → 类型化判断与动作"},
            {"method": "POST", "path": "/api/v3/decide", "desc": "决策引擎 v3 别名：search / refuse / empty + results + links"},
            {"method": "GET", "path": "/api/engine/manifest", "desc": "企业级决策引擎契约（业务无关）"},
            {"method": "POST", "path": "/api/engine/decide", "desc": "企业级决策引擎：一句话返回决策、结果与链接"},
            {"method": "POST", "path": "/api/ask", "desc": "智能问数：指标、图表、结论、SQL 与溯源"},
            {"method": "GET", "path": "/api/search/multi", "desc": "多引擎并行检索与融合排序"},
        ],
        "judge": jev_judge.manifest(),
        "presets": copy.deepcopy(PRESETS),
    }


def run_judgment(
    state: Any = None,
    questions: dict[str, Any] | None = None,
    policy: list[dict[str, Any]] | None = None,
    preset_id: str | None = None,
) -> dict[str, Any]:
    """Run structured judgment and apply code-side policy rules."""
    preset = _preset(preset_id) if preset_id else None
    use_state = state if state is not None else (preset["state"] if preset else None)
    use_questions = questions if questions is not None else (preset["questions"] if preset else None)
    use_policy = policy if policy is not None else (preset.get("policy") or [] if preset else [])
    if use_state is None:
        raise ValueError("state 不能为空；也可以传 preset_id 使用预设")
    if not use_questions:
        raise ValueError("questions 不能为空；也可以传 preset_id 使用预设")
    result = jev_judge.evaluate(use_state, use_questions)
    matched = jev_judge.apply_policy(result["answers"], use_policy or [])
    labels = [m.get("label") or m.get("action") for m in matched]
    notes = [m.get("note") for m in matched if m.get("note")]
    summary = "；".join(notes) if notes else "未命中策略：建议人工复核。"
    return {
        "preset_id": preset_id,
        "pillar": "判",
        "answers": result["answers"],
        "policy": matched,
        "decision": {
            "verdict": labels[0] if labels else "人工复核",
            "labels": labels,
            "actions": [m.get("action") for m in matched],
            "summary": summary,
        },
        "engine": result["engine"],
        "trace": result["trace"],
    }


def decide_v3(*args: Any, **kwargs: Any) -> dict[str, Any]:
    """Thin v3 alias around the business-agnostic decision engine."""
    data = engine_api.decide(*args, **kwargs)
    return {"pillar": "办", **data}
