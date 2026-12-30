# 智问 ZhiWen 4.0 · Jev-native Decision OS

> **State → Guards → 类型化问题 → 本地校准读出 → 代码策略 → 只读处理器 → 校验回退 → 回放/校准**
> 判断在模型，决策在代码，执行在只读处理器。

[在线 Demo](http://8.137.203.15/) · [GitHub](https://github.com/wangyi666-max/zhiwen) · [Release v4.0.0](https://github.com/wangyi666-max/zhiwen/releases/tag/v4.0.0)

## 4.0 是什么

智问按 Jev / TypeSafe System One 的公开架构契约重搭决策框架：模型只输出类型化概率，代码用真值表决定动作，只读处理器执行并做确定性校验。主界面只保留 3 个入口，旧版搜索/问数/后台/交付仍可兼容访问。

| 入口 | 路径 | 做什么 |
|---|---|---|
| **决策台** | `/` | 输入一句话，看守卫、7 个隔离并行类型化问题、本地校准概率、代码策略、只读处理器与校验回退 |
| **运行与校准** | `/runs` | 查看每次运行的轨迹，回放校验，标记结果反馈，查看置信度分箱 |
| **架构与接入** | `/connect` | 流水线、Choice / Score / Noul 原语、REST API、模型指标、边界与调研来源 |

## Jev 架构怎么落到智问

调研覆盖官方文档与博客、arXiv / ICML / JASA / JRSS-B / NeurIPS 论文、GitHub 开源实现（cookbook、NanoJev、laya、jevbench、JevHarness）与掘金/社区解读。证据分级与完整来源见 [docs/01-架构设计.md](docs/01-架构设计.md)。

- **共享 state、隔离并行 questions**：7 个类型化问题（`intent` Choice、`in_scope` / `needs_*` Noul、`specificity` / `risk` Score）读取同一 state，每题独立 payload 并行读出，问题 ID 不送读出。
- **直接概率读出**：`backend/app/jev/readout.py` 输出官方形状的 Choice / Score / Noul 与 confidence 公式；不生成自由文本。
- **RLCD 目标与校准**：训练以交叉熵 + Brier 为严格适当评分目标，留出校准集做温度缩放（Guo et al. 2017），报告准确率 / Brier / ECE / 可靠性分箱；这是透明的本地近似，不宣称真实 RLCD。
- **判断在模型、决策在代码**：`policy.py` 真值表 + 风险阈值（普通 0.5 / 敏感 0.65 / 高风险拒答），无自由文本输出可决定动作。
- **校验、回放与结果校准**：`verify.py` 确定性校验与回退链；运行持久化；`replay` 校验守卫 + 读出 + 策略一致；`outcome` 反馈用于观察性校准。
- **本地实现边界**：本地 readout 是离线稀疏特征线性头 + 温度校准（`model.json`，771 条标注路由样本），遵循 Jev 架构契约，但不是 TypeSafe Jev 模型本身，不调用外部模型或 API Key。

## 老师反馈的修复

- **太累赘**：文档只保留 5 篇核心 md，删除冗余研究长文与大量 mermaid；首页不再堆叠旧版 30 秒上手、演示导览、三层重复卡片。
- **重复展示**：主界面 3 个入口各司其职；旧判断台/决策引擎/交付中心不再出现在主导航，收进 `/connect` 的兼容入口。
- **业务范围列表太乱太繁琐**：架构页不再铺 13 个业务包长列表；业务差异仍由配置包/插件承载，主界面只展示当前角色与当前决策流水线。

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

# 重新训练本地校准读出（纯标准库，约 3 秒）
python scripts/train_decision_model.py
```

打开 http://127.0.0.1:8000/ 。默认演示模式；生产环境请按 [docs/02-部署运维.md](docs/02-部署运维.md) 开启登录、密钥与 HTTPS。

## 核心 API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 版本 `4.0.0`、架构 `jev-native`、模型与在线搜索状态 |
| GET | `/api/decision/manifest` | 契约：流水线、问题包、策略、原语、模型指标、边界与来源 |
| POST | `/api/decision/run` | 完整流水线：state → 类型化答案 → 策略 → 只读处理器 → 校验，返回运行 ID |
| POST | `/api/decision/evaluate` | 只跑隔离并行的类型化问题读出，返回 Jev 形状答案 |
| GET | `/api/decision/runs` · `/runs/{id}` | 运行记录列表与单次完整轨迹 |
| POST | `/api/decision/replay/{id}` | 确定性回放守卫 + 读出 + 策略并比对 |
| POST | `/api/decision/outcome` | 记录结果反馈 `good` / `partial` / `bad` |
| GET | `/api/decision/calibration` | 结果反馈汇总与置信度-准确率分箱 |
| POST | `/api/ask` · `/api/engine/decide` · `/api/v3/judge` | 兼容入口：问数、旧引擎、旧判断台 |
| POST | `/mcp` | 只读 MCP：zhiwen_decide / zhiwen_search / zhiwen_ask |

## 验证

- 后端：`python -m pytest -q`（见 [docs/03-测试与验收.md](docs/03-测试与验收.md)）
- 真人验收：`python scripts/human_acceptance.py`（Chrome；axe 无 serious / critical）
- 全链路 E2E：`python scripts/e2e_verify.py`
- 线上 Demo：`http://8.137.203.15/`（`/api/health` 返回 `ok 4.0.0`）

## 文档

| 文档 | 内容 |
|---|---|
| [docs/00-产品总览.md](docs/00-产品总览.md) | 定位、3 个入口、核心能力与交付物 |
| [docs/01-架构设计.md](docs/01-架构设计.md) | Jev 调研与证据分级、4.0 流水线、原语、策略、模型与边界 |
| [docs/02-部署运维.md](docs/02-部署运维.md) | 阿里云 ECS 部署、环境变量、安全、更新与排障 |
| [docs/03-测试与验收.md](docs/03-测试与验收.md) | 测试命令、验收项与结果 |
| [docs/04-版本记录.md](docs/04-版本记录.md) | 4.0.0 变更记录 |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 架构速览 |
| [CHANGELOG.md](CHANGELOG.md) | 版本记录 |

## 边界

- 公开 Demo 为演示模式（`ZHIWEN_AUTH_REQUIRED=0`）；生产部署请开启登录、密钥与 HTTPS。
- 只读边界：不执行交易 / 审批 / 支付 / 下单 / 删除 / 发送等写操作，也不绕过权限。
- 精确计算交给代码：计数、求和、日期与单位换算由 SQL/代码完成，不依赖读出模型做算术。
- 本地 readout 不是 TypeSafe Jev 模型本身，也不宣称完成真实 RLCD 训练；后续可替换为真实模型适配器而不改策略与处理器层。
