# 智问 ZhiWen · 整体架构说明（给汇报与评审看）

> 一句话：**智问是一个业务无关的「搜索 + 问数 + 分析」引擎，外面套一个独立管理后台；行业差异全部放在业务配置包里，换包即换业务。**
>
> 当前共 **13 个业务场景**：内置 4 个业务包（**交通监管、零售经营、设备维保、政务服务热线**）+ 9 个目录插件（**能源园区、医疗门诊、教育校园、文旅景区、农业种植、物流配送、社区物业、餐饮连锁、直播电商**）。13 个场景共用同一套引擎、同一套后台、同一套评测与权限体系，160 题闭卷基准全部 100%。

---

## 1. 先用大白话说清楚

智问不是某一个行业的 BI 报表，也不是交易系统。它做三件事：

1. **搜**：输入一句话，同时检索指标、实体（企业/车辆/门店/商品/设备/区县/工单）、知识文档、业务接口、功能入口和 FAQ。
2. **问**：用中文问数据，引擎按配置好的指标口径编译 SQL、校验护栏、只读执行，返回图表 + 结论 + 可核对的 SQL + 溯源。
3. **管**：在独立后台里配置指标、维度、术语、示例、API、FAQ、路由、角色、实体、知识、功能入口；支持导入导出、校验、快照、回滚、评测、审计、能力缺口闭环。

**它不做什么**：订票、支付、下单、退款、审批、删除/修改数据等交易或写操作，一律明确拒答；确需写操作时走独立的 **Action 网关**（申请 → 管理员审批 → 执行 → 回滚 → 审计），不混入问数、搜索或 MCP。

---

## 2. 一张总架构图

```mermaid
flowchart TB
  subgraph Access["① 接入与交互层"]
    A1["智能搜索工作台 /chat"]
    A2["场景中心 /scenarios（13 场景）"]
    A3["管理后台 /admin（18 模块）"]
    A4["示例宿主：监管大屏 / 子模块"]
    A5["企业嵌入 SDK + iframe + postMessage"]
    A6["开放 REST API /api/ask /api/search"]
    A7["只读 MCP /mcp（HTTP / SSE / stdio）"]
    A8["写操作 Action 网关 /actions"]
    A9["文档知识库 /doc/:id · 搜索运营 /admin/searchops"]
    A10["极简首页 /search · 语音搜索 · PWA 安装"]
    A11["更多功能 /more · 交付中心 /delivery"]
  end

  subgraph Dialog["② 对话与综合搜索层（确定性规则）"]
    D1["闲聊 / 能力卡 / 澄清 / 拒答"]
    D2["复合问题拆解 / 指代与上下文 / 归因分析"]
    D3["实体 / 知识 / 功能 / API / FAQ 多源检索"]
    D4["搜索 / 交易边界"]
  end

  subgraph Engine["③ 问数引擎（业务无关核心）"]
    E1["语义解析 planner"]
    E2["决策路由 retrieval"]
    E3["执行：语义层 SQL / 受控 Text2SQL / API / 示例 / FAQ"]
    E4["SQL 护栏 sql_guard"]
    E5["结果增强：图表 / 结论 / 追问 / 脱敏"]
  end

  subgraph Config["④ 业务配置包 + 插件 + 数据源"]
    C1["指标 / 维度 / 术语 / 示例 / API / FAQ"]
    C2["路由 / 角色行级列级 / 实体 / 知识 / 功能入口"]
    C3["数据源：SQLite / PostgreSQL / MySQL / 达梦方言"]
    C4["插件平台：4 内置 + 9 目录插件 + 后台安装 + CSV/JSON 数据接入"]
  end

  subgraph Gov["⑤ 治理与运营"]
    G1["配置包导入导出 / 校验 / 快照 / 回滚"]
    G2["审计 / 反馈 / 纠正 SQL / 能力缺口"]
    G3["效果评测 / 搜索评测 / 报告导出"]
    G4["SSO / 多租户 / 嵌入令牌 / MCP OAuth / 模型设置"]
  end

  Access --> Dialog --> Engine --> Config
  Engine --> Gov
  Gov --> Config
```

**五条回答路径**：语义层指标查询（确定性 SQL 编译）、受控 Text2SQL（LLM + 护栏 + 自修复 + 回退）、业务 API 工具（含深链）、示例复用、知识问答；低置信度澄清，超范围拒答并记录能力缺口。

---

## 3. 六个层次分别是什么

| 层 | 负责什么 | 关键代码 |
|---|---|---|
| ① 接入与交互 | 工作台、管理后台、示例宿主、嵌入 SDK、REST API、MCP、Action 页 | `frontend/src/`、`backend/app/main.py`、`embed.py`、`mcp.py`、`actions.py` |
| ② 对话与综合搜索 | 闲聊/能力卡、复合拆解、指代、归因、多源检索、交易边界 | `conversation.py`、`retrieval.py`、`insights.py` |
| ③ 问数引擎 | 语义解析、路由、SQL 编译、受控 Text2SQL、护栏、结论/图表 | `planner.py`、`engine.py`、`llm.py`、`sql_guard.py` |
| ④ 业务配置包 + 插件 | 指标、维度、术语、示例、API、FAQ、路由、角色、实体、知识、功能入口；插件发现/安装/启停/卸载、通用子模块、数据接入 | `pack.py`、`plugins.py`、`submodules.py`、`ingest.py`、`demo_pack.py`、`retail_pack.py`、`maintenance_pack.py`、`gov_pack.py`、`plugins/*/` |
| ⑤ 数据源 | SQLite 演示库、PostgreSQL/MySQL、达梦方言适配、真实 HTTP 业务 API | `datasources.py`、`seed_*.py`、`demo_apis.py` |
| ⑥ 治理与运营 | 配置包生命周期、评测、审计、反馈、缺口、SSO、多租户、嵌入令牌、MCP OAuth | `appdb.py`、`evaluation.py`、`auth.py`、`tenant.py`、`mcp_oauth.py`、`embed.py` |

