# 智问 ZhiWen · 企业级检索与决策引擎

[![CI](https://github.com/wangyi666-max/zhiwen/actions/workflows/ci.yml/badge.svg)](https://github.com/wangyi666-max/zhiwen/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](backend/requirements.txt)
[![React 18](https://img.shields.io/badge/React-18-61DAFB.svg)](frontend/package.json)

> 一个**业务无关**的对话式搜索与问数引擎 + 一个**独立管理后台**。业务差异全部通过「业务配置包」导入，不改引擎代码。
> 一个入口同时检索**指标、实体、业务接口、知识文档、功能入口**；支持多轮追问、复合问题、指代与归因分析。
<details>
<summary>版本演进记录（2.8.0 → 2.14.0，点击展开）</summary>

> 2.8.0 把通用搜索升级为**真正联网的多引擎检索架构**：前端仍是一个自然搜索框，后端 **9 个可插拔检索引擎**（关键词、语义相似度、指标/维度/问法、实体档案、知识与问答、业务接口、功能与场景、外部收录、**互联网搜索**）并行召回、按权重融合排序；收录 **4,345 条**（13 个业务场景 + **52 个外部来源**），并接入 **7 个在线搜索提供方**（Wikipedia / GitHub / DuckDuckGo 免 Key 默认启用，SearXNG 自建，Tavily / Brave / Serper 填 API Key）。新增 `/#/engines` 检索引擎架构页与 `/#/apis` **API 接入窗口**（在线搜索、大模型 API、业务系统 API 连接器、外部窗口/iframe/OpenAPI/MCP/嵌入 SDK），UI 为白底蓝色链接的搜索产品风格。
> 2.8.1 完成一轮桌面端/移动端 UI/UX 走查：聊天首页滚动与路由滚动重置、移动端顶栏角色切换与布局收紧、搜索页 3×3 引擎网格/热门搜索骨架/结果标签去重、API 接入窗口未配置模型提示；后端 183 passed + 1 skipped、覆盖率 88%，E2E 378 项全部通过。
> 2.8.2 继续做全站 UI、配置与系统优化：修复移动端管理后台导航/横向溢出/卡片标题、写操作与 JimuReport 表格样式、侧栏标签；补齐 `.env.example` 与 [docs/24-配置与运维手册.md](docs/24-配置与运维手册.md)；后端增加 gzip、静态缓存、安全响应头、可配置 CORS、健康检查版本/在线搜索状态；前端增加请求超时、错误边界、无障碍与减少动效；后端 186 passed + 1 skipped、覆盖率 88%（7983/976），E2E 383 项全部通过。
> 2.8.3 完成企业级交付加固：前端 108 个 API 调用与后端 132 条路由核对无缺失；业务 API 连接器增加 SSRF 防护与重定向逐跳校验；在线搜索/连接器按租户隔离；新增 `X-Request-ID`、Dockerfile/docker-compose、`scripts/backup_data.py` 与 [docs/archive/25-企业级交付与部署检查清单.md](docs/archive/25-企业级交付与部署检查清单.md)；后端 190 passed + 1 skipped、覆盖率 88%（8035/986），E2E 383 项全部通过。
> 2.9.0 围绕最初“通用搜索 + 后台收录 + 结果直达”继续扩面：新增**文档知识库**（TXT/MD/HTML/CSV/JSON/DOCX/PDF 上传、自动切片、全文检索、原文高亮直达）、**搜索运营中心**（搜索/点击分析、零结果词、同义词、自定义外部收录、查询置顶、收录索引管理）与**搜索直达增强**（`q/kind/engine` 深链、复制直达链接、最近搜索、点击追踪）；管理后台 16 → 18 个模块；后端 199 passed + 1 skipped、覆盖率 88%（8640/1030），E2E 417 项全部通过，E2E 截图 47 张。详见 [docs/archive/26-文档知识库与搜索运营.md](docs/archive/26-文档知识库与搜索运营.md)。
> 2.10.0 回应“太困难、不是简单上手；手机/电脑都能用；语音识别搜索；项目式开发与向南科技企业交付”：首页收敛为**一个搜索框 + 语音 + 30 秒上手 + 4 个常用入口**，高级能力收进“展开更多能力”和 `/#/more`；新增**浏览器语音搜索**（搜索页识别后自动搜索、问数页填入输入框，不支持时明确降级）、**移动端底部导航 + PWA 安装**（manifest / service worker / 图标）、**交付中心** `/#/delivery`（五步法、验收清单、演示脚本、一键下载交付包）；新增 [docs/archive/27-极简体验与项目式交付.md](docs/archive/27-极简体验与项目式交付.md) 与 [docs/archive/28-同行系统与顶刊研究2026.md](docs/archive/28-同行系统与顶刊研究2026.md)。
> 2.11.0 回应“全方面测试、按真人那种测试、缺什么就安装、全方面大升级”：新增 `scripts/human_acceptance.py` **165 项真人验收**（Chrome 与 Edge 均 165 passed；真实鼠标/键盘/文件上传/下载/断网/后退/手机 390×844/PWA/axe-core）；补上搜索建议键盘导航、后退/前进、零结果恢复、接口重试、404、离线提示、跳过导航、弹窗焦点陷阱、表单标签与图标按钮名称；交付中心新增 11 项真人验收脚本与 `05-真人验收脚本.md`；外部收录 44 → 52；新增 [docs/archive/29-真人验收与2.11.0全方面升级.md](docs/archive/29-真人验收与2.11.0全方面升级.md)。
> 2.12.0 回应“不要接业务，业务在上面，企业只要决策引擎”：新增**业务无关的决策引擎 API** `POST /api/engine/decide` 与 `GET /api/engine/manifest`，返回 `search / refuse / empty` 决策、结果与跳转链接；新增在线调试台 `/#/engine`、只读 MCP `zhiwen_decide`、交付包 `06-企业级决策引擎.md`；业务系统在上层调用引擎后自行跳转/办理，引擎不接业务页面、审批、支付、下单；后端 `208 passed + 1 skipped`、E2E `460 passed`、真人验收 Chrome/Edge 均 `175 passed`；CI [run 52119618858](https://github.com/wangyi666-max/zhiwen/actions/runs/52119618858) 三个 job 全绿；详见 [docs/archive/30-引擎与业务解耦.md](docs/archive/30-引擎与业务解耦.md)。
> 2.13.0 回应“把智问当作正规企业级独立开发项目，从架构、网站到每个 UI 元素都规划好；参考 GitHub 高端设计仓库、老师与工程师对话、会议记录、沟通截图、JimuReport、同行与顶刊研究，独立找到自己的方向，不照搬同行；不要再用子交付/只交决策引擎等口语”：新增**墨蓝·决策中枢（Ink Navy Decision OS）企业级设计系统** `frontend/src/design-system.css`（984 行）——深墨蓝侧栏/顶栏/搜索与引擎/交付/更多 hero + 浅色工作区 + 电光蓝/青色信号色 + 等宽数据字体 + 统一卡片/按钮/表格/表单/弹窗；新增 `Ctrl/Cmd+K` 命令面板（24 个页面/功能入口）；搜索/引擎/交付/更多/问数/后台/集成页统一改造；侧栏新增“管理后台”；PWA 主题色 `#0b1628`；措辞统一为“企业级决策引擎 / 企业级项目交付 / 在线调试台 / 企业级交付文档”，交付包文件改为 `06-企业级决策引擎.md`；后端 `208 passed + 1 skipped`、E2E `476 passed / 0 failed / 0 skipped`、真人验收 Chrome `192 passed / 0 failed / 0 skipped` / Edge `192 passed / 0 failed / 0 skipped`；CI [run 52216398928](https://github.com/wangyi666-max/zhiwen/actions/runs/52216398928) 三个 job 全绿；详见 [docs/archive/31-企业级设计系统与2.13.0视觉升级.md](docs/archive/31-企业级设计系统与2.13.0视觉升级.md)。
> 2.14.0 回应“同学反馈还没达到这种效果”“把电脑端和手机端都做到 App 级体验，按真人测试标准验收并清理垃圾”：补齐双端关键交互——搜索标题/摘要按查询词高亮（`mark.zw-hl`）；决策引擎 `/#/engine` 新增“接入代码”区（cURL / JavaScript / Python / MCP 四个 tab、复制按钮与 Toast、深色代码块与说明）；管理后台手机端用原生 `<select>`（3 optgroup × 18 模块）替代侧栏、桌面保留 18 项侧栏；手机恢复命令面板 icon 触发按钮并可打开/聚焦/Esc 关闭；手机结果页搜索框吸顶、结果卡操作按钮在视口内、问数输入提示精简；搜索首页新增“演示导览 · 5 步看懂智问”弹窗（搜索 → 结果 → 问数 → 决策引擎 → 交付一键跳转），搜索结果页新增“用这句话问数”直达问数并自动提问；补齐触控/overscroll/hover 细节；PWA manifest 新增“决策引擎” shortcut、SW 缓存 `zhiwen-v2.14.0`、侧栏显示版本号。后端 `208 passed + 1 skipped`（覆盖率 88%，8777/1034）、E2E `501 passed / 0 failed / 0 skipped`、真人验收 Chrome 与 Edge 均 `219 passed / 0 failed / 0 skipped`；CI [run 52327383608](https://github.com/wangyi666-max/zhiwen/actions/runs/52327383608) / [52328772346](https://github.com/wangyi666-max/zhiwen/actions/runs/52328772346) / [52456890119](https://github.com/wangyi666-max/zhiwen/actions/runs/52456890119) 三个 job 全绿；真实 Android 模拟器在用户自有 InstaBox 云主机（无 KVM TCG）完成启动、ADB、10.0.2.2 网络与 2.14.0 后端 health 验证，页面渲染因 TCG 下 Chrome 崩溃阻塞并如实记录；详见 [docs/32-2.14.0双端体验升级与Android模拟器验证.md](docs/32-2.14.0双端体验升级与Android模拟器验证.md)。
> 2.14.0 增补（阿里云部署）：新增 `deploy/aliyun/` 一键部署脚本（`install.sh`、`update.sh`、`backup.sh`、`healthcheck.sh`、`nginx-zhiwen.conf`）与 [docs/33-阿里云ECS部署指南.md](docs/33-阿里云ECS部署指南.md)，发布 `zhiwen-2.14.0-aliyun-deploy.tar.gz`；部署包本地解压冒烟通过（`/api/health` = `ok 2.14.0`、`/api/search/multi` total 21、`/api/engine/decide` decision `search` results 20、首页标题正常，`healthcheck.sh` 全部通过）；CI [run 52473383046](https://github.com/wangyi666-max/zhiwen/actions/runs/52473383046)（`155bf06`）三个 job 全绿。
> 2.14.0 文档与页面精简：主文档收敛为 5 篇核心文档（00 总览概括版、04 架构概括版、24 运维、32 双端升级、33 阿里云部署），其余 31 篇历史开发/研究/过程文档归档到 `docs/archive/`；方案架构页去掉 13 个业务包长列表，改为「4 内置 + 9 目录插件，共 13 个场景」概括展示，顶栏「业务频道」改为「示例配置包」；同步更新 `docs/screenshots/e2e/06-architecture.png`。
> 2.14.0 结构化判断层（Jev 架构启发）：学习 Jev / TypeSafe System One 开源架构，新增本地离线 `backend/app/jev_judge.py`、`/api/engine/judge` 与 `/#/engine` 示例评审面板；判断在判断层（Noul/Score/Choice + 概率/置信度），决策在代码（真值表策略），不调用外部模型、不需要 Key；评审记录见 `docs/archive/jev-review-2.14.0.md`。
</details>
> 内置 4 个业务包：陕西「两客一危一重」交通监管（24 指标）、零售经营分析（10 指标）、设备维保分析（制造业，12 指标）、政务服务热线分析（12345，12 指标）；另有 9 个目录插件：能源园区、医疗门诊、教育校园、文旅景区、农业种植、物流配送、社区物业、餐饮连锁、直播电商，共 **13 个业务场景**。支持场景中心、后台安装声明式插件、通用子模块运行时与 CSV/JSON 数据接入自动建模——**换包/放插件/传数据即换业务**。未配置大模型时自动使用本地确定性引擎，可完全离线运行。

![通用搜索首页](docs/screenshots/e2e/48-simple-search-home.png)

![检索引擎架构](docs/screenshots/e2e/39-engines-architecture.png)

![问数工作台](docs/screenshots/02-chat-answer-bar.png)

## 这是什么

- **通用搜索（2.8.0 默认首页）**：`/#/search` 是一个简洁搜索框 + 9 个可插拔检索引擎 + 跨场景收录索引 + 实时互联网搜索；支持引擎 chips 限定检索范围、结果 `matched_engines` 徽标、热门搜索、搜索建议、类型筛选（含“互联网”）、13 场景入口、52 个外部权威/公开来源与同行参考；每条结果带链接，点击后按类型跳转到业务档案、问数、场景或外链。`/#/engines` 展示「搜索框 → 查询理解 → 多引擎召回 → 融合排序 → 直达链接」全链路、9 张引擎卡与实时试搜。详见 [docs/archive/21-通用搜索与收录跳转.md](docs/archive/21-通用搜索与收录跳转.md) 与 [docs/archive/22-多引擎检索架构.md](docs/archive/22-多引擎检索架构.md)。
- **文档知识库与搜索运营（2.9.0）**：`/#/admin/documents` 上传/粘贴文档，自动提取文本、切片并进入收录索引；`/#/doc/:id` 展示全文、命中高亮与片段定位；`/#/admin/searchops` 提供搜索分析、零结果词补收录、同义词、自定义外部收录、查询置顶与收录索引管理；搜索页支持 `q/kind/engine` 深链、复制直达链接、最近搜索与置顶徽标。详见 [docs/archive/26-文档知识库与搜索运营.md](docs/archive/26-文档知识库与搜索运营.md)。
- **企业级设计系统与命令面板（2.13.0）**：`frontend/src/design-system.css` 定义“墨蓝·决策中枢”设计系统：深墨蓝 chrome（侧栏/顶栏/搜索顶栏/搜索与引擎/交付/更多 hero）+ 浅色工作区 + 电光蓝/青色信号色 + 等宽数据字体；`Ctrl/Cmd+K` 命令面板覆盖 24 个页面/功能入口；搜索/引擎/交付/更多/问数/后台/集成页统一卡片、按钮、表格、表单、弹窗与状态色；移动端 390×844 保持底部导航与无横向溢出。详见 [docs/archive/31-企业级设计系统与2.13.0视觉升级.md](docs/archive/31-企业级设计系统与2.13.0视觉升级.md)。
- **双端体验升级与 Android 模拟器验证（2.14.0）**：搜索标题/摘要查询词高亮 `mark.zw-hl`（正则转义）；`/#/engine`“接入代码”区提供 cURL / JavaScript / Python / MCP 四个 tab、复制按钮与 Toast；管理后台手机端原生 select（3 optgroup × 18 模块）替代侧栏；手机命令面板 icon 触发、自动聚焦、Esc 关闭；手机结果页搜索框 sticky、结果卡操作按钮在视口内、问数提示精简；搜索首页“演示导览 · 5 步看懂智问”弹窗与搜索结果页“用这句话问数”直达问数；触控/overscroll/hover 细节；PWA shortcut 新增决策引擎、缓存 `zhiwen-v2.14.0`、侧栏显示版本号。真实 Android 模拟器（用户自有 InstaBox 云主机、无 KVM TCG）完成启动/ADB/网络/2.14.0 后端验证，Chrome 在 TCG 下崩溃导致页面渲染待补测。详见 [docs/32-2.14.0双端体验升级与Android模拟器验证.md](docs/32-2.14.0双端体验升级与Android模拟器验证.md)。
- **企业级决策引擎（2.12.0）**：`POST /api/engine/decide` 输入一句话，返回 `search / refuse / empty`、结果、`link / action` 与 trace；`GET /api/engine/manifest` 给出输入输出契约与集成方式；`/#/engine` 是在线调试台；`/mcp` 提供 `zhiwen_decide`；交付中心新增“企业级决策引擎”区块与 `06-企业级决策引擎.md`。业务系统在上层，引擎只做检索/路由/决策，不执行交易或写操作；没有业务配置包也能用文档、外部收录与互联网搜索运行。详见 [docs/archive/30-引擎与业务解耦.md](docs/archive/30-引擎与业务解耦.md)。
- **真人验收与恢复路径（2.11.0）**：新增 `scripts/human_acceptance.py`（165 项：真实鼠标/键盘/文件上传/下载/断网/后退/手机 390×844/PWA/axe）；搜索支持建议键盘导航、后退/前进、零结果恢复、接口失败重试、404、离线提示；弹窗焦点陷阱、跳过导航、表单标签与图标按钮名称；交付中心新增 11 项真人验收脚本与 `05-真人验收脚本.md`。详见 [docs/archive/29-真人验收与2.11.0全方面升级.md](docs/archive/29-真人验收与2.11.0全方面升级.md)。
- **极简体验、语音搜索与交付中心（2.10.0）**：`/#/search` 第一屏只保留搜索框（含麦克风）、热门搜索、30 秒上手与 4 个常用入口；9 引擎/13 场景/52 外部收录收进“展开更多能力”；`/#/more` 分组收纳 20 个高级入口；`/#/delivery` 提供项目式开发五步法、验收清单、演示脚本与一键交付包（`/api/delivery/package`）；手机端底部导航 + PWA 安装；问数输入框也支持语音。详见 [docs/archive/27-极简体验与项目式交付.md](docs/archive/27-极简体验与项目式交付.md) 与 [docs/archive/28-同行系统与顶刊研究2026.md](docs/archive/28-同行系统与顶刊研究2026.md)。
- **在线搜索与 API 接入**：`/#/apis` 是专门的 API 接入窗口：7 个在线搜索提供方（配置/测试/保存/启用）、大模型 API（测试连接、Key 脱敏）、业务系统 API 连接器（增删改查、只读 GET 测试、自动进入 `api` 引擎与收录索引）、外部窗口/iframe/OpenAPI/MCP/嵌入 SDK 五种接入方式。在线搜索走搜索提供方，大模型只做可选查询改写/摘要与受控 Text2SQL；未配置大模型时自动回退本地确定性引擎。详见 [docs/archive/23-在线搜索与API接入.md](docs/archive/23-在线搜索与API接入.md)。
- **智能搜索（对话式工作台）**：用一句自然语言提问，引擎先做综合检索——同一句话可能同时命中指标、企业/车辆/门店实体、业务接口、知识文档和功能入口，按相关度返回多条结果；也能理解复合问题（「查一下陕A00001现在在哪，顺便看看它今年的报警数」）、指代追问（「它今年有几次报警」）、归因分析（「为什么2026年报警总数下降」）和闲聊/能力介绍（「你能做什么」）。
- **五条回答路径**：语义层指标查询（确定性 SQL 编译）、受控 Text2SQL（LLM + 护栏 + 自修复）、业务 API 工具（含深链跳转子模块）、示例复用、知识问答；低置信度澄清，超范围拒答并记录能力缺口。
- **管理后台（18 个模块）**：把指标、维度、术语规则、示例问答、业务 API、FAQ、路由策略、角色权限、实体/知识/功能检索配置、表/字段注释全部沉淀为可导入导出、可快照回滚的**业务配置包**；并提供效果评测、审计日志、用户反馈、能力缺口闭环、模型设置、文档知识库与搜索运营。
- **搜索/交易边界**：智问是搜索与问数引擎，不是交易系统；订票、支付、下单、退款、审批、删除/修改数据等交易或写操作会明确拒答，不调用 LLM 生成 SQL。
- **独立搜索 API**：`POST /api/search` 只做多源检索，返回实体/指标/知识/功能/接口结果块，支持 `role_id` 行级过滤与 `pack_id` 切换，适合被宿主系统、IM 或 Agent 直接调用。
- **企业嵌入 V2/V3**：`zhiwen-embed.js` SDK + `embed-demo.html` 向南科技示例宿主 + HMAC 签名嵌入令牌；支持 postMessage 提问/切角色/切包/跳转；`/api/messages/{id}/report` 导出 Markdown 报告；`/mcp` 提供只读 MCP 工具（search/ask/list_metrics/get_pack）。
- **示例宿主**：监管大屏 + 车辆/企业子模块，演示「通用搜索入口 + 业务子模块」定位；问数结果中的深链可跳转到业务子模块。
- **13 个业务场景（4 内置 + 9 目录插件）**：交通监管（6 表、1,500 车、60 企业、52,553 条报警）、零售经营（12 门店、30 商品、约 3 万条销售明细）、设备维保（4 车间、24 台设备、约 1,400 条维修工单）、政务服务热线（10 区县、10 部门、约 3,000 条热线工单）；目录插件覆盖能源园区、医疗门诊、教育校园、文旅景区、农业种植、物流配送、社区物业、餐饮连锁、直播电商。顶部下拉或「场景中心」一键切换，每个场景均带 9 题闭卷基准（内置包为 35/13/15/16 题）。
- **场景中心与插件平台**：`/scenarios` 场景中心展示 13 个场景的分类、指标/维度、子模块、闭卷基准与示例问题直达；`plugins/<id>/plugin.json` 自动发现；后台「插件与子模块」可安装/启停/卸载声明式插件；子模块支持 entity / iframe / external，统一 `/sub/<子模块>/<实体>` 通用详情页与「子模块中心」；后台「数据接入」上传 CSV/JSON 自动建表并生成可编辑业务配置包。详见 [docs/archive/19-插件化与通用接入.md](docs/archive/19-插件化与通用接入.md) 与 [docs/archive/20-同行竞品深研与能力对标.md](docs/archive/20-同行竞品深研与能力对标.md)。
- **文档与架构**：主文档收敛为 5 篇核心文档，见 [docs/README.md](docs/README.md)（[项目总览](docs/00-项目总览与交付清单.md)、[总体架构](docs/04-总体架构设计.md)、[配置与运维](docs/24-配置与运维手册.md)、[2.14.0 双端升级](docs/32-2.14.0双端体验升级与Android模拟器验证.md)、[阿里云部署指南](docs/33-阿里云ECS部署指南.md)）；一页架构见 [ARCHITECTURE.md](ARCHITECTURE.md)；早期开发与研究文档归档在 [docs/archive/](docs/archive/README.md)。

## 阿里云 ECS 一键部署（Demo 长期在线）

```bash
wget -O /tmp/zhiwen-deploy.tar.gz https://github.com/wangyi666-max/zhiwen/releases/download/v2.14.0/zhiwen-2.14.0-aliyun-deploy.tar.gz
tar xzf /tmp/zhiwen-deploy.tar.gz -C /opt && cd /opt/zhiwen
bash deploy/aliyun/install.sh   # Nginx 80 + systemd + Python venv（阿里云 PyPI 镜像），完成后访问 http://<公网IP>
```

详见 [docs/33-阿里云ECS部署指南.md](docs/33-阿里云ECS部署指南.md)（安全组、域名/HTTPS、`.env` 安全、备份/更新、Docker 备选、常见问题）。

## 快速启动

环境要求：Windows / macOS / Linux，Python 3.11+（已在 3.13 验证），Node 18+（仅构建前端时需要；`frontend/dist` 不纳入 Git，首次启动会自动构建）。

```bash
git clone https://github.com/wangyi666-max/zhiwen.git
cd zhiwen

# Windows（PowerShell）：自动建虚拟环境、装依赖、构建前端、生成演示库并启动
.\scripts\start.ps1
# 若执行策略受限，可双击或运行：
.\scripts\start.bat
# 指定端口 / 不自动打开浏览器 / 强制重建前端：
.\scripts\start.ps1 -Port 8010 -NoBrowser -Rebuild

# macOS / Linux
chmod +x scripts/start.sh
./scripts/start.sh
```

打开 <http://127.0.0.1:8000> 默认进入通用搜索首页（`/#/search`）；点击「智能搜索工作台」或访问 `/#/chat` 进入对话式问数（前端构建产物由后端同源托管）。

<details>
<summary>手动启动（不使用一键脚本）</summary>

```bash
# 1) 后端依赖
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# 2) 前端构建（需要 Node 18+ 与 pnpm/npm）
cd ../frontend
pnpm install
pnpm build

# 3) 启动
cd ../backend
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

</details>

- 首次启动会自动生成四个内置演示库（`data/demo_transport.db`、`data/demo_retail.db`、`data/demo_maintenance.db`、`data/demo_gov.db`）与应用库 `data/app.db`；`plugins/` 下 9 个目录插件会自动生成 `data/plugins/plugin-*.db`；数据接入上传的库在 `data/uploads/`。`data/*.db`、`data/plugins/`、`data/uploads/` 均已被 `.gitignore` 忽略，不会进入版本库（原因见 [data/README.md](data/README.md)）。
- 重置演示数据：Windows 运行 `.\scripts\reset-demo.ps1`，macOS/Linux 运行 `./scripts/reset-demo.sh`，或删除 `data/*.db` 后重启。
- 开发模式（前后端热更新）：`.\scripts\dev.ps1`（后端 8000，前端 5173 代理到 8000）。
- 接入大模型：管理后台 → 模型设置，或参考 [.env.example](.env.example) 设置环境变量；**不要把 Key 写进代码或提交到仓库**。

### 接入大模型（可选）

管理后台 → 模型设置，填写任意 OpenAI 兼容接口（DeepSeek / 通义千问 / Kimi / GPT / vLLM / Ollama）：

| 配置 | 示例 |
|---|---|
| Base URL | `https://api.deepseek.com` 或 `https://dashscope.aliyuncs.com/compatible-mode/v1` |
| Model | `deepseek-chat` / `qwen-max` / `gpt-4o-mini` |
| API Key | `sk-...`（也可用环境变量 `LLM_API_KEY`） |

引擎模式：`auto`（默认，低置信度问题交给大模型受控 Text2SQL）、`local`（强制离线确定性引擎）、`llm`（优先大模型，失败自动回退语义层）。

> 真实 LLM 验证（2026-12-25 在新目录重新配置并复测）：已接入 OpenAI 兼容接口的 `deepseek-v4.1-flash-free`（Key 仅保存在本机 `data/app.db`，接口脱敏显示）。连接测试成功（约 2.7s）；受控 Text2SQL 在「各市平均每企业报警数」「报警总数除以车辆数」「各市报警总数占全省比例」「各月报警总数环比增长率」等题上生成并执行成功（engine=llm，约 7–19s）；企业角色下模型自动带上 `e.enterprise_name = '西安长安客运有限公司'` 行级约束；坏 SQL 自动修复一次成功；结论润色成功；模型主动拒答（如订机票）转为拒答；LLM 不可用时自动回退语义层。免费模型响应约 7–27 秒，生产建议换更快的模型或内网模型。

### 企业级配置（可选）

完整变量见 [.env.example](.env.example)；常用：

| 场景 | 变量 |
|---|---|
| 嵌入生产模式 | `ZHIWEN_EMBED_SECRET`、`ZHIWEN_EMBED_TTL` |
| 企业 SSO | `ZHIWEN_AUTH_REQUIRED=1`、`ZHIWEN_AUTH_SECRET`、`ZHIWEN_OIDC_*` 或 `ZHIWEN_SAML_*` |
| 多租户 | 请求头 `X-Tenant-Id`；会话/嵌入令牌/MCP token 的 `tenant_id` |
| MCP OAuth | `ZHIWEN_MCP_CLIENT_ID`、`ZHIWEN_MCP_CLIENT_SECRET`、`ZHIWEN_MCP_REQUIRE_AUTH=1` |
| JimuReport 并排 | `ZHIWEN_JIMUREPORT_URL`、`ZHIWEN_JIMUREPORT_PUBLIC_URL`、`ZHIWEN_JIMUREPORT_REPORT_ID` |
| 真实 MySQL 测试 | `ZHIWEN_TEST_MYSQL_URL=mysql+pymysql://user:pass@127.0.0.1:3306/zhiwen_test` |

本地联调可用 `scripts/mock_oidc.py`、`scripts/mock_saml_idp.py` 启动 mock IdP；MCP 本地 stdio 客户端可用 `scripts/mcp_stdio.py --url http://127.0.0.1:8000/mcp --token ...`。

## 演示问题（可直接复制）

| 类型 | 问题 |
|---|---|
| 指标 · 分组 | 2026年各市的报警总数 |
| 趋势 | 按月看2026年报警总数趋势 / 2025年各季度报警总数 |
| 排名 | 2026年处理率最高的5个企业 / 2026年报警总数最少的3个地市 |
| 占比 | 2026年各报警类型的占比 |
| 行业指标 | 2026年各车辆类型的千公里报警数 / 2026年各市的平均在线率 |
| 术语规则 | 2026年两客一危车辆的报警总数 / 2026年高风险企业的报警总数 |
| 明细 | 2026年11月西安市的疲劳驾驶报警明细 |
| 多轮追问 | 先问「2026年各市的报警总数」，再问「那按报警类型看呢」「只看西安市」「换成2025年」「那按月看呢」 |
| 业务 API | 陕A00001现在在哪里？ / 陕A00001的车辆档案 / 查询企业档案：西安长安客运有限公司 |
| 知识问答 | 什么是两客一危一重？ / 每千公里平均报警数怎么计算？ |
| **综合搜索** | 西安长安客运有限公司（实体 + 指标）/ 两客一危（指标 + 知识）/ 哪里看监管大屏？（功能入口） |
| **复合问题** | 查一下陕A00001现在在哪，顺便看看它今年的报警数 |
| **指代追问** | 先问「西安长安客运有限公司」，再问「它2026年的报警总数」「它2026年各月的报警总数趋势」 |
| **归因分析** | 为什么2026年报警总数下降？ / 先问「2026年各市的报警总数」再问「为什么下降？」 |
| **对话能力** | 你好 / 你能做什么 / 谢谢 |
| **换业务包 · 零售** | 顶部切换到「零售经营分析」→ 2026年各品类的销售额 / 钟楼店现在客流多少？ / 查一下钟楼店现在客流多少，顺便看看它今年的销售额 |
| **换业务包 · 设备维保** | 顶部切换到「设备维保分析」→ 2026年各车间的维修费用 / 冲压机A现在状态如何？ / 查一下冲压机A现在状态如何，顺便看看它今年的维修费用 |
| **换业务包 · 政务热线** | 顶部切换到「政务服务热线分析」→ 2026年各区县的工单数 / 2026年按时办结率 / 查一下工单 T20260001 的进度 |
| 澄清 / 拒答 | 2026年各市报警总数环比（进入澄清） / 帮我订一张去北京的机票（拒答并记录能力缺口） |

**数据权限演示**：左下角切换身份——「地市监管员（西安市）」只能看到西安市数据；「企业安全员（示例企业）」只能看到本企业数据且车牌号脱敏；跨企业调用业务 API、跨企业实体检索都会被拒绝。零售包下「钟楼店店长」只能看到钟楼店数据；设备维保包下「一号车间主任」只能看到一号车间；政务热线包下「雁塔区专员」只能看到雁塔区。

## 核心特性

- **通用搜索，不是单一路径问答**：同一句话同时检索指标、实体、接口、知识、功能入口，返回带相关度的多条结果；支持复合问题拆解、指代消解、归因分析、能力介绍。
- **配置驱动、业务无关**：引擎代码不含任何行业词汇；内置 4 个配置包 + 9 个目录插件共 13 个业务场景，换包/放插件即换业务（`POST /api/packs/import` 可继续导入新行业）。
- **确定性优先**：高频问题走语义层 SQL 编译器（指标表达式 + 维度 + 术语规则 + 时间解析），不依赖模型猜口径；LLM 只做受控增强。
- **可离线**：无大模型时，语义解析、综合搜索、路由、SQL 编译、图表推断、结论生成、归因分析、评测全部可运行。
- **可解释**：每次问数记录候选路径、得分、阈值、规则命中、语义解析结果、结果块与最终 SQL（「溯源与依据」面板 + 审计日志）。
- **可治理**：sqlglot AST 护栏（单条 SELECT、表白名单、禁 DDL/DML、自动 LIMIT、只读连接、超时中断）、行级规则注入（含实体检索与 LLM 路径校验）、列级脱敏、全量审计。
- **反馈闭环**：点赞/点踩；「纠正 SQL」校验通过后一键回流为已验证示例；未答问题进入「能力缺口」，可转为示例或忽略。
- **内置评测**：交通 35 题 + 零售 13 题 + 设备维保 15 题 + 政务热线 16 题 + 9 个目录插件各 9 题，共 **160 题闭卷基准**（执行准确率 + 路由准确率），本地确定性引擎基线均 **100%**；搜索/边界基准 16/16。
- **通用引擎能力地图**：`GET /api/engine/capabilities` 与「方案架构」页展示 5 类能力域（理解与对话、搜索与检索、分析与执行、治理与运营、接入与开放）、9 个接入系统、7 种接入模式——一个通用引擎，服务多个业务系统。
- **企业级边界（2.2.0）**：
  - **SSO**：OIDC Authorization Code + PKCE + JWKS/ID Token 校验；SAML 2.0 SP metadata/login/ACS 签名断言校验；HMAC 会话 Cookie；`ZHIWEN_AUTH_REQUIRED=1` 门禁；前端登录页/用户卡/退出。
  - **多租户**：`X-Tenant-Id` / 会话 / 嵌入令牌 / MCP token 租户上下文；配置包、会话、审计、缺口、评测、Action 全隔离；新租户自动克隆内置包与评测集。
  - **MCP 生产化**：OAuth 2.0 client_credentials + Bearer + scope `mcp:read` + 租户；`/mcp/sse` + `/mcp/messages`；`scripts/mcp_stdio.py`；仍严格只读。
  - **Action 网关**：配置化写操作；申请 → 管理员审批 → 执行 → 回滚；幂等、HTTP handler/rollback、全链路审计；不暴露给问数/搜索/MCP；前端 `/actions` 页面。
  - **真实数据库/业务 API**：PostgreSQL 18.6、MariaDB 11.4.5 真实查询通过；达梦 `dm+dmPython` 方言适配（本机无达梦服务，未真实联调）；真实 HTTP 业务 API 测试通过。
  - **跨域 iframe / JimuReport**：不同 origin 宿主页 E2E 通过；`/jimu` 并排页 + 模拟报表服务 E2E 通过（真实 JimuReport Java/MySQL 部署需试点环境联调）。
  - **真实 LLM E2E / 压测 / 移动端**：真实 LLM 专项检查已通过（本轮 2.5.0 以本地确定性引擎全量验收）；200 请求 / 20 并发 0 错误（12.0 QPS，P95 1.94s）；390×844 移动端 E2E 通过。
- **通用性扩展（2.3.0）**：新增设备维保（制造业）与政务服务热线（12345）两个完整内置业务包，四个包共用同一引擎/后台/评测；租户克隆改为按 `is_builtin` 动态克隆；TopN 支持「台」并修复维度名包含取值子串的解析问题。
- **插件化平台（2.4.0）**：`plugins/<id>/plugin.json` 目录插件自动发现；后台安装声明式插件/启停/卸载/重载；通用子模块运行时（entity/iframe/external）与子模块中心；CSV/JSON 数据接入自动建模；`plugins/energy` 能源园区插件（9 题基准 100%）不改引擎代码。
- **场景中心与 13 场景（2.5.0）**：新增 `/scenarios` 场景中心与 `/api/scenarios`；新增 8 个目录插件（医疗、教育、文旅、农业、物流、物业、餐饮、直播电商），目录插件共 9 个、业务场景共 13 个；每个插件 9 题基准 100%，含 2 个业务 API、3 条 FAQ、3 条知识、3 个角色与双子模块；修复「各年级」被误判为「各年」的解析问题。
- **研究依据**：2026 同行与顶刊蒸馏见 [docs/01 第 7 节](docs/archive/01-行业与文献研究.md) 与 [docs/20 同行竞品深研](docs/archive/20-同行竞品深研与能力对标.md)（AtScale 2026、dbt 2026 语义层基准、SMQ 语义层智能体、BIRD-Interact、DABstep、ThoughtSpot Spotter Semantics、Snowflake Cortex Analyst、Databricks Genie、Tableau Pulse、FineChatBI、观远、SwiftAgent、WrenAI/Vanna、Cube/dbt MCP 等）。

## 目录结构

```
backend/                 FastAPI 后端（搜索/问数引擎 + 管理 API + 演示数据）
  app/
    main.py              API 路由与静态托管
    engine.py            问数编排：对话/搜索 → 路由 → 执行 → 增强 → 落库
    conversation.py      对话与综合搜索层：闲聊/能力、复合拆解、实体/知识/功能检索、指代、归因
    planner.py           配置驱动的确定性语义解析与 SQL 编译器
    retrieval.py         候选生成、加权打分、阈值裁决（决策引擎）
    sql_guard.py         sqlglot AST 护栏与只读执行
    apis.py              业务 API 工具（实体抽取、mock/HTTP 调用、权限校验）
    llm.py               OpenAI 兼容网关（受控 Text2SQL、自修复、结论润色）
    insights.py          结论生成、图表推断、追问建议、脱敏
    pack.py              业务配置包加载/导入导出/校验/快照回滚
    plugins.py           插件注册表、目录发现、声明式安装/启停/卸载、seed/API handler
    submodules.py        通用子模块注册表与实体详情运行时
    ingest.py            CSV/JSON 数据接入、自动建表与配置包生成
    demo_pack.py         交通演示配置包（24 指标 / 15 维度 / 7 术语 / 4 API / 3 FAQ）
    retail_pack.py       零售示例配置包（10 指标 / 7 维度 / 3 术语 / 2 API / 3 FAQ）
    maintenance_pack.py  设备维保配置包（12 指标 / 8 维度 / 5 术语 / 2 API / 3 FAQ）
    gov_pack.py          政务服务热线配置包（12 指标 / 8 维度 / 6 术语 / 2 API / 3 FAQ）
    seed_demo.py         交通演示库生成器（合成数据）
    seed_retail.py       零售演示库生成器（合成数据）
    seed_maintenance.py  设备维保演示库生成器（合成数据）
    seed_gov.py          政务服务热线演示库生成器（合成数据）
    evaluation.py        基准评测
    dashboard.py         监管大屏与子模块数据
    auth.py              企业 SSO：OIDC / SAML 2.0 SP / HMAC 会话
    tenant.py            多租户上下文
    actions.py           写操作 Action 网关（申请/审批/执行/回滚/审计）
    mcp_oauth.py         MCP OAuth 2.0 client_credentials
    embed.py             嵌入令牌
    report.py            Markdown 报告
    mcp.py               只读 MCP JSON-RPC
  tests/                 209 个 pytest 用例（208 passed + 1 skipped；含 1 个 MySQL 条件用例）
frontend/                React 18 + TypeScript + Vite + ECharts
  src/pages/             智能搜索 / 子模块中心 / 通用子模块 / 示例宿主大屏 / 管理后台 / 方案架构 / Action 网关 / JimuReport 并排
  src/admin/             后台各配置与运营模块
docs/                    项目式交付文档（研究、架构、PRD、API、评测、路线图、答辩、全流程复盘）
  screenshots/           运行截图（30 张历史 + 59 张 E2E + 14 张真人验收，E2E 位于 e2e/，真人验收位于 human/）
plugins/                 目录插件（9 个：energy / healthcare / education / tourism / agriculture / logistics / community / restaurant / ecommerce）
scripts/                 启动、开发、重置、基准生成、全链路 E2E、压测、mock OIDC/SAML、MCP stdio 桥接
data/                    运行时数据（演示库、应用库；*.db 不进入 Git，见 data/README.md）
.github/                 CI（后端测试 + 基准 + 前端构建）、Issue 模板、PR 模板
CONTRIBUTING.md          贡献指南
SECURITY.md              安全策略与密钥/数据红线
CODE_OF_CONDUCT.md       行为准则
CHANGELOG.md             更新日志
LICENSE / NOTICE         Apache License 2.0 与第三方组件声明
```

## 测试与评测

```bash
cd backend
# Windows 使用 .venv\Scripts\python.exe，macOS/Linux 使用 .venv/bin/python
python -m pytest tests -q          # 208 passed + 1 skipped（未设置 MySQL 环境变量；设置 ZHIWEN_TEST_MYSQL_URL 后 209 passed；含真实 PostgreSQL）
python scripts/human_acceptance.py # Chrome 175 passed / Edge 175 passed / 0 failed / 0 skipped（需先 pnpm install 安装 axe-core）
python -m coverage run --source=app -m pytest tests -q && python -m coverage report -m   # 总覆盖率 88%（8704 statements / 1029 missed）
python -c "from app import evaluation; r = evaluation.run_eval(mode='local'); print(r['accuracy'])"                          # 交通 35 题 100%
python -c "from app import evaluation; r = evaluation.run_eval(mode='local', pack_id='pack-retail'); print(r['accuracy'])"   # 零售 13 题 100%
python -c "from app import evaluation; r = evaluation.run_eval(mode='local', pack_id='pack-maintenance'); print(r['accuracy'])"  # 设备维保 15 题 100%
python -c "from app import evaluation; r = evaluation.run_eval(mode='local', pack_id='pack-gov'); print(r['accuracy'])"       # 政务热线 16 题 100%
python -c "from app import evaluation; r = evaluation.run_eval(mode='local', pack_id='pack-energy'); print(r['accuracy'])"    # 能源插件 9 题 100%
# 其余 8 个目录插件（healthcare/education/tourism/agriculture/logistics/community/restaurant/ecommerce）各 9 题，均 100%
python -c "from app import evaluation; r = evaluation.run_search_eval(); print(r['accuracy'])"                                  # 搜索/边界 16 题 100%
```

全链路 E2E（隔离临时数据 + 真实 HTTP + 无头 Chrome，不触碰本机 `data/app.db` 与真实 Key）：

```bash
# 在仓库根目录执行；Windows 用 backend/.venv/Scripts/python.exe，macOS/Linux 用 backend/.venv/bin/python
backend/.venv/Scripts/python.exe scripts/e2e_verify.py
# 可选：--no-browser 只跑 HTTP；--with-real-llm 跑真实 LLM E2E（只读本机 data/app.db，不打印 Key）；--keep-temp 保留临时数据
# 压测：200 请求 / 20 并发
backend/.venv/Scripts/python.exe scripts/load_test.py --requests 200 --workers 20
```

E2E 覆盖：健康检查、设置脱敏、问数/多轮/报告/CSV/反馈、交易边界与缺口、角色行级/列级/跨企业拒绝、13 个业务场景（4 内置 + 9 目录插件）、场景中心、搜索 API、13 场景基准（160 题）与搜索评测、配置包导出/校验/快照/回滚/导入、插件列表/安装/启停/卸载、通用子模块、CSV 数据接入、大屏/子模块/模拟 API、只读 MCP、嵌入 Demo 宿主、嵌入模式、跨包建议、签名令牌与生产模式拦截；2.2.0 新增多租户隔离、Action 网关、MCP OAuth/SSE/stdio、跨域 iframe、JimuReport 并排、移动端、OIDC/SAML 浏览器登录；2.5.0 新增场景中心与 13 场景浏览器检查、8 个新场景截图、后台插件/数据接入截图；2.6.0 新增通用搜索首页、实体跳转医院档案、教育指标跳转问数、外部收录/接入卡片检查；2.7.0 新增 `/api/search/engines`、`/api/search/multi`、引擎 chips、结果 `matched_engines`、引擎筛选、`/#/engines` 架构页与实时试搜检查；2.8.0 新增在线搜索 API、连接总览、业务 API 创建/搜索/删除、浏览器在线搜索结果、互联网 tab 与 API 接入窗口检查；2.8.1 新增搜索 3 列引擎网格、热门搜索渲染、结果标签去重、API 接入窗口未配置模型提示、移动端角色选择与聊天首页滚动检查；2.8.2 新增写操作表格样式、移动端管理后台子导航/无横向溢出、移动端子模块标题可读等检查；2.9.0 新增文档上传/搜索/原文高亮/删除、同义词、自定义收录、置顶、点击与搜索分析、后台搜索运营/文档知识库、移动端文档页检查；2.10.0 新增极简首页折叠/展开、30 秒上手、PWA manifest/service worker、模拟语音识别自动搜索、更多功能页、交付中心与 zip 交付包、移动端搜索/交付/问数无横向溢出与输入框不被底部导航遮挡检查；2.12.0 新增决策引擎 HTTP/浏览器/交付包检查与 `/#/engine` 真人验收；2.13.0 新增设计系统/命令面板/措辞正式化检查；当前 **476 项检查全部通过**，真人验收共 192 项。

> `mode='local'` 强制使用本地确定性引擎，不调用 LLM；不传 `mode` 时按后台当前引擎模式运行（未配置 LLM 自动回退本地）。

## 文档索引

见 [docs/README.md](docs/README.md)。建议阅读顺序：[00-项目总览与交付清单](docs/00-项目总览与交付清单.md) → [04-总体架构设计](docs/04-总体架构设计.md) → [24-配置与运维手册](docs/24-配置与运维手册.md) → [32-2.14.0双端体验升级](docs/32-2.14.0双端体验升级与Android模拟器验证.md) → [33-阿里云ECS部署指南](docs/33-阿里云ECS部署指南.md)；历史开发过程文档已归档在 [docs/archive/](docs/archive/README.md)。

## 项目全流程

从调研蒸馏、架构设计、引擎与 Demo、真实 LLM 接入、通用引擎升级到验证交付的完整过程，见 [docs/archive/13-项目全流程复盘.md](docs/archive/13-项目全流程复盘.md)。

## 许可证

本项目基于 [Apache License 2.0](LICENSE) 开源；第三方组件声明见 [NOTICE](NOTICE)。智问不打包、不修改 JimuReport 源码，JimuReport 仅作为可选的并排集成目标，其许可证与合规说明见 [docs/02](docs/archive/02-JimuReport蒸馏与集成方案.md) 与 [docs/08](docs/archive/08-安全合规与治理.md)。
