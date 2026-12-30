# 智问 ZhiWen 4.0 · 架构速览

> 一句话：**State → Guards → 类型化问题 → 本地校准读出 → 代码策略 → 只读处理器 → 校验回退 → 回放/校准**。

## 1. 决策流水线

```mermaid
flowchart LR
  S[State<br/>query + role/pack] --> G[Guards<br/>代码守卫]
  G -->|命中| R[refuse / clarify]
  G -->|通过| Q[Questions<br/>7 个类型化问题]
  Q --> M[本地校准读出<br/>Choice / Score / Noul]
  M --> P[代码策略<br/>真值表 + 风险阈值]
  P --> H[只读处理器<br/>ask_data / search / documents / clarify / refuse]
  H --> V[Verify<br/>确定性校验 + 回退]
  V --> O[Outcome<br/>运行记录 / 回放 / 反馈校准]
  CFG[配置包 + 文档 + 插件] --> H
```

| 阶段 | 实现 | 说明 |
|---|---|---|
| State | `jev/runtime.py` | 共享输入；支持字符串或对象（`query` / `role_id` / `pack_id`） |
| Guards | `jev/guards.py` | 空输入、违法/越权/交易写操作、他人隐私；信息型制度/流程问题不误拦 |
| Questions | `jev/packs.py` | `intent` Choice、`in_scope` / `needs_data` / `needs_docs` / `needs_web` Noul、`specificity` / `risk` Score |
| Readout | `jev/readout.py` + `model.json` | 稀疏特征线性头 + 温度校准；线程池并行、每题独立 payload；问题 ID 不送读出 |
| Policy | `jev/policy.py` | 代码真值表：风险 `<0.5` 阈值 0.5；`0.5–1.5` 敏感阈值 0.65 + 角色过滤；`≥1.5` 拒答 |
| Handlers | `jev/handlers.py` | 复用既有语义层、多引擎检索与目录；只读、无写操作 |
| Verify | `jev/verify.py` | 问数/检索/文档结果校验；失败按 `ask_data→search→clarify`、`documents→search→clarify` 回退 |
| Outcome | `jev/store.py` | `decision_runs` 持久化、确定性回放、结果反馈与置信度分箱 |

## 2. Jev 调研与证据分级

| 级别 | 来源 | 用于 4.0 的结论 |
|---|---|---|
| 官方披露 | TypeSafe Docs（`docs.typesafe.ai`：System One、Primitives、Confidence、Patterns、Jaggedness）、TypeSafe Blog《Introducing System One Models and Jev》 | 输入 state + 类型化 questions，输出类型化概率而非文本；Choice / Score / Noul / Box；共享 state、问题并行且彼此隔离（问题 ID 不送模型）；直接概率读出；RLCD；判断在模型、决策在代码；阈值随风险分级；数学/计数/日期/字面读取留给代码 |
| 论文方法 | Guo et al. ICML 2017（温度缩放）；Gneiting & Raftery JASA 2007（严格适当评分）；JRSS-B 2007（校准与锐度）；Geifman & El-Yaniv NeurIPS 2017（选择性分类）；arXiv 2609.29429（RLCD 校准决策）；arXiv 2610.21244（System1-Arena） | 用交叉熵 + Brier 作为严格适当评分目标；留出校准集做温度缩放；报告 ECE / 可靠性分箱；低置信度走澄清/拒答 |
| 开源与社区观察 | `jevlaya.cc` Jev Architecture（约 1 万次 API 黑盒推断：共享 state prefill、隔离问题分支、直接读出、稀疏 MoE 推测）；`hezekai.com` Jev Architecture Review（证据分级、级联、生产落地）；GitHub `datawhalechina/jev-cookbook`、`he-jev/laya`、`TianyuCodings/NanoJev`、`TianyuCodings/JevHarness`、`fstandhartinger/jevbench`、`Jev-Engineering/cookbook`、`typesafe-ai/typesafe-public-examples`；掘金 Jev 设计哲学 / Harness 快慢双模型等文章 | 工程上采用共享 state + 隔离问题 + 直接概率读出 + 代码策略；参考 NanoJev / laya 的“小模型 + 类型化头”思路，用透明本地模型落地；不把黑盒观察当作官方实现 |
| 本地实现边界 | `backend/app/jev/*`、`scripts/train_decision_model.py` | 离线特征模型 + 温度校准，771 条标注路由样本；不是 TypeSafe Jev 模型本身，不调用外部模型或 API Key，不宣称真实 RLCD |