---

## 4. 一次提问的完整链路

```mermaid
sequenceDiagram
  participant U as 用户
  participant UI as 工作台 / API / 嵌入
  participant D as 对话与搜索层
  participant E as 问数引擎
  participant P as 业务配置包
  participant DB as 只读数据源
  participant G as 治理与审计

  U->>UI: 中文问题 + 角色 + 会话
  UI->>D: /api/ask 或 /api/search
  D->>D: 交易边界检查 / 闲聊 / 复合拆解 / 指代 / 归因
  D->>E: 单问题进入引擎
  E->>P: 读取指标、维度、术语、示例、路由、角色
  E->>E: 解析 → 候选打分 → 路由裁决
  E->>DB: 语义层 SQL（护栏校验后只读执行）
  E->>E: 图表 / 结论 / 追问 / 脱敏
  E->>G: 写审计、消息、缺口、评测
  G-->>UI: 结果块 + SQL + 溯源
  UI-->>U: 图表 / 表格 / 结论 / 可核对 SQL
```

**关键点**：模型只做「理解与表达」的受控增强；口径与计算由配置包和确定性编译器负责。没有配置大模型时，本地确定性引擎可以完整运行；配置 OpenAI 兼容模型后，低置信度问题才交给受控 Text2SQL，失败自动回退。

---

## 5. 13 个业务场景（4 内置 + 9 目录插件，同一引擎）

| # | 业务包 | 场景 | 数据源 | 指标 | 维度 | API | 角色 | 基准 |
|---|---|---|---|---:|---:|---:|---:|---|
| 1 | `pack-demo` 陕西省两客一危一重安全监测 | 交通监管 | `demo_transport.db`：6 表、1,500 车、60 企业、52,553 条报警 | 24 | 15 | 4 | 4 | 35/35 |
| 2 | `pack-retail` 零售经营分析 | 零售 | `demo_retail.db`：3 表、12 门店、30 商品、约 3 万条销售明细 | 10 | 7 | 2 | 3 | 13/13 |
| 3 | `pack-maintenance` 设备维保分析 | 制造业 | `demo_maintenance.db`：3 表、4 车间、24 台设备、约 1,400 条维修工单 | 12 | 8 | 2 | 3 | 15/15 |
| 4 | `pack-gov` 政务服务热线分析 | 政务 | `demo_gov.db`：3 表、10 区县、10 部门、约 3,000 条热线工单 | 12 | 8 | 2 | 3 | 16/16 |
| 5 | `pack-energy` 能源园区能耗分析 | 能源 | `plugins/energy/data`：4 园区、276 条月度能耗 | 8 | 4 | 2 | 3 | 9/9 |
| 6 | `pack-healthcare` 医疗门诊分析 | 医疗健康 | `plugins/healthcare/data`：5 医院、10 科室、1,150 条月度就诊 | 8 | 5 | 2 | 3 | 9/9 |
| 7 | `pack-education` 教育校园分析 | 教育校园 | `plugins/education/data`：5 学校、12 班级、6 科目、1,656 条月度考试 | 8 | 5 | 2 | 3 | 9/9 |
| 8 | `pack-tourism` 文旅景区分析 | 文旅景区 | `plugins/tourism/data`：6 景区、414 条月度客流 | 8 | 4 | 2 | 3 | 9/9 |
| 9 | `pack-agriculture` 农业种植分析 | 农业种植 | `plugins/agriculture/data`：5 农场、12 地块、6 作物、276 条月度种植 | 8 | 5 | 2 | 3 | 9/9 |
| 10 | `pack-logistics` 物流配送分析 | 物流配送 | `plugins/logistics/data`：6 网点、12 线路、276 条月度运单 | 8 | 5 | 2 | 3 | 9/9 |
| 11 | `pack-community` 社区物业分析 | 社区物业 | `plugins/community/data`：6 小区、12 栋楼、276 条月度物业记录 | 9 | 4 | 2 | 3 | 9/9 |
| 12 | `pack-restaurant` 餐饮连锁分析 | 餐饮连锁 | `plugins/restaurant/data`：8 门店、12 菜品、2,208 条月度销售 | 8 | 5 | 2 | 3 | 9/9 |
| 13 | `pack-ecommerce` 直播电商分析 | 直播电商 | `plugins/ecommerce/data`：6 主播、12 商品、1,656 条月度直播 | 8 | 5 | 2 | 3 | 9/9 |

另有 **搜索/边界基准 16 题**（实体、知识、功能、跨包、角色过滤、交易拒答、API、新业务包），13 个业务场景合计 **160 题闭卷基准全部 100%**（4 个内置 79 题 + 9 个目录插件 81 题）。

**每个包都验证了同一组能力**：指标问答、维度分组、TopN、时间趋势、业务术语、业务 API、FAQ、实体检索、行级权限、归因分析、指代追问、复合问题、跨业务频道建议。新增行业不需要改引擎代码，只需要新增一个配置包和数据源，或放入一个目录插件。

---

## 6. 为什么说「换包即换业务」

业务配置包是一个可导入导出的 JSON，包含：

