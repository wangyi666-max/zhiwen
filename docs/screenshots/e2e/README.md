# E2E 截图索引（2.10.0）

> 由 `scripts/e2e_verify.py` 在隔离临时库 + 真实 HTTP + 无头 Chrome 下生成；共 54 张。2.10.0 新增极简首页、语音搜索结果、更多功能页、交付中心、移动端搜索/交付/问数 7 张截图，并刷新搜索首页/结果页/后台/移动端等既有截图：极简首页、底部导航、PWA 安装入口、交付中心五步法等均按新 UI 刷新。其中 `06-architecture.png` 与 `23-scenarios.png` 为整页长图，分别完整展示方案架构与 13 个场景。
> 运行产物输出到 `data/e2e-screenshots/`（不入库），本目录为归档副本。

## 01-chat-home

首页工作台：业务频道、示例问题与搜索/问数入口

![01-chat-home](01-chat-home.png)

## 02-chat-answer

问数回答：图表、结论、可核对 SQL、溯源与追问

![02-chat-answer](02-chat-answer.png)

## 03-role-city

角色切换与行级权限（按地市过滤）

![03-role-city](03-role-city.png)

## 04-retail-pack

零售经营分析场景

![04-retail-pack](04-retail-pack.png)

## 05-dashboard

监管大屏

![05-dashboard](05-dashboard.png)

## 06-architecture

方案架构页：能力地图、场景中心与 13 个业务场景矩阵

![06-architecture](06-architecture.png)

## 07-admin-overview

管理后台总览（18 个模块）

![07-admin-overview](07-admin-overview.png)

## 08-admin-eval

后台效果评测：13 个场景基准

![08-admin-eval](08-admin-eval.png)

## 09-embed-demo-host

嵌入宿主示例（向南科技）

![09-embed-demo-host](09-embed-demo-host.png)

## 10-embed-retail

嵌入模式：零售包行级权限

![10-embed-retail](10-embed-retail.png)

## 11-embed-token

嵌入签名令牌模式

![11-embed-token](11-embed-token.png)

## 12-cross-origin-host

跨域 iframe 宿主

![12-cross-origin-host](12-cross-origin-host.png)

## 13-jimu-side-by-side

JimuReport 并排集成（本地模拟报表服务）

![13-jimu-side-by-side](13-jimu-side-by-side.png)

## 14-actions-gateway

Action 写操作网关：申请→审批→执行→回滚

![14-actions-gateway](14-actions-gateway.png)

## 15-mobile-chat

390×844 移动端工作台

![15-mobile-chat](15-mobile-chat.png)

## 16-sso-oidc

OIDC 浏览器登录

![16-sso-oidc](16-sso-oidc.png)

## 17-sso-saml

SAML 2.0 浏览器登录

![17-sso-saml](17-sso-saml.png)

## 18-maintenance-pack

设备维保（制造业）场景

![18-maintenance-pack](18-maintenance-pack.png)

## 19-gov-pack

政务服务热线（12345）场景

![19-gov-pack](19-gov-pack.png)

## 20-energy-plugin

能源园区目录插件场景

![20-energy-plugin](20-energy-plugin.png)

## 21-submodules

子模块中心

![21-submodules](21-submodules.png)

## 22-generic-submodule

通用子模块详情页

![22-generic-submodule](22-generic-submodule.png)

## 23-scenarios

场景中心：13 个业务场景、分类筛选、搜索与基准状态

![23-scenarios](23-scenarios.png)

## 24-scenario-healthcare

医疗门诊运营分析场景

![24-scenario-healthcare](24-scenario-healthcare.png)

## 25-scenario-education

教育校园学情分析场景

![25-scenario-education](25-scenario-education.png)

## 26-scenario-tourism

文旅景区客流分析场景

![26-scenario-tourism](26-scenario-tourism.png)

## 27-scenario-agriculture

农业种植产销分析场景

![27-scenario-agriculture](27-scenario-agriculture.png)

## 28-scenario-logistics

物流配送时效分析场景

![28-scenario-logistics](28-scenario-logistics.png)

## 29-scenario-community

社区物业服务分析场景

![29-scenario-community](29-scenario-community.png)

## 30-scenario-restaurant

餐饮连锁经营分析场景

![30-scenario-restaurant](30-scenario-restaurant.png)

## 31-scenario-ecommerce

直播电商带货分析场景

![31-scenario-ecommerce](31-scenario-ecommerce.png)

## 32-admin-plugins

管理后台插件与子模块：13 个插件（4 内置 + 9 目录插件）

![32-admin-plugins](32-admin-plugins.png)

