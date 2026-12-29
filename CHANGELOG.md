# 更新日志（Changelog）

本项目遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 风格，版本号遵循语义化版本。

## [2.14.0] - 2026-12-28

本轮回应“同学反馈还没达到这种效果”“把电脑端和手机端都做到 App 级体验，按真人测试标准验收并清理”；同时按既有要求做真实 Android 模拟器验证。

### 双端体验升级

- 搜索：`SearchPage.tsx` 新增 `escapeRegExp` + `Highlight`，标题/摘要按查询词 `<mark class="zw-hl">` 高亮；`ResultCard` 接收 `query`；结果头改 `.search-result-summary` + `.search-result-head-actions`。
- 决策引擎 `/#/engine`：新增“接入代码”区（`[data-testid=engine-snippets]`），cURL / JavaScript / Python / MCP 四个 tab（`buildSnippets(origin, query)`）、复制按钮 + Toast（已复制接入代码 / 复制失败）、`pre.engine-code` 深色代码块与 foot 说明（只读检索与决策 / decision / results / links / trace / role_id / X-Tenant-Id）；查询框包 `.engine-query-field`。
- 管理后台：新增 `.admin-mobile-picker` 原生 `<select>`（3 optgroup × 18 模块，`data-testid=admin-mobile-nav`）；≤860 显示并隐藏 `.subnav`，桌面保留 18 项侧栏。
- 手机端：命令面板触发按钮改为保留 icon 按钮（≤640 `.command-trigger` 36px 高、隐藏文本/⌘K，不加冲突 aria-label），点击打开并自动聚焦输入框，Esc 关闭；搜索结果页 `.search-results-search` sticky + 模糊底；结果卡堆叠、操作按钮在视口内；问数 `.composer-hint` 拆 `.hint-desktop`/`.hint-mobile`；触控/overscroll/hover 细节。
- 演示连贯性：搜索首页新增“演示导览 · 5 步看懂智问”弹窗（通用搜索 → 结果直达 → 智能问数 → 决策引擎 → 交付中心，一键跳转）；搜索结果页新增“用这句话问数”按钮，通过 `SearchPage.onAsk` 把当前搜索词带入问数并自动提问。
- PWA 与版本：`manifest.webmanifest` shortcuts 新增“决策引擎”；`sw.js` 缓存 `zhiwen-v2.14.0`；侧栏 `.sidebar-version` 显示 `智问 2.14.0`；`APP_VERSION`/健康检查/交付包 `zhiwen-delivery-2.14.0.zip`/`06-企业级决策引擎.md`/manifest 统一 2.14.0。
- `design-system.css` 追加 2.14.0 区块（共 1103 行），全部新规则带 `@media` 边界；高亮对比度、触控与无溢出规则齐全。

### 真实 Android 模拟器验证

- 在用户自有 InstaBox 云主机（Debian 13、4 vCPU / 8 GB、无 `/dev/kvm`，不在真机安装 SDK）部署 Android SDK / emulator / Android 14 x86_64 镜像与 AVD `zw_pixel`，并部署 2.14.0 后端 + 前端 dist 到 `/data/home/zw-android/app`（隔离数据目录）。
- 已真实验证：模拟器启动 `sys.boot_completed=1`（TCG 约 12.8 分钟）、`adb devices` 为 `emulator-5554 device`、10.0.2.2 ping 通、后端 `/api/health` 返回 `version: 2.14.0`、Chrome Activity 可拉起；随后 Chrome 在 TCG 下反复 SIGSEGV/SIGTRAP 崩溃（`libmonochrome_64.so`，VkDevice 创建后销毁），System UI/Launcher ANR，页面无法渲染；未伪造截图，如实记录于 `docs/screenshots/android/README.md` 与 docs/32 第 6 节。

### 阿里云 ECS 部署

- 新增 `deploy/aliyun/`：`install.sh`（一键安装依赖、创建 venv、阿里云 PyPI 镜像、生成 `.env`、systemd 服务、Nginx 80 反代、健康检查）、`update.sh`、`backup.sh`、`healthcheck.sh`、`nginx-zhiwen.conf`；`docker-compose.yml` 升级到 2.14.0 并改为 `./data` 持久化。
- 新增 `docs/33-阿里云ECS部署指南.md`（ECS 规格/安全组、上传与一键部署、验证、`.env` 与公开 Demo/生产模式、域名与 HTTPS、运维、Docker 备选、常见问题、部署清单）；新增 `zhiwen-2.14.0-aliyun-deploy.tar.gz` 部署包（0.92 MB，129 entries，无 DB/密钥）。
- 部署包本地冒烟：解压后启动，`/api/health` = `ok 2.14.0`、`/api/search/multi` total 21、`/api/engine/decide` decision `search` results 20、首页标题正常；`deploy/aliyun/healthcheck.sh` 全部通过；`install.sh`/`healthcheck.sh` LF 换行与 `bash -n` 语法检查通过。

### 文档与架构页精简

- docs 从 35 篇收敛为 5 篇核心文档（00 总览概括版、04 架构概括版、24 运维、32 双端升级、33 阿里云部署）；01–23、25–31 及 00/04 详细版共 31 篇归档到 `docs/archive/`，新增 `docs/archive/README.md` 与精简 `docs/README.md`；README 版本演进折叠、阅读顺序收敛。
- 方案架构页去掉 13 个业务包长列表，改为「业务配置包 · 13 个场景（4 内置 + 9 目录插件）」概括展示；能力地图去掉 13 个业务包 chips 改为一行汇总；场景矩阵改为概括说明；顶栏「业务频道」改为「示例配置包」，ChatPage 同步为「示例配置包（后台导入）」；重新生成 `docs/screenshots/e2e/06-architecture.png`。
- 线上 Demo 关闭国内不可达的 Wikipedia / DuckDuckGo 在线搜索源（保留 GitHub），搜索耗时从约 6.5 秒降到约 1.1 秒；docs/33 FAQ 增加对应说明。

### 结构化判断层（Jev 架构启发）

- 学习 Jev / TypeSafe System One 开源教程与技能文档的架构（State + Questions + Noul/Score/Choice + 判断在判断层、决策在代码），新增 `backend/app/jev_judge.py`（本地离线实现，支持 checks 证据校验与词面回退）、`GET /api/engine/judge/manifest`、`POST /api/engine/judge`、`apply_policy` 真值表策略与 5 项后端测试。
- 后端测试：`213 passed + 1 skipped`（新增 5 项结构化判断测试）；`/#/engine` 新增「结构化判断原语（Jev 架构启发）」面板，可一键运行示例评审；方案架构页新增「③+ 结构化判断层」；`scripts/jev_review.py` 改为离线评审脚本并生成 `docs/archive/jev-review-2.14.0.md`（文档精简、架构清晰、业务无关、功能覆盖、交付准备度均通过；下一改进方向为生产安全/登录与 HTTPS）。

### 测试与验收

