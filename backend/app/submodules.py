"""Generic submodule registry and entity detail runtime.

Submodules are declared by a business pack (``routing.submodules``) or derived
from configured entities. The engine does not know "vehicle" or "park": it
renders any entity/iframe/external submodule from configuration.
"""
from __future__ import annotations

import re
import sqlite3
from typing import Any

from . import apis, datasources, sql_guard
from .pack import PackConfig


def _slug(name: str, fallback: str = "module") -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "_", name or "").strip("_").lower()
    if not s:
        s = fallback
    if s[0].isdigit():
        s = f"{fallback}_{s}"
    return s


def _q(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def _lit(value: Any) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, (int, float)):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def _entities(pack: PackConfig) -> list[dict]:
    return list((pack.routing or {}).get("entities") or [])


def list_submodules(pack: PackConfig) -> list[dict[str, Any]]:
    explicit = list((pack.routing or {}).get("submodules") or [])
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in explicit:
        if not isinstance(item, dict):
            continue
        sid = str(item.get("id") or _slug(item.get("name") or "module"))
        if not sid or sid in seen:
            continue
        seen.add(sid)
        out.append({
            "id": sid,
            "name": item.get("name") or sid,
            "type": item.get("type") or ("entity" if item.get("entity_type") else "external"),
            "entity_type": item.get("entity_type") or "",
            "route": item.get("route") or item.get("url_template") or "",
            "url_template": item.get("url_template") or item.get("url") or "",
            "description": item.get("description") or "",
            "icon": item.get("icon") or "",
            "pack_id": pack.id,
        })
    for ent in _entities(pack):
        name = ent.get("name") or ""
        if not name:
            continue
        sid = str(ent.get("param_key") or _slug(name))
        if sid in seen:
            continue
        if any(x.get("entity_type") == name for x in out):
            continue
        seen.add(sid)
        route = ent.get("detail_route") or f"/sub/{sid}/{{id}}"
        out.append({
            "id": sid,
            "name": f"{name}档案",
            "type": "entity",
            "entity_type": name,
            "route": route,
            "url_template": "",
            "description": ent.get("description") or f"{name}详情子模块",
            "icon": ent.get("icon") or "",
            "pack_id": pack.id,
        })
    return out


def get_submodule(pack: PackConfig, submodule_id: str) -> dict[str, Any] | None:
    return next((s for s in list_submodules(pack) if s["id"] == submodule_id), None)


def _entity_for(pack: PackConfig, submodule: dict) -> dict | None:
    target = submodule.get("entity_type") or ""
    for ent in _entities(pack):
        if ent.get("name") == target or ent.get("param_key") == submodule.get("id"):
            return ent
    return None


def _rows(ds: dict, sql: str) -> list[dict[str, Any]]:
    if ds.get("kind") == "sqlite":
        conn = apis.open_ro_conn(ds)
        try:
            return [dict(r) for r in conn.execute(sql).fetchall()]
        finally:
            conn.close()
    result = sql_guard.execute_sql(ds, sql)
    return [dict(zip(result["columns"], row)) for row in result["rows"]]


def _resolve_lookup(ds: dict, lookup: dict, value: Any) -> Any:
    table = lookup.get("table")
    key = lookup.get("key")
    val = lookup.get("value")
    if not (table and key and val) or value in (None, ""):
        return None
    try:
        rows = _rows(ds, f"SELECT {_q(val)} AS v FROM {_q(table)} WHERE {_q(key)} = {_lit(value)} LIMIT 1")
        return rows[0]["v"] if rows else None
    except Exception:
        return None


def entity_detail(pack: PackConfig, ds: dict, submodule: dict, entity_id: str) -> dict[str, Any] | None:
    ent = _entity_for(pack, submodule)
    if not ent:
        return None
    table = ent.get("table") or ""
    id_col = ent.get("id_column") or ""
    label_col = ent.get("label_column") or ""
    if not (table and (id_col or label_col)):
        return None
    where = []
    if id_col:
        where.append(f"{_q(id_col)} = {_lit(entity_id)}")
    if label_col and label_col != id_col:
        where.append(f"{_q(label_col)} = {_lit(entity_id)}")
    try:
        rows = _rows(ds, f"SELECT * FROM {_q(table)} WHERE {' OR '.join(where)} LIMIT 1")
    except Exception:
        return None
    if not rows:
        return None
    raw = rows[0]
    display = ent.get("display_columns") or []
    fields: list[dict[str, Any]] = []
    if display:
        for item in display:
            col = item.get("column") if isinstance(item, dict) else str(item)
            label = item.get("label") if isinstance(item, dict) else str(item)
            if col in raw:
                fields.append({"column": col, "label": label or col, "value": raw.get(col)})
    else:
        for k, v in raw.items():
            fields.append({"column": k, "label": k, "value": v})
    for lookup in ent.get("lookups") or []:
        col = lookup.get("column")
        if col in raw:
            resolved = _resolve_lookup(ds, lookup, raw.get(col))
            if resolved is not None:
                fields.append({"column": col, "label": lookup.get("label") or col, "value": resolved})
    related_out: list[dict[str, Any]] = []
    for spec in ent.get("related") or []:
        rtable = spec.get("table")
        fk = spec.get("foreign_key")
        if not (rtable and fk):
            continue
        key_value = raw.get(id_col) if id_col else entity_id
        try:
            rrows = _rows(ds, f"SELECT * FROM {_q(rtable)} WHERE {_q(fk)} = {_lit(key_value)} LIMIT 20")
        except Exception:
            rrows = []
        if not rrows:
            continue
        cols = spec.get("columns") or [{"column": k, "label": k} for k in rrows[0].keys()]
        related_out.append({
            "label": spec.get("label") or rtable,
            "table": rtable,
            "columns": [{"column": c.get("column"), "label": c.get("label") or c.get("column")} for c in cols],
            "rows": rrows,
        })
    label = raw.get(label_col) if label_col else raw.get(id_col)
    return {
        "submodule": submodule,
        "pack": {"id": pack.id, "name": pack.name},
        "entity": {
            "name": ent.get("name") or submodule.get("name"),
            "id": raw.get(id_col) if id_col else entity_id,
            "label": label or entity_id,
            "description": ent.get("description") or "",
            "fields": fields,
            "raw": raw,
        },
        "related": related_out,
    }


def list_entities(pack: PackConfig, ds: dict, submodule: dict, limit: int = 20) -> list[dict[str, Any]]:
    ent = _entity_for(pack, submodule)
    if not ent:
        return []
    table = ent.get("table") or ""
    id_col = ent.get("id_column") or ""
    label_col = ent.get("label_column") or ""
    if not table:
        return []
    try:
        rows = _rows(ds, f"SELECT * FROM {_q(table)} LIMIT {max(1, min(limit, 100))}")
    except Exception:
        return []
    out = []
    for r in rows:
        label = r.get(label_col) if label_col else r.get(id_col)
        out.append({
            "id": r.get(id_col) if id_col else label,
            "label": label or r.get(id_col) or "",
            "subtitle": ent.get("description") or "",
        })
    return out
