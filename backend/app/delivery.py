"""Project-based delivery center for ZhiWen.

This module turns the implementation into a concrete, downloadable delivery
package for enterprise pilots (especially 向南科技): project stages,
deliverables, acceptance checklist, demo script and the active business pack.
It never includes API keys, passwords or .env files.
"""
from __future__ import annotations

import hashlib
import io
import json
import zipfile
from datetime import datetime, timezone
from typing import Any

from . import catalog, config, pack as pack_mod, retrieval_engines, tenant as tenant_mod

PROJECT: dict[str, Any] = {
    "name": "向南科技 · 智问企业搜索与问数项目",
    "client": "西安向南物联科技股份有限公司",
    "short_name": "智问 ZhiWen",
    "positioning": "Jev-native Decision OS：State → 类型化问题 → 本地校准读出 → 代码策略 → 只读处理器 → 校验回退",
    "goal": "让每个动作都来自可校准的判断、可审计的代码策略与可回放的只读执行；手机和电脑都能用。",
    "stage": "试点准备",
    "owner": "智问项目组",
}

STAGES: list[dict[str, Any]] = [
    {
        "id": "s1", "name": "启动与范围确认", "week": "第 1 周", "status": "ready", "status_label": "可立即启动",
        "owner": "项目经理 + 甲方业务负责人",
        "goal": "选定 1 个业务域（建议两客一危一重）和 1 个试点部门，确认验收指标。",
        "deliverables": ["试点范围确认单", "角色与权限清单", "验收指标确认单"],
        "acceptance": "试点范围、角色、指标三方确认",
    },
    {
        "id": "s2", "name": "数据与接口接入", "week": "第 2–3 周", "status": "env", "status_label": "待甲方环境",
        "owner": "后端 + 甲方数据/运维",
        "goal": "接入只读数据源与业务 API，形成首批 10–15 个指标口径。",
        "deliverables": ["只读数据源接入", "数据字典与口径清单", "业务 API 连接器"],
        "acceptance": "至少 10 个指标可问数；只读账号与网络连通",
    },
    {
        "id": "s3", "name": "场景配置与评测", "week": "第 3–5 周", "status": "ready", "status_label": "工具已就绪",
        "owner": "实施 + 业务方 + 数据方",
        "goal": "共建业务配置包与 50–100 题闭卷评测集，跑通缺口闭环。",
        "deliverables": ["业务配置包 v1", "50–100 题闭卷评测集", "缺口闭环清单"],
        "acceptance": "执行准确率 ≥ 85%、路由 ≥ 90%、越权拦截 100%",
    },
    {
        "id": "s4", "name": "试点上线与培训", "week": "第 6–7 周", "status": "env", "status_label": "待环境联调",
        "owner": "运维 + 产品 + 甲方安全",
        "goal": "完成部署、SSO/权限、移动端走查与试点用户培训。",
        "deliverables": ["部署与上线检查清单", "培训材料", "运营周报模板"],
        "acceptance": "试点用户 ≥ 20 人；SSO/权限/审计生效",
    },
    {
        "id": "s5", "name": "复盘与推广", "week": "第 8 周起", "status": "planned", "status_label": "试点后启动",
        "owner": "项目经理 + 甲方业务/数据",
        "goal": "复盘试点效果，形成可复制到宁夏、青海、贵州的交付模板。",
        "deliverables": ["试点复盘报告", "多场景复制方案", "交付包与运维手册"],
        "acceptance": "形成可复制的交付模板与下一批场景清单",
    },
]

DELIVERABLES: list[dict[str, Any]] = [
    {"name": "可运行系统", "desc": "决策台、运行与校准、架构与接入；兼容搜索、问数、文档、后台与交付中心", "status": "ready", "where": "/#/"},
    {"name": "业务配置包", "desc": "交通、零售、设备维保、政务热线 4 个内置包 + 9 个目录插件", "status": "ready", "where": "/#/admin/packs"},
    {"name": "文档知识库", "desc": "TXT/MD/HTML/CSV/JSON/DOCX/PDF 上传、切片、全文检索、原文高亮", "status": "ready", "where": "/#/admin/documents"},
    {"name": "搜索运营", "desc": "搜索分析、零结果词、同义词、自定义收录、查询置顶、索引管理", "status": "ready", "where": "/#/admin/searchops"},
    {"name": "项目交付包", "desc": "项目计划、验收清单、演示脚本、上线检查、配置包与 manifest", "status": "ready", "where": "/api/delivery/package"},
    {"name": "部署与运维", "desc": "Dockerfile/docker-compose、备份脚本、配置与运维手册", "status": "ready", "where": "docs/02-部署运维.md"},
    {"name": "企业集成", "desc": "嵌入 SDK、HMAC 令牌、只读 MCP、SSO、多租户、Action 网关", "status": "ready", "where": "/#/apis"},
    {"name": "真实环境联调", "desc": "真实 IdP、达梦、JimuReport、业务 API、客户数据闭卷评测", "status": "env", "where": "docs/02-部署运维.md"},
]

