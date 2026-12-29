# 智问 ZhiWen 3.0 · 架构速览

> 一句话：**问 → 判 → 办**。搜索与问数负责“问”，判断台负责“判”，决策引擎与交付中心负责“办”。

## 1. 三层架构

```mermaid
flowchart LR
  U[用户 / 业务系统 / Agent] --> ASK[问 · 统一入口<br/>通用搜索 / 智能问数]
  U --> JUDGE[判 · 判断台<br/>State + Questions → Noul/Score/Choice]
  U --> ACT[办 · 决策引擎 / 交付中心]
  ASK --> CORE[业务无关引擎<br/>语义层 · 路由 · SQL 护栏 · 多引擎检索]
  JUDGE --> POLICY[代码策略 / 真值表<br/>可测试 · 可审计 · 可复核]
  ACT --> API[decision / results / links]
  ACT --> DELIVER[验收清单 / 一键交付包]
  POLICY --> ACT
  CORE --> ASK
  CORE --> ACT
  CFG[业务配置包 + 插件] --> CORE
```

| 层 | 职责 | 入口 | 核心 API |
|---|---|---|---|
| 问 Ask | 统一搜索、问数、文档知识库 | `/#/search`、`/#/chat` | `/api/search/multi`、`/api/ask` |
| 判 Judge | 结构化判断、证据校验、策略裁决 | `/#/judge` | `/api/v3/judge`、`/api/engine/judge` |
| 办 Act | 决策、链接跳转、交付 | `/#/engine`、`/#/delivery` | `/api/v3/decide`、`/api/engine/decide` |

## 2. 判断台：Jev 架构启发

来自开源 Jev Cookbook 与 TypeSafe Skill 的架构思想，本地离线实现（不调用外部模型、不需要 Key）：

1. **State**：证据，不是结论；只放判断需要的材料。
2. **Questions**：带类型的问题——`noul`（是非概率）、`score`（有序档位）、`choice`（有限选项）。
3. **Answers**：类型化回答 + 概率 / 置信度 + trace，不生成自由文本。
4. **Decisions in code**：判断只是输入；动作由代码里的真值表 / 策略决定。

实现：`backend/app/jev_judge.py`（原语、`checks` 证据校验、词面回退、`apply_policy`）+ `backend/app/v3.py`（3.0 契约与 4 个预设：项目评审 / 方案评审 / 风险分级 / 上线检查）。

## 3. 业务无关引擎

- 语义层确定性解析 + 受控 Text2SQL + SQL 护栏（AST 校验、只读、LIMIT、超时）。
- 9 个可插拔检索引擎并行召回、融合排序、结果带 link / action / trace。
- 13 个业务场景（4 内置 + 9 目录插件）共用同一引擎，差异全部来自配置包与插件。
- 交易 / 审批 / 支付 / 下单等写操作明确拒答。

## 4. 接入方式

REST API、只读 MCP（`/mcp`）、iframe / 嵌入 SDK、深链、配置包与插件。业务系统在上层，调用决策引擎拿结果与链接后自行办理。

## 5. 部署拓扑

```
Nginx :80 / :443
   ├── /              → frontend/dist（3.0 静态资源）
   ├── /api/*         → uvicorn 127.0.0.1:8000（FastAPI）
   └── /mcp           → FastAPI（只读 MCP）
SQLite data/（配置包、审计、对话、知识文档、上传）
```

阿里云 ECS：Ubuntu 22.04，2C2G，`/opt/zhiwen`，systemd `zhiwen`，Nginx 反向代理。详见 [docs/02-部署运维.md](docs/02-部署运维.md)。

## 6. 关键取舍

- **确定性优先**：语义层 + 规则 + 护栏，LLM 只做受控增强。
- **可离线**：没有模型 Key 也能搜索、问数、判断与决策。
- **业务无关**：引擎代码不含行业词汇。
- **可解释 / 可治理**：路由、SQL、判断 trace 全链路可追溯。
- **旧物不保留**：3.0 删除旧归档与旧版本文档，仓库只保留当前版本说明。
