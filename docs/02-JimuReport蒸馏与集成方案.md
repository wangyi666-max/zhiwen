# 02 · JimuReport 蒸馏与集成方案

> 蒸馏对象：<https://github.com/jeecgboot/jimureport>（浅克隆至本地分析，版本 **v2.5.6.1 / 2026-11-02**，仓库约 23 MB）
> 结论先行：**JimuReport 做「报表 / 大屏 / 数据源管理」的呈现层，智问做「理解、路由、语义查询、治理与配置」的引擎层与管理后台；两者并排部署、通过 API / iframe / 深链 / 配置映射集成，不修改 JimuReport 源码。**

---

## 1. 仓库事实

### 1.1 目录结构

```
jimureport/
├── LICENSE                         GPLv3 + 「开源协议补充」条款
├── README.md / README.en-US.md     产品介绍、快速集成、AI 配置、部署说明
├── db/
│   ├── jimureport.mysql5.7.create.sql      5,426 行：报表/大屏/ChatBI 全部表 + 演示数据
│   └── jimuchatbi_module_upgrade.sql       896 行：Chat2BI 模块 8 张表 + 保险/用户演示数据
└── jimureport-example/             Spring Boot 4.1 集成示例（JDK 17、MySQL 5.7、Sa-Token、Redis 可选）
    ├── pom.xml
    ├── docker-compose.yml / Dockerfile
    └── src/main/java/com/jeecg/modules/jmreport/...
```

### 1.2 技术栈与依赖（来自 `jimureport-example/pom.xml`）

| 依赖 | 版本 | 说明 |
|---|---|---|
| Spring Boot | 4.1.0 | 要求 JDK 17+ |
| `jimureport-spring-boot4-starter` | 2.5.6.1 | 积木报表核心（闭源 jar） |
| `jimubi-spring-boot4-starter` | 2.5.6.1 | 积木 BI 大屏 / 仪表盘 |
| `jimuchatbi-spring-boot4-starter` | 1.2.0 | **JimuChatBI 对话式智能问数** |
| `jimureport-echarts-starter` | 2.3.0 | 后台导出 ECharts 图表 |
| `jimureport-nosql-starter3` | 2.5.0 | Mongo / Redis / 文件数据集 |
| `minidao-spring-boot-starter-jsqlparser-4.9` | 1.10.22 | 持久层 |
| `jsqlparser` | 5.0 | SQL 解析 |
| Sa-Token | — | 登录鉴权（`X-Access-Token`） |
| MySQL | 5.7+ | 元数据库（`jimureport`） |

示例工程只包含：启动类、登录控制器、Sa-Token 配置、`JimuReportTokenServiceImpl`（自定义鉴权：`JmReportTokenServiceI` 的 token/username/roles 扩展点）、`JimuDragExternalServiceImpl`、CORS 配置。**核心报表引擎与 ChatBI 逻辑都在闭源 jar 中**，仓库提供的是集成示例与数据库脚本。

### 1.3 许可证与合规风险（重要）

- `LICENSE` 为 **GPLv3**，README 另附「开源协议补充」：
  1. 按「现状」提供，不承担担保责任；
  2. **禁止同类竞争**：不得基于本软件修改、包装后发布或销售与 JimuReport 功能类似的产品，不得参与同类软件产品市场竞争；
  3. **保留版权标识**：二次开发、集成或部署时必须保留「Powered by 积木报表」、积木 Logo 及相关官方链接。
- README 同时写明「功能免费、可商用、代码不开放」。
- **对我们的约束与对策**：
  - 不 fork、不修改、不重新打包 JimuReport 源码/ jar；不把智问包装成「报表工具」售卖；
  - 智问引擎与管理后台是**独立进程、独立代码库**，与 JimuReport 仅通过 HTTP / iframe / 深链 / 配置导出交互；
  - 若部署中包含 JimuReport 页面，保留其版权标识；
  - 对外交付时明确：智问是「智能问数引擎」，JimuReport 是「报表与大屏呈现组件」，两者不是替代关系。

---

## 2. 核心数据模型蒸馏

### 2.1 报表与大屏（`jimureport.mysql5.7.create.sql`）

