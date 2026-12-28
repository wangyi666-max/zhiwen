# Android 模拟器实测记录（2.14.0）

本目录保存 2.14.0 在**真实 Android 模拟器**上尝试走查的原始屏幕记录与边界说明。所有 Android 组件都运行在用户自有 InstaBox 云主机 `box-3d787656`（Debian 13、4 vCPU / 8 GB、无 `/dev/kvm`，QEMU TCG 软件模拟）的 `/data/home/zw-android`，没有占用用户真机内存/磁盘，也没有使用 Capy 云主机或云端子代理。

## 已验证事实

| 项目 | 结果 |
|---|---|
| 模拟器与系统镜像 | Android 14 `x86_64-34_r14`，AVD `zw_pixel`（pixel_4a，2048 MB / 4 cores / swiftshader_indirect）；`adb devices` → `emulator-5554 device` |
| 系统启动 | `getprop sys.boot_completed` → `1`；`emulator.log` → `Boot completed in 769060 ms`（TCG 无 KVM，约 12.8 分钟） |
| 模拟器网络 | `adb shell ping -c 1 10.0.2.2` → 1 received，0% loss，rtt 8.6 ms |
| 2.14.0 后端部署 | 云主机 `/data/home/zw-android/app` + 隔离数据目录 `/data/home/zw-android/app/data`；uvicorn `0.0.0.0:8000`；`GET /api/health` → `version: 2.14.0` |
| 启动浏览器 | `adb shell am start -a android.intent.action.VIEW -d 'http://10.0.2.2:8000/#/search'` 拉起 `com.android.chrome/org.chromium.chrome.browser.ChromeTabbedActivity` |
| 屏幕覆盖 | `wm size 720x1600`、`wm density 320`；动画缩放 0；停止 Gmail/Photos/YouTube/Maps/Google 搜索等后台应用 |

## 原始屏幕记录

| 文件 | 说明 |
|---|---|
| `android-emulator-01-chrome-anr.png` | 模拟器启动后通过 ADB 拉起 Chrome；System UI 在 TCG 高负载下弹出 “System UI isn't responding” ANR，背景为 Chrome 窗口。 |
| `android-emulator-02-chrome-blank.png` | 关闭 ANR 后 Chrome 在 720×1600 下打开的空白页面（Chrome 进程随后崩溃，页面未能渲染）。 |

## 真实阻塞：TCG 下 Chrome 渲染器崩溃

- Chrome 在页面加载/启动阶段反复崩溃：`Fatal signal 5 (SIGTRAP), code 128 (SI_KERNEL)` 与 `Fatal signal 11 (SIGSEGV), code 1 (SEGV_MAPERR), fault addr 0x0`，tombstone 栈位于 `TrichromeLibrary.apk!libmonochrome_64.so`。
- `emulator.log` 反复出现 `Created VkDevice ... for application:'Chromium'` → `Destroyed VkDevice / Destroyed VkInstance`；System UI / Launcher 频繁 ANR。
- 尝试 `--disable-gpu`、`--disable-features=Vulkan`、原版 flags、降低分辨率、停止后台 Google 应用后仍崩溃；打开最简单的 `http://10.0.2.2:8000/api/health` 也崩溃；镜像内无 Firefox/Edge/WebView Shell 等替代浏览器；`adb forward tcp:9222 localabstract:chrome_devtools_remote` 无法建立（Chrome 进程已死且 `/proc/net/unix` 无 devtools socket）。
- **因此本目录不包含“模拟器内已渲染智问页面”的截图**，也没有声称 Android 页面走查已完成；上表是实际可复现的真实结果，其余阻塞如实记录。

## 已替代完成的验证

- 同一 2.14.0 构建产物在本机真实 Chrome 与 Edge 的 390×844 移动视口通过 `scripts/human_acceptance.py` **213 passed / 0 failed / 0 skipped**（含 axe 无 serious/critical、无横向溢出、命令面板图标触发、手机搜索结果高亮/sticky/操作按钮、手机后台下拉、手机引擎代码块），并完成 `scripts/e2e_verify.py` 全链路浏览器验证。
- 详见 [docs/32-2.14.0双端体验升级与Android模拟器验证.md](../../32-2.14.0双端体验升级与Android模拟器验证.md) 第 6 节。
- 待补做：在带 `/dev/kvm` 的 Android 模拟器或真实 Android 手机上完成页面渲染截图、PWA 安装与真机性能走查。
