"""Business API tools: generic entity extraction, keyword matching, mock/HTTP invocation.

This module is business-agnostic. Entity tables, label columns, parameter
bindings and mock handlers all come from the active business pack (or from
handlers registered by demo/extension modules).
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
from typing import Any, Callable

import httpx

from . import datasources
from .pack import PackConfig

MOCK_HANDLERS: dict[str, Callable[[dict, dict], dict]] = {}


def register_mock_handler(name: str, handler: Callable[[dict, dict], dict]) -> None:
    MOCK_HANDLERS[name] = handler


def normalize_question(question: str) -> str:
    t = (question or "").strip().lower()
    t = t.replace("－", "-").replace("—", "-").replace("　", " ")
    return t


def _ident(name: str) -> str:
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", name or ""):
        raise ValueError(f"invalid identifier: {name}")
    return name


def open_ro_conn(ds: dict) -> sqlite3.Connection:
    path = datasources.sqlite_path(ds)
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def hash_int(s: str, mod: int) -> int:
    return int(hashlib.md5(s.encode("utf-8")).hexdigest()[:8], 16) % mod


def _entity_cfg(pack: PackConfig) -> list[dict]:
    return list((pack.routing or {}).get("entities") or [])


def _entity_for_source(pack: PackConfig, source: str | None) -> dict | None:
    if not source:
        return None
    for ent in _entity_cfg(pack):
        keys = {ent.get("param_key"), ent.get("name"), ent.get("label_column"), ent.get("id_column")}
        if source in keys:
            return ent
    return None


def _entity_dimension(pack: PackConfig, ent: dict) -> dict | None:
    for d in pack.dimensions:
        if d.get("kind") != "entity":
            continue
        if d.get("name") == ent.get("name") or (ent.get("filter_column_ref") and d.get("column_ref") == ent.get("filter_column_ref")):
            return d
    return None


def _dimension_aliases(pack: PackConfig, ent: dict) -> list[tuple[str, str]]:
    dim = _entity_dimension(pack, ent)
    if not dim:
        return []
    entries: list[tuple[str, str]] = []
    for v in dim.get("values") or []:
        entries.append((str(v).lower(), str(v)))
    for alias, canonical in (dim.get("value_aliases") or {}).items():
        entries.append((str(alias).lower(), str(canonical)))
    entries.sort(key=lambda x: len(x[0]), reverse=True)
    return entries


def extract_entities(pack: PackConfig, question: str, ds: dict | None = None) -> dict[str, Any]:
    """Match configured entities against a question.

    Returns ``{"matched": {entity_name: {id, label, score}}, "not_found": {...}, "primary": name}``.
    Matching uses entity-dimension values/aliases first, then a bounded scan of
    the configured entity table's label/search columns.
    """
    q = normalize_question(question)
    out: dict[str, Any] = {"matched": {}, "not_found": {}, "primary": None}
    for ent in _entity_cfg(pack):
        name = ent.get("name") or ""
        if not name:
            continue
        label_col = ent.get("label_column") or ""
        id_col = ent.get("id_column") or ""
        table = ent.get("table") or ""
        search_cols = list(dict.fromkeys([label_col, *(ent.get("search_columns") or [])]))
        best: tuple[float, str, Any] | None = None

        for alias, canonical in _dimension_aliases(pack, ent):
            if alias and alias in q:
                score = 0.99 if alias == q else 0.96
                if best is None or score > best[0] or (score == best[0] and len(canonical) > len(best[1])):
                    best = (score, canonical, None)

        if ds is not None and table and label_col:
            try:
                conn = open_ro_conn(ds)
                try:
                    rows = conn.execute(f"SELECT * FROM {_ident(table)} LIMIT 5000").fetchall()
                finally:
                    conn.close()
            except Exception:
                rows = []
            for r in rows:
                d = dict(r)
                label = str(d.get(label_col) or "")
                if not label:
                    continue
                matched_val = None
                for c in search_cols:
                    if not c:
                        continue
                    val = d.get(c)
                    if val is None:
                        continue
                    sval = str(val).lower()
                    if len(sval) >= 2 and sval in q:
                        matched_val = sval
                        break
                if not matched_val:
                    continue
                if matched_val == label.lower():
                    score = 0.99
                elif label.lower() in q:
                    score = 0.97
                else:
                    score = 0.92
                if best is None or score > best[0] or (score == best[0] and len(label) > len(best[1])):
                    best = (score, label, d.get(id_col) if id_col else None)

        if best is None:
            pattern = ent.get("pattern")
            if pattern and re.search(pattern, question or "", re.I):
                out["not_found"][name] = True
            continue
        score, label, eid = best
        if eid is None and ds is not None and table and label_col and id_col:
            try:
                conn = open_ro_conn(ds)
                try:
                    row = conn.execute(
                        f"SELECT {_ident(id_col)} AS id FROM {_ident(table)} WHERE {_ident(label_col)} = ? LIMIT 1",
                        (label,),
                    ).fetchone()
                    if row:
                        eid = row["id"]
                finally:
                    conn.close()
            except Exception:
                pass
        out["matched"][name] = {"id": eid, "label": label, "score": round(score, 3)}

    if out["matched"]:
        out["primary"] = max(
            out["matched"].items(),
            key=lambda kv: (kv[1].get("score", 0), len(kv[1].get("label", ""))),
        )[0]
    return out


def merge_entities(pack: PackConfig, entities: dict, ctx: dict | None) -> dict:
    """Merge entities carried from the previous turn into the current match set."""
    if not ctx:
        return entities
    out = {
        "matched": dict(entities.get("matched") or {}),
        "not_found": dict(entities.get("not_found") or {}),
        "primary": entities.get("primary"),
    }
    for name, m in (ctx.get("matched") or {}).items():
        if name not in out["matched"] and m:
            out["matched"][name] = m
    for ent in _entity_cfg(pack):
        name = ent.get("name") or ""
        if not name or name in out["matched"]:
            continue
        for key in (ent.get("param_key"), ent.get("label_column"), name):
            if key and ctx.get(key):
                out["matched"][name] = {"id": ctx.get(ent.get("id_column") or ""), "label": ctx.get(key)}
                break
        if name not in out["matched"] and ctx.get("entity_name") == name and ctx.get("entity_label"):
            out["matched"][name] = {"id": ctx.get("entity_id"), "label": ctx.get("entity_label")}
    if not out.get("primary") and out["matched"]:
        out["primary"] = next(iter(out["matched"]))
    return out


def _param_value(pack: PackConfig, param: dict, entities: dict) -> Any:
    source = param.get("source")
    ent = _entity_for_source(pack, source)
    if ent:
        m = (entities.get("matched") or {}).get(ent.get("name"))
        if not m:
            return param.get("default")
        mode = param.get("value") or "auto"
        if mode == "id":
            return m.get("id")
        if mode == "label":
            return m.get("label")
        return m.get("id") or m.get("label")
    if source:
        return entities.get(source, param.get("default"))
    return param.get("default")


def match_apis(pack: PackConfig, question: str, entities: dict) -> list[dict[str, Any]]:
    q = normalize_question(question)
    out: list[dict[str, Any]] = []
    for api in pack.apis:
        if not api.get("enabled", True):
            continue
        keywords = [api.get("name", ""), *(api.get("aliases") or [])]
        hits = [k for k in keywords if k and k.lower() in q]
        params: dict[str, Any] = {}
        params_ready = True
        for p in api.get("params") or []:
            v = _param_value(pack, p, entities)
            if v is None or v == "":
                if p.get("required"):
                    params_ready = False
            else:
                params[p["name"]] = v
        if not hits and not params_ready:
            continue
        if hits:
            longest = max(len(h) for h in hits)
            score = 0.60 + 0.12 * min(3, len(hits)) + (0.10 if params_ready else -0.30) + (0.05 if longest >= 4 else 0.0)
            for p in api.get("params") or []:
                ent = _entity_for_source(pack, p.get("source"))
                if ent and (entities.get("not_found") or {}).get(ent.get("name")):
                    score -= 0.25
                    break
            score = max(0.0, min(0.93, score))
        else:
            score = 0.30
        out.append({"api": api, "hits": hits, "params": params, "params_ready": params_ready, "score": round(score, 3)})
    return out


def api_context_label(pack: PackConfig, api: dict, data: dict) -> str:
    for ent in _entity_cfg(pack):
        lc = ent.get("label_column")
        if lc and data.get(lc) not in (None, ""):
            return f"{ent.get('name')}={data[lc]}"
    for f in api.get("response_fields") or []:
        name = f.get("name")
        if name and data.get(name) not in (None, ""):
            return str(data[name])
    return ""


def invoke_api(pack: PackConfig, api: dict, params: dict, ds: dict) -> dict[str, Any]:
    url = api.get("url", "")
    if url.startswith("mock://"):
        mock_name = url[len("mock://"):].split("?", 1)[0]
        handler = MOCK_HANDLERS.get(mock_name)
        if not handler:
            return {"ok": False, "error": f"未实现模拟接口：{mock_name}"}
        result = handler(params, ds)
    else:
        try:
            method = (api.get("method") or "GET").upper()
            with httpx.Client(timeout=10.0) as client:
                if method == "POST":
                    resp = client.post(url, json=params)
                else:
                    resp = client.get(url, params=params)
                resp.raise_for_status()
                payload = resp.json()
            if isinstance(payload, dict):
                result = {"ok": True, "data": payload.get("data", payload)}
            else:
                result = {"ok": True, "data": {"result": payload}}
        except Exception as exc:
            return {"ok": False, "error": f"业务接口调用失败：{exc}"}

    if not result.get("ok"):
        return result
    data = result["data"]
    fields = []
    configured = api.get("response_fields") or []
    for f in configured:
        name = f.get("name")
        if name in data:
            fields.append({"name": name, "label": f.get("desc", name), "value": data[name]})
    if not configured:
        for k, v in data.items():
            fields.append({"name": k, "label": k, "value": v})
    deep_link = ""
    tpl = api.get("deep_link_template") or ""
    if tpl:
        try:
            deep_link = tpl.format(**{k: v for k, v in data.items() if v is not None})
        except (KeyError, IndexError):
            deep_link = ""
    return {"ok": True, "data": data, "fields": fields, "deep_link": deep_link}


def check_api_permission(role: dict | None, data: dict) -> tuple[bool, str]:
    if not role:
        return True, ""
    for rule in role.get("row_rules") or []:
        col = rule.get("column_ref") or ""
        val = rule.get("value")
        key = col.split(".")[-1]
        if key and key in data and data[key] not in (None, "") and str(data[key]) != str(val):
            return False, f"当前身份「{role['name']}」仅可查看{rule.get('label') or val}的数据"
    return True, ""