- 后端：`208 passed + 1 skipped`，覆盖率 `88%（8777 statements / 1034 missed）`。
- 全链路 E2E：`501 passed / 0 failed / 0 skipped`（ALL E2E CHECKS PASSED；期间一次 Chrome DevTools WebSocket 断线由 `eval_js` 自动重连恢复）。
- 真人验收：Chrome `219 passed / 0 failed / 0 skipped`、Edge `219 passed / 0 failed / 0 skipped`。
- 前端：`pnpm build` 通过（JS 1,512.43 kB / CSS 136.08 kB，gzip JS 483.37 kB / CSS 23.63 kB）。
- 新增 E2E 截图 `60-engine-snippets.png`、`61-admin-desktop.png`、`62-mobile-search-results.png`、`63-mobile-engine.png`、`64-mobile-admin.png`（共 65 张）；真人验收新增 `human-15-engine-snippets.png`、`human-16-mobile-search-results.png`、`human-17-mobile-admin.png`、`human-18-mobile-engine.png`（共 20 张）；新增 `docs/screenshots/android/` 原始记录 2 张。
- 新增 `docs/32-2.14.0双端体验升级与Android模拟器验证.md` 与 ADR-035；更新 docs/00/12/14/25/27/30/31、README、ARCHITECTURE、docs/README、截图 README。
- CI：GitHub Actions run [52327383608](https://github.com/wangyi666-max/zhiwen/actions/runs/52327383608)（`46770db`）、[52328772346](https://github.com/wangyi666-max/zhiwen/actions/runs/52328772346)（`6d9ad0f`）、[52456890119](https://github.com/wangyi666-max/zhiwen/actions/runs/52456890119)（`7a5cbd8`）、[52473383046](https://github.com/wangyi666-max/zhiwen/actions/runs/52473383046)（`155bf06`，阿里云部署脚本与 docs/33）后端/前端/真人验收三个 job 全部绿色。
- 未验证项：真实 Android 设备/有 KVM 模拟器上的页面渲染与截图、真实手机 PWA 安装与语音、Android WebView 嵌入、真机性能/内存、真实企业业务系统联调、真实 IdP/达梦/JimuReport/客户数据闭卷、真实 LLM 全量基准、生产压测/监控/备份恢复/OCR/文档级权限/搜索分析隐私策略。

## [2.13.0] - 2026-12-27

本轮回应“把智问当作正规企业级独立开发项目，从架构、网站到每个 UI 元素都规划好；参考 GitHub 高端设计仓库、老师与工程师对话、会议记录、沟通截图、JimuReport、同行与顶刊研究，独立找到自己的方向，不照搬同行；不要再用子交付/只交决策引擎等口语”。

### 企业级设计系统（墨蓝 · 决策中枢）

- 新增 `frontend/src/design-system.css`（984 行，在 `styles.css` 之后加载）：深墨蓝侧栏/顶栏/搜索顶栏/搜索与引擎/交付/更多 hero + 浅色工作区 + 电光蓝/青色信号色 + 等宽数据字体 + 统一卡片/按钮/表格/表单/弹窗/状态点。
- 新增 `frontend/src/components/CommandPalette.tsx`：`Ctrl/Cmd+K` 或顶栏/搜索顶栏“快速导航”打开，24 个页面/功能入口，分组、过滤、↑↓/Enter/Esc、遮罩关闭。
- 搜索/引擎/交付/更多/问数/后台/检索引擎/API/架构/文档页统一改造；侧栏新增“管理后台”独立入口；智能问数顶栏标题改为“智能问数”。
- PWA：`index.html` 标题/描述/theme-color `#0b1628`；`manifest.webmanifest` 名称/描述/背景色 `#f4f7fb`/主题色 `#0b1628`；`sw.js` 缓存版本 `zhiwen-v2.13.0`；内联品牌色 `#1a73e8` → `#2563eb`。
- 措辞正式化：统一“企业级决策引擎 / 企业级项目交付 / 在线调试台 / 企业级交付文档”；交付包文件改为 `06-企业级决策引擎.md`；移除“子交付/只交决策引擎/只交付决策引擎/引擎独立交付”等口语。
- 新增 `docs/archive/31-企业级设计系统与2.13.0视觉升级.md` 与 ADR-034；更新 docs/00/12/14/25/27/30、README、ARCHITECTURE、docs/README、截图 README。

### 测试与验收

- 后端：`208 passed + 1 skipped`，覆盖率 `88%（8777 statements / 1034 missed）`。
- 全链路 E2E：`476 passed / 0 failed / 0 skipped`。
- 真人验收：Chrome `192 passed / 0 failed / 0 skipped`、Edge `192 passed / 0 failed / 0 skipped`。
- 前端：`pnpm build` 通过（JS 1,508.90 kB / CSS 131.42 kB，gzip JS 482.03 kB / CSS 22.75 kB）。
- CI：GitHub Actions run [52216398928](https://github.com/wangyi666-max/zhiwen/actions/runs/52216398928)（提交 `fbe7075`）后端/前端/真人验收三个 job 全部绿色。
- 未验证项：真实企业业务系统联调、真实 IdP/达梦/JimuReport/客户数据闭卷、真实手机 Safari/iOS 语音与 PWA、真实 LLM 全量基准、生产压测/监控/备份恢复/OCR/文档级权限/搜索分析隐私策略。

## [2.12.0] - 2026-12-27

本轮回应“不要接业务，就相当于是两个东西。最开始这个引擎就是全方面地检索什么的，然后后面的东西才会跳转到第二个去。业务在上面……企业只要一个决策引擎部分，剩下的完全不看”。

### 引擎与业务解耦

- 新增 `backend/app/engine_api.py`：业务无关的决策引擎门面，不要求业务配置包或业务数据源。
- 新增 `GET /api/engine/manifest`：版本、业务无关声明、端点、输入输出契约、集成方式。
- 新增 `POST /api/engine/decide`：输入 `query`，返回 `search / refuse / empty`、结果、`link / action` 与 trace；交易/写操作明确拒答。
- 新增 `/#/engine` 决策引擎在线调试台：在线输入、查看决策/结果/链接/trace；顶部导航、更多页、搜索页接入卡片均可进入。
- 新增只读 MCP 工具 `zhiwen_decide`；MCP 工具数 4 → 5。
- 交付中心新增“企业级决策引擎”区块与 `06-企业级决策引擎.md`；交付包 manifest 文件数 7 → 8；`/api/delivery/overview` 返回 `engine_delivery` 与 `engine` 元信息。
- 搜索页新增“企业级决策引擎”接入卡片；场景浏览文案明确“业务接入是可选项”；更多页新增“决策引擎”入口。
- 新增 `docs/archive/30-引擎与业务解耦.md` 与 ADR-033；更新 docs/00/12/14/21/25/27/28、README、ARCHITECTURE、docs/README。

### 测试与验收

- 后端：`208 passed + 1 skipped`，覆盖率 `88%（8777 statements / 1034 missed）`；`app/engine_api.py` 89%，`app/delivery.py` 100%。
- 全链路 E2E：`460 passed / 0 failed / 0 skipped`；新增引擎 HTTP 契约、`/#/engine` 浏览器检查、交付中心企业级决策引擎区块、交付包 06 与 manifest 8。
- 真人验收：Chrome `175 passed / 0 failed / 0 skipped`、Edge `175 passed / 0 failed / 0 skipped`；新增 `/#/engine` 真实输入/点击/拒答/axe、交付中心引擎区块、交付包 06、手机 `/#/engine` 无横向溢出；截图新增 `human-11-engine-page.png`、`human-12-engine-refuse.png`。
- 前端：`pnpm build` 通过（JS 1,502.70 kB / CSS 90.61 kB）。
- CI：GitHub Actions run [52119618858](https://github.com/wangyi666-max/zhiwen/actions/runs/52119618858)（提交 `ecf2597`）后端/前端/真人验收三个 job 全部绿色。
- E2E 截图新增 `55-engine-page.png`、`56-engine-refuse.png`，共 56 张；刷新 34/35/48/49/50/51/52/53/54。
- 未验证项：真实企业业务系统联调、真实 IdP/达梦/JimuReport/客户数据闭卷、真实手机 Safari/iOS 语音与 PWA、真实 LLM 全量基准、生产压测/监控/备份恢复/OCR/文档级权限/搜索分析隐私策略。

## [2.11.0] - 2026-12-27

本轮回应“全方面测试、按照真人那种测试、缺什么就自己找什么、缺东西就安装；全方面大升级，看看别人的项目、期刊，然后蒸馏成自己的全方面发展升级”。

### 真人验收

- 新增 `scripts/human_acceptance.py`：隔离临时库 + 真实 HTTP + 无头 Chrome，**165 passed / 0 failed / 0 skipped**。
- 真实鼠标/键盘（CDP Input）、真实文件上传（`DOM.setFileInputFiles`）、真实 zip 下载（`Page.setDownloadBehavior`）、接口失败（`Network.setBlockedURLs`）、断网事件、浏览器后退/前进、390×844 触摸视口、14 个路由无横向溢出、PWA 缓存、axe-core 4.14.1 无障碍扫描。
- 新增 `frontend` devDependency `axe-core 4.14.1`；关键页面 axe 无 serious/critical。

### 搜索恢复与键盘体验

- 搜索建议支持 `combobox/listbox/option`、方向键上下、Enter 选中、Esc 关闭、`aria-activedescendant`。
- 搜索提交改 `pushState` + `popstate/hashchange` 同步，浏览器后退/前进恢复搜索词与结果。
- 零结果增加清除筛选、互联网搜索、热门词恢复、去搜索运营补收录；接口失败增加重试。
- 新增 404 页面、全局离线提示、跳过导航；移除搜索框 `autoFocus`，保留 `/` 快捷键。
- 搜索结果卡改为语义化 `article`，避免嵌套交互控件。

### 无障碍与移动端

- `Field` 使用 `useId + cloneElement` 自动关联 `htmlFor/id`；图标按钮补 `aria-label`；品牌按钮移除冲突 `aria-label`。
- `Modal` 增加初始聚焦、Tab 焦点陷阱、Esc 关闭、关闭后归还焦点。
- 修复侧栏分组、引擎页元信息、搜索标签计数等低对比度文字；移动端语音/清空/复制/图标按钮触控尺寸提升。
- `.page` 可聚焦并加 `role=main`；搜索/更多/交付/引擎/API 页主内容加 `id=main-content`。

### 交付中心与外部收录

- 交付中心新增 11 项“真人验收脚本”（10 项已通过 + 1 项真实手机/真实环境待试点）；`/api/delivery/overview` 增加 `human_checks`。
- 交付包新增 `05-真人验收脚本.md`，manifest 文件数 6 → 7；仍不包含密钥、按租户隔离。
- 外部收录 44 → 52：Onyx、Perplexity Enterprise、Elastic 企业 AI 搜索、Microsoft Copilot Search、RAGAS、TREC RAG 2026、MTEB、WCAG 2.2。
- 新增 `docs/archive/29-真人验收与2.11.0全方面升级.md`；更新 docs/00/12/14/25/27/28、README、ARCHITECTURE。

### 测试与验收

- 后端：`202 passed + 1 skipped，覆盖率 88%（8708 statements / 1029 missed）`；全链路 E2E：`448 passed / 0 failed / 0 skipped`；真人验收：**Chrome 165 passed / Edge 165 passed / 0 failed / 0 skipped**；前端 `pnpm build` 通过；CI [run 52083108560](https://github.com/wangyi666-max/zhiwen/actions/runs/52083108560)（提交 `4aaec6f`）后端/前端/真人验收三个 job 全部绿色。
- 未验证项：真实 iPhone/Safari 语音与 PWA、真实 IdP/达梦/JimuReport/业务 API/客户数据 50–100 题闭卷、真实 LLM 全量 160 题基准、生产压测/监控/备份恢复/OCR/文档级权限/搜索分析隐私策略。

## [2.10.0] - 2026-12-27

本轮回应“太困难、不是简单上手；手机、电脑都可以操作；语音识别搜索；全方面看同行系统、顶级期刊、老师与工程师对话；不是好的项目式开发以及对应向南科技的企业交付”的反馈：把首页收敛为极简入口，新增语音搜索、移动端底部导航与 PWA、更多功能页、交付中心与一键交付包，并沉淀同行/顶刊研究。

### 极简首页与渐进披露

- 首页第一屏只保留搜索框（含语音按钮）、热门搜索、最近搜索、30 秒上手与 4 个常用入口（智能问数、文档知识库、交付中心、更多功能）。
- 9 张引擎卡、13 张场景卡、44 个外部收录、4 个接入卡收进“展开更多能力”，默认折叠；能力概览一行显示场景/收录/引擎/外部数量。
- 搜索结果页引擎筛选收进“高级筛选”，默认融合全部引擎；类型筛选保留。
- 新增 `/#/more` 更多功能页：搜索与知识（6）、管理与运营（8）、集成与交付（6）共 20 个入口；安装卡片、30 秒上手与帮助说明。
- 桌面侧栏从 12 项收敛为 5 项；顶栏统一为 5 项主导航（通用搜索/智能问数/文档知识库/交付中心/更多）。

### 语音识别搜索

- 新增 `frontend/src/components/VoiceButton.tsx`：使用浏览器原生 `SpeechRecognition / webkitSpeechRecognition`（zh-CN），支持实时识别文本、再次点击停止、权限/无声音/网络/启动失败中文提示。
- 搜索页识别完成后自动填入并搜索；问数页识别后填入输入框；浏览器不支持时提示使用 Chrome/Edge/Safari 或直接输入文字。
- 服务端不接收、不保存音频；搜索词仍按既有搜索分析记录。

### 手机 / 电脑与 PWA

- 新增 `frontend/src/components/MobileTabbar.tsx`：移动端底部 5 项导航（搜索/问数/文档/交付/更多）；搜索页、更多页、交付页与主壳统一显示。
- 新增 `frontend/public/manifest.webmanifest`、`sw.js`、`icon-192.png`、`icon-512.png`、`apple-touch-icon.png`；`index.html` 增加 manifest/theme-color/apple-touch-icon；`main.tsx` 注册 service worker。
- 新增 `frontend/src/pwa.ts` 与安装入口（顶栏“安装”按钮、更多页“安装到手机 / 电脑”卡片）；支持 `beforeinstallprompt` 时直接拉起安装，否则提示浏览器菜单安装。
- 修复移动端问数输入框被底部导航遮挡（`.page.chat-page` 预留底部安全区）；390×844 搜索/交付/更多/问数无横向溢出。

### 项目式交付中心

- 新增 `backend/app/delivery.py`、`GET /api/delivery/overview`、`GET /api/delivery/package`。
- 新增 `/#/delivery` 交付中心：项目信息、当前基线、五步法（启动与范围确认、数据与接口接入、场景配置与评测、试点上线与培训、复盘与推广）、阶段负责人/交付物/验收标准、交付物清单、验收清单、五分钟演示脚本、快速入口。
- 交付包 zip（`zhiwen-delivery-2.10.0.zip`）包含 `README.md`、`01-项目计划.md`、`02-验收清单.md`、`03-演示脚本.md`、`04-上线检查清单.md`、`config-pack.json`、`manifest.json`（文件清单、字节数、SHA-256）；不包含 API Key、密码或 `.env`；按租户隔离当前业务包。

### 同行与顶刊研究

- 新增 `docs/archive/27-极简体验与项目式交付.md`、`docs/archive/28-同行系统与顶刊研究2026.md`：老师与工程师对话再梳理、Glean/Algolia/夸克/钉钉/飞书/ChatBI 同行研究、ACM TOIS/SIGIR/CHI/ACL/VLDB 等顶刊顶会研究、2.10.0 差距矩阵与参考链接。
- 外部收录新增 8 个研究来源：Glean Enterprise Search、Algolia Voice Search、夸克 AI 搜索、钉钉 AI 搜问、飞书知识问答、SIGIR 2026、ACM TOIS、ACM CHI 2026；外部收录 36 → 44，收录总数 4,337 → 4,345。

### 测试与验收

- 新增 `backend/tests/test_delivery.py`（交付概览、zip/manifest、无密钥、租户隔离）。
- E2E 新增交付 HTTP/zip、极简首页折叠/展开、30 秒上手、4 个常用入口、PWA manifest/service worker、模拟语音识别自动搜索、更多页、交付中心、移动端搜索/交付/问数无横向溢出与输入框不被遮挡。
- 后端 **202 passed + 1 skipped**，覆盖率 **88%（8704 statements / 1029 missed）**；全链路 E2E **447 passed / 0 failed / 0 skipped**；前端 `pnpm build` 通过；GitHub Actions CI 绿色；E2E 截图 54 张。
- 未验证项：真实手机 Safari/iOS 语音识别与 PWA 安装、真实企业 IdP、真实达梦、真实 JimuReport Java/MySQL、真实业务 API、真实客户数据 50–100 题闭卷、真实 LLM 全量 160 题基准、生产压测与监控告警、备份恢复演练、扫描 PDF/OCR、文档级角色权限、搜索分析隐私脱敏与保留期策略。

## [2.9.0] - 2026-12-27

本轮回应“继续扩大范围、全方面扩大升级，核心是老师和工程师的对话内容”的要求：围绕最初“通用搜索 + 后台收录 + 结果直达”三条主线，新增文档知识库、搜索运营中心与搜索直达增强。

### 文档知识库

- 新增 `backend/app/documents.py`：支持 TXT / Markdown / HTML / CSV / JSON / DOCX / PDF 上传与粘贴文本；自动提取文本、按 600 字/片（重叠 80 字）切片，写入 `documents` / `document_chunks`。
- 新增 `kind=document` 收录类型；`knowledge` 引擎扩展为 `knowledge / document / faq`；通用搜索与多引擎检索均可命中文档，同一文档多切片按 `document_id` 去重。
- 新增文档阅读页 `/#/doc/:id?q=...&chunk=...`：展示元信息、标签、片段、命中高亮与自动定位；结果卡显示「文档」徽标与「查看文档」。
- 新增 API：`GET/POST /api/documents`、`GET/DELETE /api/documents/{id}`；按租户隔离，删除文档同步删除切片并失效收录缓存。
- 新增后台「文档知识库」模块 `/#/admin/documents`：上传/粘贴、文档列表、查看/删除、文档数/片段数/总字数统计。
- 新增依赖 `pypdf>=4.0`；新增配置 `ZHIWEN_DOC_MAX_MB`、`ZHIWEN_DOC_MAX_CHARS`、`ZHIWEN_DOC_CHUNK_SIZE`、`ZHIWEN_DOC_CHUNK_OVERLAP`。

### 搜索运营中心

- 新增 `backend/app/search_ops.py` 与 `search_events` / `search_synonyms` / `catalog_extras` / `search_pins` 表；搜索与点击事件按租户记录。
- 新增 `GET /api/search/analytics?days=7`：搜索次数、独立查询词、零结果率、点击/CTR、平均耗时、高频搜索词、零结果搜索词、热门点击、按日趋势与最近搜索。
- 新增同义词管理：`GET/POST /api/search/synonyms`、`DELETE /api/search/synonyms/{id}`；搜索自动扩展召回 token，语义引擎使用扩展查询。
- 新增自定义外部收录：`GET/POST /api/search/extras`、`DELETE /api/search/extras/{id}`；保存后自动进入 `external` 收录与引擎。
- 新增查询置顶：`GET/POST /api/search/pins`、`DELETE /api/search/pins/{id}`；命中查询词时置顶结果排在第一位并显示「置顶」徽标。
- 新增后台「搜索运营」模块 `/#/admin/searchops`：搜索分析 / 同义词 / 自定义收录 / 置顶结果 / 收录索引（按类型/关键词浏览、重建索引）；零结果词支持一键「补收录」。
- 新增 `POST /api/search/click` 点击追踪；`/api/search/universal` 与 `/api/search/multi` 自动记录搜索事件。

### 搜索直达增强

- 搜索页将 `q / kind / engine` 写入 hash（`/#/search?q=...&kind=...&engine=...`），刷新/分享/前进后退可还原。
- 结果卡新增「复制直达链接」；结果页新增「复制搜索链接」；首页新增最近搜索（localStorage，最多 8 条，可清除）。
- 零结果状态新增「去搜索运营补充收录」入口；置顶结果显示「置顶」徽标。
- 管理后台模块由 16 个扩展为 18 个；`/api/engine/capabilities` 增加文档数、文档知识库与搜索运营入口。

### 测试与验收

- 后端新增 `tests/test_search_ops.py` 9 例；全量 **199 passed + 1 skipped**，覆盖率 **88%（8640 statements / 1030 missed）**。
- 全链路 E2E **417 项全部通过**（0 failed / 0 skipped）；新增文档上传/搜索/多引擎/删除、同义词、自定义收录、置顶、点击与搜索分析、浏览器文档搜索/阅读/高亮/最近搜索、后台搜索运营/文档知识库、移动端文档页检查；截图新增 `44-document-search.png`、`45-document-viewer.png`、`46-search-ops.png`、`47-admin-documents.png`，共 47 张。
- 前端 `pnpm build` 通过；GitHub Actions CI 绿色。
- 未验证项沿用 2.8.3 边界，并新增：扫描 PDF/OCR、超大文档与并发写入、文档级角色权限、搜索分析隐私脱敏与保留期策略。

## [2.8.3] - 2026-12-27

本轮回应“前后端接口是否完成、UI 怎么样、是否可以企业级交付、是否全方面测试通过”的要求：完成接口契约核对、企业级安全加固、部署与备份能力补齐，并给出交付检查清单。

### 接口与安全

- 前端 108 个 API 调用与后端 132 条路由逐项核对，无缺失接口；动态路径（插件启停、评测查询参数、认证路由前缀）已人工复核。
- 业务 API 连接器增加 SSRF 防护：默认拦截 localhost、RFC1918、链路本地、CGNAT、IPv6 回环/ULA 等地址；重定向逐跳校验；`ZHIWEN_CONNECTOR_ALLOW_PRIVATE` / `ZHIWEN_CONNECTOR_ALLOW_HOSTS` 可显式放行。
- 在线搜索提供方配置/开关、业务 API 连接器改为按租户隔离存储（默认租户沿用全局键，兼容已有数据）。
- 增加 `X-Request-ID` 响应头，便于链路追踪。
- 新增 `tests/test_enterprise_security.py` 4 例（SSRF 拦截、显式放行、连接器租户隔离、在线搜索租户隔离）。

### 企业级交付

- 新增 `Dockerfile`（多阶段构建、非 root 用户、healthcheck）、`docker-compose.yml`、`.dockerignore`；`docker compose config` 校验通过。
- 新增 `scripts/backup_data.py`（SQLite backup API + uploads/plugins 打包，`backups/` 已忽略）。
- 新增 `docs/archive/25-企业级交付与部署检查清单.md`：交付范围、能力核对、部署步骤、反向代理、上线前检查、备份恢复、未验证外部项。
- 更新 `.env.example` 与 `docs/24-配置与运维手册.md`（SSRF、租户隔离、请求 ID、部署）。

### 测试与验收

- 后端 **190 passed + 1 skipped**；覆盖率 **88%（8035 statements / 986 missed）**。
- 全链路 E2E **383 项全部通过**（0 failed / 0 skipped）；截图 43 张刷新。
- 前端 `pnpm build` 通过；GitHub Actions CI 绿色。
- 未验证项：真实 LLM 全量 160 题基准、真实达梦/JimuReport Java/企业 IdP、Firefox/Safari、真实客户数据 50–100 题闭卷、真实业务系统插件化接入、插件签名/审批流、业务连接器审批流、备份恢复演练、生产压测与监控告警。

## [2.8.2] - 2026-12-27

本轮回应“再优化一下所有的 UI，以及所有的配置，还有优化这个系统”的要求：对全站页面做桌面/移动端走查，修复表格样式、移动端管理后台导航与横向溢出、移动端卡片标题、侧栏标签等 UI 问题；补齐环境变量与配置说明，增加配置与运维手册；后端增加 gzip、静态缓存、安全响应头、可配置 CORS、健康检查版本/在线搜索状态、环境变量安全解析；前端增加请求超时、错误边界、无障碍与减少动效支持。

### UI/UX

- 修复写操作网关与 JimuReport 配置说明表格未套用样式的问题（`data-table`）。
- 移动端管理后台子导航改为横向滚动条，内容区不再被撑宽；修复运营概览统计卡、场景中心卡片、方案架构 7 步链路/双栏在 390px 下的横向溢出。
- 移动端卡片标题与副标题自动换行；子模块详情 hero 在窄屏换行；侧栏“报表并排”缩短为单行。
- 统一剩余 indigo 强调色为品牌蓝；修复 JimuReport 文档链接；Dashboard 按钮配色与品牌一致。
- 增加 `:focus-visible` 焦点环、`prefers-reduced-motion` 降级、Toast `role/aria-live`、Modal `role=dialog`、关键按钮 `aria-label`。
- 新增 React ErrorBoundary，渲染异常时显示可恢复页面。

### 配置与系统

- `.env.example` 补齐在线搜索、CORS、插件目录、SSO Cookie/管理员角色等变量；新增 `docs/24-配置与运维手册.md`。
- `config.py` 增加安全环境变量解析（非法整数/浮点/布尔回退默认值）、`APP_VERSION=2.8.2`、`ZHIWEN_CORS_ORIGINS`。
- `main.py` 增加选择性 GZip（跳过 `/mcp/sse`）、静态资源 immutable 缓存、HTML no-cache、安全响应头、可配置 CORS 凭据策略；`/api/health` 增加 `version` 与 `online_search` 状态。
- 前端 API 客户端增加 60s 默认超时（问数 120s、评测 300s、在线测试 60/120s）与中文断网/超时错误；长耗时操作单独放宽超时。
- 新增后端测试：健康检查版本/在线搜索、安全响应头、gzip、CORS 默认通配符。

### 测试与验收

- 后端 **186 passed + 1 skipped**；覆盖率 **88%（7983 statements / 976 missed）**。
- 全链路 E2E **383 项全部通过**（新增 5 项：写操作表格样式、移动端管理后台子导航高度、移动端管理后台无横向溢出、移动端子模块标题可读、移动端管理后台无控制台错误）；截图 43 张刷新。
- 前端 `pnpm build` 通过；GitHub Actions CI 绿色。
- 未验证项沿用 2.8.1 边界：真实 LLM 全量 160 题基准、真实达梦/JimuReport Java/企业 IdP、Firefox/Safari、真实客户数据 50–100 题闭卷、真实业务系统插件化接入、插件签名/审批流、业务连接器按租户隔离/审批流/SSRF 防护。

## [2.8.1] - 2026-12-27

本轮回应“全方面检查和优化，UI 可以搞得更好”的要求：对桌面端与 390px 移动端做 UI/UX 走查，修复聊天首页滚动、路由切换滚动残留、移动端顶栏与角色切换、搜索页 3×3 引擎网格、热门搜索加载骨架、结果标签重复、API 接入窗口未配置模型提示等问题，并补充 UI 回归检查。

### 修复与优化

- **聊天首页**：空会话时滚动容器回到顶部，不再把 hero 与示例问题裁掉；路由切换时重置 `.page` / `.chat-scroll` 滚动位置。
- **移动端顶栏**：`<=860px` 顶栏紧凑排列（窄屏自动换行）、隐藏面包屑与状态 pill；新增移动端角色选择（SSO 登录时显示锁定角色名，不可切换）；侧栏保留 64px 图标栏并居中图标；聊天区、hero、AI 卡片与输入框间距收紧。
- **搜索页**：9 张引擎卡改为 3×3 网格（`/#/engines` 同步 3 列）；热门搜索在总览未加载时显示 5 个骨架 chip；结果标签去重并过滤与类型/场景/分类/引擎名重复的标签；在线搜索后端标签去重并去掉重复的“互联网”标签。
- **API 接入窗口**：大模型未配置时状态条显示“未设置模型”，不再显示默认模型名。
- **搜索页移动端**：`<=640px` 隐藏品牌副标题、限制角色选择宽度，避免顶栏溢出。
- **可访问性**：侧栏导航按钮补充 `title` / `aria-label`。

### 测试与验收

- 后端测试 **183 passed + 1 skipped**，覆盖率 **88%（7940 statements / 965 missed）**。
- 全链路 E2E **378 项全部通过**（新增 6 项 UI 回归：搜索 3 列引擎网格、热门搜索渲染、结果标签去重、API 接入窗口未配置模型提示、移动端角色选择可见、移动端聊天首页滚动顶部）；截图 43 张已按新 UI 刷新。
- 前端 `pnpm build` 通过；GitHub Actions CI 绿色。
- 未验证项沿用 2.8.0 边界：真实 LLM 全量 160 题基准、真实达梦/JimuReport Java/企业 IdP、Firefox/Safari、真实客户数据 50–100 题闭卷、真实业务系统插件化接入、插件签名/审批流、业务连接器按租户隔离/审批流/SSRF 防护。

## [2.8.0] - 2026-12-27

本轮回应“为什么是离线版、把 API/key 插进去、开一个专门放 API 的窗口、找免费/长期可用的搜索引擎 API、考虑向南科技外部窗口与业务 API 接入”的要求：新增第 9 个 `web` 互联网搜索引擎与 7 个在线搜索提供方，新增 `/#/apis` API 接入窗口与业务系统 API 连接器，并完成真实联网验证。

### 新增

- **第 9 个 `web` 引擎**：`backend/app/retrieval_engines.py` 注册“互联网搜索”（权重 1.2，负责 `web` 类型）；`/api/search/engines` 返回 9 个引擎，`web` 带 `providers`；`/api/search/multi` 将在线结果纳入融合，`matched_engines` 包含 `web`，`engine_stats.web` 带提供方统计。
- **7 个在线搜索提供方**：新增 `backend/app/online_search.py`，支持 Wikipedia、GitHub、DuckDuckGo（免 Key 默认启用）、SearXNG（自建，需填地址）、Tavily、Brave、Serper（API Key）；并发召回、结果交错、链接去重、bigram 相关性过滤、GitHub 非 ASCII/非技术查询跳过；`score = max(5, 20 - rank × 1.5)`。
- **在线搜索 API**：新增 `GET /api/search/online`（`q`、`providers`、`limit`、`timeout`、`rewrite`、`summarize`）；可选 LLM 查询改写与结果摘要，失败自动回退；`ZHIWEN_ONLINE_SEARCH=0` 可关闭在线搜索。
- **API 接入窗口**：新增 `frontend/src/pages/ApiHubPage.tsx` 与 `/#/apis` 路由；集中管理 7 个在线搜索提供方（配置/测试/保存/启用/测试全部）、大模型 API（测试连接、Key 脱敏）、业务系统 API 连接器、外部窗口/iframe/OpenAPI/MCP/嵌入 SDK 五种接入方式。
- **业务系统 API 连接器**：新增 `backend/app/connections.py`，支持增删改查、Key 脱敏、只读 GET 测试；启用的连接自动生成 `kind=api`、`link_type=external` 收录条目并进入 `api` 引擎；写操作仍走 Action 网关。
- **连接管理 API**：新增 `/api/connections/overview`、`PUT /api/connections/online`、`PUT /api/connections/online/{provider_id}`、`POST /api/connections/online/{provider_id}/test`、`POST /api/connections/online/test-all`、`GET/POST /api/connections/business`、`DELETE /api/connections/business/{cid}`、`POST /api/connections/business/{cid}/test`；`/api/engine/capabilities` 增加 `online_search`、`business_connections`。
- **搜索页/架构页升级**：`SearchPage.tsx` 增加 9 张引擎卡、10 个 chips、在线搜索状态 pill、互联网类型 tab、web 结果卡（来源提供方、“打开网页”）；`EnginesPage.tsx` 增加 `web` 引擎卡、实时联网状态、提供方与试搜；`App.tsx` 增加 `/apis` 路由与侧栏“API 接入”。
- **文档**：新增 `docs/archive/23-在线搜索与API接入.md`；更新 README、CHANGELOG、ARCHITECTURE、docs/00/14/17/18/21/22、docs/README、docs/screenshots/e2e/README。

### 测试与验收

- 后端测试 **183 passed + 1 skipped**（新增 `tests/test_online_search.py` 9 例；`tests/test_retrieval_engines.py` 更新为 9 引擎）；覆盖率 **88%**（7940 statements / 965 missed）。
- 13 个业务场景基准 **160/160 = 100%**；搜索/边界 16/16。
- 全链路 E2E **372 项全部通过**（`ZHIWEN_ONLINE_SEARCH=1`；新增在线搜索 API、连接总览、业务 API 创建/搜索/删除、浏览器在线搜索结果、互联网 tab 与 API 接入窗口检查）；截图 43 张（新增 `41-online-search.png`、`42-api-hub.png`、`43-online-web-results.png`）。
- 真实联网验证：Wikipedia/GitHub/DuckDuckGo 可用；`/api/search/online?q=西安 人工智能&limit=4` 返回 4 条、约 1.8 秒；`/api/search/multi?q=西安市第一医院` 返回 21 条且实体第一；`/api/search/multi?q=2026年各年级的平均分` 返回 35 条且指标第一、示例在 web 前。
- 大模型 API：本地 OpenAI 兼容配置 `test_connection` 成功（延迟约 20 秒）；本轮未做真实 LLM 改写/摘要与全量基准，`rewrite` / `summarize` 为可选能力，失败自动回退。
- 前端 `pnpm build` 通过；GitHub Actions CI 绿色。
- 未验证项：真实 LLM 全量 160 题基准、真实达梦/JimuReport Java/企业 IdP、Firefox/Safari、真实客户数据 50–100 题闭卷、真实业务系统插件化接入、插件签名/审批流、业务连接器按租户隔离/审批流/SSRF 防护。

## [2.7.0] - 2026-12-26

本轮回应“很多很多检索引擎、广泛拿到数据/东西、整体架构合理开发、UI 太刻板太 AI”的要求：把通用搜索升级为 8 个可插拔检索引擎 + 融合排序，外部来源扩到 36 个，新增检索引擎架构页，并对全局 UI 做去模板化收敛。

### 新增

- **可插拔检索引擎**：新增 `backend/app/retrieval_engines.py`，注册 8 个引擎：关键词检索（1.0）、语义相似度（0.8）、指标/维度/问法（1.1）、实体档案（1.1）、知识与问答（1.0）、业务接口（1.0）、功能与场景（0.9）、外部收录（0.7）；每个引擎独立负责 `kind`、独立打分、独立权重。
- **多引擎融合检索**：新增 `GET /api/search/engines` 与 `GET /api/search/multi`；并行召回后按 `Σ(engine_score × weight)` 融合排序，返回 `matched_engines`、`engine_scores`、`groups`、`engine_stats`、`took_ms`；`/api/engine/capabilities` 增加 `search_engines`。
- **语义与指标增强**：语义引擎使用本地字符 2-gram TF 余弦（阈值 12，过滤纯数字 token，可离线运行）；指标引擎改为标题/标签匹配 + 指标加权，避免摘要里的“平均分”把患者/游客满意度拉进来；命中“各/按/每”时把用户原问题写入 `question`。
- **外部来源扩到 36 个**：新增交通运输部、中国气象局、市场监管总局、中国人民银行、海关总署、国家卫健委、国家数据局、陕西省政府、西安市政府、国铁集团、民航局、国家知识产权局、Hugging Face Datasets、Kaggle Datasets，以及 Apache Superset、Metabase、dbt Semantic Layer、Cube 语义层 4 个开源参考；收录总数 **4,337 条**。
- **检索引擎架构页**：新增 `frontend/src/pages/EnginesPage.tsx` 与 `/#/engines` 路由；展示「搜索框 → 查询理解 → 多引擎召回 → 融合排序 → 直达链接」5 步链路、8 张引擎卡（含试搜）、实时试搜（各引擎命中条形图 + 融合结果）、数据与来源、如何新增引擎。
- **搜索页升级**：`SearchPage.tsx` 新增引擎 chips（融合全部 + 8 个引擎）、8 张引擎卡、结果 `matched_engines` 徽标、单引擎提示条与命中数；结果页改为紧凑搜索头；首页统计条改为 6 列数据带。
- **UI 去模板化**：全局去掉紫色渐变、渐变文字、发光阴影；主色改为 `#1a73e8`，白底、蓝色链接、细分隔线、少阴影；侧栏改为白底浅灰选中态；结果列表改为下划线分隔。
- **文档**：新增 `docs/archive/22-多引擎检索架构.md`；更新 README、CHANGELOG、ARCHITECTURE、docs/00/03/04/07/09/10/11/13/14/17/18/19/20/21、docs/README、docs/screenshots/e2e/README。

### 测试与验收

- 后端测试 **174 passed + 1 skipped**（新增 `tests/test_retrieval_engines.py` 6 例）；覆盖率 **88%**（7367 statements / 872 missed）。
- 13 个业务场景基准 **160/160 = 100%**；搜索/边界 16/16。
- 全链路 E2E **359 项全部通过**（新增 `/api/search/engines`、`/api/search/multi`、引擎 chips、结果 `matched_engines`、引擎筛选、`/#/engines` 架构页与实时试搜检查）；截图 40 张（新增 `38-search-engine-filter.png`、`39-engines-architecture.png`、`40-engines-metric.png`）。
- 前端 `pnpm build` 通过；GitHub Actions CI 绿色。
- 真实 LLM 全量基准未在 2.7.0 重跑；2.6.0 的真实 LLM 连接与两题受控 Text2SQL 实测结论沿用，外部环境项（真实达梦/JimuReport/IdP、Firefox/Safari、真实客户数据）仍列为试点联调项。

## [2.6.0] - 2026-12-26

本轮回应“通用搜索引擎前端 + 收录后跳链接 + 把没做的测试尽量补齐”的要求：新增独立通用搜索首页与跨 13 个场景的全局收录索引，结果直达档案/问数/外链；补齐目录插件、外部来源与真实 LLM 专项验证。

### 新增

- **通用搜索首页**：新增 `frontend/src/pages/SearchPage.tsx` 与 `/#/search` 路由；非嵌入模式访问 `/` 默认进入通用搜索；大搜索框、热门搜索、搜索建议、6 个统计卡、13 个场景卡片、18 个外部收录卡片、4 个接入方式卡片。
- **全局收录索引**：新增 `backend/app/catalog.py`，把 13 个场景的 4,319 条内容纳入索引：13 场景、131 指标、80 维度、3,808 实体（类型 + 实体值）、46 知识、39 FAQ、28 接口、54 功能、25 子模块、77 示例问法、18 外部来源。
- **收录检索 API**：新增 `GET /api/catalog`、`GET /api/catalog/entries`、`POST /api/catalog/reindex`、`GET /api/search/universal`、`GET /api/search/suggest`；每条结果带 `link`、`link_type`、`action`、`pack_id`、`question`。
- **结果直达链接**：`App.tsx` 新增 `openSearchResult`：实体结果跳转 `/#/sub/<子模块>/<实体>`；指标/知识/FAQ/接口结果跳转 `/#/chat` 并自动提问；场景结果切换配置包并带入示例问题；外部来源新窗口打开。
- **中文搜索与角色过滤**：中文分词（去停用词/纯数字）、标题/标签/摘要加权、类型筛选、场景筛选、搜索建议；实体值按角色行级规则过滤。
- **外部收录**：10 个权威数据/政策来源（国家统计局、陕西省统计局、国家医保局、教育部、文旅部、农业农村部、国家邮政局、住建部、商务部、国家能源局）+ 8 个同行/开源参考（FineBI/FineChatBI、观远、ThoughtSpot、Databricks Genie、WrenAI、Vanna、JimuReport、BIRD）。
- **文档**：新增 `docs/archive/21-通用搜索与收录跳转.md`；更新 README、CHANGELOG、ARCHITECTURE、docs/00/03/04/06/07/08/09/10/11/13/14/17/18/19/20、docs/README。

### 测试与验收

- 后端测试 **168 passed + 1 skipped**（新增 `tests/test_catalog.py` 9 例）；覆盖率 **88%**（7203 statements / 859 missed）。
- 13 个业务场景基准 **160/160 = 100%**；搜索/边界 16/16。
- 全链路 E2E **349 项全部通过**（新增通用搜索首页、实体结果跳转医院档案、教育指标跳转问数、外部收录/接入卡片检查）；截图 37 张。
- 真实 LLM 连接测试通过；真实 LLM 受控 Text2SQL 实测「2026年各市平均每家企业报警数」「各月报警总数环比增长率」返回 `engine=llm`、`path=llm_sql`。
- 前端 `pnpm build` 通过；GitHub Actions CI 绿色。

## [2.5.0] - 2026-12-26

本轮回应“5 个场景太少、要像子模块一样放取、要学习同行竞品”的要求：新增场景中心与 8 个生活/行业目录插件，业务场景从 5 个扩展到 **13 个**；同时沉淀同行竞品深研文档，修复语义解析与场景直达的边界问题。

### 新增

- **场景中心**：新增 `/api/scenarios` 与前端 `/scenarios` 页面；统一展示 13 个业务场景的分类、插件来源、指标/维度、子模块、闭卷基准、示例问题直达与一键切换；支持分类筛选与关键词搜索。
- **8 个新目录插件**（均不改引擎代码，`plugins/<id>/plugin.json` 自动发现）：
  - `plugins/healthcare` 医疗门诊：5 医院、10 科室、1,150 条月度就诊；8 指标/5 维度/2 API/3 FAQ/3 知识/3 角色/9 题基准；医院与科室子模块。
  - `plugins/education` 教育校园：5 学校、12 班级、6 科目、1,656 条月度考试；8 指标/5 维度/2 API/3 FAQ/3 知识/3 角色/9 题基准；学校与班级子模块。
  - `plugins/tourism` 文旅景区：6 景区、414 条月度客流；8 指标/4 维度/2 API/3 FAQ/3 知识/3 角色/9 题基准；景区子模块。
  - `plugins/agriculture` 农业种植：5 农场、12 地块、6 作物、276 条月度种植；8 指标/5 维度/2 API/3 FAQ/3 知识/3 角色/9 题基准；农场与地块子模块。
  - `plugins/logistics` 物流配送：6 网点、12 线路、276 条月度运单；8 指标/5 维度/2 API/3 FAQ/3 知识/3 角色/9 题基准；网点与线路子模块。
  - `plugins/community` 社区物业：6 小区、12 栋楼、276 条月度物业记录；9 指标/4 维度/2 API/3 FAQ/3 知识/3 角色/9 题基准；小区与楼栋子模块。
  - `plugins/restaurant` 餐饮连锁：8 门店、12 菜品、2,208 条月度销售；8 指标/5 维度/2 API/3 FAQ/3 知识/3 角色/9 题基准；门店与菜品子模块。
  - `plugins/ecommerce` 直播电商：6 主播、12 商品、1,656 条月度直播；8 指标/5 维度/2 API/3 FAQ/3 知识/3 角色/9 题基准；主播与商品子模块。
- **场景元数据**：内置 4 个业务包与 9 个目录插件均带 `scenario` 元数据（分类、标签、亮点），供场景中心与架构页展示。
- **同行竞品深研**：新增 `docs/archive/20-同行竞品深研与能力对标.md`，覆盖 FineChatBI、观远、DataWind、SwiftAgent、亿问、衡石、润乾、ThoughtSpot Spotter Semantics、Databricks Genie/Unity Ontology、Snowflake Cortex Analyst、Tableau Pulse、Power BI Copilot、Glean、WrenAI、Vanna、SQLBot、SuperSonic、Tabbit 2.0、上上参谋等，并给出 2.5.0 落地映射与后续路线。
- **架构页**：新增「场景矩阵 · 13 个业务场景」卡片；能力地图新增场景中心与 13 场景说明；接入系统增至 9 个。
- **截图**：E2E 截图从 22 张增至 **33 张**（新增场景中心、8 个新场景、后台插件页、后台数据接入页），归档至 `docs/screenshots/e2e/`。

### 修复

- **语义解析**：修复「各年级」被误判为「各年」时间粒度的问题（`按年/每年/分年/各年` 增加 `(?!级)` 约束），新增教育年级维度回归测试。
- **场景直达**：修复从场景中心点击示例问题切换业务包时，初始问题在角色尚未切换完成前发出导致 400 的竞态；ChatPage 等待角色有效后再发送初始问题。
- **E2E 稳定性**：架构页等待能力地图加载完成、后台插件页等待插件列表加载完成后再断言。

### 测试与验收

- 后端测试 **159 passed + 1 skipped**（新增场景中心、13 场景基准/API/FAQ/子模块、教育年级解析等用例；`test_plugins.py` 12 例）；覆盖率 **88%**（6860 statements / 831 missed）。
- 13 个业务场景基准：交通 35/35、零售 13/13、设备维保 15/15、政务热线 16/16、能源 9/9、医疗 9/9、教育 9/9、文旅 9/9、农业 9/9、物流 9/9、物业 9/9、餐饮 9/9、直播电商 9/9，合计 **160/160 = 100%**；搜索/边界 16/16。
- 前端 `pnpm build` 通过；全链路 E2E **327 项全部通过**（HTTP + 浏览器，含场景中心、13 场景切换与截图、后台插件/数据接入页）。
- 真实 LLM 专项检查此前已通过；本轮 2.5.0 全量验收以本地确定性引擎运行，未重跑真实 LLM 全量基准。

## [2.4.0] - 2026-12-25

本轮把“通用性”从“内置四个行业包”升级为“插件化业务平台”：业务能力可以目录插件、后台安装或 CSV/JSON 数据接入的方式放入，子模块不再写死行业页面。

### 新增

- **插件平台**：新增 `backend/app/plugins.py` 与 `plugins` 表；`plugins/<id>/plugin.json` 目录插件自动发现；支持声明式插件安装（`POST /api/plugins/install`）、启停、卸载、重载、清单校验；插件可携带业务配置包、CSV/JSON seed 数据源、子模块、声明式 mock API 与闭卷基准。
- **目录插件示例**：新增 `plugins/energy/`（能源园区能耗分析）：`plugin.json`、`pack.json`、`data/dim_park.csv`、`data/fact_energy.csv`、`benchmark.json`；8 指标、4 维度、3 术语、6 示例、2 API、3 FAQ、3 角色；9 题基准 100%；不改引擎代码，启动自动发现。
- **通用子模块运行时**：新增 `backend/app/submodules.py`、`/api/submodules*`、前端 `SubModulesPage` 与 `GenericSubModulePage`；支持 `entity / iframe / external` 子模块；实体子模块自动从 `routing.entities` 派生；通用路由 `/sub/<子模块>/<实体>` 与“子模块中心”页面。
- **数据接入自动建模**：新增 `backend/app/ingest.py` 与 `POST /api/datasources/ingest`；CSV/JSON 上传后自动建 SQLite 表、推断类型、生成指标/维度/实体/子模块/示例/FAQ/角色与配置包；后台新增“数据接入”页面。
- **后台插件中心**：管理后台新增“插件与子模块”“数据接入”两个模块（共 16 模块）；支持安装声明式插件、启停、卸载、重载、查看插件清单格式。
- **文档**：新增 `docs/archive/19-插件化与通用接入.md`；更新 `ARCHITECTURE.md`、`README.md`、`docs/00/04/06/07/12/13/14/17/18`、`docs/README.md`；新增 ADR-022。

### 测试与验收

- 后端测试 **156 passed + 1 skipped**（新增 `test_plugins.py` 9 例）；覆盖率 **88%**（6838 statements / 832 missed）。
- 五个业务场景基准：交通 35/35、零售 13/13、设备维保 15/15、政务热线 16/16、能源插件 9/9；搜索/边界 16/16。
- 前端 `pnpm build` 通过；全链路 E2E **258 项全部通过**（全量 `--with-real-llm` **262 项全部通过**），新增插件/子模块/数据接入/能源插件检查。
- 租户自动克隆目录插件配置包（`t-<tenant>-pack-energy`）。

## [2.3.0] - 2026-12-25

本轮把「通用性」从交通/零售扩展到四个行业，并补齐架构说明与汇报材料。

### 新增

- **设备维保分析（制造业）**：新增 `backend/app/seed_maintenance.py`、`maintenance_pack.py`、`maintenance_benchmark.json`；4 车间、24 台设备、约 1,400 条维修工单；12 指标、8 维度、5 术语、6 示例、2 业务 API、3 FAQ、3 角色；15 题基准 100%。
- **政务服务热线分析（12345）**：新增 `backend/app/seed_gov.py`、`gov_pack.py`、`gov_benchmark.json`；10 区县、10 部门、约 3,000 条热线工单；12 指标、8 维度、6 术语、6 示例、2 业务 API、3 FAQ、3 角色；16 题基准 100%。
- **架构与汇报文档**：新增根目录 `ARCHITECTURE.md`（分层架构、四个业务包、接入方式、新增行业步骤）、`docs/archive/18-系统全景与汇报指南.md`（效果、完成度、缺口、3/10 分钟汇报脚本、Q&A）、ADR-021。
- **截图**：E2E 截图增至 19 张（新增设备维保、政务热线），归档至 `docs/screenshots/e2e/`。

### 改进与修复

- 租户克隆改为按 `is_builtin` 动态克隆全部内置包，不再写死 `pack-demo`/`pack-retail`。
- 语义解析 TopN 支持「台」；维度名包含取值子串（如「紧急程度」包含「紧急」）时不再误识别为筛选值。
- E2E 的 MCP stdio 桥接固定 UTF-8 编码并做空值保护，避免 Windows 下解码失败。
- 搜索/边界基准扩展到 16 题（新增设备维保、政务热线、API、跨包用例）。

### 测试与验收

- 后端测试 **147 passed + 1 skipped**（未设置 `ZHIWEN_TEST_MYSQL_URL`；含真实 PostgreSQL；新增 `test_builtin_packs.py` 8 例）；覆盖率 **89%**（5931 statements / 648 missed）。
- 交通 35/35、零售 13/13、设备维保 15/15、政务热线 16/16、搜索/边界 16/16，全部 100%。
- 全链路 E2E **232 项全部通过**；全量 `--with-real-llm` **236 项全部通过**；前端 `pnpm build` 通过。
- 文档同步：README、docs/00/03/04/06/07/09/10/11/12/13/14/16/17/18、docs/README。

## [2.2.1] - 2026-12-25

### 新增

- 新增 `scripts/mock_jimu_report.py` 本地模拟 JimuReport 服务，支持 `/jmreport/view/<id>`，用于 `/jimu` 并排演示与 E2E。
- 17 张 E2E 截图归档至 `docs/screenshots/e2e/`（SSO、Action 网关、JimuReport 并排、跨域嵌入、移动端等），GitHub 可直接查看。

### 文档

- 同步 `docs/00`、`docs/17`、`docs/03`、`docs/10`、`docs/11`、`docs/README.md`、`README.md` 的最新验收数字（140 passed / 89% / E2E 222 项 / 226 项真实 LLM）与截图归档路径。

## [2.2.0] - 2026-12-25

本轮把 V2/V3 边界项全部工程化落地：企业 SSO（OIDC + SAML 2.0）、多租户隔离、MCP OAuth/SSE/stdio、写操作 Action 网关、真实 PostgreSQL/MySQL 与真实 HTTP 业务 API、跨域 iframe、真实 LLM E2E、并发压测、移动端与 JimuReport 并排集成验证。

### 新增

- **企业 SSO**：新增 `backend/app/auth.py`，支持 OIDC Authorization Code + PKCE + JWKS/ID Token 校验（PyJWT）、SAML 2.0 SP metadata/login/ACS 签名断言校验（signxml）、HMAC 会话 Cookie、角色/租户/配置包 claim 映射；`ZHIWEN_AUTH_REQUIRED=1` 开启登录门禁，SSO 会话角色不可通过请求体提权；前端新增登录页、SSO 用户卡与退出登录。
- **多租户隔离**：新增 `backend/app/tenant.py` 与租户上下文中间件；`datasources/packs/sessions/feedback/gaps/audit_logs/eval_cases/eval_runs/search_eval_runs/action_requests` 增加 `tenant_id` 并自动迁移；支持 `X-Tenant-Id`、会话、嵌入令牌租户；新租户自动克隆内置配置包与评测集；配置包、会话、审计、缺口、评测、Action 全隔离。
- **MCP 生产化**：新增 `backend/app/mcp_oauth.py`（OAuth 2.0 client_credentials、Bearer 校验、`/.well-known/oauth-protected-resource`、`/.well-known/oauth-authorization-server`、`/api/oauth/token`）；新增 `/mcp/sse` + `/mcp/messages` SSE 传输与 `scripts/mcp_stdio.py` stdio 桥接；MCP 仍严格只读。
- **写操作 Action 网关**：新增 `backend/app/actions.py` 与 `/api/actions*`，支持配置化写操作、参数校验、角色限制、申请 → 管理员审批 → 执行 → 回滚、幂等执行、HTTP 写接口与回滚端点、全链路审计；不暴露给问数、搜索或 MCP。
- **真实数据库与业务 API**：数据源支持 `postgresql` / `mysql` / `dm` / `url`；SQL 护栏按方言编译；真实 PostgreSQL 18.6（embedded-postgres）与真实 MariaDB 11.4.5（pymysql）查询测试通过；达梦提供 `dm+dmPython` 方言适配与连接失败清晰提示（本机无达梦服务，未做真实达梦联调）；新增真实 HTTP 业务 API 测试。
- **跨域 iframe 与 JimuReport 并排**：E2E 新增不同 origin 宿主页加载 `zhiwen-embed.js` 并完成提问/结果回调；新增 `/jimu` 页面与 `/api/integrations/jimu`，以独立 iframe 并排嵌入 JimuReport（不修改源码），E2E 用本地模拟报表服务验证 iframe/子 frame/深链。
- **真实 LLM E2E**：`scripts/e2e_verify.py --with-real-llm` 从本机 `data/app.db` 只读读取配置到临时库（绝不打印 Key），验证连接测试、`llm_sql` 问数与交易拒答。
- **压测与移动端**：新增 `scripts/load_test.py`（200 请求 / 20 并发，0 错误，12.0 QPS，p95 1.94s）；E2E 新增 390×844 移动端视口检查（无横向溢出、侧栏折叠、结果表可见）；Chrome 与 Edge 全量 E2E 均 222 项通过（`CHROME_PATH` 切换）。
- **文档**：新增 ADR-016～020；更新 `docs/00/02/03/04/07/08/09/12/14/16/17`、`README.md`、`docs/README.md`。

### 测试与验收

- 后端测试 125 → **140 passed**（含真实 PostgreSQL 与真实 MariaDB 测试；未设置 `ZHIWEN_TEST_MYSQL_URL` 时 MySQL 用例自动跳过）；覆盖率 **89%**（5626 statements / 622 missed）。
- 交通 35/35、零售 13/13、搜索 10/10 保持 100%。
- 全链路 E2E **222 项全部通过**（HTTP + 浏览器，含 OIDC/SAML 浏览器登录、跨域 iframe、Action 网关 UI、JimuReport 并排、移动端、MCP OAuth/SSE/stdio）；全量 `--with-real-llm` **226 项全部通过**（`--no-browser --with-real-llm` 为 117 项）。
- 前端 `pnpm build` 通过；E2E 截图 17 张（运行时输出到 `data/e2e-screenshots/` 不入库，已归档至 `docs/screenshots/e2e/`）。

### 安全与边界

- 真实 LLM Key 仅保存在本机 `data/app.db`，不进入仓库、文档或日志；E2E 输出不打印 Key。
- 真实达梦数据库与真实 JimuReport Java/MySQL 部署因本机无达梦服务、无 Java/Maven 环境，未做真实服务联调；已提供方言适配、并排集成页、模拟报表服务验证与部署说明，需在试点环境完成最终联调。

## [2.1.0] - 2026-12-25

本轮聚焦「全链路 E2E 验收、真实问题修复与嵌入安全加固」，并补齐功能全景/模块化文档。

### 新增

- **全链路 E2E 脚本**：新增 `scripts/e2e_verify.py`，在隔离临时 `ZHIWEN_DATA_DIR` 上启动真实 uvicorn，并用无头 Chrome（CDP）驱动真实页面；不触碰本机 `data/app.db` 与真实 LLM Key。当前 **167 项检查全部通过**（HTTP 90 + 浏览器 77）。
- **功能全景文档**：新增 `docs/archive/17-功能全景、模块化与全链路验收.md`，覆盖功能全景、模块边界与代码映射、数据/配置模型、嵌入与开放、E2E 结果、与老师/企业诉求对照、未验证边界与复现命令。
- **ADR-015**：嵌入生产模式必须鉴权，角色严格解析。
- **评测按包筛选**：`POST /api/eval/run` 支持 `pack_id`；`GET /api/eval/cases|last|history` 支持 `pack_id`；`eval_runs` 增加 `pack_id` 列并自动迁移；后台评测 UI 增加业务包选择。

### 修复

- **子模块切换崩溃**：车辆子模块切到企业子模块时组件复用旧 `data`，读取 `enterprise_name` 抛异常导致白屏；已用 `key` 重挂载 + 渲染守卫修复。
- **嵌入生产模式鉴权缺口**：配置 `ZHIWEN_EMBED_SECRET` 后无 token 仍可进入、无效 token 回退查询参数角色；已改为鉴权门禁，无/无效/过期/未知包/未知角色均拦截；`/api/embed/session` 校验包与角色。
- **postMessage 安全加固**：SDK 增加 `hostOrigin`、`allowedOrigins`、`targetOrigin`、ready 前消息队列与 origin 校验；嵌入页仅向 `hostOrigin` 发送消息；示例宿主支持 `?token=` 生产模式并提示签发要求。
- **交易边界不可绕过**：`force=llm_sql/metric/api/faq/example` 也必须先过交易边界。
- **未知角色严格拒绝**：显式传入不存在的角色返回 400（嵌入令牌 401），不再回退到高权限角色；评测默认角色按配置包解析。
- **后台表格 key 警告**：评测/审计表格的 Fragment 增加 key，避免开发模式 React 警告。

### 测试与文档

- 后端测试 120 → **125 passed**，总覆盖率保持 **90%**（4631 statements / 446 missed）；新增交易边界 force、评测按包、未知角色、嵌入未知包/角色、严格角色等测试。
- 交通 35/35、零售 13/13、搜索 10/10；前端 `pnpm build` 通过；E2E 中所有页面/交互无控制台错误。
- 同步更新 `README.md`、`docs/00`、`docs/01`、`docs/03`、`docs/04`、`docs/07`、`docs/09`、`docs/10`、`docs/11`、`docs/12`、`docs/13`、`docs/14`、`docs/15`、`docs/16`、`docs/README.md`。

## [2.0.0] - 2026-12-25

本轮把智问从「通用搜索/问数 Demo」升级为可嵌入企业系统的 V2/V3 版本：企业嵌入 SDK、向南科技示例宿主、签名令牌、报告导出、搜索评测与只读 MCP。

### 新增

- **企业嵌入 SDK**：新增 `frontend/public/zhiwen-embed.js`，提供 `ZhiWenEmbed.mount()`，支持 iframe 嵌入、提问、切角色、切包、跳转与结果回调；`frontend/src/App.tsx` 支持 `?embed=1&pack=&role=&token=` 嵌入模式，隐藏侧栏/顶栏/会话栏并显示紧凑嵌入顶栏。
- **签名嵌入令牌**：新增 `backend/app/embed.py`（HMAC-SHA256 签发/校验）、`GET /api/embed/config`、`POST /api/embed/session`；支持 `ZHIWEN_EMBED_SECRET` 与 `ZHIWEN_EMBED_TOKEN_TTL`，未配置密钥时启用 Demo 模式。
- **向南科技示例宿主**：新增 `frontend/public/embed-demo.html`，模拟企业系统嵌入智问，演示提问、角色切换、交易边界拒答与跳转。
- **报告导出**：新增 `backend/app/report.py`、`GET /api/messages/{id}/report`、`GET /api/sessions/{id}/report`，导出 Markdown 报告（结论、数据表、SQL、溯源、追问）。
- **搜索评测**：新增 `backend/app/search_benchmark.json`（10 题搜索/边界基准）、`search_eval_runs` 表、`evaluation.run_search_eval()`、`POST /api/eval/search`、`GET /api/eval/search/last`；当前 10/10 = 100%。
- **只读 MCP**：新增 `backend/app/mcp.py` 与 `GET/POST /mcp`（JSON-RPC 2.0），暴露 `zhiwen_search`、`zhiwen_ask`、`zhiwen_list_metrics`、`zhiwen_get_pack`；不暴露交易/写操作。
- **文档**：新增 `docs/archive/16-企业嵌入与V2V3升级.md`；新增 ADR-013「企业嵌入采用 iframe + SDK + HMAC 令牌」、ADR-014「只读 MCP 优先，写操作走独立 Action 网关」；同步更新 `README.md`、`docs/00`、`docs/03`、`docs/07`、`docs/09`、`docs/12`、`docs/13`、`docs/14`、`docs/15`、`docs/README.md`。

### 测试与构建

- 新增 `backend/tests/test_embed.py`（3）、`test_report.py`（1）、`test_mcp.py`（3），`test_search.py` 扩至 7 例（含搜索评测端点）。
- 后端测试 112 → **120 passed**，总覆盖率保持 **90%**（4602 statements / 448 missed）；`embed.py` 92%、`mcp.py` 91%、`report.py` 92%、`main.py` 97%、`evaluation.py` 85%。
- 交通 35/35、零售 13/13、搜索基准 10/10。
- 前端 `pnpm build` 通过，生成 `dist/zhiwen-embed.js` 与 `dist/embed-demo.html`（构建产物不入库）。

### 安全与边界

- 嵌入 token 使用 HMAC-SHA256 短时签名；生产环境必须配置 `ZHIWEN_EMBED_SECRET`，并收紧 postMessage `origin`、规划 OIDC/SAML 与租户隔离。
- MCP 仅只读；订票、支付、下单、退款、审批、删除/修改数据等交易/写操作仍由搜索/交易边界拒答。
- 真实 LLM Key 仅保存在本机 `data/app.db`，不进入仓库、文档或日志。

## [1.2.0] - 2026-12-25

本轮聚焦「搜索/问数引擎定位校准 + 2026 前沿调研 + 搜索能力开放」。

### 新增

- **搜索/交易边界**：新增 `conversation.detect_transaction`，在路由后、搜索/LLM 前拦截订票、支付、下单、退款、审批、删除/修改数据等交易或写操作；命中指标/FAQ/API/知识的问题不误判；返回 `status=refused`、`trace.decision=out_of_scope`、`trace.transaction`，缺口原因 `transaction`，不调用 LLM。
- **独立搜索 API**：新增 `POST /api/search`，只做多源检索，返回 `{query, status, total, blocks, lead, followups, trace}`；支持 `role_id` 行级过滤与 `pack_id` 切换；`force="search"` 强制走检索路径。
- **能力地图**：新增「搜索/交易边界」「独立搜索 API」；REST API 描述补充 `/api/search`。
- **2026 前沿研究文档**：新增 `docs/archive/15-2026前沿研究与同行系统蒸馏.md`，覆盖 BIRD/Spider 2.0 2026-12 榜单、dbt 2026 语义层基准、Noesis、AgenticRAG、ACL 2026 对话搜索、Databricks Unity Ontology、Snowflake Cortex Analyst、Glean、FineChatBI、观远问数 Agent、DataWind ChatBI、数势 SwiftAgent、亿问 DataAgent、衡石 NL2Metrics、润乾 NLQ、美团 Tabbit 2.0「页问」、上上参谋等，并给出 P0/P1/P2 路线。
- **ADR**：新增 ADR-011「搜索/问数引擎不做交易执行」、ADR-012「提供独立搜索 API `/api/search`」。

### 修复

- `evaluation.run_eval(mode=...)` 运行前保存、结束后恢复 `engine_mode`，避免评测把 `auto` 永久改成 `local`。

### 测试与文档

- 新增 `backend/tests/test_search.py` 6 例；后端测试 106 → **112 passed**，总覆盖率保持 **90%**（4276 statements / 426 missed）。
- 交通 35/35、零售 13/13 双基准保持 100%。
- 同步更新 `README.md`、`docs/00`、`docs/03`、`docs/05`、`docs/07`、`docs/09`、`docs/10`、`docs/11`、`docs/12`、`docs/13`、`docs/14`、`docs/README.md`。

## [1.1.0] - 2026-12-25

本轮聚焦「全方面检查、优化、测试补强与引擎通用性验证」，在 `feat/generic-engine` 分支完成并快进合并到 `main`。

### 变更

- **引擎业务无关化**
  - 重写 `backend/app/apis.py`：实体抽取、参数绑定、API 匹配、调用与权限校验全部由配置包驱动，移除交通/零售硬编码。
  - 新增 `backend/app/demo_apis.py`：演示 mock 接口从通用模块剥离，仅作为 demo 适配层注册。
  - `conversation.py`、`insights.py`、`planner.py`、`engine.py`、`llm.py`、`main.py` 移除行业词与硬编码路由；`/mock-api/{name}` 统一按注册表分发。
  - `demo_pack.py` / `retail_pack.py` 补齐实体 `param_key`、`pronouns`、`followup_question`、`pattern` 与参数取值配置。
- **通用性验证**
  - 新增核心模块行业词静态扫描测试。
  - 新增第三业务包「设备维保分析」零代码端到端测试（指标、FAQ、实体、API、行级权限、归因、指代、跨频道建议）。
- **测试与覆盖率**
  - 后端测试由 68 增至 **106 passed**，总覆盖率 **90%**（4209 statements / 426 missed）。
  - 新增 `test_api_crud.py`、`test_apis_generic.py`、`test_datasources.py`、`test_generic.py`、`test_llm.py`、`test_pack.py`，扩展 `test_sql_guard.py`。
  - 交通 35/35、零售 13/13 双基准保持 100%，路由准确率 100%。
- **问题修复**
  - SQL 护栏：修复 `sqlglot` 将 `readfile` / `load_extension` 等解析为 `Anonymous` 导致禁用函数漏检的问题。
  - 数据源 introspect：损坏视图的 `PRAGMA table_info` 异常不再拖垮整个数据源。
  - 评测：直接运行 `evaluation.run_eval` 且 `app.db` 已存在时，确保 demo mock handler 已注册。
- **文档与构建**
  - 新增 `docs/archive/14-通用性验证与测试覆盖.md`，同步更新 `README.md`、`docs/00`、`docs/03`、`docs/09`、`docs/10`、`docs/11`、`docs/12`、`docs/13`、`docs/README.md`。
  - 前端 `pnpm install --frozen-lockfile && pnpm build` 验证通过；新增 `frontend/pnpm-workspace.yaml` 允许 esbuild 构建脚本。

### 说明

- 原工作目录被误删后，本轮在 `D:\zhiwen` 重建并完成；旧目录若恢复可仅作备份对照。
- 新目录已重新配置真实 LLM（OpenAI 兼容中转站，模型 `deepseek-v4.1-flash-free`）并完成实测：连接、受控 Text2SQL、企业角色行级约束、坏 SQL 自动修复、结论润色、拒答、失败回退、HTTP `/api/ask` 与前端首页均通过；Key 仅保存在本机 `data/app.db`，不进入仓库。

## [1.0.0] - 2026-12-24

首个可运行、可评测、可交付的版本：企业级检索与决策引擎「智问 ZhiWen」。

### 新增

- **通用引擎 + 多业务系统**
  - 对话式智能搜索工作台：一次提问同时检索指标、实体、业务接口、知识文档、功能入口，按相关度返回多条结果。
  - 对话层：闲聊/能力介绍、复合问题拆解、指代消解、归因分析、多轮追问。
  - 五条回答路径：语义层确定性编译、受控 Text2SQL（LLM + 护栏 + 自修复）、业务 API 工具（含深链跳转）、示例复用、知识问答；低置信度澄清、超范围拒答并记录能力缺口。
  - 跨业务频道建议：当前业务包未覆盖时，自动检索其他业务包的知识/实体，并支持一键切换业务包后自动重问。
  - 系统直达与业务频道入口：首页直达示例宿主大屏/子模块，或切换后台导入的业务包。
  - 结果类型筛选：全部 / 指标 / 实体 / 知识 / 功能 / 接口 / 分析 / 问答 / 业务频道。
- **业务配置包**
  - 内置交通监管包（24 指标、15 维度、7 术语、4 API、3 FAQ）与零售经营包（10 指标、7 维度、3 术语、2 API、3 FAQ）。
  - 配置包 JSON 导入/导出/校验/快照回滚；换包即换业务，不改引擎代码。
- **独立管理后台**
  - 业务配置包、数据源、指标/维度/术语/示例/API/FAQ、路由策略、角色权限、实体/知识/功能检索配置、表/字段注释、评测、审计日志、用户反馈、能力缺口、模型设置。
- **安全与治理**
  - sqlglot AST SQL 护栏（单条 SELECT、表白名单、禁 DDL/DML、自动 LIMIT、只读连接、超时中断）。
  - 行级规则注入（含实体检索、复合问题、指代、归因与 LLM 路径校验）、列级脱敏、全量审计。
  - 反馈闭环：点赞/点踩、纠正 SQL 回流示例、能力缺口转示例。
- **真实 LLM 接入**
  - OpenAI 兼容接口（DeepSeek / 通义千问 / Kimi / GPT / vLLM / Ollama），支持 `auto` / `local` / `llm` 三种模式；未配置或失败自动回退本地确定性引擎。
  - 已实测受控 Text2SQL、企业角色行级约束、结论润色、模型拒答转拒答。
- **示例宿主**
  - 陕西「两客一危一重」交通监管大屏 + 车辆/企业子模块，演示「通用搜索入口 + 业务子模块」定位。
- **评测与测试**
  - 交通 35 题 + 零售 13 题闭卷基准（执行准确率 + 路由准确率），本地确定性引擎均 100%。
  - 68 个 pytest 用例；GitHub Actions CI 自动运行测试、双基准与前端构建。
- **文档与截图**
  - `docs/00`–`docs/13` 全套项目式交付文档（研究、蒸馏、PRD、架构、引擎、后台规范、数据模型与 API、安全、评测、路线图、演示答辩、ADR、全流程复盘）。
  - 30 张运行截图（`docs/screenshots/`）。

### 安全

- 仓库不包含任何 API Key、`.env` 或运行时数据库；`data/*.db` 已加入 `.gitignore`。
- 演示数据全部为合成数据。

### 已知限制

- 免费 LLM 响应约 8–26 秒，生产建议使用更快的模型或内网模型。
- 真实 LLM 的「坏 SQL 自动修复一次」路径目前仅用本地 Mock 验证，尚未用真实模型触发。
- 部分行业调研数字在 `docs/01` 中标注为「待核实」。
- 多轮/洞察尚未纳入闭卷基准；MCP、报告导出、订阅预警、技能库等列入后续路线图。
