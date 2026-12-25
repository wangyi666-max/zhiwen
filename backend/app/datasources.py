from __future__ import annotations

import sqlite3
import uuid
from pathlib import Path
from typing import Any

from . import appdb, tenant as tenant_mod


def register_datasource(name: str, kind: str, location: str, description: str = "", is_demo: bool = False, ds_id: str | None = None, tenant_id: str | None = None) -> str:
    ds_id = ds_id or f"ds-{uuid.uuid4().hex[:8]}"
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    with appdb.db() as conn:
        conn.execute(
            "INSERT INTO datasources(id, name, kind, location, description, is_demo, created_at, tenant_id) VALUES(?,?,?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, kind=excluded.kind, location=excluded.location, description=excluded.description",
            (ds_id, name, kind, location, description, 1 if is_demo else 0, appdb.now_iso(), tid),
        )
    return ds_id


def list_datasources(tenant_id: str | None = None) -> list[dict]:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    with appdb.db() as conn:
        rows = conn.execute("SELECT * FROM datasources WHERE tenant_id = ? OR is_demo = 1 ORDER BY created_at", (tid,)).fetchall()
    return [dict(r) for r in rows]


def get_datasource(ds_id: str, tenant_id: str | None = None) -> dict | None:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    with appdb.db() as conn:
        row = conn.execute("SELECT * FROM datasources WHERE id = ? AND (tenant_id = ? OR is_demo = 1)", (ds_id, tid)).fetchone()
    return dict(row) if row else None


def delete_datasource(ds_id: str, tenant_id: str | None = None) -> None:
    tid = tenant_mod.normalize_tenant(tenant_id or tenant_mod.current_tenant())
    with appdb.db() as conn:
        conn.execute("DELETE FROM datasources WHERE id = ? AND is_demo = 0 AND tenant_id = ?", (ds_id, tid))


def sqlite_path(ds: dict) -> Path:
    p = Path(ds["location"])
    if not p.is_absolute():
        from . import config

        p = config.ROOT_DIR / p
    return p


def _sqlite_tables(ds: dict) -> list[dict]:
    path = sqlite_path(ds)
    uri = f"file:{path}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()]
        out = []
        for name in names:
            try:
                count = conn.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
            except sqlite3.Error:
                count = 0
            cols = []
            try:
                table_info = conn.execute(f'PRAGMA table_info("{name}")').fetchall()
            except sqlite3.Error:
                table_info = []
            for c in table_info:
                col_name = c["name"]
                sample_values: list[Any] = []
                try:
                    rows = conn.execute(f'SELECT DISTINCT "{col_name}" FROM "{name}" WHERE "{col_name}" IS NOT NULL LIMIT 6').fetchall()
                    sample_values = [r[0] for r in rows if not isinstance(r[0], (bytes, bytearray))]
                except sqlite3.Error:
                    pass
                cols.append({
                    "name": col_name,
                    "type": c["type"] or "",
                    "pk": bool(c["pk"]),
                    "notnull": bool(c["notnull"]),
                    "sample_values": sample_values,
                })
            out.append({"table_name": name, "row_count": count, "columns": cols})
        return out
    finally:
        conn.close()


def _sqlalchemy_tables(ds: dict) -> list[dict]:
    try:
        from sqlalchemy import create_engine, inspect, text
    except Exception as exc:  # pragma: no cover
        raise RuntimeError("缺少 sqlalchemy，无法读取该数据源") from exc
    engine = create_engine(ds["location"], pool_pre_ping=True)
    try:
        insp = inspect(engine)
        out = []
        for name in insp.get_table_names():
            cols = []
            for c in insp.get_columns(name):
                cols.append({"name": c["name"], "type": str(c.get("type", "")), "pk": bool(c.get("primary_key")), "notnull": bool(c.get("nullable") is False), "sample_values": []})
            count = 0
            try:
                quoted = engine.dialect.identifier_preparer.quote(name)
                with engine.connect() as cn:
                    count = int(cn.execute(text(f"SELECT COUNT(*) FROM {quoted}")).scalar() or 0)
            except Exception:
                count = 0
            out.append({"table_name": name, "row_count": count, "columns": cols})
        return out
    finally:
        engine.dispose()


def introspect(ds: dict) -> list[dict]:
    if ds["kind"] == "sqlite":
        return _sqlite_tables(ds)
    return _sqlalchemy_tables(ds)


def table_names(ds: dict) -> set[str]:
    try:
        return {t["table_name"] for t in introspect(ds)}
    except Exception:
        return set()
