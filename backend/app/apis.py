"""Business API tools: entity extraction, keyword matching, mock invocation."""
from __future__ import annotations

import hashlib
import re
import sqlite3
from datetime import timedelta
from typing import Any

import httpx

from . import config, datasources
from .pack import PackConfig

PLATE_RE = re.compile(r"陕([a-k])[\-·\s]?([a-z0-9]{4,6})")
ALARM_RE = re.compile(r"al\d{7}")

LOCATIONS = [
    ("西安市绕城高速 K12+300 处", "东向"),
    ("咸阳市 G30 连霍高速 K1082 处", "西向"),
    ("榆林市 G65 包茂高速 K326 处", "北向"),
    ("宝鸡市 G85 银昆高速 K612 处", "南向"),
    ("渭南市 G310 国道 K1024 处", "东向"),
    ("延安市 G210 国道 K533 处", "北向"),
    ("汉中市 G5 京昆高速 K1388 处", "南向"),
    ("安康市 G7011 十天高速 K258 处", "西向"),
]


def normalize_question(question: str) -> str:
    t = (question or "").strip().lower()
    t = t.replace("－", "-").replace("—", "-").replace("　", " ")
    return t


def _conn(ds: dict) -> sqlite3.Connection:
    path = datasources.sqlite_path(ds)
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def extract_entities(pack: PackConfig, question: str, ds: dict | None = None) -> dict[str, Any]:
    q = normalize_question(question)
    out: dict[str, Any] = {"plate": None, "enterprise_name": None, "enterprise_id": None, "alarm_id": None, "entity_name": None, "entity_label": None}
    m = PLATE_RE.search(q)
    if m:
        out["plate"] = "陕" + m.group(1).upper() + m.group(2).upper()
    m2 = ALARM_RE.search(q)
    if m2:
        out["alarm_id"] = m2.group(0).upper()

    ent_dim = next((d for d in pack.dimensions if d.get("kind") == "entity"), None)
    if ent_dim:
        entries: list[tuple[str, str]] = []
        for v in ent_dim.get("values") or []:
            entries.append((v.lower(), v))
        for alias, canonical in (ent_dim.get("value_aliases") or {}).items():
            entries.append((str(alias).lower(), canonical))
        entries.sort(key=lambda x: len(x[0]), reverse=True)
        for alias, canonical in entries:
            if alias and alias in q:
                out["enterprise_name"] = canonical
                out["entity_name"] = ent_dim.get("name")
                out["entity_label"] = canonical
                break

    if ds is not None:
        try:
            conn = _conn(ds)
            try:
                if out["plate"]:
                    row = conn.execute("SELECT vehicle_id, plate_no, enterprise_id, enterprise_name, region_name FROM dim_vehicle v JOIN dim_enterprise e ON e.enterprise_id = v.enterprise_id JOIN dim_region r ON r.region_id = v.region_id WHERE upper(v.plate_no) = ?", (out["plate"],)).fetchone()
                    if row:
                        out["vehicle_id"] = row["vehicle_id"]
                        out["plate"] = row["plate_no"]
                        out["vehicle_enterprise_name"] = row["enterprise_name"]
                        out["vehicle_region_name"] = row["region_name"]
                    else:
                        out["plate_not_found"] = True
                if out["enterprise_name"]:
                    row2 = conn.execute("SELECT enterprise_id FROM dim_enterprise WHERE enterprise_name = ?", (out["enterprise_name"],)).fetchone()
                    if row2:
                        out["enterprise_id"] = row2["enterprise_id"]
            finally:
                conn.close()
        except Exception:
            pass
    return out


def _param_value(param: dict, entities: dict) -> Any:
    source = param.get("source")
    if source == "plate":
        return entities.get("plate")
    if source == "enterprise":
        return entities.get("enterprise_id") or entities.get("enterprise_name")
    if source == "alarm_id":
        return entities.get("alarm_id")
    if source == "vehicle_id":
        return entities.get("vehicle_id")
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
            v = _param_value(p, entities)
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
            if entities.get("plate_not_found") and any(p.get("source") == "plate" for p in api.get("params") or []):
                score -= 0.25
            score = max(0.0, min(0.93, score))
        else:
            score = 0.30
        out.append({"api": api, "hits": hits, "params": params, "params_ready": params_ready, "score": round(score, 3)})
    return out


