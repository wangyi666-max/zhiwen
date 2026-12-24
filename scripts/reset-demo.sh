#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DATA="$ROOT/data"

for f in app.db app.db-wal app.db-shm demo_transport.db demo_retail.db; do
  if [ -f "$DATA/$f" ]; then
    rm -f "$DATA/$f"
    echo "[ZhiWen] 已删除 data/$f"
  fi
done

echo "[ZhiWen] 演示数据已重置：下次启动会自动重建演示库与内置配置包。"