- **指标**：名称、别名、口径说明、SQL 表达式、基表、格式、单位
- **维度**：字段引用、取值字典、取值别名、实体/分类类型
- **术语与规则**：业务术语 → 筛选条件 / 时间口径（如「两客一危」「大单」「大修」「紧急工单」）
- **示例问答**：已验证的 Q→SQL，用于示例复用与 LLM few-shot
- **业务 API 工具**：名称、关键词、参数、返回字段、深链模板
- **知识文档 / FAQ**：口径解释、业务概念、政策依据
- **实体 / 功能入口**：企业/车辆/门店/商品/设备/区县/工单等实体卡；宿主系统功能导航
- **路由与角色权限**：阈值、权重、硬规则；行级规则、列级脱敏
- **首页文案与示例**：`home_title` / `home_subtitle` / `home_hint` / `home_examples`

**新增一个行业的 5 步**：

1. 准备只读数据源（SQLite 文件或 PostgreSQL/MySQL 连接）。
2. 在管理后台「业务配置包」里新建/导入配置包，配置指标、维度、术语、示例、API、FAQ、路由、角色。
3. 在「数据字典」里补表/字段注释，在「角色权限」里配行级/列级规则。
4. 在「效果评测」里导入 10–50 道闭卷题，跑执行准确率与路由准确率。
5. 在顶部业务频道切换即可使用；需要嵌入宿主时用 `zhiwen-embed.js` 或 REST API / MCP 接入。

> 现有四个内置包就是按这个流程接入的；设备维保、政务热线是 2.3.0 新增的第三、第四个内置包；2.4.0 把接入方式插件化；2.5.0 进一步新增场景中心与 8 个生活/行业目录插件（医疗、教育、文旅、农业、物流、物业、餐饮、直播电商），目录插件共 9 个、业务场景共 13 个，都不需要改引擎代码。

---

## 6A. 插件化与通用子模块（2.4.0）

```mermaid
flowchart LR
  A["plugins/&lt;id&gt;/plugin.json"] --> B["plugins.bootstrap 自动发现"]
  C["POST /api/plugins/install"] --> D["声明式插件安装"]
  E["POST /api/datasources/ingest"] --> F["CSV/JSON 自动建表 + 自动配置包"]
  B --> G["插件注册表 + 配置包 + 数据源"]
  D --> G
  F --> G
  G --> H["通用子模块注册表 entity / iframe / external"]
  G --> I["问数 / 搜索 / 对话引擎"]
  H --> J["/submodules 子模块中心 + /sub/{submodule}/{id} 通用详情页"]
```

- **目录插件**：`plugins/` 下现有 9 个完整示例（`plugin.json` + `pack.json` + `data/*.csv` + `benchmark.json`）：能源、医疗、教育、文旅、农业、物流、物业、餐饮、直播电商；启动自动发现并注册，不改引擎代码。
- **场景中心**：`/scenarios` 与 `/api/scenarios` 统一展示 13 个场景的分类、插件来源、指标/维度、子模块、闭卷基准与示例问题直达；支持分类筛选与一键切换。
- **后台安装**：管理后台 → 插件与子模块 → 安装声明式插件；支持启停、卸载、重载；内置插件不可卸载。
- **通用子模块**：配置包 `routing.submodules` 或 `routing.entities` 自动派生；`entity` 渲染档案字段 + 关联表，`iframe`/`external` 渲染嵌入页或外链。
- **数据接入**：管理后台 → 数据接入，上传 CSV/JSON 自动生成指标、维度、实体、子模块与配置包，可继续编辑。
- **安全边界**：声明式安装不执行代码；`entry` Python 入口仅支持本地 `plugins/` 目录；声明式 API SQL 走 SQL 护栏；路径不得越出插件目录。

详见 [docs/archive/19-插件化与通用接入.md](docs/archive/19-插件化与通用接入.md)。

---

## 7. 代码目录地图

```text
zhiwen/
├─ backend/
│  ├─ app/
│  │  ├─ main.py             FastAPI 入口、REST API、静态资源、中间件
│  │  ├─ engine.py           问数主流程（对话→解析→路由→执行→增强→审计）
│  │  ├─ conversation.py     闲聊/复合/指代/归因/交易边界
│  │  ├─ planner.py          语义解析与 SQL 编译
│  │  ├─ retrieval.py        候选生成与路由打分
│  │  ├─ sql_guard.py        AST 护栏与只读执行
│  │  ├─ llm.py              OpenAI 兼容模型与受控 Text2SQL
│  │  ├─ pack.py             配置包读写、校验、快照、回滚、租户克隆
│  │  ├─ plugins.py          插件注册表、目录发现、声明式安装/启停/卸载、seed/API handler
│  │  ├─ submodules.py       通用子模块注册表与实体详情运行时
│  │  ├─ ingest.py           CSV/JSON 数据接入、自动建表与配置包生成
│  │  ├─ demo_pack.py        交通业务包
│  │  ├─ retail_pack.py      零售业务包
│  │  ├─ maintenance_pack.py 设备维保业务包
│  │  ├─ gov_pack.py         政务服务热线业务包
│  │  ├─ seed_demo.py / seed_retail.py / seed_maintenance.py / seed_gov.py
│  │  ├─ datasources.py      数据源注册与 introspection
│  │  ├─ demo_apis.py        演示用 mock 业务 API 适配器
│  │  ├─ auth.py             OIDC / SAML SSO 与会话
│  │  ├─ tenant.py           多租户上下文
│  │  ├─ actions.py          写操作 Action 网关
│  │  ├─ mcp.py / mcp_oauth.py  只读 MCP 与 OAuth
│  │  ├─ embed.py            嵌入令牌
│  │  ├─ evaluation.py       基准评测与搜索评测
│  │  ├─ online_search.py    在线搜索提供方（Wikipedia/GitHub/DuckDuckGo/SearXNG/Tavily/Brave/Serper）
│  │  ├─ connections.py      业务系统 API 连接器（只读 GET）
│  │  └─ report.py           Markdown 报告导出
│  └─ tests/                 209 个 pytest 用例（208 passed + 1 skipped；含真实 PostgreSQL/MySQL 条件用例）
├─ frontend/
│  ├─ src/pages/             工作台 / 大屏 / 后台 / 子模块 / 架构 / Action / JimuReport
│  ├─ src/admin/             后台配置与运营模块
│  └─ public/                zhiwen-embed.js、embed-demo.html
├─ plugins/                  目录插件（9 个：energy / healthcare / education / tourism / agriculture / logistics / community / restaurant / ecommerce）
├─ scripts/                  启动/重置、E2E、压测、mock OIDC/SAML/JimuReport、MCP stdio
├─ docs/                     00–26 文档 + 30 张历史截图 + 47 张 E2E 截图
├─ data/                     运行时数据库（*.db 不入库）
└─ .github/                  CI、Issue/PR 模板
```

