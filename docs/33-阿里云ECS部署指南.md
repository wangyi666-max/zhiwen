# 33 · 阿里云 ECS 部署指南（2.14.0 Demo 长期在线访问）

> 目标：把智问 ZhiWen 2.14.0 部署到你的阿里云 ECS 上，得到一个别人可以直接访问的固定地址（`http://公网IP` 或 `https://你的域名`）。
> 关联文档：[README](../README.md)、[24-配置与运维手册](24-配置与运维手册.md)、[25-企业级交付与部署检查清单](25-企业级交付与部署检查清单.md)、[32-2.14.0双端体验升级与Android模拟器验证](32-2.14.0双端体验升级与Android模拟器验证.md)。

---

## 0. 最快路径（3 条命令）

在阿里云 ECS（Ubuntu 22.04/24.04 或 Debian 12，2 核 4G 即可）上，用 root 执行：

```bash
# 1) 下载部署包（约 1 MB；也可用 scp 上传 deliverables/zhiwen-2.14.0-aliyun-deploy.tar.gz）
wget -O /tmp/zhiwen-deploy.tar.gz https://github.com/wangyi666-max/zhiwen/releases/download/v2.14.0/zhiwen-2.14.0-aliyun-deploy.tar.gz

# 2) 解压
tar xzf /tmp/zhiwen-deploy.tar.gz -C /opt && cd /opt/zhiwen

# 3) 一键部署（Nginx 80 端口 + systemd + Python venv，自动装依赖、生成 .env、启动、健康检查）
bash deploy/aliyun/install.sh
```

执行完成后会打印访问地址：

- 首页：`http://<你的公网IP>/#/search`
- 决策引擎：`http://<你的公网IP>/#/engine`
- 交付中心：`http://<你的公网IP>/#/delivery`

> 记得在阿里云 ECS 控制台 → 安全组 → 入方向放行 **80/443**（脚本用 Nginx 监听 80）；如果不想用 Nginx，可用 `bash deploy/aliyun/install.sh --port 8000 --no-nginx`，并放行 **8000**。

---

## 1. 准备 ECS

| 项目 | 建议 |
|---|---|
| 地域 | 离访问者最近的地域（如华东 1 杭州 / 华北 2 北京） |
| 镜像 | Ubuntu 22.04 LTS / 24.04 LTS，或 Debian 12；Alibaba Cloud Linux 3 也可（脚本兼容 dnf/yum） |
| 规格 | 2 vCPU / 4 GB 内存 / 40 GB 系统盘起步；Demo 演示足够 |
| 公网 IP | 分配公网 IPv4，按固定带宽计费（1–5 Mbps 足够） |
| 安全组入方向 | 22（SSH，建议限制来源 IP）、80、443；如果 `--no-nginx` 则放行 8000 |

> 说明：智问没有外部数据库依赖，SQLite 数据在部署目录 `data/` 下；首次启动会自动生成演示库（约 10–30 秒）。

---

## 2. 上传部署包

**方式 A：ECS 直接下载（推荐，无需本地传文件）**

```bash
wget -O /tmp/zhiwen-deploy.tar.gz https://github.com/wangyi666-max/zhiwen/releases/download/v2.14.0/zhiwen-2.14.0-aliyun-deploy.tar.gz
tar xzf /tmp/zhiwen-deploy.tar.gz -C /opt && cd /opt/zhiwen
```

**方式 B：本地 scp 上传**

```bash
# 在本机（Windows PowerShell / Git Bash）执行
scp D:\zhiwen\deliverables\zhiwen-2.14.0-aliyun-deploy.tar.gz root@<ECS公网IP>:/tmp/
# 登录 ECS 后
ssh root@<ECS公网IP>
tar xzf /tmp/zhiwen-2.14.0-aliyun-deploy.tar.gz -C /opt && cd /opt/zhiwen
```

部署包 `zhiwen-2.14.0-aliyun-deploy.tar.gz` 包含：后端代码 `backend/app`、预构建前端 `frontend/dist`、`plugins/`、部署脚本 `deploy/aliyun/`、`.env.example`、`Dockerfile`、`docker-compose.yml`、`README.md` 与本文档。**不包含任何数据库、密钥、`.env` 或本机数据。**

---

## 3. 一键部署

```bash
cd /opt/zhiwen
sudo bash deploy/aliyun/install.sh
```

脚本会依次完成：

1. 安装系统依赖：`python3`、`python3-venv`、`python3-pip`、`curl`、`nginx`（可加 `--no-nginx` 跳过）；
2. 创建 `backend/.venv` 并用**阿里云 PyPI 镜像**安装 `backend/requirements.txt`（失败自动回退默认 PyPI）；
3. 生成 `.env`（`ZHIWEN_DATA_DIR=/opt/zhiwen/data`、`ZHIWEN_PUBLIC_URL=http://<公网IP>`、`ZHIWEN_CORS_ORIGINS`、`ZHIWEN_ONLINE_SEARCH=1`、`ZHIWEN_AUTH_REQUIRED=0`）；
4. 写入并启动 systemd 服务 `zhiwen`（uvicorn 监听 `127.0.0.1:8000`，开机自启、异常自动重启）；
5. 写入 `/etc/nginx/conf.d/zhiwen.conf`（80 → 127.0.0.1:8000，支持 SSE/WebSocket、上传 50 MB、gzip），重载 Nginx；
6. 等待 `/api/health` 就绪并打印访问地址。