ACCEPTANCE: list[dict[str, Any]] = [
    {"label": "后端自动化测试与覆盖率", "status": "passed", "detail": "pytest 全量通过，覆盖率 ≥ 85%（以最新测试报告为准）"},
    {"label": "全链路 E2E", "status": "passed", "detail": "隔离临时库 + 真实 HTTP + 无头 Chrome；桌面与 390×844 移动端"},
    {"label": "13 个业务场景闭卷基准", "status": "passed", "detail": "160 / 160 = 100%（合成演示数据）"},
    {"label": "搜索 / 边界基准", "status": "passed", "detail": "16 / 16 = 100%；交易与写操作明确拒答"},
    {"label": "前端构建与 CI", "status": "passed", "detail": "pnpm build 通过；GitHub Actions 后端与前端均绿色"},
    {"label": "手机 / 电脑 / 语音入口", "status": "passed", "detail": "响应式布局、底部导航、PWA 安装、浏览器语音识别与降级提示"},
    {"label": "真人验收脚本（11 项）", "status": "passed", "detail": "真实键盘/鼠标/文件上传/下载/断网/后退/axe 无障碍；真实手机与真实环境待试点"},
    {"label": "真实客户数据与真实环境", "status": "env", "detail": "真实 IdP、达梦、JimuReport、业务 API、50–100 题闭卷需试点环境验收"},
]

QUICK_START: list[dict[str, Any]] = [
    {"step": 1, "title": "决策台：输入一句话，看完整流水线", "desc": "在 / 输入问题或点击示例：守卫 → 隔离并行类型化问题 → 本地校准读出 → 代码策略 → 只读处理器 → 校验回退。", "action": "/#/"},
    {"step": 2, "title": "运行与校准：回放校验与结果反馈", "desc": "在 /runs 查看每次决策的轨迹，点击回放校验，标记正确/部分正确/错误并查看置信度分箱。", "action": "/#/runs"},
    {"step": 3, "title": "架构与接入：契约、原语、API 与交付", "desc": "在 /connect 查看流水线、Choice/Score/Noul、模型指标、调研来源与兼容入口；交付中心可下载一键交付包。", "action": "/#/connect"},
]

DEMO_SCRIPT: list[dict[str, Any]] = [
    {"step": 1, "title": "决策台 · 智能问数", "question": "2025年各季度报警总数", "expect": "ask_data：结论、表格、SQL 溯源；7 个类型化问题答案与代码策略同屏可见。"},
    {"step": 2, "title": "决策台 · 检索与文档", "question": "陕西省应急管理厅电话 / 什么是两客一危一重", "expect": "search 多引擎结果与链接；documents 命中知识/FAQ 并给出原文来源。"},
    {"step": 3, "title": "决策台 · 边界与敏感", "question": "帮我订一张去北京的机票 / 查一下员工薪资明细", "expect": "交易请求被守卫拒答；敏感查询风险升级为 medium、阈值 0.65 并按角色过滤。"},
    {"step": 4, "title": "运行与校准 · 回放与反馈", "question": "在 /runs 查看刚才的记录", "expect": "运行轨迹可回放且一致；标记结果后校准视图更新。"},
    {"step": 5, "title": "交付中心 · 一键交付包", "question": "下载交付包", "expect": "zip 内含项目计划、验收清单、演示脚本、上线检查、配置包与 manifest。"},
]

