#!/usr/bin/env bash
# ZhiWen 2.14.0 · 阿里云 ECS / Ubuntu / Debian / Alibaba Cloud Linux 一键部署脚本
# 用法（root 或 sudo）：
#   bash deploy/aliyun/install.sh                    # 默认：Nginx 80 端口 + systemd + Python venv
#   bash deploy/aliyun/install.sh --port 8000 --no-nginx   # 直接暴露 8000 端口
#   bash deploy/aliyun/install.sh --domain demo.example.com # 指定域名（用于生成 PUBLIC_URL）
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PORT="8000"
USE_NGINX="1"
DOMAIN=""
while [ $# -gt 0 ]; do
  case "$1" in
    --port) PORT="${2:?}"; shift 2 ;;
    --no-nginx) USE_NGINX="0"; shift ;;
    --domain) DOMAIN="${2:?}"; shift 2 ;;
    -h|--help) sed -n '2,7p' "$0"; exit 0 ;;
    *) echo "未知参数: $1" >&2; exit 1 ;;
  esac
done

if [ "$(id -u)" -ne 0 ]; then
  echo "[ZhiWen] 请使用 root 或 sudo 运行：sudo bash deploy/aliyun/install.sh" >&2
  exit 1
fi

log() { echo "[ZhiWen] $*"; }

# 1. 安装系统依赖
if command -v apt-get >/dev/null 2>&1; then
  export DEBIAN_FRONTEND=noninteractive
  log "安装系统依赖（apt）..."
  apt-get update -y
  PKGS="python3 python3-venv python3-pip curl ca-certificates"
  [ "$USE_NGINX" = "1" ] && PKGS="$PKGS nginx"
  apt-get install -y $PKGS
elif command -v dnf >/dev/null 2>&1; then
  log "安装系统依赖（dnf）..."
  PKGS="python3 python3-pip curl ca-certificates"
  [ "$USE_NGINX" = "1" ] && PKGS="$PKGS nginx"
  dnf install -y $PKGS
elif command -v yum >/dev/null 2>&1; then
  log "安装系统依赖（yum）..."
  PKGS="python3 python3-pip curl ca-certificates"
  [ "$USE_NGINX" = "1" ] && PKGS="$PKGS nginx"
  yum install -y $PKGS
else
  echo "[ZhiWen] 未识别的包管理器，请手动安装 python3 / python3-venv / curl / nginx" >&2
  exit 1
fi

# 2. Python 虚拟环境与依赖（优先阿里云 PyPI 镜像）
VENV="$ROOT/backend/.venv"
PY="$VENV/bin/python"
if [ ! -x "$PY" ]; then
  log "创建 Python 虚拟环境 $VENV ..."
  python3 -m venv "$VENV"
fi
PIP_MIRROR="${PIP_INDEX_URL:-https://mirrors.aliyun.com/pypi/simple/}"
log "安装后端依赖（镜像：$PIP_MIRROR）..."
"$PY" -m pip install --upgrade pip -i "$PIP_MIRROR" >/dev/null 2>&1 || true
if ! "$PY" -m pip install -r "$ROOT/backend/requirements.txt" -i "$PIP_MIRROR"; then
  log "阿里云镜像安装失败，回退默认 PyPI ..."
  "$PY" -m pip install -r "$ROOT/backend/requirements.txt"
fi

# 3. 数据目录与 .env
mkdir -p "$ROOT/data"
if [ ! -f "$ROOT/.env" ]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
fi
PUBLIC_IP=""
if [ -n "$DOMAIN" ]; then
  HOST="$DOMAIN"
else
  PUBLIC_IP="$(curl -fsS --max-time 3 http://100.100.100.200/latest/meta-data/eipv4 2>/dev/null || true)"
  [ -z "$PUBLIC_IP" ] && PUBLIC_IP="$(curl -fsS --max-time 5 https://ifconfig.me 2>/dev/null || true)"
  HOST="${PUBLIC_IP:-127.0.0.1}"
fi
if [ "$USE_NGINX" = "1" ]; then
  PUBLIC_URL="http://${HOST}"
else
  PUBLIC_URL="http://${HOST}:${PORT}"
fi
set_env() {
  local key="$1" value="$2"
  if grep -q "^${key}=" "$ROOT/.env"; then
    sed -i "s|^${key}=.*|${key}=${value}|" "$ROOT/.env"
  else
    echo "${key}=${value}" >> "$ROOT/.env"
  fi
}
set_env "ZHIWEN_DATA_DIR" "$ROOT/data"
set_env "ZHIWEN_PUBLIC_URL" "$PUBLIC_URL"
set_env "ZHIWEN_CORS_ORIGINS" "$PUBLIC_URL"
set_env "ZHIWEN_ONLINE_SEARCH" "1"
set_env "ZHIWEN_AUTH_REQUIRED" "0"

