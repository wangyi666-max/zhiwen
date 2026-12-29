# 23 · 在线搜索与 API 接入

> 对应代码：`backend/app/online_search.py`、`backend/app/connections.py`、`backend/app/retrieval_engines.py`、`backend/app/main.py`、`frontend/src/pages/ApiHubPage.tsx`、`frontend/src/pages/SearchPage.tsx`、`frontend/src/pages/EnginesPage.tsx`、`scripts/e2e_verify.py`
> 核心思想：**本地收录是确定性核心，互联网搜索是第 9 个可插拔引擎；API 接入窗口统一管理在线搜索提供方、大模型 API 与业务系统 API；业务系统连接只读，写操作走 Action 网关。**

---

## 1. 为什么升级

2.7.0 的 8 个检索引擎都基于本地收录索引，优点是确定性、可解释、离线可用，但用户提出一个直接的问题：**“为什么是离线版？”** 通用搜索引擎不能只搜本地目录，必须能真正访问互联网，同时把 API/key 放到一个专门窗口里管理，并考虑向南科技后续的外部窗口与业务系统 API 接入。

2.8.0 的整改：

1. **真正联网**：新增第 9 个 `web` 引擎，接入 7 个在线搜索提供方；免 Key 的 Wikipedia、GitHub、DuckDuckGo 默认启用，SearXNG 可自建，Tavily / Brave / Serper 填 API Key 即可用。
2. **不把大模型当搜索来源**：在线搜索走搜索提供方；大模型只做可选的查询改写与结果摘要，以及原有的受控 Text2SQL 与结论润色；未配置大模型时自动回退本地确定性引擎。
3. **专门的 API 接入窗口**：新增 `/#/apis`，集中管理在线搜索提供方、大模型 API、业务系统 API，以及外部窗口 / iframe / OpenAPI / MCP / 嵌入 SDK 五种接入方式。
4. **业务系统 API 连接器**：新增 `connections.py`，支持业务 API 的增删改查、Key 脱敏、只读 GET 测试，并自动进入收录索引与 `api` 引擎，供搜索与问数跳转。
5. **面向向南科技**：外部窗口可独立打开或 iframe 嵌入宿主系统；业务 API 连接器为后续接入公司业务系统预留统一入口；写操作仍走 Action 网关的申请—审批—执行—回滚—审计链路。

---

## 2. 在线搜索提供方

| id | 名称 | 类型 | 默认状态 | 地址 / Key | 说明 |
|---|---|---|---|---|---|
| `wikipedia` | Wikipedia | 免 Key | 默认启用 | `https://zh.wikipedia.org/w/api.php`（可改） | 中英文维基百科搜索，适合人物、机构、概念与背景知识 |
| `github` | GitHub | 免 Key | 默认启用 | `https://api.github.com` | 仓库搜索；可填 Token 提升额度；非 ASCII / 非技术查询自动跳过 |
| `duckduckgo` | DuckDuckGo | 免 Key | 默认启用 | `https://api.duckduckgo.com/` | 即时答案与实体摘要，不是完整网页结果，作为补充来源 |
| `searxng` | SearXNG | 自建 | 需填地址 | 自建实例地址 | 开源自建元搜索，聚合 Google/Bing/Brave/DuckDuckGo 等；需开启 JSON 输出 |
| `tavily` | Tavily | API Key | 需填 Key | `https://api.tavily.com` | 面向 AI 的搜索 API，有免费额度 |
| `brave` | Brave Search | API Key | 需填 Key | `https://api.search.brave.com` | 独立索引的网页搜索 API，有免费档 |
| `serper` | Serper (Google) | API Key | 需填 Key | `https://google.serper.dev` | Google 搜索结果 API，有免费额度 |

- **设置键**：`online_providers`（每个提供方的 `base_url` / `api_key` / `enabled`）、`online_search_enabled`（全局开关）。
- **环境变量**：`ZHIWEN_ONLINE_SEARCH=0` 可关闭在线搜索（pytest 用 `0` 保持确定性，E2E 用 `1` 做真实在线检查）；`GITHUB_TOKEN`、`TAVILY_API_KEY`、`BRAVE_API_KEY`、`SERPER_API_KEY`、`SEARXNG_BASE_URL` 可作为环境变量回退。
- **Key 安全**：Key 只保存在服务端设置中；`/api/connections/overview`、`/api/connections/online/*` 等公开接口只返回 `api_key_set` 与脱敏后的 `api_key_masked`，不返回明文。
- **默认启用逻辑**：免 Key 提供方在地址可用时默认启用；需要 Key 的提供方只有填了 Key 才启用；SearXNG 只有填了地址才启用；也可在 API 接入窗口手动停用。