常用参数：

```bash
sudo bash deploy/aliyun/install.sh --domain demo.example.com   # 生成 https 用的 PUBLIC_URL
sudo bash deploy/aliyun/install.sh --port 8000 --no-nginx       # 不装 Nginx，直接暴露 8000
```

---

## 4. 部署后验证

```bash
bash deploy/aliyun/healthcheck.sh
# 或指定公网地址：bash deploy/aliyun/healthcheck.sh http://<公网IP>
```

脚本会检查：`/api/health` 返回 `ok 2.14.0`、`/api/engine/manifest` 版本 2.14.0、`/api/search/multi` 有结果、`/api/engine/decide` 返回 `decision: search`、首页 HTML 标题。

浏览器打开 `http://<公网IP>/#/search`，可以依次看：

1. 搜索首页：输入“西安市第一医院”→ 结果高亮与直达；
2. 智能问数：`/#/chat` 输入“2026年各市的报警总数”→ 柱状图与结论；
3. 决策引擎：`/#/engine` 查看接入代码（cURL / JavaScript / Python / MCP）；
4. 交付中心：`/#/delivery` 下载交付包；
5. 演示导览：搜索首页点“演示导览 · 5 步看懂智问”。

---

## 5. 配置与安全（`.env`）

`install.sh` 生成的 `/opt/zhiwen/.env` 关键项：

```ini
ZHIWEN_DATA_DIR=/opt/zhiwen/data
ZHIWEN_PUBLIC_URL=http://<公网IP>
ZHIWEN_CORS_ORIGINS=http://<公网IP>
ZHIWEN_ONLINE_SEARCH=1
ZHIWEN_AUTH_REQUIRED=0
# 可选：接入大模型（不填则使用本地确定性引擎，可完全离线运行）
# LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
# LLM_MODEL=qwen-plus
# LLM_API_KEY=sk-xxxx
```

修改后重启：`sudo systemctl restart zhiwen`。

**公开 Demo 与生产模式**：

- 公开 Demo：`ZHIWEN_AUTH_REQUIRED=0`，任何人打开即可用搜索/问数/后台（方便老师直接体验）；不要填写真实的敏感 Key，不要上传真实客户数据。
- 正式生产：`.env` 设置 `ZHIWEN_AUTH_REQUIRED=1`、`ZHIWEN_AUTH_SECRET=<随机长字符串>`，并按需配置 OIDC/SAML SSO、`ZHIWEN_ADMIN_ROLES`；把 `ZHIWEN_CORS_ORIGINS` 改成你的正式域名；在“管理后台 → 模型设置”或 `.env` 配置模型 Key。
- `.env` 已被 `.gitignore` 忽略；不要把 `.env`、`data/` 上传到 GitHub 或发给别人。
- 如使用大模型，推荐阿里云百炼（DashScope）兼容接口：`LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1`。

---

## 6. 绑定域名与 HTTPS（可选）

1. 在阿里云 DNS 解析添加 A 记录：`demo.example.com` → ECS 公网 IP；
2. 在 ECS 上申请免费证书（二选一）：
   - **certbot 自动**：`apt install -y certbot python3-certbot-nginx && certbot --nginx -d demo.example.com`（自动改 Nginx 配置并续期）；
   - **阿里云 SSL 证书**：在阿里云“数字证书管理服务”申请免费证书，下载 Nginx 版 pem/key 上传到 `/etc/nginx/ssl/`，参考 `deploy/aliyun/nginx-zhiwen.conf` 的 HTTPS 段；
3. 修改 `/opt/zhiwen/.env`：`ZHIWEN_PUBLIC_URL=https://demo.example.com`、`ZHIWEN_CORS_ORIGINS=https://demo.example.com`；
4. `sudo systemctl restart zhiwen && sudo nginx -t && sudo systemctl reload nginx`；
5. 打开 `https://demo.example.com` 验证。

---

## 7. 日常运维

```bash
systemctl status zhiwen            # 服务状态
journalctl -u zhiwen -f            # 实时日志
systemctl restart zhiwen           # 重启
sudo bash deploy/aliyun/backup.sh  # 备份 data/ 到 /opt/zhiwen-backups（保留最近 7 份）
sudo bash deploy/aliyun/update.sh  # 更新依赖并重启（git 目录会先 git pull）
du -sh /opt/zhiwen/data            # 数据目录大小
```

