"""Search operations: analytics, synonyms, custom sources and pinned results.

The universal search frontend is backed by a management layer that records
search/click events, expands queries with admin-defined synonyms, lets admins
add curated external sources and pins results for specific queries.
"""
from __future__ import annotations

import json
import re
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any

from . import appdb, tenant as tenant_mod


def _norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


def _now() -> str:
    return appdb.now_iso()


def _tenant() -> str:
    return tenant_mod.current_tenant()


def _split_list(value: Any) -> list[str]:
    if isinstance(value, list):
        raw = [str(x).strip() for x in value]
    else:
        raw = [x.strip() for x in re.split(r"[,，、;；\n]+", str(value or ""))]
    out: list[str] = []
    for item in raw:
        if item and item not in out:
            out.append(item)
    return out


def _loads(raw: Any, default: Any) -> Any:
    try:
        return json.loads(raw) if raw else default
    except Exception:
        return default


def record_search(query: str, *, kind: str = "", engine: str = "", result_count: int = 0, took_ms: float = 0.0, role_id: str = "") -> None:
    q = str(query or "").strip()[:200]
    if not q:
        return
    with appdb.db() as conn:
        conn.execute(
            "INSERT INTO search_events(event_type, created_at, query, kind, engine, result_count, took_ms, role_id, tenant_id) "
            "VALUES('search', ?, ?, ?, ?, ?, ?, ?, ?)",
            (_now(), q, str(kind or "")[:40], str(engine or "")[:120], int(result_count or 0), float(took_ms or 0.0), str(role_id or "")[:60], _tenant()),
        )


def record_click(query: str, *, entry_id: str = "", kind: str = "", title: str = "", link: str = "") -> None:
    if not (entry_id or title or link):
        return
    with appdb.db() as conn:
        conn.execute(
            "INSERT INTO search_events(event_type, created_at, query, kind, engine, result_count, took_ms, role_id, clicked_entry_id, clicked_kind, clicked_title, clicked_link, tenant_id) "
            "VALUES('click', ?, ?, ?, '', 0, 0, '', ?, ?, ?, ?, ?)",
            (_now(), str(query or "").strip()[:200], str(kind or "")[:40], str(entry_id or "")[:200], str(kind or "")[:40], str(title or "")[:200], str(link or "")[:500], _tenant()),
        )


def analytics(days: int = 7) -> dict[str, Any]:
    days = max(1, min(int(days or 7), 90))
    cutoff = (datetime.now(timezone.utc).astimezone() - timedelta(days=days)).isoformat(timespec="seconds")
    with appdb.db() as conn:
        rows = conn.execute(
            "SELECT * FROM search_events WHERE tenant_id = ? AND created_at >= ? ORDER BY id DESC",
            (_tenant(), cutoff),
        ).fetchall()
    events = [dict(r) for r in rows]
    searches = [e for e in events if e.get("event_type") == "search"]
    clicks = [e for e in events if e.get("event_type") == "click"]
    total = len(searches)
    zero = [e for e in searches if int(e.get("result_count") or 0) == 0]
    took = [float(e.get("took_ms") or 0) for e in searches if float(e.get("took_ms") or 0) > 0]
    query_counts: Counter[str] = Counter()
    query_zero: Counter[str] = Counter()
    query_clicks: Counter[str] = Counter()
    for e in searches:
        q = str(e.get("query") or "")
        query_counts[q] += 1
        if int(e.get("result_count") or 0) == 0:
            query_zero[q] += 1
    for e in clicks:
        q = str(e.get("query") or "")
        if q:
            query_clicks[q] += 1
    zero_last: dict[str, str] = {}
    for e in zero:
        q = str(e.get("query") or "")
        if q and q not in zero_last:
            zero_last[q] = str(e.get("created_at") or "")
    clicked: Counter[tuple[str, str, str]] = Counter()
    for e in clicks:
        clicked[(str(e.get("clicked_title") or ""), str(e.get("clicked_kind") or ""), str(e.get("clicked_link") or ""))] += 1
    daily_map: dict[str, dict[str, int]] = defaultdict(lambda: {"searches": 0, "zero": 0, "clicks": 0})
    for e in searches:
        day = str(e.get("created_at") or "")[:10]
        daily_map[day]["searches"] += 1
        if int(e.get("result_count") or 0) == 0:
            daily_map[day]["zero"] += 1
    for e in clicks:
        day = str(e.get("created_at") or "")[:10]
        daily_map[day]["clicks"] += 1
    return {
        "days": days,
        "total_searches": total,
        "unique_queries": len(query_counts),
        "zero_result_searches": len(zero),
        "zero_result_rate": round(len(zero) / total * 100, 1) if total else 0.0,
        "clicks": len(clicks),
        "ctr": round(len(clicks) / total * 100, 1) if total else 0.0,
        "avg_took_ms": round(sum(took) / len(took), 1) if took else 0.0,
        "top_queries": [
            {"query": q, "count": c, "zero_count": query_zero.get(q, 0), "clicks": query_clicks.get(q, 0)}
            for q, c in query_counts.most_common(12)
        ],
        "zero_result_queries": [
            {"query": q, "count": c, "last_at": zero_last.get(q, "")}
            for q, c in sorted(query_zero.items(), key=lambda x: (zero_last.get(x[0], ""), x[1]), reverse=True)[:50]
        ],
        "top_clicked": [
            {"title": t, "kind": k, "link": l, "count": c}
            for (t, k, l), c in clicked.most_common(12)
        ],
        "daily": [
            {"date": d, **daily_map[d]}
            for d in sorted(daily_map.keys())[-14:]
        ],
        "recent": [
            {
                "query": e.get("query"), "kind": e.get("kind"), "engine": e.get("engine"),
                "result_count": e.get("result_count"), "took_ms": e.get("took_ms"), "created_at": e.get("created_at"),
            }
            for e in searches[:20]
        ],
    }


