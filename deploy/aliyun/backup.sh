#!/usr/bin/env bash
# 备份 ZhiWen 数据（app.db、演示库、上传文档与插件数据）
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
BACKUP_DIR="${BACKUP_DIR:-/opt/zhiwen-backups}"
mkdir -p "$BACKUP_DIR"
TS="$(date +%Y%m%d-%H%M%S)"
OUT="$BACKUP_DIR/zhiwen-data-$TS.tar.gz"
tar czf "$OUT" -C "$ROOT" data
ls -1t "$BACKUP_DIR"/zhiwen-data-*.tar.gz | tail -n +8 | xargs -r rm -f
 echo "[ZhiWen] 备份完成: $OUT"