- 数据持久化：`/opt/zhiwen/data`（`app.db`、演示库、上传文档、插件数据）；迁移/升级时保留该目录即可。
- 备份恢复：`tar xzf zhiwen-data-YYYYmmdd-HHMMSS.tar.gz -C /opt/zhiwen` 后重启服务。
- 首次启动：会自动写入内置业务配置包并生成演示库；如浏览器打开过早看到“加载中”，等 10–30 秒刷新即可。
- 安全组/防火墙：脚本会尝试放行 ufw/firewalld 的 80/443；阿里云安全组仍需在控制台放行。

---

## 8. Docker 备选方案

仓库根目录已提供多阶段 `Dockerfile` 与 `docker-compose.yml`（2.14.0）：

```bash
cd /opt/zhiwen
cp .env.example .env
# 编辑 .env：ZHIWEN_PUBLIC_URL=http://<公网IP>:8000
docker compose up -d --build
docker compose ps
curl http://127.0.0.1:8000/api/health
```

- 访问 `http://<公网IP>:8000`，安全组放行 8000；
- 如果 ECS 访问 Docker Hub 较慢，可在 `/etc/docker/daemon.json` 配置阿里云容器镜像加速器（控制台 → 容器镜像服务 → 镜像工具 → 镜像加速器），然后 `systemctl restart docker`；
- Docker 方案同样把 `./data` 挂载到容器 `/app/data`，数据持久化在宿主机。

---

## 9. 常见问题

| 现象 | 处理 |
|---|---|
| 浏览器打不开 `http://公网IP` | 检查阿里云安全组入方向是否放行 80/443；ECS 内 `curl http://127.0.0.1/api/health` 是否正常；`systemctl status nginx zhiwen` |
| 502 Bad Gateway | 后端未启动：`journalctl -u zhiwen -n 80 --no-pager`，常见为依赖未装完或端口被占用 |
| 搜索很慢（约 6 秒） | 国内 ECS 访问 Wikipedia / DuckDuckGo 超时；在管理后台「API 接入」或 `PUT /api/connections/online/wikipedia`、`/duckduckgo` 设置 `{"enabled": false}`，保留 GitHub 或配置国内搜索 API，搜索可降到约 1 秒 |
| pip 安装慢/失败 | 脚本已用阿里云镜像；可手动 `source backend/.venv/bin/activate && pip install -r backend/requirements.txt -i https://mirrors.aliyun.com/pypi/simple/` |
| 80 端口被占用 | 停掉占用服务，或 `sudo bash deploy/aliyun/install.sh --port 8000 --no-nginx` 并放行 8000 |
| 首次打开很慢/空白 | 首次启动生成演示库需要 10–30 秒，稍等刷新；`curl http://127.0.0.1:8000/api/health` 确认就绪 |
| 上传文档失败（413） | Nginx 默认已设 `client_max_body_size 50m`；若自建 Nginx 请确认该值 |
| 页面显示“离线模式” | 未配置 LLM，属正常回退：本地确定性引擎仍可搜索/问数；在 `.env` 填 `LLM_API_KEY` 后重启即可启用大模型 |
| 想恢复初始演示数据 | 停止服务，删除 `/opt/zhiwen/data/app.db` 与 `demo_*.db`，重启后自动重建（先备份） |

---

## 10. 部署检查清单

- [ ] ECS 安全组放行 80/443（或 8000）
- [ ] `bash deploy/aliyun/healthcheck.sh` 全部通过（版本 2.14.0、search、decide）
- [ ] `http://公网IP/#/search` 可打开，搜索“西安市第一医院”有结果
- [ ] `/#/chat` 问“2026年各市的报警总数”有图表与结论
- [ ] `/#/engine` 接入代码可切换/复制
- [ ] `/#/delivery` 可下载交付包
- [ ] 手机浏览器打开 `http://公网IP` 正常（底部导航、无横向溢出）
- [ ] 已决定是否绑定域名 + HTTPS；已确认 `.env` 不泄露、`data/` 已备份

---

## 11. 相关交付物

- GitHub 仓库：https://github.com/wangyi666-max/zhiwen
- GitHub Release v2.14.0：https://github.com/wangyi666-max/zhiwen/releases/tag/v2.14.0
  - `zhiwen-2.14.0-aliyun-deploy.tar.gz`：阿里云一键部署包
  - `zhiwen-2.14.0-complete-delivery.zip`：完整交付包（视频/动图/PPT/文档/源码/交付包）
  - `zhiwen-2.14.0-demo-25s.mp4` / `zhiwen-2.14.0-demo.gif`：演示视频与动图
- 本地 `D:\zhiwen\deliverables\` 同样保留以上文件。
- CI 验证：GitHub Actions run [52473383046](https://github.com/wangyi666-max/zhiwen/actions/runs/52473383046)（`155bf06`）后端/前端/真人验收三个 job 全绿。
- 本地冒烟（非真实 ECS）：部署包解压后启动，`/api/health` = `ok 2.14.0`、`/api/search/multi` total 21、`/api/engine/decide` decision `search` results 20、首页标题正常；`deploy/aliyun/healthcheck.sh` 全部通过。真实 ECS 上的 apt/dnf 安装、Nginx 与 systemd 需按本文步骤执行。