# 4. systemd 服务
BIND_HOST="127.0.0.1"
[ "$USE_NGINX" = "0" ] && BIND_HOST="0.0.0.0"
cat > /etc/systemd/system/zhiwen.service <<UNIT
[Unit]
Description=ZhiWen Enterprise Search and Decision Engine 2.14.0
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=$ROOT/backend
EnvironmentFile=$ROOT/.env
Environment=PYTHONUTF8=1
Environment=PYTHONUNBUFFERED=1
ExecStart=$PY -m uvicorn app.main:app --host $BIND_HOST --port $PORT
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
log "启动 systemd 服务 zhiwen ..."
systemctl daemon-reload
systemctl enable zhiwen >/dev/null
systemctl restart zhiwen

# 5. Nginx 反向代理（可选）
if [ "$USE_NGINX" = "1" ]; then
  rm -f /etc/nginx/sites-enabled/default 2>/dev/null || true
  if [ -f /etc/nginx/conf.d/default.conf ]; then mv /etc/nginx/conf.d/default.conf /etc/nginx/conf.d/default.conf.bak.$(date +%s) 2>/dev/null || true; fi
  cat > /etc/nginx/conf.d/zhiwen.conf <<NGINX
server {
    listen 80 default_server;
    listen [::]:80 default_server;
    server_name _;
    client_max_body_size 50m;
    gzip on;
    gzip_types text/css application/javascript application/json image/svg+xml;
    location / {
        proxy_pass http://127.0.0.1:$PORT;
        proxy_http_version 1.1;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto \$scheme;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_buffering off;
        proxy_read_timeout 300s;
        proxy_send_timeout 300s;
    }
}
NGINX
  nginx -t
  systemctl enable --now nginx >/dev/null 2>&1 || systemctl enable nginx >/dev/null
  systemctl reload nginx || systemctl restart nginx
  if command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | grep -q "Status: active"; then
    ufw allow 80/tcp >/dev/null 2>&1 || true
    ufw allow 443/tcp >/dev/null 2>&1 || true
  fi
  if command -v firewall-cmd >/dev/null 2>&1 && firewall-cmd --state >/dev/null 2>&1; then
    firewall-cmd --permanent --add-service=http >/dev/null 2>&1 || true
    firewall-cmd --permanent --add-service=https >/dev/null 2>&1 || true
    firewall-cmd --reload >/dev/null 2>&1 || true
  fi
fi

# 6. 等待健康检查
log "等待服务就绪 ..."
OK="0"
for i in $(seq 1 60); do
  if curl -fsS --max-time 3 "http://127.0.0.1:${PORT}/api/health" >/dev/null 2>&1; then OK="1"; break; fi
  sleep 1
done
if [ "$OK" != "1" ]; then
  echo "[ZhiWen] 服务未在 60 秒内就绪，请查看日志：journalctl -u zhiwen -n 80 --no-pager" >&2
  journalctl -u zhiwen -n 40 --no-pager || true
  exit 1
fi

if [ "$USE_NGINX" = "1" ]; then FIREWALL_PORTS="80/443"; else FIREWALL_PORTS="$PORT"; fi
cat <<DONE

============================================================
  智问 ZhiWen 2.14.0 已部署成功！

  本机健康检查: http://127.0.0.1:${PORT}/api/health
  对外访问地址: ${PUBLIC_URL}
  演示首页:     ${PUBLIC_URL}/#/search
  决策引擎:     ${PUBLIC_URL}/#/engine
  交付中心:     ${PUBLIC_URL}/#/delivery

  常用命令:
    systemctl status zhiwen
    systemctl restart zhiwen
    journalctl -u zhiwen -f
    备份数据: sudo bash deploy/aliyun/backup.sh
    更新版本: sudo bash deploy/aliyun/update.sh

  重要提示:
    1) 请在阿里云 ECS 控制台「安全组」放行 ${FIREWALL_PORTS} 端口；
    2) 当前为公开演示模式（ZHIWEN_AUTH_REQUIRED=0），后台管理无需登录；
       正式生产请在 .env 设置 ZHIWEN_AUTH_REQUIRED=1、ZHIWEN_AUTH_SECRET 与 SSO；
    3) 未配置 LLM_API_KEY 时使用本地确定性引擎，可离线运行；
       需要大模型时在 .env 填写 LLM_BASE_URL / LLM_MODEL / LLM_API_KEY 后 systemctl restart zhiwen。
============================================================
DONE