### 2.1 搜索流程

1. **选择提供方**：`providers` 为空时使用所有已启用且就绪的提供方；传入 `wikipedia,github` 时只跑选中的提供方；未知提供方返回 400。
2. **并发召回**：`ThreadPoolExecutor` 并行调用各提供方，每个提供方独立超时（默认 6 秒），互不阻塞。
3. **结果交错与去重**：按各提供方内部排名交错合并，按链接去重；避免某一个提供方独占前排。
4. **相关性过滤**：用查询 bigram 与标题/摘要做匹配，过滤明显不相关的结果；GitHub 对非 ASCII 或非技术查询跳过，避免把中文医院名硬匹配到代码仓库。
5. **打分**：`score = max(5, 20 - rank * 1.5)`，排名越靠前分越高；融合时再乘以 `web` 引擎权重 1.2。
6. **统计**：返回每个提供方的 `ok`、`count`、`raw_count`、`latency_ms`、`error`，以及总耗时 `took_ms`。

### 2.2 可选的大模型增强

- **查询改写**：`rewrite=1` 时调用已配置的 OpenAI 兼容模型，把用户问题改写成 1–3 条适合搜索引擎的查询；失败自动回退原查询。
- **结果摘要**：`summarize=1` 时把前 6 条结果交给模型写 2–4 句中文摘要，并要求引用来源编号；只使用给定结果，不编造；失败返回空摘要。
- **定位**：大模型不是搜索来源，也不替代本地收录；没有配置大模型时，在线搜索与本地 9 引擎仍可完整运行。

### 2.3 边界

- 免 Key 提供方有速率限制与可用性波动；DuckDuckGo 是即时答案接口，不是完整网页索引；Wikipedia/GitHub 的覆盖范围也有限。
- 需要稳定、完整的网页结果时，建议在 API 接入窗口配置 SearXNG（自建）或 Tavily / Brave / Serper（API Key）。
- 在线搜索只返回标题、摘要与链接，不抓取、不复制第三方页面内容；点击后跳转原站，不保证外站可达。
- 在线结果会参与 `/api/search/multi` 融合，但本地精确实体/指标仍会因多引擎累加与精确匹配加分排在前面；不会因为联网而把“西安市第一医院”这类本地档案挤掉。

---

## 3. 第 9 个检索引擎：`web`

`backend/app/retrieval_engines.py` 的 `ENGINE_DEFS` 新增：

| id | 名称 | 权重 | 负责类型 | 索引条数 | 状态 |
|---|---|---|---:|---|---|
| `web` | 互联网搜索 | 1.2 | `web` | 0（实时） | 在线搜索启用且至少一个提供方就绪时为 `online`，否则 `offline` |

- `GET /api/search/engines` 返回 **9 个引擎**；`web` 引擎带 `providers` 字段，列出已启用且就绪的提供方 id。
- `GET /api/search/multi` 默认并行调用 9 个引擎；`web` 结果以 `kind=web`、`link_type=external`、`action=external` 进入融合，`matched_engines` 包含 `web`，`engine_stats.web` 带提供方统计。
- `GET /api/engine/capabilities` 的 `search_engines` 同步为 9 个；`capabilities` 增加 `online_search` 与 `business_connections`。
- 在线搜索关闭时，`web` 引擎仍出现在引擎列表与架构页，但状态为 `offline`、`entries=0`，不会发起网络请求。

### 3.1 搜索页 `/#/search`

- 引擎 chips 从 8 个变为 **9 个**（融合全部 + 9 个引擎）；`web` chip 显示“实时”，引擎卡显示“实时联网”与已启用提供方。
- 顶栏显示“在线搜索已启用 / 已关闭”状态 pill；hero 文案更新为 9 引擎 + 在线搜索。
- 类型筛选新增“互联网”tab；`web` 结果卡带“互联网”类型徽标、来源提供方 chip、摘要与“打开网页”按钮。
- 在线搜索关闭时，搜索页仍可正常使用本地 8 引擎，不显示在线结果。