---

## 8. 部署与集成方式

| 方式 | 适用场景 | 入口 |
|---|---|---|
| 单服务部署 | Demo / 试点：FastAPI 同时托管 API 与前端构建产物 | `uvicorn app.main:app --host 127.0.0.1 --port 8000` |
| REST API | IM、门户、第三方系统、Agent 调用 | `POST /api/ask`、`POST /api/search` |
| 嵌入 SDK / iframe | 宿主系统内嵌工作台，支持角色/业务包/跳转/结果回调 | `/zhiwen-embed.js`、`/embed-demo.html` |
| 只读 MCP | 外部 AI 客户端读取搜索、问数、指标、配置包元信息 | `/mcp`、`/mcp/sse`、`scripts/mcp_stdio.py` |
| Action 网关 | 需要写操作时，独立申请/审批/执行/回滚/审计 | `/actions`、`/api/actions*` |
| JimuReport 并排 | 报表/大屏呈现层，独立 iframe 并排，不修改其源码 | `/jimu`、`/api/integrations/jimu` |

**生产建议**：HTTPS + 反向代理、`ZHIWEN_AUTH_REQUIRED=1` 接企业 IdP、`ZHIWEN_EMBED_SECRET` 开启嵌入签名令牌、`ZHIWEN_MCP_REQUIRE_AUTH=1` 开启 MCP OAuth、PostgreSQL/MySQL 替换 SQLite、连接池与缓存、日志/监控/备份。

---

## 9. 安全与权限

- **SQL 护栏**：sqlglot AST 校验，只允许单条 SELECT、表白名单、禁止 DDL/DML、自动 LIMIT、只读连接、超时中断。
- **权限**：行级规则在 SQL 编译阶段注入；列级脱敏；API 与实体检索归属校验；未知角色严格拒绝。
- **交易边界**：订票、支付、下单、退款、审批、删除/修改数据等明确拒答，所有 `force` 模式不可绕过。
- **SSO**：OIDC Authorization Code + PKCE + JWKS/ID Token 校验；SAML 2.0 SP 签名断言校验；HMAC 会话 Cookie；SSO 角色不可由请求体提权。
- **多租户**：`X-Tenant-Id` / 会话 / 嵌入令牌 / MCP token 租户上下文；配置包、会话、审计、缺口、评测、Action 全隔离；新租户自动克隆全部内置包与目录插件包（13 个场景）。
- **嵌入**：HMAC-SHA256 签名令牌；生产模式必须携带有效 token；postMessage origin 校验与 ready 前队列。
- **审计**：问题、路径、SQL、角色、耗时、候选得分、结果块、上下文全量落库；反馈与纠正 SQL 回流。

---

## 10. 当前完成度与边界

**已完成并验证**：多引擎通用搜索（9 个可插拔检索引擎 + 4,337 条基础收录 + 文档知识库 + 36 个外部来源 + 7 个在线搜索提供方，结果直达档案/问数/文档/外链）、`/#/engines` 检索引擎架构页、`/#/apis` API 接入窗口、业务系统 API 连接器、13 个业务场景（4 内置 + 9 目录插件）、场景中心、插件安装/启停/卸载/重载、通用子模块运行时与子模块中心、CSV/JSON 数据接入自动建模、文档知识库、搜索运营中心、综合搜索/对话层、五条回答路径、管理后台 18 模块、配置包生命周期、评测体系（160 题场景基准 + 搜索 16 题）、嵌入 SDK/令牌/跨域 iframe、SSO OIDC/SAML、多租户、MCP OAuth/SSE/stdio、Action 网关、真实 PostgreSQL/MariaDB、真实 HTTP 业务 API、JimuReport 并排（模拟报表服务）、200 请求/20 并发压测、390×844 移动端、Chrome/Edge E2E（417 项全部通过）。

**仍需外部环境或试点数据**：真实达梦数据库实例与 `dmPython` 驱动；真实 JimuReport Java/MySQL 部署；真实企业 IdP（Keycloak/ADFS/Azure AD）；Firefox/Safari 回归；生产 HTTPS/限流/日志平台；真实客户数据与 50–100 题闭卷评测；真实 LLM 全量基准（当前真实 LLM 已通过连接、受控 Text2SQL、交易拒答 E2E）。

---

## 11. 汇报时三句话怎么讲

1. **能跑**：多引擎通用搜索（含互联网搜索）+ 文档知识库 + 13 个业务场景（4 内置 + 9 目录插件）、160 题闭卷基准全部 100%，全链路 E2E 417 项全部通过（真实 LLM 另测）。
2. **能管**：独立后台管配置、权限、评测、审计、缺口闭环；插件可安装/启停/卸载，配置包可导入导出、快照回滚。
3. **能复制**：引擎不懂业务，换配置包、放插件或上传 CSV/JSON 就换行业；可嵌入宿主、开放 API、只读 MCP，写操作走独立 Action 网关。