def _hash_int(s: str, mod: int) -> int:
    return int(hashlib.md5(s.encode("utf-8")).hexdigest()[:8], 16) % mod


def _mock_vehicle_location(params: dict, ds: dict) -> dict:
    plate = (params.get("plate") or "").upper()
    conn = _conn(ds)
    try:
        row = conn.execute(
            "SELECT v.vehicle_id, v.plate_no, v.vehicle_type, v.brand, v.online_status, v.install_date, e.enterprise_name, r.region_name, d.driver_name "
            "FROM dim_vehicle v JOIN dim_enterprise e ON e.enterprise_id = v.enterprise_id JOIN dim_region r ON r.region_id = v.region_id "
            "LEFT JOIN dim_driver d ON d.vehicle_id = v.vehicle_id WHERE upper(v.plate_no) = ?", (plate,),
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return {"ok": False, "error": f"未找到车牌号 {plate} 对应的车辆，请核对车牌号（示例：陕A00123）"}
    addr, direction = LOCATIONS[_hash_int(row["plate_no"], len(LOCATIONS))]
    base_time = config.DATA_AS_OF
    from datetime import datetime as _dt

    ts = _dt(base_time.year, base_time.month, base_time.day, 14, 20, 0) + timedelta(minutes=_hash_int(row["plate_no"] + "t", 180) - 90)
    online = row["online_status"] == "在线"
    return {
        "ok": True,
        "data": {
            "vehicle_id": row["vehicle_id"], "plate_no": row["plate_no"], "vehicle_type": row["vehicle_type"],
            "enterprise_name": row["enterprise_name"], "region_name": row["region_name"],
            "address": addr if online else f"{row['region_name']}（终端离线，最后定位：{addr}）",
            "direction": direction, "speed": float(_hash_int(row["plate_no"] + "s", 780) / 10) if online else 0.0,
            "online_status": row["online_status"], "updated_at": ts.strftime("%Y-%m-%d %H:%M:%S"),
            "source": "车载定位平台（模拟）",
        },
    }


def _mock_vehicle_profile(params: dict, ds: dict) -> dict:
    plate = (params.get("plate") or "").upper()
    conn = _conn(ds)
    try:
        row = conn.execute(
            "SELECT v.vehicle_id, v.plate_no, v.vehicle_type, v.brand, v.online_status, v.install_date, e.enterprise_name, e.risk_level, r.region_name, d.driver_name, d.driver_id "
            "FROM dim_vehicle v JOIN dim_enterprise e ON e.enterprise_id = v.enterprise_id JOIN dim_region r ON r.region_id = v.region_id "
            "LEFT JOIN dim_driver d ON d.vehicle_id = v.vehicle_id WHERE upper(v.plate_no) = ?", (plate,),
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return {"ok": False, "error": f"未找到车牌号 {plate} 对应的车辆，请核对车牌号（示例：陕A00123）"}
    return {"ok": True, "data": dict(row)}


def _mock_enterprise_profile(params: dict, ds: dict) -> dict:
    key = params.get("enterprise_id") or ""
    conn = _conn(ds)
    try:
        row = conn.execute(
            "SELECT e.enterprise_id, e.enterprise_name, e.industry_type, e.credit_level, e.risk_level, r.region_name "
            "FROM dim_enterprise e JOIN dim_region r ON r.region_id = e.region_id WHERE e.enterprise_id = ? OR e.enterprise_name = ? OR e.short_name = ?",
            (key, key, key),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"未找到企业：{key}"}
        eid = row["enterprise_id"]
        vehicle_count = conn.execute("SELECT COUNT(*) FROM dim_vehicle WHERE enterprise_id = ?", (eid,)).fetchone()[0]
        driver_count = conn.execute("SELECT COUNT(*) FROM dim_driver WHERE enterprise_id = ?", (eid,)).fetchone()[0]
        as_of = config.DATA_AS_OF
        start = as_of - timedelta(days=29)
        alarm_30d = conn.execute(
            "SELECT COUNT(*) FROM fact_alarm WHERE enterprise_id = ? AND alarm_time >= ? AND alarm_time < ?",
            (eid, start.isoformat(), (as_of + timedelta(days=1)).isoformat()),
        ).fetchone()[0]
    finally:
        conn.close()
    data = dict(row)
    data.update({
        "vehicle_count": vehicle_count, "driver_count": driver_count, "alarm_30d": alarm_30d,
        "contact": ["张建国", "李卫东", "王海涛", "赵永刚", "刘振华"][_hash_int(eid, 5)] + "（安全负责人）",
    })
    return {"ok": True, "data": data}


def _mock_driver_profile(params: dict, ds: dict) -> dict:
    plate = (params.get("plate") or "").upper()
    conn = _conn(ds)
    try:
        row = conn.execute(
            "SELECT d.driver_id, d.driver_name, d.gender, d.age, d.age_group, d.driving_years, v.vehicle_id, v.plate_no, e.enterprise_name, r.region_name "
            "FROM dim_vehicle v JOIN dim_driver d ON d.vehicle_id = v.vehicle_id JOIN dim_enterprise e ON e.enterprise_id = v.enterprise_id JOIN dim_region r ON r.region_id = v.region_id "
            "WHERE upper(v.plate_no) = ?", (plate,),
        ).fetchone()
    finally:
        conn.close()
    if not row:
        return {"ok": False, "error": f"未找到车牌号 {plate} 对应的车辆及驾驶员"}
    return {"ok": True, "data": dict(row)}


def _mock_store_traffic(params: dict, ds: dict) -> dict:
    store = params.get("store") or params.get("store_name") or ""
    conn = _conn(ds)
    try:
        row = conn.execute(
            "SELECT store_id, store_name, city, area, store_type, manager FROM dim_store WHERE store_name = ? OR store_id = ?",
            (store, store),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"未找到门店：{store}"}
        sid = row["store_id"]
        today_sales = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM fact_sales WHERE store_id = ? AND sale_date >= ? AND sale_date < ?",
            (sid, config.DATA_AS_OF.isoformat(), (config.DATA_AS_OF + timedelta(days=1)).isoformat()),
        ).fetchone()[0]
    finally:
        conn.close()
    h = _hash_int(sid + "traffic", 1000)
    return {
        "ok": True,
        "data": {
            "store_id": sid, "store_name": row["store_name"], "city": row["city"], "store_type": row["store_type"],
            "current_customers": 20 + h % 180, "queue_length": h % 12,
            "today_sales": round(float(today_sales), 2), "updated_at": f"{config.DATA_AS_OF.isoformat()} 15:30:00",
            "source": "门店客流系统（模拟）",
        },
    }


def _mock_store_profile(params: dict, ds: dict) -> dict:
    store = params.get("store") or params.get("store_name") or ""
    conn = _conn(ds)
    try:
        row = conn.execute(
            "SELECT store_id, store_name, city, area, store_type, open_date, manager FROM dim_store WHERE store_name = ? OR store_id = ?",
            (store, store),
        ).fetchone()
        if not row:
            return {"ok": False, "error": f"未找到门店：{store}"}
        sid = row["store_id"]
        sales = conn.execute(
            "SELECT COALESCE(SUM(amount), 0) FROM fact_sales WHERE store_id = ? AND sale_date >= '2026-01-01' AND sale_date < '2027-01-01'",
            (sid,),
        ).fetchone()[0]
        orders = conn.execute(
            "SELECT COUNT(DISTINCT order_id) FROM fact_sales WHERE store_id = ? AND sale_date >= '2026-01-01' AND sale_date < '2027-01-01'",
            (sid,),
        ).fetchone()[0]
    finally:
        conn.close()
    data = dict(row)
    data.update({"sales_2026": round(float(sales), 2), "orders_2026": orders})
    return {"ok": True, "data": data}


MOCK_HANDLERS = {
    "vehicle_location": _mock_vehicle_location,
    "vehicle_profile": _mock_vehicle_profile,
    "enterprise_profile": _mock_enterprise_profile,
    "driver_profile": _mock_driver_profile,
    "store_traffic": _mock_store_traffic,
    "store_profile": _mock_store_profile,
}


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