### 3.2 检索引擎架构页 `/#/engines`

- 引擎卡从 8 张变为 **9 张**；`web` 卡展示“实时联网”、权重 1.2、负责类型 `web`、已启用提供方与试搜按钮。
- 链路图、实时试搜、数据来源与“如何新增引擎”同步更新；试搜 `web` 引擎会真实调用在线提供方。
- 代码片段与示例查询增加 `web` 引擎。

---

## 4. API 接入窗口 `/#/apis`

`frontend/src/pages/ApiHubPage.tsx` 是 2.8.0 新增的专门窗口，侧栏“API 接入”进入；嵌入模式也支持 `/?embed=1#/apis`。

### 4.1 页面结构

1. **状态条**：在线搜索（已启用/已关闭 + 就绪提供方数）、大模型 API（已配置/未配置 + 模型名）、业务系统 API（连接数/启用数）、外部窗口（当前地址）。
2. **在线搜索提供方**：7 张提供方卡片；每张卡展示类型（免 Key / 自建 / API Key）、状态（就绪 / 待填 Key / 待填地址 / 已停用）、地址、Key 脱敏、启用开关、保存与测试按钮；支持“测试全部”。
3. **大模型 API**：展示 Base URL、模型名、Key 脱敏、模式（auto/local/llm）；提供“测试连接”；说明大模型只用于可选改写/摘要与受控 Text2SQL，未配置时自动回退本地引擎。
4. **业务系统 API**：新增/编辑/删除连接；字段包括名称、Base URL、路径、认证方式（none / bearer / header）、认证头、API Key、描述、标签、启用；支持只读 GET 测试连接；Key 只显示脱敏值。
5. **接入方式**：外部窗口（`/#/apis`）、iframe 嵌入片段、OpenAPI（`/docs`、`/openapi.json`）、只读 MCP（`/mcp`）、嵌入 SDK（`/zhiwen-embed.js` + `/embed-demo.html`）；每张卡提供复制或打开按钮。

### 4.2 业务系统 API 连接器

- 存储键：`business_connections`；每条连接包含 `id`、`name`、`base_url`、`path`、`method=GET`、`auth_type`、`auth_header`、`api_key`、`description`、`tags`、`enabled`。
- 只允许 `http/https` 地址；`auth_type` 只允许 `none / bearer / header`；`api_key` 支持 `__clear__` 清空。
- `test_connection` 只发只读 GET，返回 `ok`、`status_code`、`latency_ms`、`content_type`、`preview`（截断 300 字符）或错误信息。
- 启用的连接自动生成 `kind=api`、`link_type=external`、`action=external` 的收录条目，`pack_id=external`、`scenario=外部业务系统`、`category=业务 API`；`api` 引擎会检索到它们，搜索结果可直接打开业务系统链接。
- **写操作边界**：连接器只做只读 GET 测试与检索跳转；订票、支付、下单、退款、审批、删除/修改数据等写操作仍由 Action 网关处理（申请 → 审批 → 执行 → 回滚 → 审计），不暴露给问数/搜索/MCP。

### 4.3 安全与边界

- Key 只保存在服务端设置中；公开接口只返回 `api_key_set` 与 `api_key_masked`；日志与文档不输出明文 Key。
- 业务连接器目前是全局配置（未按租户隔离）；按租户隔离、审批流、出站白名单/SSRF 防护列为试点项。
- 连接器只支持 GET；不支持任意方法、任意请求体或脚本执行。
- 在线搜索提供方的可用性取决于第三方服务；生产环境建议配置 SearXNG 或商业 API Key，并监控提供方错误率与延迟。

---

