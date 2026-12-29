# 07 · 数据模型与 API 设计

> 对应代码：`backend/app/appdb.py`、`seed_demo.py`、`seed_retail.py`、`seed_maintenance.py`、`seed_gov.py`、`main.py`、`demo_pack.py`、`retail_pack.py`、`maintenance_pack.py`、`gov_pack.py`
> 数据库：**应用库** `data/app.db`（配置、会话、审计、评测）与四套**内置演示业务库** `data/demo_transport.db`（交通监管）、`data/demo_retail.db`（零售经营）、`data/demo_maintenance.db`（设备维保）、`data/demo_gov.db`（政务服务热线）；9 个目录插件的数据源由 `plugins/<id>/data/*.csv` 在首次启动时生成到 `data/plugins/plugin-<id>.db`。以上业务库均为只读分析数据。

---

## 1. 应用库 ER 图

```mermaid
erDiagram
  settings {
    TEXT key PK
    TEXT value
  }
  datasources {
    TEXT id PK
    TEXT name
    TEXT kind
    TEXT location
    TEXT description
    INTEGER is_demo
    TEXT created_at
  }
  packs {
    TEXT id PK
    TEXT name
    TEXT version
    TEXT description
    TEXT datasource_id FK
    INTEGER is_builtin
    TEXT created_at
    TEXT updated_at
  }
  pack_metrics {
    INTEGER id PK
    TEXT pack_id FK
    TEXT name
    TEXT aliases
    TEXT description
    TEXT expression
    TEXT base_table
    TEXT format
    TEXT unit
    INTEGER sort_no
  }
  pack_dimensions {
    INTEGER id PK
    TEXT pack_id FK
    TEXT name
    TEXT aliases
    TEXT column_ref
    TEXT kind
    TEXT values_json
    TEXT value_aliases_json
    TEXT description
    INTEGER sort_no
  }
  pack_joins {
    INTEGER id PK
    TEXT pack_id FK
    TEXT alias
    TEXT table_name
    TEXT join_type
    TEXT on_clause
    TEXT base_tables
    INTEGER sort_no
  }
  pack_terms {
    INTEGER id PK
    TEXT pack_id FK
    TEXT name
    TEXT aliases
    TEXT description
    TEXT apply_kind
    TEXT apply_value
    INTEGER sort_no
  }
  pack_tables {
    INTEGER id PK
    TEXT pack_id FK
    TEXT table_name
    TEXT description
    TEXT aliases
  }
  pack_columns {
    INTEGER id PK
    TEXT pack_id FK
    TEXT table_name
    TEXT column_name
    TEXT description
    TEXT aliases
  }
  pack_examples {
    INTEGER id PK
    TEXT pack_id FK
    TEXT question
    TEXT sql
    TEXT path
    INTEGER verified
    TEXT source
    TEXT created_at
  }
  pack_apis {
    INTEGER id PK
    TEXT pack_id FK
    TEXT name
    TEXT aliases
    TEXT description
    TEXT method
    TEXT url
    TEXT params_json
    TEXT response_fields_json
    TEXT deep_link_template
    INTEGER enabled
    INTEGER sort_no
  }
  pack_faqs {
    INTEGER id PK
    TEXT pack_id FK
    TEXT question
    TEXT answer
    TEXT aliases
    INTEGER sort_no
  }
  pack_routing {
    TEXT pack_id PK
    TEXT config_json
  }
  pack_roles {
    TEXT id PK
    TEXT pack_id FK
    TEXT name
    TEXT description
    TEXT row_rules_json
    TEXT col_rules_json
    INTEGER sort_no
  }
  pack_versions {
    INTEGER id PK
    TEXT pack_id FK
    TEXT version
    TEXT note
    TEXT snapshot_json
    TEXT created_at
  }
  sessions {
    TEXT id PK
    TEXT title
    TEXT pack_id FK
    TEXT role_id
    TEXT created_at
    TEXT updated_at
  }
  messages {
    TEXT id PK
    TEXT session_id FK
    INTEGER seq
    TEXT question
    TEXT path
    TEXT sql
    TEXT explanation
    TEXT columns
    TEXT rows
    INTEGER row_count
    REAL elapsed_ms
    TEXT chart
    TEXT insight
    TEXT followups
    TEXT engine
    REAL confidence
    TEXT trace
    TEXT result_type
    TEXT status
    TEXT error
    TEXT created_at
  }
  feedback {
    INTEGER id PK
    TEXT message_id FK
    INTEGER rating
    TEXT comment
    TEXT created_at
  }
  gaps {
    INTEGER id PK
    TEXT question
    TEXT reason
    TEXT path
    REAL confidence
    TEXT status
    TEXT created_at
  }
  audit_logs {
    INTEGER id PK
    TEXT created_at
    TEXT session_id
    TEXT message_id
    TEXT question
    TEXT path
    TEXT engine
    TEXT sql
    TEXT status
    INTEGER row_count
    REAL elapsed_ms
    REAL confidence
    TEXT role_id
    TEXT error
    TEXT trace
  }
  eval_cases {
    INTEGER id PK
    TEXT pack_id FK
    TEXT question
    TEXT expected_sql
    TEXT expected_path
    TEXT category
    TEXT difficulty
  }
  eval_runs {
    INTEGER id PK
    TEXT created_at
    TEXT engine
    TEXT mode
    INTEGER total
    INTEGER passed
    REAL accuracy
    REAL routing_accuracy
    TEXT details
  }

  datasources ||--o{ packs : "binds"
  packs ||--o{ pack_metrics : contains
  packs ||--o{ pack_dimensions : contains
  packs ||--o{ pack_joins : contains
  packs ||--o{ pack_terms : contains
  packs ||--o{ pack_tables : contains
  packs ||--o{ pack_columns : contains
  packs ||--o{ pack_examples : contains
  packs ||--o{ pack_apis : contains
  packs ||--o{ pack_faqs : contains
  packs ||--|| pack_routing : contains
  packs ||--o{ pack_roles : contains
  packs ||--o{ pack_versions : snapshots
  packs ||--o{ sessions : uses
  sessions ||--o{ messages : contains
  messages ||--o{ feedback : receives
  messages ||--o| audit_logs : audits
  packs ||--o{ eval_cases : benchmarks
```

---

## 2. 应用库表说明

### 2.1 配置类

