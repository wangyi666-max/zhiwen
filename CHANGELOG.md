# 更新记录

## [4.0.0] - 2026-12-29

### Jev-native Decision OS 重构

- **后端核心 `backend/app/jev/`**：新增类型化原语（Choice / Score / Noul，官方 confidence 公式）、守卫（空输入 / 违法越权 / 交易写操作 / 他人隐私；信息型制度流程问题不误拦）、7 个路由问题包、本地校准读出（稀疏特征线性头 + 温度缩放）、代码策略（风险分级阈值 0.5 / 0.65 / 拒答）、只读处理器（ask_data / search / documents / clarify / refuse）、确定性校验与回退链、运行持久化 / 回放 / 结果反馈与校准。
- **模型与数据**：`backend/app/jev/data/route_dataset.json`（771 条标注样本，5 类意图）、`backend/app/jev/model.json`、`scripts/train_decision_model.py`（纯标准库可复现训练，留出测试集 intent 93.5% / ECE 0.028，risk 96.1% / ECE 0.045）。
- **新 API**：`GET /api/decision/manifest`、`POST /api/decision/run`、`POST /api/decision/evaluate`、`GET /api/decision/runs`、`GET /api/decision/runs/{id}`、`POST /api/decision/replay/{id}`、`POST /api/decision/outcome`、`GET /api/decision/calibration`；`/api/health` 返回 4.0.0 与 `architecture: jev-native`。
- **新主界面**：只保留 3 个入口——决策台 `/`、运行与校准 `/runs`、架构与接入 `/connect`；新 `DecisionShell` 顶栏与响应式样式，支持桌面与 390×844 移动端。
- **老师反馈修复**：主界面不再堆叠旧版 30 秒上手/演示导览/重复三层卡片；架构页不再铺 13 个业务包长列表；文档保持 5 篇核心 md；旧搜索/问数/判断台/引擎/后台/交付收进 `/connect` 兼容入口。
- **兼容**：旧路由 `/search`、`/chat`、`/judge`、`/engine`、`/delivery`、`/admin/*` 与旧 API `/api/v3/*`、`/api/engine/*`、`/api/ask`、`/mcp` 保持可用。
- **版本与缓存**：`APP_VERSION = 4.0.0`、`frontend/package.json` 4.0.0、PWA 缓存 `zhiwen-v4.0.0`、manifest 与 index 元信息更新。
- **测试**：新增 `backend/tests/test_decision_runtime.py`（12 项：契约、原语公式、隔离并行、守卫覆盖 105/105 且零误拦、策略阈值、五类处理器、敏感查询提阈值与回退、自定义问题/策略、回放、反馈与校准、错误输入 400）；真人验收与 E2E 更新 4.0 页面断言。

### 历史版本

3.0.0（问 → 判 → 办、判断台）、2.14.0（双端体验与 Jev 启发结构化判断）、2.13.0（企业级设计系统）、2.11.0（真人验收）等历史细节已由 4.0 文档替代；需要追溯可查看 Git 历史。