## 5. API 清单

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/search/online` | 在线搜索：`q`、`providers`（逗号分隔，可省略）、`limit`、`timeout`、`rewrite`、`summarize` |
| GET | `/api/connections/overview` | API 接入总览：在线搜索、业务连接、大模型设置、接入端点 |
| PUT | `/api/connections/online` | 全局启用/关闭在线搜索：`{enabled}` |
| PUT | `/api/connections/online/{provider_id}` | 保存提供方：`{base_url, api_key, enabled}`；`api_key="__clear__"` 清空 |
| POST | `/api/connections/online/{provider_id}/test` | 测试单个提供方（真实请求，返回条数、延迟、样例） |
| POST | `/api/connections/online/test-all` | 测试所有已配置/可配置提供方 |
| GET | `/api/connections/business` | 业务 API 连接列表与统计（Key 脱敏） |
| POST | `/api/connections/business` | 新增/更新业务 API 连接 |
| DELETE | `/api/connections/business/{cid}` | 删除业务 API 连接 |
| POST | `/api/connections/business/{cid}/test` | 只读 GET 测试业务 API 连接 |
| GET | `/api/search/engines` | 9 个检索引擎（含 `web` 与 `providers`） |
| GET | `/api/search/multi` | 9 引擎融合检索（含 `web` 结果与 `engine_stats.web`） |

`GET /api/engine/capabilities` 增加 `online_search`、`business_connections` 字段；`/api/connections/overview` 的 `endpoints` 给出在线搜索、多引擎检索、引擎列表、MCP、嵌入 SDK 与 API 窗口地址。

---

## 6. 验证

- **后端测试**：`190 passed + 1 skipped`；覆盖率 `88%（8035 statements / 986 missed）`。新增 `tests/test_online_search.py` 9 例（提供方列表与 Key 脱敏、在线搜索关闭、结果交错与去重、在线搜索 API 与 `web` 引擎、业务连接 CRUD 与 `api` 引擎、连接总览与提供方更新）；`tests/test_retrieval_engines.py` 更新为 9 引擎（`web` 离线/条目 0、capabilities 9）。
- **真实联网验证**：本地调用 `online_search.search_web('西安 人工智能')` 约 1.8 秒，Wikipedia 3 条、GitHub 2 条保留；`西安市第一医院` Wikipedia 5 条、GitHub 跳过；`2026年各年级的平均分` Wikipedia 2 条弱相关保留。本地 API `/api/search/online?q=西安 人工智能&limit=4` 返回 4 条、约 1.8 秒；`/api/search/multi?q=西安市第一医院` 返回 21 条且实体第一；`/api/search/multi?q=2026年各年级的平均分` 返回 35 条且指标第一、示例在 web 前。
- **大模型 API**：本地 `data/app.db` 的 OpenAI 兼容配置 `test_connection` 成功（延迟约 20 秒）；本轮未做真实 LLM 改写/摘要与全量基准，`rewrite` / `summarize` 为可选能力，失败自动回退。
- **全链路 E2E**：`383 项全部通过`（隔离临时库 + 真实 HTTP + 无头 Chrome；`ZHIWEN_ONLINE_SEARCH=1`；2.8.1 新增 6 项、2.8.2 新增 5 项 UI 回归）。新增在线搜索 API、连接总览、业务 API 创建/搜索/删除、浏览器在线搜索结果、API 接入窗口 7 个提供方卡与状态条检查；截图新增 `41-online-search.png`、`42-api-hub.png`、`43-online-web-results.png`，E2E 截图共 `43` 张。
- **前端**：`pnpm build` 通过；搜索页 9 张引擎卡、10 个 chips、在线搜索状态 pill；API 接入窗口 7 个提供方卡、状态条与 4 个接入方式卡，无 console error。
- **CI**：推送后 GitHub Actions 后端测试 + 基准 + 前端构建通过。

---

## 7. 边界与后续

- 免 Key 提供方（Wikipedia / GitHub / DuckDuckGo）适合演示与轻量使用，但有速率限制与覆盖范围限制；DuckDuckGo 不是完整网页搜索。
- SearXNG 需要自建实例并开启 JSON 输出；Tavily / Brave / Serper 需要用户自己的 API Key 与额度。
- 在线搜索结果是第三方内容，智问只做检索与跳转，不抓取、不复制、不保证外站可达；生产环境应增加缓存、提供方健康检查与错误率监控。
- 业务 API 连接器目前只读 GET、全局配置；按租户隔离、审批流、出站白名单/SSRF 防护、写操作接入 Action 网关列为试点项。
- 真实 LLM 全量基准、真实达梦/JimuReport/IdP、Firefox/Safari、真实客户数据 50–100 题闭卷、真实业务系统插件化接入仍为外部环境/试点项，未在 2.8.0 伪造结果。
- 后续可在 `web` 引擎内增加更多免费/长期可用提供方（如自建 SearXNG、维基数据、开放学术 API），并把提供方配置做成按租户隔离；前端可增加在线结果摘要与来源筛选。

---

## 8. 复现

```bash
# 后端测试（在线搜索关闭，保持确定性）
cd backend
./.venv/Scripts/python.exe -m pytest tests -q