## 3. 类型化原语（对齐官方响应形状）

- **Choice**：`{type, choice, confidence, probabilities}`；`confidence = (K · max(p) − 1) / (K − 1)`。
- **Score**：`{type, score, confidence, legend, probabilities}`；`score = Σ i·p_i`；`confidence = max(0, 1 − Σ p_i|i−m| / ((1/n)Σ|i−(n−1)/2|))`。
- **Noul**：`{type, noul}`；`noul` 是陈述为真的概率，没有 confidence 字段。
- **Box**：保留原语，本地 readout 未启用图像定位。

## 4. 模型与校准结果（留出测试集 155 条）

| 读出任务 | 类型 | 准确率 | Brier | ECE | 温度 T |
|---|---|---|---|---|---|
| intent | Choice (5 类) | 93.5% | 0.098 | 0.028 | 1.10 |
| in_scope | Noul | 93.5% | 0.042 | 0.034 | 1.00 |
| needs_data | Noul | 98.7% | 0.011 | 0.020 | 1.60 |
| needs_docs | Noul | 96.1% | 0.029 | 0.034 | 1.85 |
| needs_web | Noul | 100.0% | 0.005 | 0.031 | 2.00 |
| specificity | Score (3 档) | 95.5% | 0.066 | 0.021 | 1.40 |
| risk | Score (3 档) | 96.1% | 0.074 | 0.045 | 0.95 |

数据：771 条（ask_data 208 / search 202 / documents 144 / clarify 112 / refuse 105），train 462 / calib 154 / test 155；对 `risk=1` 稀有类做 3× 损失加权，使 15 条敏感样本全部进入 medium 阈值档。真实指标由 `GET /api/decision/manifest` 返回。

## 5. 主界面与兼容入口

- 主界面 3 个入口：决策台 `/`、运行与校准 `/runs`、架构与接入 `/connect`。
- 兼容入口（`/connect` 底部）：通用搜索 `/search`、智能问数 `/chat`、文档知识库 `/admin/documents`、管理后台 `/admin/overview`、交付中心 `/delivery`、更多工具 `/more`、旧判断台 `/judge`、旧引擎 `/engine`。
- 旧 API `/api/v3/*`、`/api/engine/*` 与 `/api/ask` 保持兼容。

## 6. 部署拓扑

```
Nginx :80 / :443
   ├── /              → frontend/dist（4.0 静态资源）
   ├── /api/*         → uvicorn 127.0.0.1:8000（FastAPI）
   └── /mcp           → FastAPI（只读 MCP）
SQLite data/（配置包、审计、对话、知识文档、decision_runs）
```

阿里云 ECS：Ubuntu 22.04，2C2G，`/opt/zhiwen`，systemd `zhiwen`，Nginx 反向代理。详见 [docs/02-部署运维.md](docs/02-部署运维.md)。

## 7. 关键取舍

- **确定性优先**：守卫、策略、校验、回退都是代码；本地读出只给概率。
- **可离线**：没有模型 Key 也能完成完整决策流水线。
- **可回放**：运行记录保存 state / questions / answers / policy / handler / verify，回放比对一致。
- **业务无关**：业务差异来自配置包、文档与插件；主界面不铺业务包长列表。
- **诚实边界**：本地 readout 与真实 Jev 模型、真实 RLCD 训练区分清楚；观察性反馈不自动重训。
