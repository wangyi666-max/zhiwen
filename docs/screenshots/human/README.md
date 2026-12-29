# 真人验收截图（2.14.0）

> 由 `scripts/human_acceptance.py` 在隔离临时库 + 真实 HTTP + 无头 Chrome 下生成；共 20 张（Chrome 与 Edge 各跑一轮，均 219 passed / 0 failed / 0 skipped）。
> 覆盖：极简首页、搜索结果、零结果恢复、404、问数结果、文档原文高亮、交付中心真人验收脚本、手机搜索、手机问数、手机交付、决策引擎在线调试台、交易拒答、命令面板、墨蓝·决策中枢问数工作台、引擎接入代码、手机搜索结果高亮与 sticky 搜索、手机后台下拉、手机引擎代码、演示导览、用这句话问数。

| 文件 | 场景 |
|---|---|
| `human-01-search-home.png` | 首次打开极简首页：搜索框、语音、30 秒上手、4 个常用入口 |
| `human-02-search-results.png` | 真实键盘输入 + 方向键建议 + 回车搜索 |
| `human-03-zero-result.png` | 零结果恢复入口（清除筛选/互联网/热门词/运营补收录） |
| `human-04-not-found.png` | 未知路由 404 页面 |
| `human-05-chat-answer.png` | 问数结果、图表/表格、导出与溯源 |
| `human-06-document-viewer.png` | 文档阅读页与命中高亮 |
| `human-07-delivery-human-checks.png` | 交付中心 11 项真人验收脚本 |
| `human-08-mobile-search.png` | 390×844 手机搜索页、底部导航与命令面板图标按钮 |
| `human-09-mobile-chat.png` | 手机问数输入框不被底栏遮挡、输入提示精简 |
| `human-10-mobile-delivery.png` | 手机交付中心 |
| `human-11-engine-page.png` | 决策引擎在线调试台：`/#/engine` 自动检索、结果与跳转链接、引擎清单 |
| `human-12-engine-refuse.png` | 决策引擎交易拒答：订票请求返回 `refuse` 与边界说明 |
| `human-13-command-palette.png` | 命令面板：真实点击“快速导航”、输入“决策引擎”、回车跳转、Ctrl+K 打开、Esc 关闭、axe 扫描 |
| `human-14-design-system-chat.png` | 智能问数工作台：深墨蓝侧栏/顶栏、管理后台入口、正式标题 |
| `human-15-engine-snippets.png` | 2.14.0 引擎接入代码：真实点击 JavaScript/Python/MCP tab、复制 Toast、axe 扫描 |
| `human-16-mobile-search-results.png` | 2.14.0 手机搜索结果：查询词高亮、sticky 搜索框、操作按钮在视口内 |
| `human-17-mobile-admin.png` | 2.14.0 手机管理后台：原生模块选择器（3 optgroup × 18 模块）与底部导航 |
| `human-18-mobile-engine.png` | 2.14.0 手机决策引擎：接入代码块不出屏、4 个 tab 在视口内 |
| `human-19-demo-tour.png` | 2.14.0 演示导览：5 步看懂智问（通用搜索 → 结果直达 → 智能问数 → 决策引擎 → 交付中心），axe 扫描 |
| `human-20-ask-from-search.png` | 2.14.0 搜索结果页“用这句话问数”直达问数并自动提问 |