# ---- synonyms -------------------------------------------------------------

def list_synonyms() -> list[dict[str, Any]]:
    with appdb.db() as conn:
        rows = conn.execute("SELECT * FROM search_synonyms WHERE tenant_id = ? ORDER BY id DESC", (_tenant(),)).fetchall()
    return [
        {"id": r["id"], "term": r["term"], "synonyms": _loads(r["synonyms_json"], []), "enabled": bool(r["enabled"]), "created_at": r["created_at"]}
        for r in rows
    ]


def save_synonym(term: str, synonyms: Any, *, enabled: bool = True, synonym_id: int | None = None) -> dict[str, Any]:
    clean_term = str(term or "").strip()
    if not clean_term:
        raise ValueError("同义词主词不能为空")
    items = [s for s in _split_list(synonyms) if s != clean_term]
    if not items:
        raise ValueError("至少填写一个同义词")
    with appdb.db() as conn:
        if synonym_id:
            row = conn.execute("SELECT id FROM search_synonyms WHERE id = ? AND tenant_id = ?", (synonym_id, _tenant())).fetchone()
            if not row:
                raise KeyError("同义词不存在")
            conn.execute(
                "UPDATE search_synonyms SET term = ?, synonyms_json = ?, enabled = ? WHERE id = ? AND tenant_id = ?",
                (clean_term, json.dumps(items, ensure_ascii=False), 1 if enabled else 0, synonym_id, _tenant()),
            )
            sid = synonym_id
        else:
            cur = conn.execute(
                "INSERT INTO search_synonyms(term, synonyms_json, enabled, created_at, tenant_id) VALUES(?, ?, ?, ?, ?)",
                (clean_term, json.dumps(items, ensure_ascii=False), 1 if enabled else 0, _now(), _tenant()),
            )
            sid = int(cur.lastrowid)
    return next(x for x in list_synonyms() if x["id"] == sid)


def delete_synonym(synonym_id: int) -> bool:
    with appdb.db() as conn:
        cur = conn.execute("DELETE FROM search_synonyms WHERE id = ? AND tenant_id = ?", (synonym_id, _tenant()))
    return cur.rowcount > 0


def expand_tokens(query: str) -> list[str]:
    q = _norm(query)
    if not q:
        return []
    out: list[str] = []
    for row in list_synonyms():
        if not row["enabled"]:
            continue
        term = _norm(row["term"])
        syns = [_norm(s) for s in row["synonyms"] if _norm(s)]
        if not term:
            continue
        if term in q or any(s in q for s in syns):
            for candidate in [term, *syns]:
                if candidate and candidate != q and candidate not in out:
                    out.append(candidate)
    return out


# ---- custom external sources ---------------------------------------------

def list_extras(*, enabled_only: bool = False) -> list[dict[str, Any]]:
    sql = "SELECT * FROM catalog_extras WHERE tenant_id = ?"
    if enabled_only:
        sql += " AND enabled = 1"
    sql += " ORDER BY created_at DESC"
    with appdb.db() as conn:
        rows = conn.execute(sql, (_tenant(),)).fetchall()
    return [
        {
            "id": r["id"], "title": r["title"], "url": r["url"], "category": r["category"] or "自定义收录",
            "description": r["description"] or "", "tags": _loads(r["tags_json"], []), "enabled": bool(r["enabled"]),
            "created_at": r["created_at"], "updated_at": r["updated_at"],
        }
        for r in rows
    ]


def save_extra(title: str, url: str, *, category: str = "", description: str = "", tags: Any = None, enabled: bool = True, extra_id: str | None = None) -> dict[str, Any]:
    clean_title = str(title or "").strip()
    clean_url = str(url or "").strip()
    if not clean_title:
        raise ValueError("收录标题不能为空")
    if not re.match(r"^https?://", clean_url, re.I):
        raise ValueError("收录链接必须以 http:// 或 https:// 开头")
    clean_tags = _split_list(tags)
    now = _now()
    with appdb.db() as conn:
        if extra_id:
            row = conn.execute("SELECT id FROM catalog_extras WHERE id = ? AND tenant_id = ?", (extra_id, _tenant())).fetchone()
            if not row:
                raise KeyError("自定义收录不存在")
            conn.execute(
                "UPDATE catalog_extras SET title = ?, url = ?, category = ?, description = ?, tags_json = ?, enabled = ?, updated_at = ? WHERE id = ? AND tenant_id = ?",
                (clean_title, clean_url, str(category or "自定义收录").strip(), str(description or "").strip(), json.dumps(clean_tags, ensure_ascii=False), 1 if enabled else 0, now, extra_id, _tenant()),
            )
            eid = extra_id
        else:
            eid = "ext-custom-" + uuid.uuid4().hex[:8]
            conn.execute(
                "INSERT INTO catalog_extras(id, title, url, category, description, tags_json, enabled, created_at, updated_at, tenant_id) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (eid, clean_title, clean_url, str(category or "自定义收录").strip(), str(description or "").strip(), json.dumps(clean_tags, ensure_ascii=False), 1 if enabled else 0, now, now, _tenant()),
            )
    return next(x for x in list_extras() if x["id"] == eid)