---

## 12. 相关文档

- [docs/archive/18-系统全景与汇报指南.md](docs/archive/18-系统全景与汇报指南.md)：当前效果、完成度、缺口清单、汇报脚本与 Q&A
- [docs/archive/17-功能全景、模块化与全链路验收.md](docs/archive/17-功能全景、模块化与全链路验收.md)：功能全景与验收证据
- [docs/04-总体架构设计.md](docs/04-总体架构设计.md)：更详细的分层架构与部署设计
- [docs/archive/06-管理后台与业务配置包规范.md](docs/archive/06-管理后台与业务配置包规范.md)：配置包 JSON 规范与编写指南
- [docs/archive/07-数据模型与API设计.md](docs/archive/07-数据模型与API设计.md)：数据模型与 REST API 清单
- [docs/archive/09-评测与验收方案.md](docs/archive/09-评测与验收方案.md)：基准、E2E 与现场闭卷评测流程
- [docs/archive/19-插件化与通用接入.md](docs/archive/19-插件化与通用接入.md)：插件清单、目录插件、通用子模块与数据接入
- [docs/archive/20-同行竞品深研与能力对标.md](docs/archive/20-同行竞品深研与能力对标.md)：同行竞品研究、能力对标与后续路线
- [docs/archive/21-通用搜索与收录跳转.md](docs/archive/21-通用搜索与收录跳转.md)：通用搜索首页、4,337 条基础收录 + 文档知识库与结果直达链接
- [docs/archive/26-文档知识库与搜索运营.md](docs/archive/26-文档知识库与搜索运营.md)：文档上传/切片/全文检索/原文高亮、搜索分析/零结果词/同义词/自定义收录/置顶/索引管理
- [docs/archive/22-多引擎检索架构.md](docs/archive/22-多引擎检索架构.md)：9 个可插拔检索引擎、融合排序、`/#/engines` 架构页与 36 个外部来源
- [docs/archive/23-在线搜索与API接入.md](docs/archive/23-在线搜索与API接入.md)：7 个在线搜索提供方、`/#/apis` API 接入窗口、业务系统 API 连接器与外部窗口/iframe/OpenAPI/MCP/嵌入 SDK


---

## 13. 2.6.0 架构增补：通用搜索与收录跳转

- **前端入口**：`/#/search` 为通用搜索首页（非嵌入模式默认首页）；`/#/chat` 保留为智能搜索工作台；`SearchPage.tsx` 提供大搜索框、热门搜索、搜索建议、13 场景入口、外部收录与接入方式。
- **收录层**：`backend/app/catalog.py` 从 13 个配置包/插件构建 4,319 条索引（场景/指标/维度/实体值/知识/FAQ/接口/功能/子模块/示例/外部来源），支持中文分词、加权排序、类型/场景筛选与角色行级过滤。
- **检索 API**：`GET /api/catalog`、`GET /api/catalog/entries`、`POST /api/catalog/reindex`、`GET /api/search/universal`、`GET /api/search/suggest`；`/api/engine/capabilities` 增加 `catalog` 与「通用搜索」系统入口。
- **结果直达**：每条结果带 `link`、`link_type`、`action`、`pack_id`、`question`；`App.tsx` 的 `openSearchResult` 按动作切换配置包并跳转档案、问数、场景或外链。
- **缓存与失效**：索引按租户+角色缓存；插件安装/启停/卸载/重载、配置包导入/恢复、CRUD `_touch`、数据接入后自动失效重建。
- **验收**：后端 168 passed + 1 skipped、覆盖率 88%（7203/859）；E2E 349 项全部通过；截图 37 张；真实 LLM 连接与两题受控 Text2SQL 实测通过。


---

## 14. 2.7.0 架构增补：多引擎检索架构

- **检索层**：`backend/app/retrieval_engines.py` 注册 8 个可插拔引擎：关键词检索（1.0）、语义相似度（0.8）、指标/维度/问法（1.1）、实体档案（1.1）、知识与问答（1.0）、业务接口（1.0）、功能与场景（0.9）、外部收录（0.7）。
- **融合层**：`GET /api/search/multi` 并行召回后按 `Σ(engine_score × weight)` 融合排序，返回 `matched_engines`、`engine_scores`、`groups`、`engine_stats`；实体精确名称额外 +30，语义引擎使用本地字符 2-gram TF 余弦（阈值 12）。
- **API**：`GET /api/search/engines` 返回引擎清单；`/api/engine/capabilities` 增加 `search_engines`；保留 `/api/search/universal` 兼容旧调用。
- **前端**：`SearchPage.tsx` 增加引擎 chips、8 张引擎卡、结果 `matched_engines` 徽标与单引擎提示条；新增 `EnginesPage.tsx` 与 `/#/engines` 架构页（5 步链路、引擎清单、实时试搜、数据来源、新增引擎步骤）。
- **数据**：外部来源扩到 36 个，收录总数 4,337 条；外部来源仍为人工整理目录，不抓取第三方页面。
- **UI**：主色改为 `#1a73e8`，白底、蓝色链接、细分隔线、少阴影；去掉紫色渐变与渐变文字。
- **验收**：后端 174 passed + 1 skipped、覆盖率 88%（7367/872）；E2E 359 项全部通过；截图 40 张。

---

## 15. 2.8.0 架构增补：在线搜索与 API 接入