| 表 | 主键 | 说明 |
|---|---|---|
| `settings` | key | 全局设置：`active_pack_id`、`llm_base_url`、`llm_api_key`、`llm_model`、`engine_mode` |
| `datasources` | id | 数据源注册：`kind` ∈ `sqlite/url`，`location` 为文件路径或 SQLAlchemy URL，`is_demo` 标记内置演示源 |
| `packs` | id | 配置包元信息：名称、版本、描述、绑定数据源、是否内置 |
| `pack_metrics` | id | 指标：`expression` 为 SQL 聚合片段，`base_table` 决定基表，`aliases` 为 JSON 数组 |
| `pack_dimensions` | id | 维度：`column_ref` 为 `别名.列`，`values_json` 为取值枚举，`value_aliases_json` 为取值别名 |
| `pack_joins` | id | 关联：`on_clause` 含 `{base}` 占位符，`base_tables` 为适用基表 JSON 数组 |
| `pack_terms` | id | 术语：`apply_kind` ∈ `none/time/filter` |
| `pack_tables` / `pack_columns` | id | 数据字典注释与别名 |
| `pack_examples` | id | 示例：`verified`、`source` ∈ `manual/feedback/gap` |
| `pack_apis` | id | API 工具：`params_json`、`response_fields_json`、`deep_link_template` |
| `pack_faqs` | id | 知识问答 |
| `pack_routing` | pack_id | 路由配置 JSON（阈值、权重、规则、默认值、明细列等） |
| `pack_roles` | id（`pack_id:role_id`） | 角色：`row_rules_json`、`col_rules_json` |
| `pack_versions` | id | 配置包快照（完整 JSON） |

### 2.2 运行类

| 表 | 说明 |
|---|---|
| `sessions` | 会话：标题（取首问前 24 字）、配置包、角色、时间 |
| `messages` | 每条问答完整结果：问题、路径、SQL、列/行（JSON）、图表、结论、追问、引擎、置信度、`trace`（候选/得分/阈值/规则/解析/API 数据）、`result_type`、`status`、错误 |
| `feedback` | 点赞/点踩与评论；纠正 SQL 通过校验后写入 `pack_examples` |
| `gaps` | 能力缺口：问题、原因（`clarify/refuse/sql_error/llm_error/permission/error`）、状态（`open/converted/dismissed`） |
| `audit_logs` | 全量审计：问题、路径、引擎、SQL、状态、行数、耗时、置信度、角色、错误、trace |
| `eval_cases` | 评测题：问题、期望 SQL、期望路径、分类、难度 |
| `eval_runs` | 评测记录：引擎、模式、总数、通过数、执行准确率、路由准确率、逐题明细 |

### 2.3 索引与约束建议（生产）

演示库仅建主键；生产（PostgreSQL）建议补充：

```sql
CREATE INDEX idx_messages_session ON messages(session_id, seq);
CREATE INDEX idx_audit_created ON audit_logs(created_at DESC);
CREATE INDEX idx_audit_path ON audit_logs(path);
CREATE INDEX idx_gaps_status ON gaps(status);
CREATE INDEX idx_pack_metrics_pack ON pack_metrics(pack_id);
CREATE INDEX idx_pack_examples_pack ON pack_examples(pack_id);
```

---

## 3. 演示业务库（`data/demo_transport.db`）

### 3.1 表与数据量

| 表 | 类型 | 行数 | 说明 |
|---|---|---|---|
| `dim_region` | 维度 | 10 | 陕西 10 个地市（西安、宝鸡、咸阳、渭南、延安、汉中、榆林、安康、商洛、铜川）及片区（关中/陕北/陕南） |
| `dim_enterprise` | 维度 | 60 | 运输企业：名称、简称、地市、行业类型（客运/危运/货运/公交）、信用等级（A–E）、风险等级（高/中/低） |
| `dim_vehicle` | 维度 | 1,500 | 重点车辆：车牌、车辆类型（长途客车/旅游包车/危化品运输车/重型货车）、企业、地市、品牌、安装日期、在线状态 |
| `dim_driver` | 维度 | 1,500 | 驾驶员：姓名、性别、年龄、年龄段、驾龄、所属企业、绑定车辆 |
| `fact_alarm` | 事实 | 52,553 | 报警：报警编号、车辆、驾驶员、企业、地市、报警类型（9 类）、等级（一/二/三级）、时间（2025-01 ~ 2026-11）、车速、处理状态（已处理/待处理/处理中/误报）、处理时长、处理时间、来源（车载终端/平台巡查） |
| `fact_vehicle_monthly` | 事实 | 34,500 | 车辆月度：月份（2025-01 ~ 2026-11，23 个月 × 1,500 车）、里程、在线时长、在线率、报警数、风险评分 |

### 3.2 关联关系

```mermaid
erDiagram
  dim_region ||--o{ dim_enterprise : "region_id"
  dim_enterprise ||--o{ dim_vehicle : "enterprise_id"
  dim_enterprise ||--o{ dim_driver : "enterprise_id"
  dim_vehicle ||--o| dim_driver : "vehicle_id"
  dim_vehicle ||--o{ fact_alarm : "vehicle_id"
  dim_driver ||--o{ fact_alarm : "driver_id"
  dim_enterprise ||--o{ fact_alarm : "enterprise_id"
  dim_region ||--o{ fact_alarm : "region_id"
  dim_vehicle ||--o{ fact_vehicle_monthly : "vehicle_id"
```

> 事实表冗余了 `enterprise_id`、`region_id` 等外键，便于直接聚合；配置包 JOIN 仍按别名关联维度表取名称。

### 3.3 关键实体（演示用）

| 实体 | 值 |
|---|---|
| 高风险企业 | `E001` 西安长安客运有限公司（简称「长安客运」，风险等级：高风险，地市：西安市） |
| 演示车辆 | 车牌 `陕A00001` → `V00002`（属 E001）；`陕G00001` 属其他企业（用于跨企业 API 拒绝测试） |
| 角色绑定 | `enterprise` 角色行级规则绑定「西安长安客运有限公司」；`city` 角色绑定「西安市」 |
| 数据截至 | 2026-11-30（`config.DATA_AS_OF`） |

### 3.4 零售演示库（`data/demo_retail.db`）

| 表 | 类型 | 行数 | 说明 |
|---|---|---|---|
| `dim_store` | 维度 | 12 | 门店：名称（钟楼店、高新店、曲江店…）、城市（西安/咸阳/宝鸡/渭南/延安）、区域、门店类型（旗舰店/标准店/社区店）、店长、开业日期 |
| `dim_product` | 维度 | 30 | 商品：名称、品类（饮料/零食/生鲜/日化/粮油 5 类）、品牌、单价 |
| `fact_sales` | 事实 | 30,447 | 销售明细：小票号、日期（2025-01-01 ~ 2026-11-30）、门店、商品、渠道（到店/外卖/小程序）、数量、金额、成本、会员标识、促销标识 |

```mermaid
erDiagram
  dim_store ||--o{ fact_sales : "store_id"
  dim_product ||--o{ fact_sales : "product_id"
```

| 实体 | 值 |
|---|---|
| 演示门店 | `S01` 钟楼店（西安市，旗舰店）；`store` 角色行级规则绑定「钟楼店」 |
| 演示商品 | 30 个 SKU，覆盖 5 个品类、3 个渠道 |
| 数据截至 | 2026-11-30 |

> 零售库用于证明「换包即换业务」：同一套引擎、对话层、管理后台与评测框架，仅切换配置包（`pack-retail`）与数据源（`ds-retail`）。

### 3.5 设备维保演示库（`data/demo_maintenance.db`）