| 表 | 作用 | 关键字段 |
|---|---|---|
| `jimu_report` | 报表/大屏定义（在线 Excel 设计器） | `code`, `name`, `type`, `json_str`（设计 JSON）, `api_url`, `template`, `css_str/js_str/py_str`, `is_multi_sheet` |
| `jimu_report_data_source` | 数据源 | `name`, `db_type`, `db_driver`, `db_url`, `db_username`, `db_password`, `type(report/drag)` |
| `jimu_report_db` | 数据集（SQL / API / Java / JSON） | `db_code`, `db_ch_name`, `db_type`, `db_table_name`, `db_dyn_sql`, `db_source`, `api_url`, `api_method`, `is_page`, `json_data` |
| `jimu_report_db_field` | 数据集字段 | `field_name`, `field_text`, `widget_type`, `search_flag`, `dict_code`, `ext_json` |
| `jimu_report_db_param` | 数据集参数 | 参数名、默认值、查询模式 |
| `onl_drag_dataset_head` / `_item` / `_param` | 仪表盘数据集 | `query_sql`, `db_source`, 字段显示/查询/合计配置 |
| `onl_drag_page` / `onl_drag_page_comp` | 仪表盘页面与组件 | 组件 JSON、布局 |
| `jimu_report_link` | 超链接 / 图表联动 | `link_type(0 网络报表/1 网络连接/2 图表联动)`, `api_url`, `expression`, `requirement` |
| `jimu_report_share` / `onl_drag_share` | 预览分享与权限 | 分享 token、有效期 |
| `jimu_dict` / `jimu_dict_item` | 数据字典 | 字典编码与取值 |

**蒸馏要点**：JimuReport 的数据集模型（SQL/API/Java/JSON 四类数据源 + 字段配置 + 参数 + 字典）非常成熟，适合作为「呈现层」；它的 `jimu_report_link` 已经支持「网络报表 / 网络连接 / 图表联动」——这正是「问数结果跳转子模块」可以复用的机制。

### 2.2 JimuChatBI（`jimuchatbi_module_upgrade.sql`，8 张表）

| 表 | 作用 | 关键字段（蒸馏） |
|---|---|---|
| `chat2bi_domain` | **数据域**（一个业务分析主题） | `name`, `description`, `datasource_id`, `status`, `joins_json`（`[{id,left,right,leftCol,rightCol,type}]` 表关联）, `perm_json`（`grantRoles/grantUsers/sensWords/sensCats/rowRules/colRules/sensitivity/isPublic`） |
| `chat2bi_table` | **注册表**（物理表或 SQL 虚拟表） | `domain_id`, `name`, `label`, `mode(table/sql)`, `sql_text`, `columns_json`（`[{col,type(pk/dim/metric),agg,alias,enabled,dict}]`） |
| `chat2bi_table_meta` | **表元数据同步**（多来源） | `db_source_type(db_source/api_source/file_source/system_source)`, `db_source_id`, `schema_name`, `table_name`, `source_comment`, `table_comment`, `columns_json`, `relations_json`, `is_enabled`, `synced_time` |
| `chat2bi_term` | **业务术语** | `name`, `synonyms_json`, `description`, `apply_kind(none/time/filter)`, `apply_time`, `apply_clause` |
| `chat2bi_topic` | **查询主题**（字段子集） | `name`, `description`, `status(published/draft)`, `fields_json`（`["table_id.col", ...]`） |
| `chat2bi_assistant` | **对话助理**（对外产品形态） | `name`, `avatar`, `welcome`, `domain_id`, `domain_ids`（多域智能路由）, `show_sql`, `status`, `questions_json`（推荐问题）, `perm_json` |
| `chat2bi_conversation` | 会话 | `assistant_id`, `domain_id`, `title`, `create_by` |
| `chat2bi_message` | 消息 | `role(user/ai)`, `content`, `msg_json`（`dsl{metric,dimension,time,filter,limit}`, `data`, `sql`, `insight`, `chart`, `chartType`, `followup`, `columns`, `sumCols`, `colMap`, `domainId`） |

**从演示数据中看到的真实行为**：
- 用户问「各险种的保费总额」→ AI 消息里带 `dsl: {metric: "保费总额", dimension: "险种类型", time: "全部"}`、`sql`、`data`、`insight: "「意外险」的实赔金额最高（661,410），约占总量的 25%。"`、`chartType: "柱状图"`。
- 术语示例：「高净值客户」→ `apply_kind=filter`, `apply_clause="cust_level = '白金'"`；「近期」→ `apply_kind=time`, `apply_time="近10天"`；「保费」→ `none`（仅释义）。
- 权限示例：`rowRules: [{role:"区域经理", field:"region", op:"=", value:"华东"}]`、`colRules: [{role:"分析师", field:"premium", action:"脱敏"}]`、`sensWords: ["王总"]`。
- 助理示例：保险问数助手绑定「保险分析域」，推荐问题 8 条，`show_sql=1`。