- **在线搜索层**：`backend/app/online_search.py` 提供 7 个在线搜索提供方：Wikipedia、GitHub、DuckDuckGo（免 Key 默认启用）、SearXNG（自建）、Tavily、Brave、Serper（API Key）；并发召回、结果交错、链接去重、bigram 相关性过滤；`ZHIWEN_ONLINE_SEARCH=0` 可关闭。
- **第 9 个引擎**：`retrieval_engines.py` 注册 `web` 引擎（权重 1.2，负责 `web` 类型）；`/api/search/multi` 融合在线结果，`/api/search/engines` 返回 9 个引擎与 `providers`。
- **API 接入窗口**：`frontend/src/pages/ApiHubPage.tsx` 与 `/#/apis`；管理 7 个在线搜索提供方、大模型 API、业务系统 API 连接器、外部窗口/iframe/OpenAPI/MCP/嵌入 SDK；Key 只保存在服务端并脱敏返回。
- **业务 API 连接器**：`backend/app/connections.py` 支持增删改查、只读 GET 测试；启用的连接自动进入 `api` 引擎与收录索引；写操作仍走 Action 网关。
- **验收**：后端 183 passed + 1 skipped、覆盖率 88%（7940 statements / 965 missed）；E2E 372 项全部通过；截图 43 张（新增 `41-online-search.png`、`42-api-hub.png`、`43-online-web-results.png`）。

---

## 16. 2.8.1 架构增补：UI/UX 走查与移动端优化

- **前端布局**：`App.tsx` 路由切换重置 `.page` / `.chat-scroll` 滚动；顶栏 `<=860px` 自动换行、隐藏面包屑/状态 pill，新增移动端角色选择（SSO 锁定角色名）；侧栏 64px 图标居中；`ChatPage.tsx` 空会话滚动回顶部；`SearchPage.tsx` 9 引擎卡 3×3、热门搜索骨架、结果标签去重；`ApiHubPage.tsx` 未配置模型显示“未设置模型”。
- **后端**：`online_search.py` 结果标签去重并过滤空值。
- **验收**：后端 183 passed + 1 skipped、覆盖率 88%（7940/965）；E2E 378 项全部通过（新增 6 项 UI 回归）；截图 43 张刷新。

---

## 17. 2.8.2 架构增补：全站 UI、配置与系统优化

- **UI**：写操作网关/JimuReport 表格统一 `data-table`；移动端管理后台子导航横向滚动、内容区拉伸；修复运营概览统计卡、场景中心卡片、方案架构 7 步链路/双栏在 390px 下的横向溢出；移动端卡片标题/子模块 hero 换行；侧栏“报表并排”单行；统一剩余 indigo 强调色为品牌蓝；补充焦点环、减少动效、Toast/Modal ARIA 与关键按钮 `aria-label`；新增 React ErrorBoundary。
- **配置**：`.env.example` 补齐在线搜索、CORS、插件目录、SSO Cookie/管理员角色；新增 `docs/24-配置与运维手册.md`；`config.py` 安全解析环境变量、`APP_VERSION=2.8.2`、`ZHIWEN_CORS_ORIGINS`。
- **系统**：`main.py` 选择性 GZip（跳过 `/mcp/sse`）、静态资源 immutable 缓存、HTML no-cache、安全响应头、可配置 CORS 凭据策略；`/api/health` 增加 `version` 与 `online_search` 状态；前端 API 客户端增加超时与中文断网/超时错误。
- **验收**：后端 186 passed + 1 skipped、覆盖率 88%（7983/976）；E2E 383 项全部通过（新增 5 项 UI 回归）；截图 43 张刷新；前端 `pnpm build` 通过。

---

## 18. 2.8.3 架构增补：企业级交付加固

- **接口契约**：前端 108 个 API 调用与后端 132 条路由逐项核对，无缺失接口。
- **SSRF 防护**：`connections.py` 默认拦截 localhost、RFC1918、链路本地、CGNAT、IPv6 回环/ULA 等地址；重定向逐跳校验；`ZHIWEN_CONNECTOR_ALLOW_PRIVATE` / `ZHIWEN_CONNECTOR_ALLOW_HOSTS` 显式放行。
- **多租户**：在线搜索提供方配置/开关、业务 API 连接器按租户隔离存储（`tenant:<id>:<key>`），默认租户兼容全局键。
- **可观测性**：`X-Request-ID` 响应头（透传或自动生成）。
- **部署与备份**：新增 `Dockerfile`、`docker-compose.yml`、`.dockerignore`、`scripts/backup_data.py`、`docs/archive/25-企业级交付与部署检查清单.md`。
- **验收**：后端 190 passed + 1 skipped、覆盖率 88%（8035/986）；E2E 383 项全部通过；前端 `pnpm build` 通过；`docker compose config` 校验通过。

---

## 19. 2.9.0 架构增补：文档知识库、搜索运营与直达增强