- `dim_workshop`：4 个车间（西安/宝鸡/咸阳/渭南），含负责人。
- `dim_device`：24 台设备（冲压机/焊接机/包装机/数控机床/注塑机/装配线），含类型、车间、状态、厂商、安装日期。
- `fact_repair`：约 1,400 条维修工单（2025-01 至 2026-11），含维修类型（大修/小修/保养）、故障类型、费用、维修时长、停机时长、状态、技师。
- 配置包 `pack-maintenance`：12 指标、8 维度、5 术语、6 示例、2 业务 API（设备状态/设备档案）、3 FAQ、3 角色（全部车间/一号车间主任/系统管理员）、15 题基准。

### 3.6 政务服务热线演示库（`data/demo_gov.db`）

- `dim_district`：10 个区县（雁塔/碑林/莲湖/未央/长安/高新/经开/曲江/浐灞/国际港务区），含人口、区域类型。
- `dim_department`：10 个承办部门（交通/市场监管/住建/教育/卫健/城管/人社/生态环境/公安/水务），含类别、联系电话。
- `fact_ticket`：约 3,000 条 12345 热线工单（2025-01 至 2026-11），含受理时间、区县、部门、工单类型、渠道、紧急程度、状态、满意度、办理时长、时限、是否逾期、是否重复投诉。
- 配置包 `pack-gov`：12 指标、8 维度、6 术语、6 示例、2 业务 API（工单进度查询/部门值班信息）、3 FAQ、3 角色（全部区县/雁塔区专员/系统管理员）、16 题基准。

---

## 4. 指标口径（内置交通 24 + 零售 10 + 设备维保 12 + 政务热线 12）

| # | 指标 | 基表 | 表达式 | 格式/单位 |
|---|---|---|---|---|
| 1 | 报警总数 | fact_alarm | `COUNT(a.alarm_id)` | integer / 起 |
| 2 | 一级报警数 | fact_alarm | `SUM(CASE WHEN a.alarm_level = '一级' THEN 1 ELSE 0 END)` | integer / 起 |
| 3 | 二级报警数 | fact_alarm | `SUM(CASE WHEN a.alarm_level = '二级' THEN 1 ELSE 0 END)` | integer / 起 |
| 4 | 三级报警数 | fact_alarm | `SUM(CASE WHEN a.alarm_level = '三级' THEN 1 ELSE 0 END)` | integer / 起 |
| 5 | 已处理报警数 | fact_alarm | `SUM(CASE WHEN a.status = '已处理' THEN 1 ELSE 0 END)` | integer / 起 |
| 6 | 待处理报警数 | fact_alarm | `SUM(CASE WHEN a.status = '待处理' THEN 1 ELSE 0 END)` | integer / 起 |
| 7 | 误报数 | fact_alarm | `SUM(CASE WHEN a.status = '误报' THEN 1 ELSE 0 END)` | integer / 起 |
| 8 | 处理率 | fact_alarm | `ROUND(SUM(CASE WHEN a.status = '已处理' THEN 1.0 ELSE 0 END) / NULLIF(COUNT(a.alarm_id), 0) * 100, 2)` | percent / % |
| 9 | 处置率 | fact_alarm | `ROUND(SUM(CASE WHEN a.status IN ('已处理','已忽略','误报') THEN 1.0 ELSE 0 END) / NULLIF(COUNT(a.alarm_id), 0) * 100, 2)` | percent / % |
| 10 | 误报率 | fact_alarm | `ROUND(SUM(CASE WHEN a.status = '误报' THEN 1.0 ELSE 0 END) / NULLIF(COUNT(a.alarm_id), 0) * 100, 2)` | percent / % |
| 11 | 平均处理时长 | fact_alarm | `ROUND(AVG(a.handle_minutes), 1)` | decimal / 分钟 |
| 12 | 报警车辆数 | fact_alarm | `COUNT(DISTINCT a.vehicle_id)` | integer / 辆 |
| 13 | 报警驾驶员数 | fact_alarm | `COUNT(DISTINCT a.driver_id)` | integer / 人 |
| 14 | 涉及企业数 | fact_alarm | `COUNT(DISTINCT a.enterprise_id)` | integer / 家 |
| 15 | 总里程 | fact_vehicle_monthly | `ROUND(SUM(m.mileage_km), 1)` | km / 公里 |
| 16 | 平均在线率 | fact_vehicle_monthly | `ROUND(AVG(m.online_rate), 2)` | percent / % |
| 17 | 平均在线时长 | fact_vehicle_monthly | `ROUND(AVG(m.online_hours), 1)` | decimal / 小时 |
| 18 | 高风险车辆数 | fact_vehicle_monthly | `COUNT(DISTINCT CASE WHEN m.risk_score >= 80 THEN m.vehicle_id END)` | integer / 辆 |
| 19 | 平均风险评分 | fact_vehicle_monthly | `ROUND(AVG(m.risk_score), 1)` | decimal / 分 |
| 20 | 千公里报警数 | fact_vehicle_monthly | `ROUND(SUM(m.alarm_count) * 1000.0 / NULLIF(SUM(m.mileage_km), 0), 2)` | decimal / 起/千公里 |
| 21 | 车辆数 | fact_vehicle_monthly | `COUNT(DISTINCT m.vehicle_id)` | integer / 辆 |
| 22 | 在线车辆数 | fact_vehicle_monthly | `COUNT(DISTINCT CASE WHEN v.online_status = '在线' THEN m.vehicle_id END)` | integer / 辆 |
| 23 | 企业数 | fact_vehicle_monthly | `COUNT(DISTINCT m.enterprise_id)` | integer / 家 |
| 24 | 驾驶员数 | fact_vehicle_monthly | `COUNT(DISTINCT d.driver_id)` | integer / 人 |

> 口径说明：处理率 = 已处理 / 总数；处置率 =（已处理 + 已忽略 + 误报）/ 总数；千公里报警数 = 报警数 × 1000 / 总里程。三者区别已写入 FAQ，避免业务争议。

### 4.1 零售包指标（`pack-retail`，10 个）

| # | 指标 | 基表 | 表达式 | 格式/单位 |
|---|---|---|---|---|
| 1 | 销售额 | fact_sales | `SUM(f.amount)` | number / 元 |
| 2 | 订单数 | fact_sales | `COUNT(DISTINCT f.order_id)` | integer / 单 |
| 3 | 销量 | fact_sales | `SUM(f.quantity)` | integer / 件 |
| 4 | 客单价 | fact_sales | `ROUND(SUM(f.amount) * 1.0 / NULLIF(COUNT(DISTINCT f.order_id), 0), 2)` | decimal / 元 |
| 5 | 毛利额 | fact_sales | `ROUND(SUM(f.amount - f.cost), 2)` | number / 元 |
| 6 | 毛利率 | fact_sales | `ROUND(SUM(f.amount - f.cost) * 100.0 / NULLIF(SUM(f.amount), 0), 2)` | percent / % |
| 7 | 会员销售占比 | fact_sales | `ROUND(SUM(CASE WHEN f.member_flag = 1 THEN f.amount ELSE 0 END) * 100.0 / NULLIF(SUM(f.amount), 0), 2)` | percent / % |
| 8 | 促销销售占比 | fact_sales | `ROUND(SUM(CASE WHEN f.promotion = 1 THEN f.amount ELSE 0 END) * 100.0 / NULLIF(SUM(f.amount), 0), 2)` | percent / % |
| 9 | 商品数 | fact_sales | `COUNT(DISTINCT f.product_id)` | integer / 个 |
| 10 | 门店数 | fact_sales | `COUNT(DISTINCT f.store_id)` | integer / 家 |