## 33-admin-ingest

管理后台数据接入：CSV/JSON 自动建模

![33-admin-ingest](33-admin-ingest.png)


## 34-search-home

通用搜索首页：简洁搜索框、9 个检索引擎 chips、6 列统计条、9 张引擎卡、13 个场景入口、36 个外部来源与接入方式。

![34-search-home](34-search-home.png)

## 35-search-results

通用搜索结果：跨场景检索结果、类型筛选、来源场景与直达链接。

![35-search-results](35-search-results.png)

## 36-search-link-hospital

点击搜索结果跳转到医院档案子模块（`/#/sub/hospital/H01`）。

![36-search-link-hospital](36-search-link-hospital.png)

## 37-search-link-education

点击教育指标结果跳转到智能搜索工作台并自动提问「2026年各年级的平均分」。

![37-search-link-education](37-search-link-education.png)


## 38-search-engine-filter

搜索结果页按「语义相似度」单引擎筛选：显示当前引擎、权重与命中条数，结果徽标只保留该引擎。

![38-search-engine-filter](38-search-engine-filter.png)

## 39-engines-architecture

检索引擎架构页 `/#/engines`：搜索框 → 查询理解 → 多引擎召回 → 融合排序 → 直达链接 5 步链路，9 张引擎卡（含互联网搜索）与实时试搜。

![39-engines-architecture](39-engines-architecture.png)

## 40-engines-metric

在架构页点击「指标/维度/问法」引擎卡的「试搜」：左侧各引擎命中条形图，右侧融合排序结果（「2026年各年级的平均分」→ 平均分指标）。

![40-engines-metric](40-engines-metric.png)


## 41-online-search

在线搜索结果页：顶栏「在线搜索已启用」状态、9 个检索引擎 chips、互联网类型筛选与在线结果。

![41-online-search](41-online-search.png)

## 42-api-hub

API 接入窗口 `/#/apis`：在线搜索 7 个提供方（3/7 就绪）、大模型 API、业务系统 API 连接器与外部窗口/iframe/OpenAPI/MCP/嵌入 SDK 接入方式；Wikipedia 测试通过（3 条，1220.5 ms）。

![42-api-hub](42-api-hub.png)

## 43-online-web-results

在线搜索「互联网」tab：Wikipedia / GitHub 实时结果，展示来源提供方、摘要与「打开网页」链接。

![43-online-web-results](43-online-web-results.png)

## 44-document-search

文档知识库搜索结果：搜索「E2E 知识文档」命中 `kind=document` 条目，结果卡显示「文档」徽标、「查看文档」与复制直达链接按钮。

![44-document-search](44-document-search.png)

## 45-document-viewer

文档阅读页 `/#/doc/:id?q=...&chunk=...`：展示文档元信息、标签、片段与命中高亮，支持复制链接与返回搜索。

![45-document-viewer](45-document-viewer.png)

## 46-search-ops

管理后台「搜索运营」：搜索分析 / 同义词 / 自定义收录 / 置顶结果 / 收录索引五个页签；截图展示收录索引浏览、类型筛选、关键词查询与重建索引。

![46-search-ops](46-search-ops.png)

## 47-admin-documents

管理后台「文档知识库」：上传/粘贴文档、文档数/片段数/总字数统计与已收录文档列表（查看/删除）。

![47-admin-documents](47-admin-documents.png)


## 48-simple-search-home

2.10.0 极简首页：搜索框（含语音按钮）、热门搜索、30 秒上手、4 个常用入口与能力概览一行；高级能力默认折叠。

![48-simple-search-home](48-simple-search-home.png)

## 49-voice-search

语音搜索：模拟浏览器语音识别「西安市第一医院」后自动填入并搜索，结果直达医院档案。

![49-voice-search](49-voice-search.png)

## 50-more-page

更多功能页 `/#/more`：安装到手机/电脑、30 秒上手、搜索与知识 / 管理与运营 / 集成与交付三组入口。

![50-more-page](50-more-page.png)

## 51-delivery-center

交付中心 `/#/delivery`：项目式开发五步法、阶段负责人/交付物/验收标准、验收清单与一键下载交付包。

![51-delivery-center](51-delivery-center.png)

## 52-mobile-search

390×844 移动端极简搜索：底部 5 项导航、语音按钮、单列布局无横向溢出。

![52-mobile-search](52-mobile-search.png)

## 53-mobile-delivery

390×844 移动端交付中心：底部导航「交付」高亮，阶段与验收卡片单列展示。

![53-mobile-delivery](53-mobile-delivery.png)

## 54-mobile-chat