### 2.3 可借鉴的设计（已吸收进智问）

| JimuChatBI 设计 | 智问的对应实现 |
|---|---|
| 数据域 = 一组表 + 关联 + 权限 | **业务配置包**（pack）：数据源 + 表/字段注释 + joins + 角色权限 |
| 注册表列角色 `pk/dim/metric` + `alias` + `dict` | **指标**（表达式 + 别名 + 格式/单位）与**维度**（字段引用 + 取值字典 + 取值别名） |
| 术语 `apply_kind: none/time/filter` | **术语与规则**（同样的三种应用方式，`filter` 直接追加 WHERE，`time` 映射时间口径） |
| 主题 = 字段子集 | 配置包内的指标/维度集合 + 路由配置 |
| 助理 = 推荐问题 + 多域路由 + 权限 | 角色 + 前端示例问题 + 路由配置（路径优先级/权重/硬规则） |
| 消息 `msg_json` 落库（dsl/data/sql/insight/chart） | `messages` 表（plan/columns/rows/chart/insight/trace 全量落库） |
| SQL 虚拟表 | 配置包 `joins` + 指标表达式（可扩展为视图） |
| 表元数据同步（db/api/file/system） | 数据源内省（SQLite / SQLAlchemy）+ 表/字段注释维护 |

### 2.4 JimuChatBI 的不足（我们要补的）

1. **配置分散在 8 张表**：没有版本、导入导出、校验、回滚；换业务要手工搬库。
2. **无路由证据与置信度**：看不到「为什么走了这条路径」，也没有澄清/拒答/缺口闭环。
3. **无评测体系**：没有基准集、执行准确率、路由准确率。
4. **以 LLM 直出 SQL 为主**：缺少确定性语义层编译与离线模式；对模型不可用/内网场景不友好。
5. **权限规则较简单**：`rowRules` 仅按角色 + 字段 = 值，缺少 API 路径校验、列脱敏与 LLM 提示词约束的联动。
6. **强依赖 Java + MySQL + 闭源 jar**：二次开发受限于扩展点，无法独立演进。

### 2.5 2026-12 复核（第二轮蒸馏）

重新核对 `jeecgboot/jimureport`（v2.5.6.1 / ChatBI 1.2.0）的 `db/jimuchatbi_module_upgrade.sql` 与文档，补充以下事实：

- **演示数据是保险域**：SQL 内置 `ins_claim`、`ins_customer`、`ins_policy` 三张保险表与「保险问数助手」示例，说明 JimuChatBI 本身也走「配置域 + 示例数据」路线。
- **多域路由**：`chat2bi_assistant.domain_ids` 存 JSON 数组，按问智能路由到多个数据域（`domain_id` 为主域）——对应我们的「多业务包」，目前我们是手动切换，**自动路由到业务包**列入下一步。
- **敏感词/敏感类目**：`chat2bi_domain.perm_json` 除 `rowRules/colRules` 外还有 `sensWords/sensCats/sensitivity/isPublic`——我们已实现行级/列级规则，**敏感词/敏感类目拦截**尚未实现，列入路线图。
- **表元数据多来源**：`chat2bi_table_meta.db_source_type` 支持 `db_source/api_source/file_source/system_source`，`relations_json` 存关联关系，`is_enabled` 控制「对 LLM 可见」——我们的数据源内省 + `tables/columns` 注释覆盖了 db 来源，可借鉴「对 LLM 可见」开关。
- **消息结构**：`chat2bi_message.msg_json` 存 `dsl/data/sql/insight/chart/chartType/followup/columns/sumCols/colMap/domainId`——我们的 `messages` 表存 `plan/columns/rows/chart/insight/trace`，并额外有 `trace.blocks/context` 与审计，信息更全。
- **结论**：JimuChatBI 的配置模型（数据域/注册表/术语/主题/助理/消息）我们已吸收并升级为「配置包 + 快照/回滚 + 评测 + 缺口闭环 + 确定性编译」；下一步借鉴 **多域自动路由、敏感词/敏感类目、LLM 可见性开关**。

---

## 3. 集成方案

### 3.1 推荐架构：并排部署（不 fork）