零售包同时配置 7 个维度（门店、城市、门店类型、品类、商品、渠道、品牌）、3 个术语（大单、促销商品、会员）、3 个示例、2 个业务 API（门店实时客流、门店档案）、3 条 FAQ、3 个角色（总部运营、钟楼店店长、系统管理员）与 13 道评测题。

### 4.2 设备维保包指标（`pack-maintenance`，12 个）

维修工单数、维修费用、平均维修时长、平均停机时长、维修完成率、待处理工单数、大修费用、平均单次维修费用、单台设备维修费用、故障设备数、保养工单数、设备总数；维度 8 个（车间、城市、设备类型、设备、维修类型、故障类型、工单状态、设备状态）；术语 5 个（大修、小修、保养、待处理、已完成）。

### 4.3 政务热线包指标（`pack-gov`，12 个）

工单数、已办结工单数、按时办结率、平均办理时长、满意度、逾期工单数、重复投诉数、紧急工单数、办理中工单数、按期办结工单数、特急工单数、承办部门数；维度 8 个（区县、承办部门、部门类别、工单类型、渠道、紧急程度、工单状态、区县类型）；术语 6 个（紧急工单、特急工单、逾期工单、重复投诉、已办结、办理中）。

---

## 5. REST API 设计

Base URL：`http://127.0.0.1:8000`；请求/响应均为 JSON（CSV 导出除外）；错误统一 `{"detail": "..."}` 或 `{"detail": {"message": "...", "issues": {...}}}`。