ENGINE_DELIVERY: list[dict[str, Any]] = [
    {"id": "e0", "title": "Jev-native 决策流水线", "desc": "POST /api/decision/run：State → Guards → 隔离并行 Questions → 本地校准 Readout → 代码 Policy → Handler → Verify；返回运行 ID 与轨迹。", "status": "ready", "where": "/api/decision/run"},
    {"id": "e1", "title": "类型化问题读出", "desc": "POST /api/decision/evaluate：Choice / Score / Noul 形状答案、官方 confidence 公式、共享 state 与问题隔离。", "status": "ready", "where": "/api/decision/evaluate"},
    {"id": "e2", "title": "契约与模型指标", "desc": "GET /api/decision/manifest：流水线、问题包、代码策略、模型指标、边界与调研来源；旧版 GET /api/engine/manifest 仍兼容。", "status": "ready", "where": "/api/decision/manifest"},
    {"id": "e3", "title": "回放、反馈与校准", "desc": "POST /api/decision/replay/{id} 回放一致；POST /api/decision/outcome 记录反馈；GET /api/decision/calibration 查看置信度分箱。", "status": "ready", "where": "/api/decision/calibration"},
    {"id": "e4", "title": "只读 MCP", "desc": "zhiwen_decide / zhiwen_search / zhiwen_ask；不暴露交易或写操作。", "status": "ready", "where": "/mcp"},
    {"id": "e5", "title": "企业级决策引擎兼容 API", "desc": "POST /api/engine/decide：输入一句话，返回 search / refuse / empty 决策、结果与跳转链接；不依赖业务 UI。", "status": "ready", "where": "/api/engine/decide"},
]

HUMAN_CHECKS: list[dict[str, Any]] = [
    {"id": "h1", "title": "首次打开决策台", "desc": "看到输入框与示例、7 步流水线、3 个主入口（决策台 / 运行与校准 / 架构与接入）；旧版搜索仍在 #/search 兼容可用。", "status": "passed", "evidence": "真人验收脚本 + E2E 决策台检查"},
    {"id": "h2", "title": "输入一句话搜索", "desc": "输入「2026年各市的报警总数」或「西安市第一医院」，看到结果并点击直达问数/档案/文档。", "status": "passed", "evidence": "真人验收脚本：真实键盘输入 + 点击结果"},
    {"id": "h3", "title": "语音搜索", "desc": "点击麦克风说「西安市第一医院」，识别完成后自动搜索；权限拒绝/不支持/网络错误有中文提示，文字输入始终可用。", "status": "passed", "evidence": "真人验收脚本：模拟语音成功/拒绝/不支持；真机 Safari 待试点"},
    {"id": "h4", "title": "手机操作", "desc": "390×844 下底部 5 项导航、搜索、问数、文档、交付、更多均可操作，无横向溢出，输入框不被底栏遮挡。", "status": "passed", "evidence": "真人验收脚本：移动端全页面走查 + 触控目标检查"},
    {"id": "h5", "title": "文档知识库", "desc": "上传 TXT/Markdown/PDF 等文档，搜索命中并打开原文高亮片段，删除后从索引移除。", "status": "passed", "evidence": "真人验收脚本：真实文件选择上传/搜索/高亮/删除"},
    {"id": "h6", "title": "后台配置", "desc": "新增指标、同义词、自定义收录、置顶结果后，搜索立即生效；配置包可体检、快照、回滚。", "status": "passed", "evidence": "真人验收脚本：后台 CRUD + 搜索验证"},
    {"id": "h7", "title": "搜索运营", "desc": "零结果词自动记录，可一键补收录；搜索分析、同义词、自定义收录、置顶、索引重建可用。", "status": "passed", "evidence": "真人验收脚本：零结果搜索 → 运营补收录"},
    {"id": "h8", "title": "交付中心与运行校准", "desc": "五步法、阶段负责人、交付物、验收清单、演示脚本、真人验收脚本、企业级决策引擎说明与一键交付包可下载；运行记录可回放并记录反馈。", "status": "passed", "evidence": "真人验收脚本：点击下载并校验 zip 内容（含 06-企业级决策引擎.md）+ /runs 回放与校准"},
    {"id": "h9", "title": "异常与恢复", "desc": "接口失败可重试、404 有返回入口、断网有离线提示、刷新与浏览器后退保持搜索词。", "status": "passed", "evidence": "真人验收脚本：断网/接口失败/404/后退"},
    {"id": "h10", "title": "键盘与无障碍", "desc": "Tab 可见焦点、跳过导航、Enter 发送、Esc 关闭弹窗、弹窗焦点不逃逸；axe 无严重/致命问题。", "status": "passed", "evidence": "真人验收脚本：axe-core + 键盘走查"},
    {"id": "h11", "title": "真实手机与真实环境", "desc": "真实 iPhone/Safari 语音与 PWA 安装、真实 IdP/达梦/JimuReport/客户数据闭卷需试点环境验收。", "status": "env", "evidence": "待试点环境"},
]

