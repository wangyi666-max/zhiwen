# E2E 截图索引（2.5.0）

> 由 `scripts/e2e_verify.py` 在隔离临时库 + 真实 HTTP + 无头 Chrome 下生成；共 37 张。其中 `06-architecture.png` 与 `23-scenarios.png` 为整页长图，分别完整展示方案架构与 13 个场景。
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

管理后台总览（16 个模块）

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

通用搜索首页：简洁搜索框、8 个检索引擎 chips、6 列统计条、8 张引擎卡、13 个场景入口、36 个外部来源与接入方式。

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

检索引擎架构页 `/#/engines`：搜索框 → 查询理解 → 多引擎召回 → 融合排序 → 直达链接 5 步链路，8 张引擎卡与实时试搜。

![39-engines-architecture](39-engines-architecture.png)

## 40-engines-metric

在架构页点击「指标/维度/问法」引擎卡的「试搜」：左侧各引擎命中条形图，右侧融合排序结果（「2026年各年级的平均分」→ 平均分指标）。

![40-engines-metric](40-engines-metric.png)