### 5.1 问数与会话

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/ask` | 提问。Body：`{question, session_id?, role_id?, force?, pack_id?}`；`force` ∈ `metric/api/faq/example/llm_sql/search` 用于澄清选项或强制搜索 |
| POST | `/api/search` | 纯检索。Body：`{query, role_id?, pack_id?}`；返回 `{query, status, total, blocks, lead, followups, trace}`，不执行交易/写操作 |
| GET | `/api/sessions` | 会话列表（含消息数、首问标题） |
| GET | `/api/sessions/{id}` | 会话详情（含消息数组） |
| DELETE | `/api/sessions/{id}` | 删除会话及消息 |
| POST | `/api/messages/{id}/feedback` | 反馈。Body：`{rating: 1|-1, comment?, corrected_sql?}`；纠正 SQL 通过护栏后写入示例库 |
| GET | `/api/messages/{id}/export` | 导出结果为 CSV（UTF-8 BOM） |
| GET | `/api/messages/{id}/report` | 导出单条消息 Markdown 报告（结论、数据表、SQL、溯源、追问） |
| GET | `/api/sessions/{id}/report` | 导出会话 Markdown 报告 |
| POST | `/api/sql/run` | 受控执行 SQL。Body：`{sql, datasource_id?}`；经护栏校验、只读、LIMIT、超时 |

**`POST /api/ask` 响应示例（语义层指标查询）**

```json
{
  "id": "3f2a9c1d8b7e4a60",
  "session_id": "9c1e...",
  "seq": 1,
  "question": "2026年各市的报警总数",
  "path": "metric",
  "sql": "SELECT r.region_name AS \"地市\", COUNT(a.alarm_id) AS \"报警总数\" FROM fact_alarm a LEFT JOIN dim_vehicle v ON v.vehicle_id = a.vehicle_id LEFT JOIN dim_enterprise e ON e.enterprise_id = a.enterprise_id LEFT JOIN dim_region r ON r.region_id = a.region_id WHERE a.alarm_time >= '2026-01-01' AND a.alarm_time < '2027-01-01' GROUP BY 1 ORDER BY 2 DESC LIMIT 1000",
  "explanation": "按「地市」分组统计「报警总数」（2026-01-01 ~ 2026-12-31）",
  "columns": ["地市", "报警总数"],
  "rows": [["西安市", 5761], ["咸阳市", 4480], ["..."], ["铜川市", 1234]],
  "row_count": 10,
  "elapsed_ms": 182.4,
  "chart": {"type": "bar", "x": "地市", "y": ["报警总数"], "title": "各 地市 的 报警总数"},
  "insight": "按地市看，西安市最高（5,761 起，占 25.2%），其次是咸阳市（4,480 起）；最低的是铜川市（1,234 起）。",
  "followups": ["按月看2026年报警总数趋势", "2026年各报警类型的报警总数", "2026年报警总数最高的5个企业"],
  "engine": "local",
  "confidence": 1.0,
  "result_type": "bar",
  "status": "ok",
  "error": "",
  "trace": {
    "decision": "route",
    "chosen": "metric",
    "candidates": [{"path": "metric", "score": 1.0, "reason": "语义层解析：报警总数 / 地市 / 2026年"}],
    "thresholds": {"route": 0.72, "clarify": 0.4},
    "rules_hit": [],
    "plan": {"metrics": ["报警总数"], "dimensions": ["地市"], "time": {"start": "2026-01-01", "end": "2027-01-01", "label": "2026年"}, "granularity": null, "filters": [], "top_n": null, "order": "desc", "share": false, "detail": false, "confidence": 1.0},
    "entities": {},
    "llm_available": false,
    "engine_mode": "auto",
    "role": {"id": "province", "name": "省厅监管员"}
  },
  "session_title": "2026年各市的报警总数"
}
```

**其他 `result_type`**：`kpi`（单值指标卡）、`line`/`pie`/`bar`（图表）、`table`（表格/明细）、`api`（业务接口卡片，`trace.api.deep_link` 为深链）、`faq`（知识问答）、`clarify`（澄清，`trace.options` 为可点击选项）、`refused`（拒答）、`text`（错误/提示）。

**对话与综合搜索新增的 `result_type`**

| result_type | 含义 | 关键字段 |
|---|---|---|
| `search` | 综合搜索：一次返回多个结果块（实体卡 + 指标/知识/功能/FAQ） | `trace.blocks[]`、`trace.context`、`trace.search` |
| `multi` | 复合问题：拆成多个子问题分别执行后合并 | `trace.blocks[]`（每块含独立 `sql`/`chart`/`trace`）、`trace.sub_questions` |
| `analysis` | 归因分析（为什么/原因）：本期 vs 上期按维度拆解 | `trace.analysis`（基准、对比期、维度、贡献率）、`trace.blocks[]` |
| `chitchat` | 闲聊/能力介绍/感谢 | `trace.capabilities`（当前包指标/维度/实体/知识/接口/功能统计） |

**`trace.blocks[]` 统一结构**（`search`/`multi`/`analysis` 共用）

```json
{
  "kind": "entity | knowledge | module | api | metric | analysis | faq | pack",
  "title": "企业 · 西安长安客运有限公司",
  "result_type": "entity | knowledge | module | api | table | faq",
  "insight": "找到企业「西安长安客运有限公司」（长安客运 · 道路客运 · B）。",
  "columns": [], "rows": [], "row_count": 0, "chart": {}, "sql": "", "explanation": "",
  "followups": ["它2026年的报警总数", "它2026年各月的报警总数趋势"],
  "score": 0.99,
  "trace": {"entity": {"name": "企业", "id": "E001", "label": "西安长安客运有限公司", "fields": [], "route": "/sub/enterprise/E001"}},
  "context": {"entity": "企业=西安长安客运有限公司"}
}
```

**`trace.context`**：本轮生效的上下文（实体、时间、指标、维度、粒度、筛选），前端在输入框上方展示为可清除的 chips；下一轮指代（它/该车/这家门店）据此注入筛选。

**跨业务频道建议（`kind=pack`）**：当前业务频道未覆盖问题时，引擎检索其他已导入业务包的知识/实体/功能，返回 `result_type=search`、`trace.search.mode=cross_pack`、`trace.blocks[0].kind=pack`，块内 `trace.pack` 含 `{id, name, description, question, hits}`；前端渲染「切换到该业务频道并提问」按钮。

> 搜索/交易边界：订票、支付、下单、退款、审批、删除/修改数据等请求在 `/api/ask` 与 `/api/search` 中均返回 `status=refused`、`trace.decision=out_of_scope`、`trace.transaction`，不调用 LLM 生成 SQL；命中指标/FAQ/API/知识的问题不误判。

**`POST /api/ask` 响应示例（综合搜索 `search`）**

```json
{
  "question": "西安长安客运有限公司",
  "path": "search",
  "result_type": "search",
  "insight": "找到企业「西安长安客运有限公司」（长安客运 · 道路客运 · B）。",
  "followups": ["它2026年的报警总数", "它2026年各月的报警总数趋势", "2026年各报警类型的报警总数"],
  "trace": {
    "decision": "search",
    "search": {"mode": "entity", "entity": "企业", "score": 0.99},
    "blocks": [
      {"kind": "entity", "title": "企业 · 西安长安客运有限公司", "result_type": "entity", "score": 0.99, "trace": {"entity": {"id": "E001", "label": "西安长安客运有限公司", "route": "/sub/enterprise/E001"}}},
      {"kind": "metric", "title": "2026年报警总数", "result_type": "kpi", "rows": [["报警总数", 1234]], "sql": "SELECT COUNT(a.alarm_id) ..."}
    ],
    "context": {"entity": "企业=西安长安客运有限公司"}
  }
}
```

**`POST /api/ask` 响应示例（归因分析 `analysis`）**

```json
{
  "question": "为什么2026年报警总数下降？",
  "path": "analysis",
  "result_type": "analysis",
  "insight": "2026年报警总数 6,900 起，较 2025 年 9,965 起减少 3,065 起（-30.8%）。按报警类型看，疲劳驾驶减少 1,805 起（贡献 26.3%）、超速减少 1,260 起（贡献 18.3%）……",
  "trace": {
    "decision": "analysis",
    "analysis": {"metric": "报警总数", "current": {"label": "2026年", "value": 6900}, "previous": {"label": "2025年", "value": 9965}, "change": -3065, "change_pct": -30.8, "dimensions": ["报警类型", "地市"]},
    "blocks": [
      {"kind": "analysis", "title": "按报警类型拆解", "result_type": "bar", "columns": ["报警类型", "2026年", "2025年", "变化", "贡献率"], "rows": [["疲劳驾驶", 1200, 3005, -1805, 26.3]]}
    ]
  }
}
```

**`POST /api/ask` 响应示例（复合问题 `multi`）**

```json
{
  "question": "查一下陕A00001现在在哪，顺便看看它今年的报警数",
  "path": "multi",
  "result_type": "multi",
  "trace": {
    "decision": "multi",
    "sub_questions": ["查一下陕A00001现在在哪", "看看它今年的报警数"],
    "blocks": [
      {"kind": "api", "title": "车辆实时位置", "result_type": "api", "trace": {"api": {"name": "车辆实时位置", "deep_link": "/sub/vehicle/V00002"}}},
      {"kind": "metric", "title": "2026年报警总数", "result_type": "kpi", "rows": [["报警总数", 37]], "sql": "SELECT COUNT(a.alarm_id) ... WHERE v.plate_no = '陕A00001' ..."}
    ],
    "context": {"entity": "车辆=陕A00001"}
  }
}
```

### 5.2 配置包

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/packs` | 配置包列表（含指标/维度/术语/示例/API 数量与是否启用） |
| GET | `/api/packs/active` | 当前启用包完整 JSON |
| GET | `/api/packs/{id}/export` | 导出配置包 JSON（含 `meta`） |
| POST | `/api/packs/import` | 导入。Body：`{pack, activate?, name?}`；校验失败返回 400 + `issues` |
| POST | `/api/packs/{id}/activate` | 启用配置包 |
| PUT | `/api/packs/{id}` | 修改名称/版本/描述 |
| POST | `/api/packs/{id}/validate` | 校验当前配置（含数据源表存在性） |
| POST | `/api/packs/{id}/snapshot` | 创建快照。Body：`{note}` |
| GET | `/api/packs/{id}/snapshots` | 快照列表 |
| POST | `/api/packs/{id}/restore` | 回滚。Body：`{version_id}` |

### 5.3 配置 CRUD

| 资源 | 列表 | 新增 | 修改 | 删除 |
|---|---|---|---|---|
| 指标 | `GET /api/packs/{id}/metrics` | `POST /api/packs/{id}/metrics` | `PUT /api/metrics/{mid}` | `DELETE /api/metrics/{mid}` |
| 维度 | `GET /api/packs/{id}/dimensions` | `POST /api/packs/{id}/dimensions` | `PUT /api/dimensions/{did}` | `DELETE /api/dimensions/{did}` |
| 术语 | `GET /api/packs/{id}/terms` | `POST /api/packs/{id}/terms` | `PUT /api/terms/{tid}` | `DELETE /api/terms/{tid}` |
| 示例 | `GET /api/packs/{id}/examples` | `POST /api/packs/{id}/examples` | `PUT /api/examples/{eid}` | `DELETE /api/examples/{eid}` |
| API 工具 | `GET /api/packs/{id}/apis` | `POST /api/packs/{id}/apis` | `PUT /api/apis/{aid}` | `DELETE /api/apis/{aid}` |
| FAQ | `GET /api/packs/{id}/faqs` | `POST /api/packs/{id}/faqs` | `PUT /api/faqs/{fid}` | `DELETE /api/faqs/{fid}` |
| 路由 | `GET /api/packs/{id}/routing` | — | `PUT /api/packs/{id}/routing` | — |
| 角色 | `GET /api/packs/{id}/roles` | — | `PUT /api/packs/{id}/roles/{rid}` | — |
| 数据字典 | `GET /api/packs/{id}/schema` | — | `PUT /api/packs/{id}/tables/{table}`、`PUT /api/packs/{id}/columns/{table}/{column}` | — |
| API 测试 | `POST /api/apis/{aid}/test` | 用示例参数调用并返回结果 | | |