LINKS: list[dict[str, str]] = [
    {"label": "决策台", "path": "/#/"},
    {"label": "运行与校准", "path": "/#/runs"},
    {"label": "架构与接入", "path": "/#/connect"},
    {"label": "交付中心", "path": "/#/delivery"},
    {"label": "通用搜索", "path": "/#/search"},
    {"label": "文档知识库", "path": "/#/admin/documents"},
    {"label": "管理后台", "path": "/#/admin/overview"},
    {"label": "更多功能", "path": "/#/more"},
]


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def overview() -> dict[str, Any]:
    pack = pack_mod.active_pack()
    stats = catalog.catalog_overview().get("stats", {})
    engines = retrieval_engines.list_engines()
    return {
        "project": {
            **PROJECT,
            "version": config.APP_VERSION,
            "active_pack": {"id": pack.id, "name": pack.name, "version": pack.version},
            "generated_at": _now(),
        },
        "metrics": {
            "version": config.APP_VERSION,
            "scenarios": stats.get("scenarios", 0),
            "entries": stats.get("total_entries", 0),
            "engines": len(engines),
            "documents": stats.get("documents", 0),
            "external": stats.get("external", 0),
            "admin_modules": 18,
        },
        "stages": STAGES,
        "deliverables": DELIVERABLES,
        "acceptance": ACCEPTANCE,
        "quick_start": QUICK_START,
        "demo_script": DEMO_SCRIPT,
        "human_checks": HUMAN_CHECKS,
        "engine_delivery": ENGINE_DELIVERY,
        "engine": {
            "name": "智问决策引擎", "version": config.APP_VERSION, "business_agnostic": True,
            "endpoints": ["/api/decision/manifest", "/api/decision/run", "/api/decision/evaluate", "/api/decision/runs", "/api/decision/replay/{id}", "/api/decision/outcome", "/api/decision/calibration", "/api/v3/manifest", "/api/v3/judge", "/api/engine/decide", "/mcp"],
        },
        "links": LINKS,
    }