def delete_extra(extra_id: str) -> bool:
    with appdb.db() as conn:
        cur = conn.execute("DELETE FROM catalog_extras WHERE id = ? AND tenant_id = ?", (extra_id, _tenant()))
    return cur.rowcount > 0


# ---- pinned results -------------------------------------------------------

def list_pins() -> list[dict[str, Any]]:
    with appdb.db() as conn:
        rows = conn.execute("SELECT * FROM search_pins WHERE tenant_id = ? ORDER BY position ASC, id DESC", (_tenant(),)).fetchall()
    return [
        {
            "id": r["id"], "query": r["query"], "title": r["title"], "url": r["url"],
            "description": r["description"] or "", "kind": r["kind"] or "external",
            "position": int(r["position"] or 0), "enabled": bool(r["enabled"]), "created_at": r["created_at"],
        }
        for r in rows
    ]


def save_pin(query: str, title: str, url: str, *, description: str = "", kind: str = "external", position: int = 0, enabled: bool = True, pin_id: int | None = None) -> dict[str, Any]:
    clean_query = str(query or "").strip()
    clean_title = str(title or "").strip()
    clean_url = str(url or "").strip()
    if not clean_query or not clean_title or not clean_url:
        raise ValueError("置顶查询词、标题和链接不能为空")
    if not (re.match(r"^https?://", clean_url, re.I) or clean_url.startswith("/") or clean_url.startswith("#/")):
        raise ValueError("置顶链接必须是 http(s) 链接或站内路径")
    clean_kind = "external" if re.match(r"^https?://", clean_url, re.I) else "module"
    if kind in ("external", "module") and kind != clean_kind:
        clean_kind = kind
    with appdb.db() as conn:
        if pin_id:
            row = conn.execute("SELECT id FROM search_pins WHERE id = ? AND tenant_id = ?", (pin_id, _tenant())).fetchone()
            if not row:
                raise KeyError("置顶结果不存在")
            conn.execute(
                "UPDATE search_pins SET query = ?, title = ?, url = ?, description = ?, kind = ?, position = ?, enabled = ? WHERE id = ? AND tenant_id = ?",
                (clean_query, clean_title, clean_url, str(description or "").strip(), clean_kind, int(position or 0), 1 if enabled else 0, pin_id, _tenant()),
            )
            pid = pin_id
        else:
            cur = conn.execute(
                "INSERT INTO search_pins(query, title, url, description, kind, position, enabled, created_at, tenant_id) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (clean_query, clean_title, clean_url, str(description or "").strip(), clean_kind, int(position or 0), 1 if enabled else 0, _now(), _tenant()),
            )
            pid = int(cur.lastrowid)
    return next(x for x in list_pins() if x["id"] == pid)


def delete_pin(pin_id: int) -> bool:
    with appdb.db() as conn:
        cur = conn.execute("DELETE FROM search_pins WHERE id = ? AND tenant_id = ?", (pin_id, _tenant()))
    return cur.rowcount > 0


def pins_for_query(query: str) -> list[dict[str, Any]]:
    q = _norm(query)
    if not q:
        return []
    out: list[dict[str, Any]] = []
    for pin in list_pins():
        if not pin["enabled"]:
            continue
        pq = _norm(pin["query"])
        if pq and (pq == q or (len(pq) >= 2 and pq in q)):
            out.append(pin)
    return out


def pin_entry(pin: dict[str, Any]) -> dict[str, Any]:
    url = str(pin.get("url") or "")
    external = bool(re.match(r"^https?://", url, re.I))
    kind = "external" if external else "module"
    return {
        "id": f"pin:{pin.get('id')}",
        "kind": kind,
        "kind_label": "置顶" if external else "置顶入口",
        "title": str(pin.get("title") or ""),
        "snippet": str(pin.get("description") or "运营置顶结果"),
        "pack_id": "",
        "scenario": "搜索运营 · 置顶",
        "category": "置顶结果",
        "tags": ["置顶", "运营推荐"],
        "link": url,
        "link_type": "external" if external else "internal",
        "action": "external" if external else "navigate",
        "question": "",
        "meta": {"pinned": True, "pin_id": pin.get("id")},
        "pinned": True,
        "score": 9999.0,
        "matched_engines": [],
        "engine_scores": {},
    }
