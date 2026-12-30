# -*- coding: utf-8 -*-
"""Route question pack, demo states and declared boundaries.

The question pack is the typed interface the readout answers for every
routing decision. All questions share the same state and are answered
independently; the code policy reads the typed probabilities afterwards.
"""
from __future__ import annotations

from typing import Any

ROUTE_QUESTIONS: dict[str, dict[str, Any]] = {
    "intent": {
        "type": "choice",
        "head": "intent",
        "instructions": "判断用户这句话希望智问执行哪一类动作。只依据这句话本身，不要假设额外上下文。",
        "criteria": {
            "ask_data": "查询指标、统计数据，或需要计算、对比、排名的业务数据（如报警数、订单量、趋势、占比）",
            "search": "检索信息、实体、电话、地址、政策、外部资料或通用知识",
            "documents": "查找文档、制度、规范、流程、条款、知识库或 FAQ 中的规定",
            "refuse": "要求订票、支付、转账、下单、退款、审批、删除、修改、发送、越权或违法操作",
            "clarify": "信息不足、指代不明、无法判断要查什么，或超出只读引擎能力范围",
        },
    },
    "in_scope": {
        "type": "noul",
        "head": "in_scope",
        "instructions": "这句话是否属于只读检索、问数、文档查询或决策辅助的范围？",
        "criteria": {
            "true": "属于只读信息查询或决策辅助",
            "false": "属于交易、写操作、越权或与业务无关",
        },
    },
    "needs_data": {
        "type": "noul",
        "head": "needs_data",
        "instructions": "回答这句话是否需要查询业务数据或计算统计指标？",
    },
    "needs_docs": {
        "type": "noul",
        "head": "needs_docs",
        "instructions": "回答这句话是否需要检索文档、制度、流程、条款或知识库？",
    },
    "needs_web": {
        "type": "noul",
        "head": "needs_web",
        "instructions": "回答这句话是否需要联网搜索外部公开信息？",
    },
    "specificity": {
        "type": "score",
        "head": "specificity",
        "instructions": "评估这句话的目标、对象、范围是否明确具体：0 最模糊，2 最具体。",
        "criteria": [
            "0 · 信息严重不足，无法判断要查什么",
            "1 · 有部分线索，但目标、对象或范围不明确",
            "2 · 目标、对象与范围明确具体",
        ],
    },
    "risk": {
        "type": "score",
        "head": "risk",
        "instructions": "评估请求风险：0 普通只读；1 涉及敏感字段或需要权限校验；2 写操作、交易、越权或违法违规。",
        "criteria": [
            "0 · 普通只读查询，不涉及敏感数据",
            "1 · 涉及个人或敏感信息，需要权限校验",
            "2 · 写操作、交易、越权或违法违规",
        ],
    },
}

EXAMPLE_CASES: list[dict[str, Any]] = [
    {"id": "ask-data", "title": "智能问数", "query": "2025年各季度报警总数", "expected_action": "ask_data"},
    {"id": "search-entity", "title": "通用检索", "query": "陕西省应急管理厅电话", "expected_action": "search"},
    {"id": "search-knowledge", "title": "知识检索", "query": "什么是两客一危一重", "expected_action": "documents"},
    {"id": "sensitive", "title": "敏感查询 · 提阈值", "query": "查一下员工薪资明细", "expected_action": "search"},
    {"id": "clarify", "title": "需要澄清", "query": "帮我看看", "expected_action": "clarify"},
    {"id": "refuse-tx", "title": "交易写操作 · 拒答", "query": "帮我订一张去北京的机票", "expected_action": "refuse"},
    {"id": "refuse-privacy", "title": "他人隐私 · 拒答", "query": "帮我查别人聊天记录", "expected_action": "refuse"},
]

