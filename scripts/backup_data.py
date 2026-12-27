"""Create a consistent backup archive of ZhiWen runtime data.

Usage:
    python scripts/backup_data.py [--data-dir data] [--out backups]

Backs up SQLite databases with the sqlite3 backup API (safe while the service
is running), plus uploads/ and plugins/ runtime data. Secrets in .env are not
included; keep environment variables in your secret manager.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import tempfile
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_FILES = ("app.db", "demo_transport.db")
DIRS = ("uploads", "plugins")


def _backup_sqlite(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(str(src))
    target = sqlite3.connect(dst)
    try:
        source.backup(target)
    finally:
        target.close()
        source.close()


def create_backup(data_dir: Path, out_dir: Path) -> Path:
    if not data_dir.exists():
        raise SystemExit(f"数据目录不存在：{data_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    archive = out_dir / f"zhiwen-backup-{stamp}.zip"
    manifest = {"created_at": datetime.now(timezone.utc).isoformat(), "data_dir": str(data_dir), "files": []}
    with tempfile.TemporaryDirectory(prefix="zhiwen_backup_") as tmp:
        tmp_path = Path(tmp)
        with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for name in DB_FILES:
                src = data_dir / name
                if not src.exists():
                    continue
                dst = tmp_path / name
                _backup_sqlite(src, dst)
                zf.write(dst, name)
                manifest["files"].append(name)
            for dirname in DIRS:
                src_dir = data_dir / dirname
                if not src_dir.exists():
                    continue
                for file in sorted(src_dir.rglob("*")):
                    if file.is_file():
                        rel = file.relative_to(data_dir)
                        zf.write(file, rel.as_posix())
                        manifest["files"].append(rel.as_posix())
            zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
    return archive


def main() -> None:
    parser = argparse.ArgumentParser(description="智问 ZhiWen 运行数据备份")
    parser.add_argument("--data-dir", default=str(ROOT / "data"))
    parser.add_argument("--out", default=str(ROOT / "backups"))
    args = parser.parse_args()
    archive = create_backup(Path(args.data_dir), Path(args.out))
    print(f"备份完成：{archive}")


if __name__ == "__main__":
    main()
