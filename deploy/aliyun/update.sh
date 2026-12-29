#!/usr/bin/env bash
# 更新代码并重启 ZhiWen（在部署目录执行：sudo bash deploy/aliyun/update.sh）
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
if [ "$(id -u)" -ne 0 ]; then echo "请使用 sudo 运行" >&2; exit 1; fi
cd "$ROOT"
if [ -d .git ] && git remote get-url origin >/dev/null 2>&1; then
  echo "[ZhiWen] 拉取最新代码 ..."
  git pull --ff-only || echo "[ZhiWen] git pull 失败（可忽略，继续使用当前代码）"
fi
PY="$ROOT/backend/.venv/bin/python"
[ -x "$PY" ] || { echo "未找到虚拟环境，请先运行 deploy/aliyun/install.sh"; exit 1; }
echo "[ZhiWen] 更新后端依赖 ..."
"$PY" -m pip install -r "$ROOT/backend/requirements.txt" -i "${PIP_INDEX_URL:-https://mirrors.aliyun.com/pypi/simple/}" >/dev/null 2>&1 || \
  "$PY" -m pip install -r "$ROOT/backend/requirements.txt"
echo "[ZhiWen] 重启服务 ..."
systemctl daemon-reload
systemctl restart zhiwen
for i in $(seq 1 60); do
  if curl -fsS --max-time 3 http://127.0.0.1:8000/api/health >/dev/null 2>&1; then echo "[ZhiWen] 更新成功，服务已就绪"; exit 0; fi
  sleep 1
done
echo "[ZhiWen] 服务未就绪，请查看 journalctl -u zhiwen -n 80" >&2
exit 1