> 新增示例会先经护栏试执行，SQL 不合法返回 400；API 工具可在后台用「测试」按钮以示例参数试调用（`POST /api/apis/{id}/test`）。

### 5.4 数据源

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/datasources` | 数据源列表（含表数量） |
| POST | `/api/datasources` | 注册。Body：`{name, kind: "sqlite"|"url", location, description?}`；注册时内省，失败自动回滚 |
| DELETE | `/api/datasources/{id}` | 删除（内置演示源不可删） |
| GET | `/api/datasources/{id}/schema` | 内省表/字段/行数/样例值 |

### 5.5 运营与评测

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/overview` | 运营概览：总问数、自动解决率、平均耗时、会话数、开放缺口、正反馈率、路径分布、最近问题、Top 问题、最近评测 |
| GET | `/api/logs?limit=&path=&status=` | 审计日志（含 trace） |
| GET | `/api/gaps?status=` | 能力缺口列表 |
| POST | `/api/gaps/{id}/dismiss` | 忽略缺口 |
| POST | `/api/gaps/{id}/to-example` | 缺口转示例。Body：`{sql}`；校验通过后写入示例库 |
| GET | `/api/feedback?limit=` | 反馈列表（关联问题与路径） |
| GET | `/api/eval/cases` | 当前包评测题（交通 35 / 零售 13 / 设备维保 15 / 政务热线 16 题） |
| POST | `/api/eval/run` | 运行评测。Body：`{mode?, pack_id?}`；返回 `{total, passed, accuracy, routing_accuracy, details}`；按 `pack_id` 使用对应配置包与基准题 |
| GET | `/api/eval/last` | 最近一次评测 |
| GET | `/api/eval/history` | 评测历史（含各包历史记录） |
| POST | `/api/eval/search` | 运行搜索/边界基准（16 题）。Body：`{pack_id?}`；返回 `{total, passed, accuracy, details}` |
| GET | `/api/eval/search/last` | 最近一次搜索评测结果 |

### 5.6 系统与演示宿主

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查：状态、LLM 配置（脱敏）、启用包、数据源、数据截至日 |
| GET | `/api/settings` | 模型与运行设置（API Key 脱敏为 `sk-****`） |
| PUT | `/api/settings` | 修改 `base_url/model/mode/api_key`（`api_key="__clear__"` 清空） |
| POST | `/api/settings/test` | 测试大模型连接（发送一条极短消息） |
| GET | `/api/dashboard` | 监管大屏数据（KPI、趋势、地市分布、报警类型、企业排名、实时报警流） |
| GET | `/api/sub/vehicle/{vehicle_id}` | 车辆详情子模块数据（档案、月度趋势、近期报警） |
| GET | `/api/sub/enterprise/{enterprise_id}` | 企业档案子模块数据（指标、车辆、报警分布） |
| GET | `/mock-api/vehicle_location?plate=` | 模拟业务接口：实时位置 |
| GET | `/mock-api/vehicle_profile?plate=` | 模拟业务接口：车辆档案 |
| GET | `/mock-api/enterprise_profile?enterprise_id=` | 模拟业务接口：企业档案 |
| GET | `/mock-api/driver_profile?plate=` | 模拟业务接口：驾驶员档案 |
| GET | `/api/embed/config` | 嵌入配置：是否配置密钥、TTL、SDK 与示例宿主路径 |
| POST | `/api/embed/session` | 校验嵌入 token。Body：`{token}`；返回 `{ok, user, role_id, pack_id, expires_at, claims}`；无效返回 401 |
| GET | `/mcp` | MCP 服务发现：协议、工具列表、只读标记 |
| POST | `/mcp` | MCP JSON-RPC 2.0：`initialize` / `tools/list` / `tools/call` / `ping`；支持批量与通知（202） |

### 5.7 错误码

| HTTP | 场景 | 响应 |
|---|---|---|
| 400 | 问题为空、配置包校验失败、SQL 未通过护栏、纠正 SQL 非法、数据源文件不存在/连接失败 | `{"detail": "..."}` 或 `{"detail": {"message": "...", "issues": {"errors": [], "warnings": []}}}` |
| 404 | 配置包/会话/消息/数据源/快照/车辆/企业不存在 | `{"detail": "..."}` |
| 500 | 未预期异常（引擎内部已捕获并转为 `status=error` 的消息） | FastAPI 默认 |

> 问数过程中的业务失败（SQL 执行失败、LLM 失败、API 失败、拒答、澄清）**不返回 HTTP 错误**，而是返回 `status` 为 `error/clarify/refused` 的消息对象，保证前端对话流不中断、审计可追溯。

---

## 6. MCP 暴露设计（只读，已实现）

`GET /mcp` 返回服务发现；`POST /mcp` 提供 JSON-RPC 2.0（`initialize` / `ping` / `tools/list` / `tools/call`，支持批量与通知 202）。当前只读工具：

| MCP 工具 | 输入 | 输出 | 对应 API |
|---|---|---|---|
| `zhiwen_search` | `query, role_id?, pack_id?` | 多源检索结果块、总数、导语、追问 | `POST /api/search` |
| `zhiwen_ask` | `question, role_id?, pack_id?` | 结论、表格数据、SQL、路由证据 | `POST /api/ask` |
| `zhiwen_list_metrics` | `pack_id?` | 指标名称、别名、口径说明、单位 | `GET /api/packs/{id}/export` |
| `zhiwen_get_pack` | `pack_id?` | 配置包元信息、能力统计、角色列表 | `GET /api/packs/{id}/export` |

设计约束：MCP 工具复用同一套引擎、护栏、权限与交易边界；`role_id` 由调用方传入，未知角色返回工具错误；不暴露交易、写操作、配置修改或任意 SQL 执行；写操作未来走独立 Action 网关（授权 + 审批 + 审计 + 回滚）。当前传输为 HTTP JSON-RPC；stdio/SSE 与 OAuth 认证列入生产化路线。

---

## 7. 数据保留与备份