- **文档知识库**：新增 `documents.py` 与 `documents` / `document_chunks` 表；支持 TXT/MD/HTML/CSV/JSON/DOCX/PDF 上传与粘贴文本；提取文本、切片（600 字/片、重叠 80 字）后由 `catalog.py` 生成 `kind=document` 收录条目；`knowledge` 引擎扩展为 `knowledge / document / faq`；同一文档多切片按 `document_id` 去重；结果链接带 `q` 与 `chunk` 直达 `/#/doc/:id` 高亮原文。
- **搜索运营**：新增 `search_ops.py` 与 `search_events` / `search_synonyms` / `catalog_extras` / `search_pins` 表；`/api/search/analytics` 聚合搜索/点击指标；同义词扩展召回 token；自定义外部收录进入 `external` 引擎；查询置顶以 `pinned=true` 排在融合结果第一位；`/api/search/click` 记录点击。
- **直达增强**：`SearchPage.tsx` 将 `q/kind/engine` 写入 hash，新增复制直达链接、复制搜索链接、最近搜索、置顶徽标与零结果补收录入口；新增 `DocumentPage.tsx` 文档阅读页。
- **后台**：新增 `admin/Documents.tsx` 与 `admin/SearchOps.tsx`，管理后台 16 → 18 模块；`/api/engine/capabilities` 增加文档数、文档知识库与搜索运营入口。
- **配置**：`config.py` 增加 `ZHIWEN_DOC_MAX_MB`、`ZHIWEN_DOC_MAX_CHARS`、`ZHIWEN_DOC_CHUNK_SIZE`、`ZHIWEN_DOC_CHUNK_OVERLAP`；`requirements.txt` 增加 `pypdf>=4.0`。
- **验收**：后端 199 passed + 1 skipped、覆盖率 88%（8640/1030）；E2E 417 项全部通过；前端 `pnpm build` 通过；截图新增 `44-document-search.png`、`45-document-viewer.png`、`46-search-ops.png`、`47-admin-documents.png`，共 47 张。


---

## 10. 2.10.0 极简入口、语音搜索与交付中心

- **极简首页**：`/#/search` 第一屏只保留搜索框（含麦克风）、热门搜索、30 秒上手、4 个常用入口；9 引擎/13 场景/44 外部收录收进“展开更多能力”，默认折叠。
- **语音搜索**：`frontend/src/components/VoiceButton.tsx` 使用浏览器 `SpeechRecognition / webkitSpeechRecognition`（zh-CN）；搜索页识别后自动搜索，问数页填入输入框；不支持/权限/网络错误有中文提示，文字输入始终可用。
- **手机 / 电脑**：移动端底部 5 项导航（搜索/问数/文档/交付/更多）；桌面侧栏收敛为 5 项；PWA manifest + service worker + 192/512/180 图标；顶栏与更多页提供安装入口。
- **更多功能页**：`/#/more` 分组收纳 20 个高级入口（搜索与知识 / 管理与运营 / 集成与交付）。
- **交付中心**：`backend/app/delivery.py` + `/#/delivery`；`GET /api/delivery/overview` 返回五步法、阶段负责人、交付物、验收清单、演示脚本；`GET /api/delivery/package` 返回 zip（项目计划、验收清单、演示脚本、上线检查、配置包、manifest），不包含密钥。
- **研究来源**：外部收录新增 Glean、Algolia Voice、夸克、钉钉 AI 搜问、飞书知识问答、SIGIR 2026、ACM TOIS、CHI 2026；详见 [docs/archive/28-同行系统与顶刊研究2026.md](docs/archive/28-同行系统与顶刊研究2026.md)。

---

## 11. 2.11.0 真人验收、恢复路径与无障碍

- **真人验收**：新增 `scripts/human_acceptance.py`（165 项）：隔离临时库 + 真实 HTTP + 无头 Chrome；CDP 真实鼠标/键盘、`DOM.setFileInputFiles` 文件上传、`Page.setDownloadBehavior` zip 下载、`Network.setBlockedURLs` 接口失败、`offline` 事件、`history.back/forward`、390×844 触摸视口、PWA 缓存、axe-core 4.14.1。
- **搜索恢复**：`SearchPage.tsx` 增加建议键盘导航（combobox/listbox/option、方向键/Enter/Esc）、`pushState` + `popstate/hashchange` 后退/前进、零结果恢复（清除筛选/互联网搜索/热门词/运营补收录）、接口失败重试；`App.tsx` 新增 404 页面与全局离线提示；`SearchTopbar.tsx` 新增跳过导航。
- **无障碍**：`ui.tsx` 的 `Field` 用 `useId + cloneElement` 关联标签；`Modal` 增加初始聚焦/Tab 焦点陷阱/Esc/归还焦点；图标按钮补 `aria-label`；品牌按钮移除冲突 `aria-label`；低对比度颜色加深；`.page` 可聚焦并加 `role=main`；移动端触控尺寸提升。
- **交付中心**：`delivery.py` 增加 `HUMAN_CHECKS`（11 项）与 `05-真人验收脚本.md`；`/api/delivery/overview` 返回 `human_checks`；交付包 manifest 文件数 6 → 7。
- **外部收录**：44 → 52（Onyx、Perplexity Enterprise、Elastic 企业 AI 搜索、Microsoft Copilot Search、RAGAS、TREC RAG 2026、MTEB、WCAG 2.2）。
- **验收**：后端 `202 passed + 1 skipped，覆盖率 88%（8708 statements / 1029 missed）`；E2E `448 passed / 0 failed / 0 skipped`；真人验收 **165 passed / 0 failed / 0 skipped**；前端 `pnpm build` 通过；CI `GitHub Actions 后端/前端/真人验收均绿色`；详见 [docs/archive/29-真人验收与2.11.0全方面升级.md](docs/archive/29-真人验收与2.11.0全方面升级.md)。


---

## 12. 2.12.0 引擎与业务解耦