# 启动后端（默认启用在线搜索）
./.venv/Scripts/python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 在线搜索 API
curl "http://127.0.0.1:8000/api/search/online?q=西安%20人工智能&limit=4"

# 连接总览
curl "http://127.0.0.1:8000/api/connections/overview"

# 全链路 E2E（真实在线检查 + 无头 Chrome）
cd ..
backend/.venv/Scripts/python.exe scripts/e2e_verify.py
```

浏览器入口：`http://127.0.0.1:8000/#/search`（通用搜索）、`http://127.0.0.1:8000/#/engines`（9 引擎架构）、`http://127.0.0.1:8000/#/apis`（API 接入窗口）。

---

## 9. 2.8.1 增补：API 接入窗口 UI 优化

- 大模型未配置时状态条显示“未设置模型”，不再显示默认模型名。
- 移动端顶栏紧凑排列（窄屏自动换行）、隐藏状态 pill、显示角色选择；API 接入窗口在 390px 下无横向溢出。
- 验收：后端 183 passed + 1 skipped、覆盖率 88%（7940/965）；E2E 378 项全部通过；截图 43 张刷新。

---

## 10. 2.8.2 增补：API 接入窗口与配置完善

- `.env.example` 补齐在线搜索、CORS、插件目录、SSO Cookie/管理员角色；新增 [24-配置与运维手册](24-配置与运维手册.md)。
- API 接入窗口移动端无横向溢出；大模型未配置时显示“未设置模型”；在线搜索测试超时放宽到 60/120 秒。
- 验收：后端 186 passed + 1 skipped、覆盖率 88%（7983/976）；E2E 383 项全部通过；截图 43 张刷新。

---

## 11. 2.8.3 增补：企业级安全与多租户

- 在线搜索提供方配置/开关、业务 API 连接器按租户隔离（默认租户兼容全局键）。
- 业务 API 连接器 SSRF 防护：默认拦截 localhost/RFC1918/链路本地/CGNAT/IPv6 回环与 ULA；重定向逐跳校验；`ZHIWEN_CONNECTOR_ALLOW_PRIVATE` / `ZHIWEN_CONNECTOR_ALLOW_HOSTS` 显式放行。
- 新增 `X-Request-ID`；Dockerfile/docker-compose/备份脚本/企业级交付检查清单。
- 验收：后端 190 passed + 1 skipped、覆盖率 88%（8035/986）；E2E 383 项全部通过；截图 43 张刷新。

---

## 12. 2.9.0 增补：文档知识库与搜索运营 API

- 新增文档知识库 API：`GET/POST /api/documents`、`GET/DELETE /api/documents/{id}`；支持 TXT/MD/HTML/CSV/JSON/DOCX/PDF 上传与粘贴文本，自动切片进入收录索引，按租户隔离。
- 新增搜索运营 API：`POST /api/search/click`、`GET /api/search/analytics`、`GET/POST/DELETE /api/search/synonyms`、`GET/POST/DELETE /api/search/extras`、`GET/POST/DELETE /api/search/pins`。
- 搜索页与 API 接入窗口保持独立：在线搜索提供方仍由 `/#/apis` 管理；文档知识库与搜索运营由 `/#/admin/documents`、`/#/admin/searchops` 管理。
- 验收：后端 199 passed + 1 skipped、覆盖率 88%（8640/1030）；E2E 417 项全部通过；截图新增 `44-document-search.png`、`45-document-viewer.png`、`46-search-ops.png`、`47-admin-documents.png`，共 47 张；详见 [26-文档知识库与搜索运营](26-文档知识库与搜索运营.md)。
