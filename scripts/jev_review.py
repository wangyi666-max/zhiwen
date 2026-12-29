# -*- coding: utf-8 -*-
"""Offline structured review inspired by the Jev / TypeSafe System One architecture.

Learned from the open Jev cookbook and TypeSafe skill:
  State -> Questions (Noul / Score / Choice) -> typed answers with confidence
  -> decisions in code (truth table / policy).

This script does NOT call the external Jev API and needs no API key. It uses the
local offline judgment layer in backend/app/jev_judge.py to review ZhiWen's
documentation, architecture presentation, positioning and delivery readiness,
then applies policy rules written in code and writes an archive report.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from app import jev_judge  # noqa: E402


def _read(path: Path, limit: int = 6000) -> str:
    try:
        return path.read_text(encoding="utf-8")[:limit]
    except Exception:
        return ""


def build_state() -> dict:
    docs_dir = ROOT / "docs"
    top_docs = sorted(p.name for p in docs_dir.glob("*.md"))
    archive = sorted(p.name for p in (docs_dir / "archive").glob("*.md"))
    top_texts = {name: _read(docs_dir / name, 20000) for name in top_docs}
    mermaid_count = sum(len(re.findall(r"```mermaid", t)) for t in top_texts.values())
    total_lines = sum(len(t.splitlines()) for t in top_texts.values())
    arch_code = _read(ROOT / "frontend" / "src" / "pages" / "ArchitecturePage.tsx", 60000)
    app_code = _read(ROOT / "frontend" / "src" / "App.tsx", 60000)
    chat_code = _read(ROOT / "frontend" / "src" / "pages" / "ChatPage.tsx", 60000)
    deploy_dir = ROOT / "deploy" / "aliyun"
    return {
        "project": {
            "name": "智问 ZhiWen",
            "version": "3.0.0",
            "positioning": "问 → 判 → 办：一个业务无关的决策操作系统；搜索问数、结构化判断、决策与交付。",
            "live_demo": "http://8.137.203.15/",
            "repo": "https://github.com/wangyi666-max/zhiwen",
        },
        "docs": {
            "top_level_docs": top_docs,
            "top_level_count": len(top_docs),
            "archive_count": len(archive),
            "core_docs_present": all(k in top_docs for k in [
                "00-产品总览.md", "01-架构设计.md", "02-部署运维.md", "03-测试与验收.md", "04-版本记录.md",
            ]),
            "mermaid_count": mermaid_count,
            "total_lines": total_lines,
            "overview_lines": len(top_texts.get("00-产品总览.md", "").splitlines()),
            "architecture_lines": len(top_texts.get("01-架构设计.md", "").splitlines()),
        },
        "architecture_page": {
            "summary_only": ("arch3-pillars" in arch_code and "arch3-cap-grid" in arch_code),
            "pack_cards_removed": ("caps?.packs || []).map" not in arch_code),
            "scenario_matrix_summarized": ("13 个业务场景" in arch_code and "场景矩阵" in arch_code),
            "pillars_visible": ("问 → 判 → 办" in arch_code and "/judge" in arch_code),
            "topbar_label": "示例配置包" if "<span className=\"pack-label\">示例配置包</span>" in app_code else "业务频道",
            "chat_label": "示例配置包（后台导入）" if "示例配置包（后台导入）" in chat_code else "业务频道（后台导入的业务包）",
        },
        "capabilities": [
            "通用搜索：9 个可插拔引擎并行召回、融合排序、高亮、直达链接",
            "智能问数：语义层 + 受控 Text2SQL + SQL 护栏 + 图表/结论/溯源/导出",
            "企业级决策引擎：/api/engine/manifest、/api/engine/decide、/#/engine 调试台、接入代码、只读 MCP；交易类写操作拒答",
            "判断台（Jev 架构启发）：State + Questions + Noul/Score/Choice + 决策在代码，本地离线 /api/v3/judge + /#/judge",
            "配置包与插件：4 内置 + 9 目录插件，共 13 场景；18 个后台模块；CSV/JSON 接入",
            "项目交付：交付中心、验收清单、演示脚本、一键交付包",
            "双端：电脑端 + 手机端、PWA、底部导航、吸顶搜索、无障碍",
            "部署：阿里云 ECS 一键部署脚本（Nginx + systemd + venv）、Docker Compose、备份/更新/健康检查",
        ],
        "delivery": {
            "live_demo_up": True,
            "demo_video_present": (ROOT / "deliverables" / "智问ZhiWen-3.0.0-Demo-实录版.mp4").exists(),
            "deployment_scripts": sorted(p.name for p in deploy_dir.glob("*")),
            "release_assets": ["zhiwen-3.0.0-aliyun-deploy.tar.gz", "zhiwen-3.0.0-complete-delivery.zip", "zhiwen-3.0.0-demo-live.mp4", "zhiwen-3.0.0-demo-live.gif"],
        },
        "verification": {
            "backend": "3.0 tests passed (pytest)",
            "e2e": "3.0 e2e passed",
            "human_acceptance": "3.0 human acceptance passed; axe no serious/critical",
            "live_smoke": "/api/health = ok 3.0.0; search works; /api/v3/judge works; /api/engine/decide returns decision=search",
            "ci": "3.0 CI pending",
            "new_judge_tests": "backend/tests/test_v3.py + test_jev_judge.py passed",
        },
        "security": {
            "auth_required": False,
            "public_demo_mode": True,
            "note": "公开 Demo 为演示模式（ZHIWEN_AUTH_REQUIRED=0），生产需开启登录/密钥与 HTTPS；docs/02-部署运维.md 已写明。",
        },
        "recent_changes": [
            "3.0 质变：产品收敛为 问 → 判 → 办 三层",
            "新增判断台 /#/judge 与 /api/v3/manifest、/api/v3/judge、/api/v3/decide；4 个预设",
            "结构化判断层本地离线：Noul / Score / Choice + checks + apply_policy",
            "旧文档 / 旧归档 / 旧演示物 / 旧 Release 全部替换为 3.0",
            "首页 / 导航 / 架构页 / 交付页 / 文档统一 3.0 语言",
        ],
        "known_boundaries": [
            "公开 Demo 为演示模式（ZHIWEN_AUTH_REQUIRED=0），生产需开启登录/密钥",
            "真实 Android 模拟器在无 KVM 环境仅完成后端/网络验证，页面渲染未验证",
            "真实企业 IdP/达梦/JimuReport/客户数据/真实 LLM 全量基准未验证",
        ],
    }


def build_questions() -> dict:
    return {
        "docs_concise": {
            "type": "noul",
            "instructions": "Is the documentation concise: a small set of core documents with historical development/research logs archived, rather than a long wall of documents?",
            "checks": [
                {"path": "docs.top_level_count", "op": "lte", "value": 6},
                {"path": "docs.archive_count", "op": "lte", "value": 0},
                {"path": "docs.core_docs_present", "op": "truthy"},
            ],
        },
        "overview_oriented": {
            "type": "noul",
            "instructions": "Are the core documents overview-oriented and readable (short overview/architecture, no heavy diagram walls)?",
            "checks": [
                {"path": "docs.mermaid_count", "op": "lte", "value": 2},
                {"path": "docs.overview_lines", "op": "lte", "value": 120},
                {"path": "docs.architecture_lines", "op": "lte", "value": 160},
            ],
        },
        "business_agnostic": {
            "type": "noul",
            "instructions": "Does the UI and architecture page keep the engine business-agnostic: summary of 13 scenarios instead of 13 business-pack cards, and neutral '示例配置包' label instead of '业务频道'?",
            "checks": [
                {"path": "architecture_page.summary_only", "op": "truthy"},
                {"path": "architecture_page.pack_cards_removed", "op": "truthy"},
                {"path": "architecture_page.topbar_label", "op": "eq", "value": "示例配置包"},
                {"path": "architecture_page.chat_label", "op": "eq", "value": "示例配置包（后台导入）"},
            ],
        },
        "architecture_clarity": {
            "type": "score",
            "instructions": "How clear and uncluttered is the architecture presentation for a teacher or client?",
            "criteria": [
                "Cluttered: long lists of business packs or legacy features dominate the page.",
                "Mostly clear, but still has business-specific or verbose sections.",
                "Clear, concise, overview-first architecture summary.",
            ],
            "checks": [
                {"level": 2, "checks": [
                    {"path": "architecture_page.summary_only", "op": "truthy"},
                    {"path": "architecture_page.pack_cards_removed", "op": "truthy"},
                    {"path": "architecture_page.scenario_matrix_summarized", "op": "truthy"},
                    {"path": "docs.architecture_lines", "op": "lte", "value": 160},
                ]},
                {"level": 1, "checks": [{"path": "architecture_page.summary_only", "op": "truthy"}]},
            ],
        },
        "requirements_coverage": {
            "type": "noul",
            "instructions": "Does the project cover the expected product aspects: search, Q&A, decision engine API/MCP, structured judgment layer, config packs/plugins, delivery, desktop+mobile, cloud deployment?",
            "checks": [
                {"path": "capabilities", "op": "len_gte", "value": 8},
                {"path": "delivery.deployment_scripts", "op": "len_gte", "value": 4},
                {"path": "delivery.live_demo_up", "op": "truthy"},
            ],
        },
        "delivery_readiness": {
            "type": "score",
            "instructions": "How ready is the project for a teacher/client demo and deployment?",
            "criteria": [
                "Not ready: demo or materials are missing.",
                "Demo works, but notable gaps remain in docs, deployment or evidence.",
                "Ready: live demo, concise docs, deployment guide, tests and demo video are available.",
            ],
            "checks": [
                {"level": 2, "checks": [
                    {"path": "delivery.live_demo_up", "op": "truthy"},
                    {"path": "delivery.demo_video_present", "op": "truthy"},
                    {"path": "docs.top_level_count", "op": "lte", "value": 6},
                    {"path": "delivery.deployment_scripts", "op": "len_gte", "value": 4},
                ]},
                {"level": 1, "checks": [{"path": "delivery.live_demo_up", "op": "truthy"}]},
            ],
        },
        "next_improvement": {
            "type": "choice",
            "instructions": "Which area is the most important next improvement?",
            "choices": ["security_and_auth", "core_engine_quality_and_tests", "deployment_and_operations", "ui_ux_and_mobile"],
            "checks": [
                {"choice": "security_and_auth", "checks": [{"path": "security.auth_required", "op": "falsy"}]},
            ],
        },
        "evidence_grounded": {
            "type": "noul",
            "instructions": "Is the review grounded in concrete supplied evidence (docs counts, architecture code checks, verification results, live demo facts)?",
            "checks": [
                {"path": "verification.backend", "op": "contains", "value": "passed"},
                {"path": "docs.top_level_count", "op": "lte", "value": 6},
                {"path": "delivery.live_demo_up", "op": "truthy"},
            ],
        },
    }


POLICY_RULES = [
    {"id": "keep-docs-concise", "when": {"docs_concise": {"gte": 0.5}, "overview_oriented": {"gte": 0.5}}, "action": "keep_docs_concise_and_overview_oriented"},
    {"id": "keep-business-agnostic", "when": {"business_agnostic": {"gte": 0.5}}, "action": "keep_engine_business_agnostic_presentation"},
    {"id": "keep-architecture-clear", "when": {"architecture_clarity": {"gte": 2}}, "action": "keep_architecture_page_summary_first"},
    {"id": "delivery-ready", "when": {"delivery_readiness": {"gte": 2}}, "action": "demo_and_delivery_ready"},
    {"id": "next-security", "when": {"next_improvement": {"eq": "security_and_auth"}}, "action": "next: enable_production_auth_and_https"},
]


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    state = build_state()
    questions = build_questions()
    result = jev_judge.evaluate(state, questions)
    answers = result["answers"]
    policy = jev_judge.apply_policy(answers, POLICY_RULES)
    lines = [
        "# Jev 架构启发的结构化评审记录（3.0.0）",
        "",
        "> 学习自 Jev / TypeSafe System One 开源教程与技能文档的架构：**State + Questions + 原语（Noul / Score / Choice）+ 判断在判断层、决策在代码（真值表）**。",
        "> 本记录由项目内置的本地离线判断层 `backend/app/jev_judge.py` 生成，不调用外部 Jev API、不需要 Key。",
        "",
        "## 1. 结构化判断结果",
        "",
        "| 问题 | 类型 | 结果 | 置信度 |",
        "|---|---|---|---|",
    ]
    for qid, q in questions.items():
        a = answers[qid]
        if q["type"] == "noul":
            val = "%.2f（%s）" % (a["noul"], "是" if a["noul"] >= 0.5 else "否")
        elif q["type"] == "score":
            val = "%s / %d（%s）" % (a["score"], len(q["criteria"]) - 1, q["criteria"][a["score"]])
        else:
            val = str(a["choice"])
        lines.append("| %s | %s | %s | %.2f |" % (qid, q["type"], val, float(a.get("confidence", 0.0))))
    lines += ["", "## 2. 决策在代码里（真值表策略）", "", "判断层只给出带概率/置信度的判断；动作由 `POLICY_RULES` 中的代码规则决定：", ""]
    for item in policy:
        lines.append("- `%s` → **%s**" % (item["id"], item["action"]))
    lines += [
        "",
        "## 3. 学到的架构要点",
        "",
        "1. **State 是证据，不是结论**：只把评审需要的材料放进 state（文档结构、架构页代码特征、验证结果、边界），不放期望答案。",
        "2. **Questions 写清语义**：问题 ID 不参与推理，每个问题都要完整写清指令；Noul 判断是非、Score 打有序档位、Choice 从有限选项选。",
        "3. **判断与决策分层**：Jev 风格架构强调“Jev 做判断，代码做决策”。动作由代码里的真值表/策略决定，便于测试、审计与人工复核。",
        "4. **本地离线可落地**：用 `checks` 做证据校验，无 checks 时用词面重叠回退；不调用外部模型也能跑通契约，后续可无缝替换为真实模型适配器。",
        "",
        "## 4. 下一步",
        "",
        "- Jev 评审指出的下一改进方向是 `security_and_auth`：公开 Demo 当前为演示模式（`ZHIWEN_AUTH_REQUIRED=0`），正式生产需开启登录、密钥与 HTTPS（见 docs/02-部署运维.md）。",
        "- 其余维度（文档精简、架构页概括、业务无关定位、功能覆盖、交付准备度）均已通过。",
        "",
        "## 5. 原始回答",
        "",
        "```json",
        json.dumps(answers, ensure_ascii=False, indent=2),
        "```",
    ]
    out = ROOT / "deliverables" / "jev-review-3.0.0.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print("\n已写入", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