- **两个东西**：引擎（下层）只做检索、路由、问数、知识问答、排序与决策；业务系统（上层）负责页面、流程、审批、支付、下单等交易或写操作。引擎返回 `decision / results / links`，业务系统按 `link / action` 跳转或办理。
- **业务无关 API**：新增 `backend/app/engine_api.py`；`GET /api/engine/manifest` 返回契约、端点与集成方式；`POST /api/engine/decide` 返回 `search / refuse / empty`、结果、跳转链接与 trace；不要求业务配置包或业务数据源。
- **在线调试台**：`frontend/src/pages/EnginePage.tsx` + `/#/engine`；在线输入问题，查看决策、结果、链接与 trace；顶部导航、更多页、搜索页接入卡片均可进入。
- **MCP**：`/mcp` 新增只读工具 `zhiwen_decide`；`SERVER_INFO.version` 跟随 `APP_VERSION`。
- **交付中心**：`delivery.py` 新增 `ENGINE_DELIVERY` 区块与 `06-企业级决策引擎.md`；交付包 manifest 文件数 7 → 8；`/api/delivery/overview` 返回 `engine_delivery` 与 `engine` 元信息。
- **边界**：交易/写操作继续拒答；业务办理留在上层；演示业务包保留但为可选项；真实企业业务系统联调仍待试点环境。
- **详见**：[docs/archive/30-引擎与业务解耦.md](docs/archive/30-引擎与业务解耦.md)。

---

## 13. 2.13.0 企业级设计系统（墨蓝 · 决策中枢）

- **设计方向**：深墨蓝 chrome（侧栏/顶栏/搜索顶栏/搜索与引擎/交付/更多 hero）+ 浅色工作区 + 电光蓝/青色信号色 + 等宽数据字体 + “引擎在下、业务在上”的两层世界视觉；不照搬 Linear/Vercel 或国外 SaaS。
- **设计系统**：新增 `frontend/src/design-system.css`（984 行，在 `styles.css` 之后加载），定义颜色/字体/圆角/阴影/动效 token，统一卡片、按钮、pill/tag、输入框、表格、弹窗、Toast、子导航、统计卡、代码块与空/错/离线状态。
- **命令面板**：新增 `frontend/src/components/CommandPalette.tsx`；`Ctrl/Cmd+K` 或顶栏/搜索顶栏“快速导航”打开，24 个页面/功能入口，分组、过滤、↑↓/Enter/Esc、遮罩关闭。
- **页面改造**：搜索首页/结果、决策引擎、交付中心、更多功能、智能问数、管理后台、检索引擎、API 接入、方案架构、文档知识库统一视觉；侧栏新增“管理后台”独立入口；智能问数顶栏标题改为“智能问数”。
- **PWA 与品牌**：`index.html` theme-color `#0b1628`；`manifest.webmanifest` 名称/描述/背景色 `#f4f7fb`/主题色 `#0b1628`；`sw.js` 缓存 `zhiwen-v2.13.0`；内联品牌色 `#1a73e8` → `#2563eb`。
- **措辞正式化**：统一“企业级决策引擎 / 企业级项目交付 / 在线调试台 / 企业级交付文档”；交付包 `06-企业级决策引擎.md`；移除“子交付/只交决策引擎/只交付决策引擎/引擎独立交付”等口语。
- **响应式与无障碍**：`design-system.css` 末尾恢复 980/860/640 断点；≤860 侧栏 64px 图标栏；≤640 隐藏侧栏、显示底部导航、hero 缩小、卡片单列；文字对比度 ≥ 4.5、焦点可见、命令面板键盘可用、axe 无 serious/critical。
- **详见**：[docs/archive/31-企业级设计系统与2.13.0视觉升级.md](docs/archive/31-企业级设计系统与2.13.0视觉升级.md) 与 [docs/archive/12-关键决策记录ADR与方案争论.md](docs/archive/12-关键决策记录ADR与方案争论.md)（ADR-034）。


---

## 14. 2.14.0 双端体验升级与真实 Android 模拟器验证

- **电脑端**：搜索标题/摘要查询词高亮 `mark.zw-hl`（正则转义）；`/#/engine` 接入代码区（cURL / JavaScript / Python / MCP + 复制 Toast + foot 说明）；桌面后台保留 `.subnav` 18 模块；侧栏显示版本号。
- **手机端（390×844）**：命令面板触发按钮改为 icon 按钮并自动聚焦/ Esc 关闭；结果页 `.search-results-search` sticky；结果卡操作按钮在视口内；后台 `.admin-mobile-picker` 原生 select（3 optgroup × 18 模块）替代 `.subnav`；问数提示精简；触控/overscroll/hover 细节。
- **演示连贯性**：搜索首页“演示导览 · 5 步看懂智问”弹窗（搜索 → 结果 → 问数 → 决策引擎 → 交付一键跳转）；搜索结果页“用这句话问数”直达问数并自动提问（`SearchPage.onAsk`）。
- **PWA/版本**：manifest shortcut 新增决策引擎；SW 缓存 `zhiwen-v2.14.0`；`APP_VERSION = 2.14.0`；交付包与 `06-企业级决策引擎.md` 同步 2.14.0。
- **验收**：前端 `pnpm build` 通过（JS 1,512.43 kB / CSS 136.08 kB）；后端 `208 passed + 1 skipped`、覆盖率 88%（8777/1034）；E2E `501 passed / 0 failed / 0 skipped`；真人验收 Chrome 与 Edge 均 `219 passed / 0 failed / 0 skipped`。
- **真实 Android 模拟器**：用户自有 InstaBox 云主机（Debian 13、无 KVM TCG）；Android 14 x86_64 AVD `zw_pixel` 启动成功（`sys.boot_completed=1`）、10.0.2.2 可达、后端 health 返回 2.14.0、Chrome Activity 可拉起；TCG 下 Chrome SIGSEGV/SIGTRAP 崩溃导致应用页面无法渲染，未伪造截图，边界见 `docs/screenshots/android/README.md`。
- **详见**：[docs/32-2.14.0双端体验升级与Android模拟器验证.md](docs/32-2.14.0双端体验升级与Android模拟器验证.md) 与 ADR-035。
