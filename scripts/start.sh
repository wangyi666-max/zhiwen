#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
VENV="$BACKEND/.venv"
PORT="${PORT:-8000}"
PY="$VENV/bin/python"

echo "[ZhiWen] 项目目录: $ROOT"

if [ ! -x "$PY" ]; then
  echo "[ZhiWen] 未找到虚拟环境，正在创建 backend/.venv ..."
  if ! command -v python3 >/dev/null 2>&1; then
    echo "未找到 python3，请先安装 Python 3.11+。" >&2
    exit 1
  fi
  python3 -m venv "$VENV"
  "$PY" -m pip install --upgrade pip
  "$PY" -m pip install -r "$BACKEND/requirements.txt"
fi

if ! "$PY" -c "import fastapi, uvicorn, sqlglot, httpx, sqlalchemy" >/dev/null 2>&1; then
  echo "[ZhiWen] 正在安装后端依赖 ..."
  "$PY" -m pip install -r "$BACKEND/requirements.txt"
fi

if [ ! -f "$FRONTEND/dist/index.html" ]; then
  PM=""
  if command -v pnpm >/dev/null 2>&1; then
    PM="pnpm"
  elif command -v npm >/dev/null 2>&1; then
    PM="npm"
  fi
  if [ -n "$PM" ]; then
    echo "[ZhiWen] 正在构建前端（$PM）..."
    cd "$FRONTEND"
    if [ ! -d node_modules ]; then
      "$PM" install
    fi
    "$PM" run build
    cd "$ROOT"
  else
    echo "[ZhiWen] 未找到 pnpm/npm 且 frontend/dist 不存在：仅启动 API（无前端页面）。" >&2
  fi
fi

export PYTHONUTF8=1
echo "[ZhiWen] 启动服务: http://127.0.0.1:$PORT  （Ctrl+C 停止）"
cd "$BACKEND"
exec "$PY" -m uvicorn app.main:app --host 127.0.0.1 --port "$PORT"