390×844 移动端问数：底部导航与输入框（含语音）不重叠，输入框位于导航上方。

![54-mobile-chat](54-mobile-chat.png)

## 55-engine-page

`/#/engine` 决策引擎在线调试台：自动检索「西安市第一医院」，展示 decision、结果、跳转链接与 trace；右侧为业务在上层/引擎在下层的流程与引擎清单。

![55-engine-page](55-engine-page.png)

## 56-engine-refuse

`/#/engine` 输入「帮我订一张去北京的机票」，返回 `refuse` 边界拒答与说明。

![56-engine-refuse](56-engine-refuse.png)

## 2.11.0 说明

2.11.0 新增真人验收截图 10 张，见 [../human/README.md](../human/README.md)。E2E 截图 54 张，覆盖 2.10.0 极简首页/语音/更多/交付/移动端与既有全链路页面；2.11.0 的 404、零结果恢复、交付中心真人验收脚本、手机问数等见真人验收截图。

## 2.12.0 说明

2.12.0 新增 E2E 截图 `55-engine-page.png`、`56-engine-refuse.png`，E2E 截图共 56 张；刷新 `34/35/48/49/50/51/52/53/54` 以反映新增「决策引擎」导航、搜索页企业级决策引擎卡片、交付中心企业级决策引擎区块与手机端变化。真人验收截图新增 `human-11-engine-page.png`、`human-12-engine-refuse.png`，共 12 张。


## 57-design-system-search

2.13.0 墨蓝·决策中枢搜索首页：深墨蓝顶栏与 hero、白色搜索框、常用入口与能力条。

![57-design-system-search](57-design-system-search.png)

## 58-command-palette

`Ctrl/Cmd+K` 命令面板：工作区/平台与集成/管理后台分组、过滤与键盘导航。

![58-command-palette](58-command-palette.png)

## 59-design-system-chat

2.13.0 智能问数工作台：深墨蓝侧栏/顶栏 + 浅色工作区 + 侧栏“管理后台”入口。

![59-design-system-chat](59-design-system-chat.png)

## 2.13.0 说明

2.13.0 新增 E2E 截图 `57-design-system-search.png`、`58-command-palette.png`、`59-design-system-chat.png`，E2E 截图共 59 张；刷新搜索首页/结果、引擎页、交付中心、更多页、问数、后台与移动端截图以反映墨蓝·决策中枢设计系统、命令面板与正式措辞。真人验收截图新增 `human-13-command-palette.png`、`human-14-design-system-chat.png`，共 14 张。

## 60-engine-snippets

2.14.0 决策引擎接入代码：cURL / JavaScript / Python / MCP 四个 tab、复制按钮与 Toast、深色代码块与 foot 说明。

![60-engine-snippets](60-engine-snippets.png)

## 61-admin-desktop

2.14.0 桌面端管理后台：`.subnav` 保留 18 个模块入口，手机下拉选择器在桌面隐藏。

![61-admin-desktop](61-admin-desktop.png)

## 62-mobile-search-results

2.14.0 手机搜索结果：标题/摘要查询词高亮、sticky 搜索框、结果卡与操作按钮在视口内。

![62-mobile-search-results](62-mobile-search-results.png)

## 63-mobile-engine

2.14.0 手机决策引擎：查询框独占一行、接入代码块内部横向滚动不出屏、4 个 tab 可换行。

![63-mobile-engine](63-mobile-engine.png)

## 64-mobile-admin

2.14.0 手机管理后台：原生 `<select>` 按 3 个分组列出 18 个模块并切换到文档知识库，底部导航保持“文档”激活。

![64-mobile-admin](64-mobile-admin.png)

## 2.14.0 说明

2.14.0 新增 E2E 截图 `60-engine-snippets.png`、`61-admin-desktop.png`、`62-mobile-search-results.png`、`63-mobile-engine.png`、`64-mobile-admin.png`，E2E 截图共 65 张；2.14.0 E2E 共 501 项全部通过。真人验收截图新增 `human-15-engine-snippets.png`、`human-16-mobile-search-results.png`、`human-17-mobile-admin.png`、`human-18-mobile-engine.png`，共 20 张；Chrome 与 Edge 均 219 passed / 0 failed / 0 skipped。另见 `docs/screenshots/android/README.md`（真实 Android 模拟器实测记录与 Chrome TCG 崩溃边界）。

## 65-demo-tour

2.14.0 演示导览弹窗：5 步看懂智问（通用搜索 → 结果直达 → 智能问数 → 决策引擎 → 交付中心），点击“去引擎”跳转决策引擎。

![65-demo-tour](65-demo-tour.png)