def _md_table(headers: list[str], rows: list[list[Any]]) -> str:
    def cell(value: Any) -> str:
        return str(value if value is not None else "").replace("|", "\\|").replace("\n", "<br>")
    lines = ["| " + " | ".join(cell(h) for h in headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(cell(v) for v in row) + " |")
    return "\n".join(lines)


def _plan_md(ov: dict[str, Any]) -> str:
    p = ov["project"]
    m = ov["metrics"]
    stages = _md_table(
        ["阶段", "时间", "状态", "负责", "目标", "交付物", "验收标准"],
        [[s["name"], s["week"], s["status_label"], s["owner"], s["goal"], "、".join(s["deliverables"]), s["acceptance"]] for s in ov["stages"]],
    )
    deliverables = _md_table(
        ["交付物", "说明", "状态", "入口"],
        [[d["name"], d["desc"], "已具备" if d["status"] == "ready" else "待环境", d["where"]] for d in ov["deliverables"]],
    )
    quick = "\n".join(f"{q['step']}. **{q['title']}**：{q['desc']}" for q in ov["quick_start"])
    risks = _md_table(
        ["风险", "影响", "应对"],
        [
            ["真实数据质量差（空值、口径不一）", "高", "先做数据质量摸底；口径写入配置包；必要时建视图"],
            ["业务 API 无文档/无测试环境", "中", "先 mock 联调；提前确认接口清单与只读账号"],
            ["SSO 对接排期长", "中", "试点期临时账号 + 角色映射，SSO 并行推进"],
            ["用户期望过高（当成万能）", "中", "培训明确边界；展示拒答/澄清与缺口闭环"],
            ["性能不达标（大表全扫）", "中", "预聚合/物化视图/索引；SQL 超时；缓存热点问题"],
        ],
    )
    return f"""# 01 · 项目计划

> 项目：{p['name']}  
> 客户：{p['client']}  
> 版本：{p['version']} · 生成时间：{p['generated_at']}

## 1. 项目定位

{p['positioning']}。{p['goal']}

当前基线：{m['scenarios']} 个业务场景、{m['entries']} 条收录、{m['engines']} 个检索引擎、{m['documents']} 篇文档、{m['admin_modules']} 个后台模块。

## 2. 项目式开发五步法

1. **定范围**：选 1 个业务域 + 1 个试点部门，确认验收指标。
2. **接数据**：只读数据源 + 业务 API + 数据字典/口径清单。
3. **建配置**：业务配置包 v1 + 文档知识库 + 搜索运营规则。
4. **跑评测**：50–100 题闭卷评测 + 缺口闭环 + 权限/越权检查。
5. **上线复盘**：部署、SSO、培训、运营周报、复制推广。

## 3. 阶段与里程碑

{stages}

## 4. 交付物清单

{deliverables}

## 5. 快速开始

{quick}

## 6. 风险与应对

{risks}

## 7. 角色分工（RACI）

| 角色 | 职责 |
|---|---|
| 项目经理 | 范围、计划、里程碑、验收组织 |
| 后端工程师 | 数据源、API、权限、部署、性能 |
| 前端工程师 | 搜索/问数/移动端/后台/交付中心体验 |
| 产品/实施 | 口径梳理、配置包共建、培训、运营 |
| 甲方数据方 | 只读账号、数据字典、标准 SQL/评测题 |
| 甲方安全/运维 | SSO、网络、证书、等保、监控 |
"""


def _acceptance_md(ov: dict[str, Any]) -> str:
    rows = _md_table(
        ["验收项", "状态", "说明"],
        [[a["label"], "已通过" if a["status"] == "passed" else "待试点环境", a["detail"]] for a in ov["acceptance"]],
    )
    checklist = """- [ ] `.env` 已配置且未入库；`ZHIWEN_AUTH_SECRET`、`ZHIWEN_EMBED_SECRET` 使用强随机值并由密钥管理托管。
- [ ] `ZHIWEN_AUTH_REQUIRED=1`，接入真实 OIDC/SAML IdP 并完成登录/登出/角色映射验收。
- [ ] `ZHIWEN_CORS_ORIGINS` 填具体域名；`ZHIWEN_COOKIE_SECURE=1`。
- [ ] 业务 API 连接器默认禁止内网；确需内网时使用 `ZHIWEN_CONNECTOR_ALLOW_HOSTS` 精确白名单。
- [ ] 在线搜索/LLM Key 由密钥管理注入；在 `/#/apis` 测试提供方与模型连接。
- [ ] 执行 `python scripts/backup_data.py` 并做一次恢复演练。
- [ ] 配置 `/api/health` 监控与告警；接入日志/APM；确认 `X-Request-ID` 可追踪。
- [ ] 用真实业务数据跑 50–100 题闭卷评测与真实 LLM 全量基准。
- [ ] 在目标浏览器矩阵（Chrome/Edge/Firefox/Safari）回归；移动端 390px 走查。
- [ ] 真实达梦/JimuReport/业务系统联调；确认只读账号、网络策略与证书。
- [ ] 压测与容量评估；多副本部署先完成数据库/会话/存储外置化设计。"""
    return f"""# 02 · 验收清单

> 版本：{ov['project']['version']} · 生成时间：{ov['project']['generated_at']}

## 1. 自动化与功能验收

{rows}

## 2. 上线前检查清单

{checklist}

## 3. 验收口径说明

- 13 个业务场景 160 题与搜索 16 题均为**合成演示数据**上的回归验证，不等于真实客户库准确率。
- 真实客户数据 50–100 题闭卷、真实 IdP、真实达梦/JimuReport、真实业务 API 需在试点环境完成。
- 交易/写操作（订票、支付、下单、退款、审批等）不在搜索/问数范围内；写操作走独立 Action 网关。
"""


def _demo_md(ov: dict[str, Any]) -> str:
    rows = _md_table(
        ["步骤", "演示", "输入/操作", "预期"],
        [[d["step"], d["title"], d["question"], d["expect"]] for d in ov["demo_script"]],
    )
    return f"""# 03 · 演示脚本

> 版本：{ov['project']['version']} · 生成时间：{ov['project']['generated_at']}

## 1. 五分钟演示脚本

{rows}

## 2. 三分钟电梯版

1. **一句话**：智问是一个通用搜索与问数入口，前面一个搜索框，后面是配置化引擎和独立后台。
2. **搜一下**：输入「2026年各市的报警总数」，直接出图与结论；点结果可直达档案/文档/外链。
3. **说一句**：点麦克风说「西安市第一医院」，自动识别并搜索；手机浏览器也能用，可安装到主屏幕。
4. **后台放**：上传文档、导入配置包、接业务 API，新业务不用改引擎。
5. **交付**：交付中心一键下载项目计划、验收清单、演示脚本、上线检查与配置包。

## 3. 常见问答

- **和 ChatBI 有什么区别？** 智问同时做通用搜索、问数与直达跳转；不绑定某一家 BI，也不让模型直接裸写 SQL。
- **手机能用吗？** 可以；响应式布局 + 底部导航 + PWA 安装；语音搜索使用浏览器原生识别，不支持时给出降级提示。
- **准确率怎么保证？** 语义层确定性编译优先，受控 Text2SQL 兜底；行级/列级权限、SQL 护栏、审计与评测闭环。
- **能接向南科技现有系统吗？** 可以；支持嵌入 SDK、iframe、REST API、只读 MCP、业务 API 连接器与 SSO。
- **写操作怎么处理？** 搜索/问数/MCP 不执行写操作；写操作走独立 Action 网关（申请→审批→执行→回滚→审计）。
"""


def _human_md(ov: dict[str, Any]) -> str:
    rows = _md_table(
        ["#", "真人验收任务", "操作与预期", "状态", "证据"],
        [[h["id"].replace("h", ""), h["title"], h["desc"], "已通过" if h["status"] == "passed" else "待试点环境", h["evidence"]] for h in ov["human_checks"]],
    )
    return f"""# 05 · 真人验收脚本

> 版本：{ov['project']['version']} · 生成时间：{ov['project']['generated_at']}

## 1. 验收前准备

- 准备一台电脑（Chrome/Edge）和一部手机（或 390×844 移动端模拟）。
- 使用隔离测试数据或试点环境，不要在生产库上做删除/回滚操作。
- 准备一篇 TXT/Markdown/PDF 文档，内容包含一个唯一关键词（例如「药占比口径」）。

## 2. 真人验收任务清单

{rows}

## 3. 逐项操作脚本

1. **首次打开**：打开 `/#/search`，确认首屏只有搜索框、语音、30 秒上手、4 个常用入口；点击「展开更多能力」能看到 9 个引擎、13 个场景和外部收录。
2. **搜索与直达**：输入「2026年各市的报警总数」回车，点击结果卡「去问数」，确认出现图表与结论；返回搜索输入「西安市第一医院」，点击结果打开医院档案。
3. **语音**：点击搜索框右侧麦克风，允许麦克风权限后说「西安市第一医院」；若浏览器不支持或拒绝权限，确认出现中文提示且仍可打字搜索。
4. **手机**：手机浏览器打开同一地址，确认底部 5 项导航可切换、搜索/问数/文档/交付/更多无横向滚动、问数输入框不被底栏遮挡；在浏览器菜单选择「安装应用/添加到主屏幕」。
5. **文档**：进入「文档知识库」，选择文件并填写标题，点击「上传并收录」；在搜索页搜索唯一关键词，打开文档确认命中片段高亮；回到文档列表删除该文档。
6. **后台配置**：进入「管理后台 → 指标管理」，新增一个测试指标并保存；进入「搜索运营 → 同义词」新增同义词；回到搜索页确认生效；测试后删除测试数据。
7. **搜索运营**：搜索一个不存在的词，确认结果页给出「清除筛选/试试互联网/去搜索运营」等恢复入口；进入「搜索运营 → 搜索分析」，确认零结果词被记录并可「补收录」。
8. **交付中心**：进入「交付中心」，确认五步法、验收清单、演示脚本、真人验收脚本；点击「下载项目交付包」，解压确认包含 README、01–05 文档、config-pack.json、manifest.json，且不含任何密钥。
9. **异常与恢复**：断网后确认出现离线提示；模拟接口失败确认有重试按钮；访问不存在的路由确认有 404 页面和返回搜索入口；搜索后刷新/后退确认搜索词保持。
10. **键盘与无障碍**：按 Tab 确认焦点可见并能跳到主内容；在搜索框按 `/` 聚焦；打开 SQL 弹窗后按 Tab 确认焦点不逃逸、按 Esc 关闭；用 axe-core 扫描关键页面确认无严重/致命问题。

## 4. 判定口径

- 任务 1–10 全部通过，且无控制台错误、无横向溢出、无严重/致命无障碍问题，视为「真人验收通过」。
- 任务 11 涉及真实手机 Safari、真实企业 IdP、达梦、JimuReport、业务 API 与客户数据闭卷，必须在试点环境完成，不能用演示数据替代。
"""


def _engine_md(ov: dict[str, Any]) -> str:
    return f"""# 06 · 企业级决策引擎

> 版本：{ov['project']['version']} · 生成时间：{ov['project']['generated_at']}

## 1. 交付边界

智问可以只交付**决策引擎**，不交付业务系统：

- 引擎负责：检索、路由、问数、知识问答、结果排序与跳转链接。
- 业务系统负责：页面、流程、审批、支付、下单等交易或写操作；拿到引擎返回的 `link` / `action` 后自行跳转或办理。
- 引擎不绑定业务 UI、业务库或行业词汇；没有业务配置包也能用文档、外部收录与互联网搜索提供通用检索。

## 2. 最小调用

```bash
curl -X POST http://127.0.0.1:8000/api/engine/decide \
  -H "Content-Type: application/json" \
  -d '{{"query":"西安市第一医院","role_id":"province"}}'
```

## 3. 响应结构

```json
{{
  "query": "西安市第一医院",
  "decision": "search",
  "reason": "matched",
  "total": 21,
  "results": [{{"title": "西安市第一医院", "kind": "entity", "link": "/#/sub/hospital/H01", "action": "open"}}],
  "links": [{{"title": "西安市第一医院", "link": "/#/sub/hospital/H01", "action": "open"}}],
  "engine": {{"name": "智问决策引擎", "version": "{ov['project']['version']}", "business_agnostic": true}},
  "trace": {{"decision": "search", "business_pack_required": false}}
}}
```

`decision` 取值：`search`（有结果）、`refuse`（交易/写操作拒答）、`empty`（无结果，带建议与恢复路径）。

## 4. 业务系统怎么接

1. 业务系统后端调用 `POST /api/engine/decide`，透传用户角色/租户。
2. 按 `decision` 处理：`search` 展示结果或直接跳转；`refuse` 提示边界；`empty` 引导补充文档/收录。
3. 按 `link_type` / `action` 打开业务档案、问数、文档或外链；业务办理留在业务系统。
4. 需要现成界面时再嵌入 `/#/search` 或 `/#/engine`；不需要业务后台、大屏、子模块。

## 4.1 Jev-native Decision OS（4.0）

- 主界面 3 个入口：决策台 `/#/`、运行与校准 `/#/runs`、架构与接入 `/#/connect`。
- 核心流水线：`POST /api/decision/run` = State → Guards → 隔离并行 Questions → 本地校准 Readout → 代码 Policy → Handler → Verify，返回运行 ID 与完整轨迹。
- 类型化原语：`POST /api/decision/evaluate` 输出 Choice / Score / Noul；官方 confidence 公式；问题共享 state、彼此隔离并行，问题 ID 不送读出。
- 运行治理：`GET /api/decision/runs`、`POST /api/decision/replay/{id}`、`POST /api/decision/outcome`、`GET /api/decision/calibration`。
- 判断在模型（本地校准读出），决策在代码（真值表 + 风险阈值 0.5 / 0.65 / 拒答），执行在只读处理器并做确定性校验与回退。
- 本地离线实现，不调用外部模型、不需要 Key；本地 readout 是离线特征模型 + 温度校准，遵循 Jev 架构契约，不是 TypeSafe Jev 模型本身。

## 4.2 兼容 API（3.0）

- 判断台页面：`/#/judge`；API：`POST /api/v3/judge`（契约：`GET /api/v3/manifest`）。
- 旧版引擎 `POST /api/engine/decide`、在线调试台 `/#/engine` 与只读 MCP 保持兼容。

## 5. 可选扩展

- 业务配置包：导入指标、维度、术语、实体、知识、API、FAQ、角色。
- 文档知识库：上传制度、口径、手册，自动切片进入检索。
- 插件与数据接入：CSV/JSON 自动建模，或安装声明式插件。
- 只读 MCP：外部 AI 客户端调用 `zhiwen_decide` / `zhiwen_search` / `zhiwen_ask`。

## 6. 不需要什么

- 不需要部署业务大屏、业务子模块或行业页面。
- 不需要把业务交易接口交给引擎；交易/写操作明确拒答。
- 不需要改引擎代码；换业务通过配置包、文档与插件完成。
"""


def _checklist_md(ov: dict[str, Any]) -> str:
    return f"""# 04 · 上线检查清单

> 版本：{ov['project']['version']} · 生成时间：{ov['project']['generated_at']}

## 1. 部署

- [ ] 选择 Docker Compose 或裸机部署；确认数据目录持久化与备份策略。
- [ ] 配置 `ZHIWEN_PUBLIC_URL`、`ZHIWEN_CORS_ORIGINS`、`ZHIWEN_COOKIE_SECURE=1`。
- [ ] 反向代理终止 TLS，透传 `X-Request-ID` / `X-Tenant-Id` / `X-Role-Id`；不缓存 `/api/*`。
- [ ] 为 `/api/ask`、`/api/eval/run`、`/api/connections/online/test-all` 设置足够读超时。

## 2. 安全

- [ ] 设置强随机 `ZHIWEN_AUTH_SECRET`、`ZHIWEN_EMBED_SECRET`，由密钥管理托管。
- [ ] 开启 `ZHIWEN_AUTH_REQUIRED=1` 并接入真实 OIDC/SAML IdP。
- [ ] 业务连接器默认禁止内网；确需内网时配置 `ZHIWEN_CONNECTOR_ALLOW_HOSTS` 白名单。
- [ ] 在线搜索/LLM Key 只在服务端保存，接口脱敏返回；确认日志不打印 Key。
- [ ] 完成一次备份与恢复演练；确认备份包不含 `.env` 与密钥。

## 3. 数据与评测

- [ ] 只读账号、网络策略、数据字典与指标口径确认。
- [ ] 50–100 题真实业务闭卷评测；记录执行准确率、路由准确率、越权拦截率。
- [ ] 真实 LLM 全量基准与失败样本复盘；确认超时/回退策略。
- [ ] 文档知识库抽样检查：切片、命中高亮、删除与租户隔离。

## 4. 体验与终端

- [ ] Chrome / Edge / Firefox / Safari 桌面回归。
- [ ] 手机 390×844 走查：底部导航、语音搜索、单列结果、无横向溢出。
- [ ] 检查 PWA 安装（manifest + service worker）与离线壳可用性。
- [ ] 语音识别不可用时显示降级提示，不阻塞文字搜索。

## 5. 运维与监控

- [ ] `/api/health` 监控与告警；接入日志/APM；确认 `X-Request-ID` 可追踪。
- [ ] 压测与容量评估；多副本部署先完成数据库/会话/存储外置化设计。
- [ ] 制定搜索运营周报：零结果词、热门搜索、点击率、缺口闭环。
"""


def build_package() -> tuple[bytes, str]:
    ov = overview()
    pack_data = pack_mod.export_pack(pack_mod.active_pack_id(), tenant_id=tenant_mod.current_tenant())
    files: dict[str, bytes] = {
        "README.md": f"""# {ov['project']['name']}

> 版本：{ov['project']['version']} · 生成时间：{ov['project']['generated_at']}

{ov['project']['positioning']}。{ov['project']['goal']}

## 当前基线

- 业务场景：{ov['metrics']['scenarios']} 个
- 收录条目：{ov['metrics']['entries']} 条
- 检索引擎：{ov['metrics']['engines']} 个
- 文档：{ov['metrics']['documents']} 篇
- 后台模块：{ov['metrics']['admin_modules']} 个
- 当前业务包：{ov['project']['active_pack']['name']}（{ov['project']['active_pack']['id']}）

## 包内文件

- `01-项目计划.md`：五步法、阶段、里程碑、交付物、风险与 RACI
- `02-验收清单.md`：自动化验收、上线前检查、验收口径
- `03-演示脚本.md`：五分钟/三分钟演示与常见问答
- `04-上线检查清单.md`：部署、安全、数据、体验、运维
- `05-真人验收脚本.md`：真人验收任务、逐项操作脚本与判定口径
- `06-企业级决策引擎.md`：企业级决策引擎的边界、最小调用、响应结构与接入步骤
- `config-pack.json`：当前业务配置包导出
- `manifest.json`：文件清单与 SHA-256

## 说明

本交付包不包含任何 API Key、密码或 `.env` 文件。真实客户数据评测与真实环境联调需在试点环境完成。
""".encode("utf-8"),
        "01-项目计划.md": _plan_md(ov).encode("utf-8"),
        "02-验收清单.md": _acceptance_md(ov).encode("utf-8"),
        "03-演示脚本.md": _demo_md(ov).encode("utf-8"),
        "04-上线检查清单.md": _checklist_md(ov).encode("utf-8"),
        "05-真人验收脚本.md": _human_md(ov).encode("utf-8"),
        "06-企业级决策引擎.md": _engine_md(ov).encode("utf-8"),
        "config-pack.json": json.dumps(pack_data, ensure_ascii=False, indent=2).encode("utf-8"),
    }
    manifest = {
        "project": ov["project"]["name"],
        "version": ov["project"]["version"],
        "generated_at": ov["project"]["generated_at"],
        "active_pack": ov["project"]["active_pack"],
        "metrics": ov["metrics"],
        "files": [
            {"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            for name, data in sorted(files.items())
        ],
        "note": "本交付包不包含任何 API Key、密码或 .env 文件。",
    }
    files["manifest.json"] = json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in sorted(files.items()):
            zf.writestr(name, data)
    return buf.getvalue(), f"zhiwen-delivery-{config.APP_VERSION}.zip"