| 数据 | 保留策略（建议） | 备份 |
|---|---|---|
| `messages` / `audit_logs` | 在线 180 天，之后归档到冷存储 | 每日全量 + WAL 增量 |
| `gaps` / `feedback` | 长期保留（运营资产） | 随应用库 |
| `pack_versions` | 保留最近 50 个快照/包 | 随应用库；导出 JSON 另存 |
| `eval_runs` | 保留最近 100 次 | 随应用库 |
| 演示库 `demo_transport.db` | 可由 `seed_demo.py` 重建 | 无需备份 |
| 演示库 `demo_retail.db` | 可由 `seed_retail.py` 重建 | 无需备份 |
| 演示库 `demo_maintenance.db` | 可由 `seed_maintenance.py` 重建 | 无需备份 |
| 演示库 `demo_gov.db` | 可由 `seed_gov.py` 重建 | 无需备份 |

---

## 8. 2.2.0 增补：企业认证、多租户、Action 网关与 MCP 生产化

### 8.1 通用请求头与租户上下文

| 请求头 / 来源 | 说明 |
|---|---|
| `X-Tenant-Id` | 租户 ID（`[A-Za-z0-9_-]{1,64}`）；非法值回退 `default`；会话/嵌入令牌/MCP token 中的租户优先 |
| `X-Role-Id` | 非 SSO 场景角色（SSO 会话角色由断言决定，不可由请求体切换） |
| `Authorization: Bearer <token>` | MCP OAuth access token（scope `mcp:read`） |
| Cookie `zhiwen_session` | SSO / 嵌入会话 HMAC Cookie |

### 8.2 认证 API（`backend/app/auth.py`）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/auth/config` | 返回 `auth_required`、OIDC/SAML 是否启用与登录入口 |
| GET | `/api/auth/me` | 当前会话用户；未登录返回 `authenticated=false` |
| GET | `/api/auth/oidc/login?redirect=/` | 生成 state/nonce/PKCE，302 到 IdP authorization_endpoint |
| GET | `/api/auth/oidc/callback` | 校验 state、交换 code、JWKS 校验 ID Token、映射角色/租户、写会话 Cookie |
| GET | `/api/auth/saml/metadata` | SP metadata XML |
| GET | `/api/auth/saml/login?redirect=/` | 生成 AuthnRequest（Redirect 绑定），302 到 IdP SSO |
| POST | `/api/auth/saml/acs` | 校验 XMLDSig 签名/Status/Conditions/Audience/RelayState，写会话 Cookie |
| POST | `/api/auth/logout` | 清除会话 Cookie |

环境变量：`ZHIWEN_AUTH_REQUIRED`、`ZHIWEN_AUTH_SECRET`、`ZHIWEN_AUTH_TTL`、`ZHIWEN_COOKIE_SECURE`、`ZHIWEN_OIDC_ISSUER/CLIENT_ID/CLIENT_SECRET/REDIRECT_URI/SCOPES/DISCOVERY_URL/ROLE_CLAIM/TENANT_CLAIM/PACK_CLAIM/DEFAULT_ROLE/DEFAULT_TENANT`、`ZHIWEN_SAML_IDP_ENTITY_ID/IDP_SSO_URL/IDP_X509_CERT/SP_ENTITY_ID/ACS_URL/DEFAULT_ROLE/DEFAULT_TENANT/CLOCK_SKEW`。

### 8.3 多租户数据模型

- 新增 `tenants(id, name, created_at)`。
- `datasources/packs/sessions/feedback/gaps/audit_logs/eval_cases/eval_runs/search_eval_runs/action_requests` 增加 `tenant_id`（默认 `default`），`init_db()` 自动 `ALTER TABLE` 迁移。
- 租户设置键：`tenant:<tid>:active_pack_id`；默认租户沿用 `active_pack_id`。
- 新租户首次访问按 `is_builtin` 动态克隆全部内置包（`pack-demo` / `pack-retail` / `pack-maintenance` / `pack-gov`）为 `t-<tid>-<pack_id>`，并复制评测集；演示数据源为共享合成库，生产租户应绑定独立数据源。

### 8.4 Action 网关 API（`backend/app/actions.py`）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/actions?status=` | 当前配置包写操作目录 + 当前租户申请记录 |
| POST | `/api/actions/{name}/request` | 申请写操作：`{params, reason, role_id?}`；校验动作/角色/参数；状态 `pending` |
| POST | `/api/actions/{id}/approve` | 管理员审批：`{approve, comment, role_id?}`；`approved` / `rejected` |
| POST | `/api/actions/{id}/execute` | 管理员执行：仅 `approved`；幂等；`executed` / `failed` |
| POST | `/api/actions/{id}/rollback` | 管理员回滚：仅 `executed`；`rolled_back` |

配置包 `routing.actions[]` 字段：`name/title/description/risk/approval_required/roles/params[{name,type,required,max_length,desc}]/handler/rollback_url/enabled`。`handler` 支持 `mock://notify_enterprise`、`mock://create_followup_task` 与 `http(s)://`（POST JSON，带 `X-Idempotency-Key`）。所有状态迁移写 `audit_logs`（`path=action`、`engine=action-gateway`）。

### 8.5 MCP OAuth / SSE / stdio

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/.well-known/oauth-protected-resource` | 受保护资源元数据 |
| GET | `/.well-known/oauth-authorization-server` | 授权服务器元数据 |
| POST | `/api/oauth/token` | `grant_type=client_credentials`；支持 form / JSON / Basic；返回 Bearer token（含 `tenant_id`、`scope`） |
| GET | `/mcp` | 服务发现；OAuth 开启时需 Bearer |
| POST | `/mcp` | JSON-RPC 2.0（Streamable HTTP） |
| GET | `/mcp/sse` | SSE 传输：先返回 `event: endpoint`，再推送 `event: message` |
| POST | `/mcp/messages?session_id=` | 向 SSE 会话提交 JSON-RPC，返回 202 |
| CLI | `scripts/mcp_stdio.py` | stdin/stdout 与 HTTP MCP 桥接，支持 `--url/--token/--tenant` |

环境变量：`ZHIWEN_MCP_CLIENT_ID`、`ZHIWEN_MCP_CLIENT_SECRET`、`ZHIWEN_MCP_TOKEN_TTL`、`ZHIWEN_MCP_REQUIRE_AUTH`。

### 8.6 真实数据源与 JimuReport 配置

- `POST /api/datasources` 的 `kind` 支持 `sqlite` / `url` / `postgresql` / `mysql` / `dm`；非 SQLite 使用 SQLAlchemy URL（如 `postgresql+psycopg2://...`、`mysql+pymysql://...`、`dm+dmPython://...`）；SQL 护栏按方言编译。
- `GET /api/integrations/jimu` 返回 JimuReport 并排集成配置；环境变量 `ZHIWEN_JIMUREPORT_URL`、`ZHIWEN_JIMUREPORT_PUBLIC_URL`、`ZHIWEN_JIMUREPORT_REPORT_ID`。


---

## 9. 2.4.0 增补：插件、子模块与数据接入 API

### 9.1 数据表

- `plugins`：`id`、`name`、`version`、`description`、`kind`、`source`（builtin/directory/api）、`path`、`pack_id`、`manifest_json`、`enabled`、`installed_at`、`updated_at`。