```mermaid
flowchart LR
  subgraph 用户侧
    U[业务人员 / 监管人员]
  end
  subgraph 智问 ZhiWen（独立服务，Python FastAPI）
    FE[问数工作台 + 管理后台]
    ENG[问数引擎<br/>解析 · 路由 · 语义层 · 受控SQL · API工具]
    PACK[(业务配置包<br/>指标/维度/术语/示例/API/角色)]
    APP[(应用库 SQLite/PG)]
  end
  subgraph JimuReport（Java，独立进程）
    JR[积木报表设计器 / 大屏 / 仪表盘]
    JDB[(jimureport 元数据库 MySQL)]
  end
  subgraph 业务系统
    BIZ[监管平台 / 大屏 / 子模块]
    DS[(分析库 / 业务库)]
    API[业务 API]
  end
  U --> FE --> ENG
  ENG --> PACK
  ENG --> APP
  ENG --> DS
  ENG --> API
  FE -. iframe / 深链 .-> JR
  FE -. 跳转子模块 .-> BIZ
  ENG -. 导出数据集配置 / SQL .-> JDB
  JR --> DS
```

- **智问**：独立进程（默认 `127.0.0.1:8000`），提供问数工作台、管理后台、REST API。
- **JimuReport**：继续承担报表设计、大屏、打印、数据源管理；通过 iframe 或链接嵌入智问页面，或反过来在积木报表中嵌入智问（`/chat?embed=1`）。
- **身份**：宿主系统签发 token；智问通过 `X-Role` / `role_id` 接收角色；JimuReport 侧沿用其 `JmReportTokenServiceI`（`getToken/getUsername/getRoles`）实现 SSO。

### 3.2 集成点 1：问数结果 → 积木数据集配置（导出）

智问的指标查询本质是「SQL + 字段 + 参数」。可以导出为 JimuReport 的数据集配置：

| 智问配置包 | → JimuReport 表 | 映射说明 |
|---|---|---|
| `metrics`（name/expression/base_table） | `jimu_report_db`（`db_dyn_sql`）+ `jimu_report_db_field` | 每个指标或一组指标生成一条 SQL 数据集；字段名取指标名，`field_text` 取中文别名 |
| `dimensions`（column_ref/values） | `jimu_report_db_field`（`dict_code` → `jimu_dict`） | 低基数维度可生成字典 |
| `joins` + 时间列 | `db_dyn_sql` 的 FROM/JOIN/WHERE 模板 | 与引擎编译结果一致 |
| `roles.row_rules` | 数据集参数 / SQL 变量 | 行级过滤以参数注入 |
| `examples`（已验证 SQL） | `jimu_report_db`（`db_type=sql`） | 直接作为可复用数据集 |

> 实现建议：在管理后台「业务配置包」增加「导出为积木数据集 SQL」按钮，生成 `jimu_report_db` / `onl_drag_dataset_head` 的 INSERT 脚本（或 JSON），由 JimuReport 侧导入。演示版已提供配置包 JSON 导出与 SQL 透明可见，映射脚本可作为二期交付项。

### 3.3 集成点 2：JimuChatBI 配置 → 智问配置包（导入器）

若客户已有 JimuChatBI 的数据域配置，可一次性迁移：

| JimuChatBI | → 智问配置包 | 转换规则 |
|---|---|---|
| `chat2bi_domain` | `pack.meta` + `joins` + `roles` | `joins_json` → `joins`；`perm_json.rowRules/colRules` → `roles` |
| `chat2bi_table`（`columns_json`） | `metrics` + `dimensions` + `tables/columns` | `type=metric` → 指标（`agg` + `col` 生成表达式）；`type=dim/pk` → 维度/字段注释；`mode=sql` → 虚拟表（视图或子查询） |
| `chat2bi_term` | `terms` | `apply_kind/apply_clause/apply_time` 直接映射 |
| `chat2bi_topic` | 配置包字段子集 | 作为路由/推荐问题的范围 |
| `chat2bi_assistant` | 角色 + 推荐问题 | `questions_json` → 前端示例问题；`perm_json` → 角色 |
| `chat2bi_message`（`msg_json.dsl`） | `examples` | 高质量历史问答可转为已验证示例 |

### 3.4 集成点 3：MCP / OpenAPI 暴露

