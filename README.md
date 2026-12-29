# 智问 ZhiWen 3.0

> **问 → 判 → 办**：一个业务无关的决策操作系统。先问清楚，再判明白，最后办到位。

[在线 Demo](http://8.137.203.15/) · [GitHub](https://github.com/wangyi666-max/zhiwen) · [Release v3.0.0](https://github.com/wangyi666-max/zhiwen/releases/tag/v3.0.0)

## 3.0 是什么

智问把搜索、问数、判断、决策与交付收敛成三层：

| 层 | 入口 | 做什么 |
|---|---|---|
| **问** | `/#/search` · `/#/chat` | 一个入口搜索指标、实体、文档、网页；也能直接问指标、看图表与结论 |
| **判** | `/#/judge` | 判断台：State + Questions → Noul / Score / Choice；判断在判断层，决策在代码 |
| **办** | `/#/engine` · `/#/delivery` | 决策引擎返回 decision / results / links，业务系统在上层办理；交付中心一键打包 |

引擎只做检索、路由、判断与决策，不执行交易、审批、支付、下单；业务差异来自配置包与插件，不改引擎代码。

## 3.0 的质变

- **架构收敛**：从“功能很多、解释很长”收敛为 **问 → 判 → 办** 三层，首页、导航、架构页、交付页与文档统一用这一套语言。
- **判断台成为核心**：Jev / TypeSafe System One 架构启发的本地离线结构化判断层，独立页面 `/#/judge` 与 `POST /api/v3/judge`；不调用外部模型、不需要 Key。
- **决策在代码**：判断只输出概率、置信度与 trace；动作由代码里的真值表策略决定，可测试、可审计、可人工复核。
- **文档瘦身**：只保留 5 篇核心文档，删除旧归档、旧版本说明与冗长研究段落；根目录 README / ARCHITECTURE / CHANGELOG 同步重写。
- **旧物替换**：旧 2.14 文档、旧演示视频 / PPT / 交付包与旧 Release 全部替换为 3.0 版本。
- **双端一致**：电脑端与手机端共用同一套 3.0 界面；PWA 缓存升级为 `zhiwen-v3.0.0`。

## 快速开始

```bash
# 后端（Python 3.11+）
cd backend
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt   # Windows
# .venv/bin/python -m pip install -r requirements.txt          # macOS / Linux
.venv/Scripts/python.exe -m uvicorn app.main:app --port 8000

# 前端（Node 20+ / pnpm）
cd frontend
pnpm install
pnpm build          # 产物在 frontend/dist，由后端直接托管
```

打开 http://127.0.0.1:8000/ 。默认演示模式；生产环境请按 [docs/02-部署运维.md](docs/02-部署运维.md) 开启登录、密钥与 HTTPS。

## 核心 API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 版本 `3.0.0`、模型与在线搜索状态 |
| GET | `/api/v3/manifest` | 3.0 契约：问 → 判 → 办、端点、判断台 4 个预设 |
| POST | `/api/v3/judge` | 判断台：State + Questions + 策略 → 类型化判断与动作 |
| POST | `/api/v3/decide` | 决策引擎 v3 别名：decision / results / links |
| POST | `/api/engine/decide` | 企业级决策引擎：search / refuse / empty + links + trace |
| POST | `/api/engine/judge` | 结构化判断原语（兼容入口） |
| POST | `/api/ask` | 智能问数：指标、图表、结论、SQL 与溯源 |
| GET | `/api/search/multi` | 多引擎并行检索与融合排序 |
| POST | `/mcp` | 只读 MCP：zhiwen_decide / zhiwen_search / zhiwen_ask |

## 验证

- 后端：`218 passed + 1 skipped`
- 真人验收：`233 passed / 0 failed（Chrome；axe 无 serious / critical）`
- 全链路 E2E：`508 passed / 0 failed / 0 skipped`
- 线上 Demo：`http://8.137.203.15/`（`/api/health` 返回 `ok 3.0.0`）
- CI：GitHub Actions run 52536601828 三个 job 全绿。
- 详细命令与结果见 [docs/03-测试与验收.md](docs/03-测试与验收.md)。

## 文档

| 文档 | 内容 |
|---|---|
| [docs/00-产品总览.md](docs/00-产品总览.md) | 一句话定位、三层能力、在线 Demo 与交付物 |
| [docs/01-架构设计.md](docs/01-架构设计.md) | 问 → 判 → 办 架构、判断层、API 与部署拓扑 |
| [docs/02-部署运维.md](docs/02-部署运维.md) | 阿里云 ECS 部署、环境变量、安全、更新与排障 |
| [docs/03-测试与验收.md](docs/03-测试与验收.md) | 测试命令、验收项与结果 |
| [docs/04-版本记录.md](docs/04-版本记录.md) | 3.0.0 变更记录 |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 架构速览（英文文件名，中文内容） |
| [CHANGELOG.md](CHANGELOG.md) | 版本记录 |

## 交付物

- GitHub Release v3.0.0：阿里云部署包、完整交付包、实录演示视频 / 动图、PPT 与说明文档。
- 本地 `deliverables/`：与 Release 一致的 3.0 交付物（不纳入 Git）。
- 在线 Demo：http://8.137.203.15/ （搜索 / 问数 / 判断台 / 决策引擎 / 交付中心）。

## 边界

- 公开 Demo 为演示模式（`ZHIWEN_AUTH_REQUIRED=0`）；生产部署请开启登录、密钥与 HTTPS。
- 引擎不执行交易 / 审批 / 支付 / 下单等写操作，遇到此类请求明确拒答。
- 结构化判断层为本地离线实现（`checks` 证据校验 + 词面回退）；可替换为真实模型适配器而不改策略层。