### 9.2 插件 API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/plugins` | 插件列表（含业务包统计与子模块） |
| GET | `/api/plugins/schema` | 插件清单示例、字段说明、接口清单 |
| POST | `/api/plugins/install` | 安装声明式插件（`{plugin, pack, seed}` 或含 `pack`/`seed` 的清单） |
| GET | `/api/plugins/{id}` | 插件详情 |
| POST | `/api/plugins/{id}/enable` | 启用（配置包缺失时按清单重装） |
| POST | `/api/plugins/{id}/disable` | 停用（当前业务包指向它时切回默认包） |
| DELETE | `/api/plugins/{id}` | 卸载外部插件（内置不可卸载） |
| POST | `/api/plugins/reload` | 重载 `plugins/` 目录 |

### 9.3 子模块 API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/submodules` | 当前业务包（或 `?pack_id=`）子模块注册表 |
| GET | `/api/submodules/{id}` | 单个子模块定义 |
| GET | `/api/submodules/{id}/entities?limit=20` | 实体子模块样例实体 |
| GET | `/api/submodules/{id}/{entity_id}` | 通用实体详情（字段、lookup、关联表） |

### 9.4 数据接入 API

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/datasources/ingest` | 上传 CSV/JSON（`name`、`content`、`format`、`table_name`、`activate`、`description`），自动建表并生成配置包 |


---

## 10. 2.5.0 增补：场景中心 API 与 9 个目录插件数据源

### 10.1 场景中心 API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/scenarios` | 返回 13 个业务场景：`id`、`pack_id`、`name`、`category`、`tagline`、`description`、`examples`、`submodules`、`benchmark`、`plugin_id` 等 |

`/api/engine/capabilities` 同步增加 `scenario_count`、`scenarios` 与场景中心入口。

### 10.2 目录插件数据源

| 插件 | 数据源文件 | 表与规模 |
|---|---|---|
| `healthcare` | `data/plugins/plugin-healthcare.db` | 5 医院、10 科室、1,150 条门诊记录 |
| `education` | `data/plugins/plugin-education.db` | 5 学校、12 班级、6 科目、1,656 条成绩记录 |
| `tourism` | `data/plugins/plugin-tourism.db` | 6 景区、414 条日客流记录 |
| `agriculture` | `data/plugins/plugin-agriculture.db` | 5 农场、12 地块、6 作物、276 条记录 |
| `logistics` | `data/plugins/plugin-logistics.db` | 6 网点、12 线路、276 条记录 |
| `community` | `data/plugins/plugin-community.db` | 6 小区、12 栋楼、276 条记录 |
| `restaurant` | `data/plugins/plugin-restaurant.db` | 8 门店、12 菜品、2,208 条记录 |
| `ecommerce` | `data/plugins/plugin-ecommerce.db` | 6 主播、12 商品、1,656 条记录 |
| `energy` | `data/plugins/plugin-energy.db` | 4 园区、276 条月度能耗记录 |

数据由插件内 CSV 在首次启动时确定性导入；`data/plugins/` 为运行时目录，不进入 Git。


---

## 11. 2.6.0 增补：通用搜索与收录 API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/catalog` | 收录概览：统计、类型、热门搜索、13 场景、外部来源 |
| GET | `/api/catalog/entries` | 收录条目：`kind`、`pack_id`、`q`、`limit`、`offset` |
| POST | `/api/catalog/reindex` | 清空缓存并重建收录索引 |
| GET | `/api/search/universal` | 全局搜索：`q`、`kind`、`pack_id`、`role_id`、`limit` |
| GET | `/api/search/suggest` | 搜索建议：`q`、`role_id`、`limit` |

结果字段：`id`、`kind`、`kind_label`、`title`、`snippet`、`pack_id`、`scenario`、`category`、`tags`、`link`、`link_type`、`action`、`question`、`meta`、`score`。


---

## 12. 2.7.0 增补：多引擎检索 API

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/search/engines` | 9 个可插拔检索引擎：`id`、`name`、`description`、`weight`、`kinds`、`entries`、`status`；`web` 带 `providers` |
| GET | `/api/search/multi` | 多引擎检索：`q`、`engines`（逗号分隔，可省略）、`kind`、`pack_id`、`role_id`、`limit` |
| GET/POST | `/api/documents` | 文档列表 / 上传或粘贴文档（TXT/MD/HTML/CSV/JSON/DOCX/PDF） |
| GET/DELETE | `/api/documents/{id}` | 文档详情（含切片）/ 删除文档 |
| POST | `/api/search/click` | 记录结果点击 |
| GET | `/api/search/analytics` | 搜索分析（`days` 默认 7） |
| GET/POST/DELETE | `/api/search/synonyms` | 同义词管理 |
| GET/POST/DELETE | `/api/search/extras` | 自定义外部收录管理 |
| GET/POST/DELETE | `/api/search/pins` | 查询置顶结果管理 |
| GET | `/api/search/online` | 在线搜索：`q`、`providers`、`limit`、`timeout`、`rewrite`、`summarize` |
| GET | `/api/connections/overview` | API 接入总览：在线搜索、业务连接、大模型设置、接入端点 |
| PUT | `/api/connections/online` | 全局启用/关闭在线搜索：`{enabled}` |
| PUT | `/api/connections/online/{provider_id}` | 保存提供方：`{base_url, api_key, enabled}`；`api_key="__clear__"` 清空 |
| POST | `/api/connections/online/{provider_id}/test` | 测试单个在线搜索提供方 |
| POST | `/api/connections/online/test-all` | 测试所有已配置/可配置提供方 |
| GET | `/api/connections/business` | 业务 API 连接列表与统计（Key 脱敏） |
| POST | `/api/connections/business` | 新增/更新业务 API 连接 |
| DELETE | `/api/connections/business/{cid}` | 删除业务 API 连接 |
| POST | `/api/connections/business/{cid}/test` | 只读 GET 测试业务 API 连接 |

`/api/search/multi` 返回字段：`query`、`engines`、`total`、`results`、`groups`、`engine_stats`、`took_ms`；每条结果在原有字段基础上增加 `matched_engines`、`engine_scores`、`score`；2.9.0 增加 `pinned` 与 `kind=document` 结果（链接带 `q`/`chunk`）。`/api/engine/capabilities` 增加 `search_engines` 摘要、`online_search`、`business_connections` 与文档数。`/api/catalog` 外部来源 44 个 + 自定义收录，基础收录 4,345 条 + 文档切片；在线搜索结果不进入本地收录索引，按 `kind=web` 实时返回。

2.9.0 新增表：`documents`、`document_chunks`、`search_events`、`search_synonyms`、`catalog_extras`、`search_pins`；均带 `tenant_id`（`document_chunks` 通过 `document_id` 归属文档）。

2.10.0 新增接口：`GET /api/delivery/overview`（项目式交付概览：阶段/交付物/验收/演示脚本）与 `GET /api/delivery/package`（zip 交付包：项目计划、验收清单、演示脚本、上线检查、配置包、manifest；不包含密钥）。