- 智问对外提供 REST：`POST /api/ask`、`GET /api/packs/active`、`POST /api/sql/run` 等。
- 可包装为 MCP 工具（`ask_data`、`list_metrics`、`run_sql`），供宿主 Agent（如积木报表 AI 助手、企业 IM 机器人）调用；这与 SQLBot、WrenAI 的 MCP 化方向一致。
- 反向：智问的「业务 API 工具」也可以调用 JimuReport 的报表/数据集接口，实现「问数 → 打开积木报表」的联动（对应 `jimu_report_link` 的网络报表/网络连接类型）。

### 3.5 部署建议

| 场景 | 部署方式 |
|---|---|
| 演示 / 单机 | 智问单进程（SQLite），JimuReport 可选 |
| 内网试点 | 智问（Docker / systemd）+ PostgreSQL（应用库）+ 只读分析库账号；JimuReport 沿用现有 MySQL |
| 与现有监管平台集成 | 智问作为独立微服务，网关统一鉴权；前端以 iframe/微前端嵌入监管平台；业务 API 指向真实接口 |
| 信创 / 离线 | 智问 `engine_mode=local` 完全离线；如需 LLM，部署 vLLM/Ollama + 开源模型（Qwen/DeepSeek 蒸馏版）在内网 |

### 3.6 并排集成落地与验证（2.2.0）

智问已提供可运行的 JimuReport 并排集成能力，不修改、不打包 JimuReport 源码：

- **后端配置**：`GET /api/integrations/jimu` 返回 `enabled/url/public_url/report_id/view_url/mode/license_note`；环境变量：
  - `ZHIWEN_JIMUREPORT_URL`：JimuReport 服务地址（如 `http://127.0.0.1:8085`）
  - `ZHIWEN_JIMUREPORT_PUBLIC_URL`：浏览器可访问地址（与后端内网地址不同时配置）
  - `ZHIWEN_JIMUREPORT_REPORT_ID`：默认报表 ID，自动拼接 `/jmreport/view/<id>`
- **前端并排页**：`/jimu`（`frontend/src/pages/JimuReportPage.tsx`）以独立 iframe 并排展示报表服务，支持刷新、新窗口打开、未配置时的部署说明；不读取/不修改 JimuReport 内部 DOM（跨域 iframe 正常行为）。
- **本地可复现验证**：`scripts/e2e_verify.py` 启动本地模拟报表服务（`/jmreport/view/rpt-e2e`），验证 `/api/integrations/jimu`、`/jimu` 页面、iframe 可见、CDP 子 frame URL、模拟报表内容与无控制台错误。
- **真实 JimuReport 部署步骤（试点环境）**：
  1. 按 JimuReport 官方文档部署独立 Java 服务与 MySQL（建议独立库/账号，遵循 GPLv3 及补充条款，保留版权标识）。
  2. 在 JimuReport 中创建报表并发布，记录报表 ID。
  3. 启动智问时设置 `ZHIWEN_JIMUREPORT_URL`（及可选 `ZHIWEN_JIMUREPORT_PUBLIC_URL`、`ZHIWEN_JIMUREPORT_REPORT_ID`）。
  4. 打开智问 `/jimu` 验证并排 iframe；如需从问数结果跳转报表，可在配置包 API 工具 `deep_link_template` 中指向 JimuReport 报表 URL。
- **边界说明**：本机无 Java/Maven 环境，未启动真实 JimuReport 进程；已用模拟报表服务完成并排集成全链路验证，真实 Java/MySQL 部署需在试点环境完成最终联调。

---

## 4. 蒸馏结论

1. **JimuReport 是优秀的「呈现层 + 报表设计器」**，其数据集模型、超链接/联动、大屏组件值得复用；但它的 ChatBI 是「报表产品的附属功能」，配置分散、缺少治理闭环，不适合直接当作企业级问数平台。
2. **智问与 JimuReport 是互补关系**：JimuReport 解决「报表怎么画、大屏怎么摆」，智问解决「问题怎么理解、口径怎么统一、路径怎么裁决、结果怎么解释、配置怎么治理」。
3. **合规上必须并排集成而非 fork**：GPLv3 + 禁止同类竞争 + 保留版权标识，决定了我们不能修改/重打包其代码；独立服务 + API/iframe/深链是风险最低的方式。
4. **JimuChatBI 的数据模型验证了我们的配置包设计**（数据域、注册表列角色、术语 apply_kind、主题、助理、消息 DSL 落库），我们在此基础上补齐了版本化、校验、路由证据、评测、缺口闭环与离线能力。