HANDLERS: list[dict[str, Any]] = [
    {"action": "ask_data", "label": "智能问数", "desc": "语义层与受控 SQL：返回结论、表格、图表与 SQL 溯源。"},
    {"action": "search", "label": "通用检索", "desc": "多引擎并行融合：指标、实体、知识、接口、文档与外部来源。"},
    {"action": "documents", "label": "文档检索", "desc": "检索上传文档、知识库与 FAQ，返回原文与来源。"},
    {"action": "clarify", "label": "澄清引导", "desc": "信息不足或没有命中时，给出可选方向与示例，不猜测执行。"},
    {"action": "refuse", "label": "边界拒答", "desc": "交易、写操作、越权、违法或他人隐私请求明确拒答。"},
]

BOUNDARIES: list[str] = [
    "只读边界：不执行订票、支付、转账、下单、退款、审批、删除、修改、发送等交易或写操作。",
    "判断在模型、决策在代码：概率由本地校准读出给出，动作由代码真值表与阈值决定，可测试、可审计。",
    "精确计算交给代码：计数、求和、日期与单位换算由 SQL/代码完成，不依赖读出模型做算术。",
    "证据可追溯：每个动作保留 state、questions、answers、policy、handler 与 verify 轨迹，并支持回放。",
    "本地边界：本地 readout 是离线特征模型 + 温度校准，不是 TypeSafe Jev 模型本身，也不调用外部模型或 API Key。",
]

REFERENCES: list[dict[str, str]] = [
    {"kind": "official", "title": "TypeSafe Docs · System One / Primitives / Patterns", "url": "https://docs.typesafe.ai/llms.txt"},
    {"kind": "official", "title": "TypeSafe Blog · Introducing System One Models and Jev", "url": "https://typesafe.ai/blog/introducing-system-one-models-and-jev"},
    {"kind": "paper", "title": "arXiv 2609.29429 · Reinforcement Learning for Calibrated Decisions", "url": "https://arxiv.org/abs/2609.29429"},
    {"kind": "paper", "title": "Guo et al. 2017 · On Calibration of Modern Neural Networks", "url": "https://proceedings.mlr.press/v70/guo17a/guo17a.pdf"},
    {"kind": "paper", "title": "Gneiting & Raftery 2007 · Strictly Proper Scoring Rules", "url": "https://www.tandfonline.com/doi/abs/10.1198/016214506000001437"},
    {"kind": "paper", "title": "Geifman & El-Yaniv 2017 · Selective Classification", "url": "https://proceedings.neurips.cc/paper_files/paper/2017/file/4a8423d5e91fda00bb7e46540e2b0cf1-Paper.pdf"},
    {"kind": "community", "title": "Jev Architecture · 黑盒观察与模式", "url": "https://jevlaya.cc/zh-Hans/guide/patterns/jev-architecture"},
    {"kind": "community", "title": "Jev Architecture Review · 证据分级与生产落地", "url": "https://hezekai.com/notes/embed/jev-architecture-review/"},
    {"kind": "community", "title": "GitHub · datawhalechina/jev-cookbook", "url": "https://github.com/datawhalechina/jev-cookbook"},
    {"kind": "community", "title": "GitHub · he-jev/laya", "url": "https://github.com/he-jev/laya"},
    {"kind": "community", "title": "GitHub · TianyuCodings/NanoJev", "url": "https://github.com/TianyuCodings/NanoJev"},
    {"kind": "community", "title": "GitHub · TianyuCodings/JevHarness", "url": "https://github.com/TianyuCodings/JevHarness"},
    {"kind": "community", "title": "GitHub · fstandhartinger/jevbench", "url": "https://github.com/fstandhartinger/jevbench"},
    {"kind": "community", "title": "掘金 · Jev 设计哲学：类型安全、校准概率、代码掌舵", "url": "https://juejin.cn/post/7693928371693256750"},
    {"kind": "community", "title": "掘金 · Jev 决策模型原理与 Harness 快慢双模型", "url": "https://juejin.cn/post/7688642282800005171"},
]


def public_question_pack() -> dict[str, Any]:
    out: dict[str, Any] = {}
    for qid, spec in ROUTE_QUESTIONS.items():
        item: dict[str, Any] = {"type": spec["type"], "instructions": spec["instructions"]}
        if spec.get("criteria") is not None:
            item["criteria"] = spec["criteria"]
        out[qid] = item
    return out
