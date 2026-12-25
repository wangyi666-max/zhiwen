"""Demo mock business API handlers (traffic + retail).

These handlers are demo data adapters, not part of the generic engine. They are
registered into ``apis.MOCK_HANDLERS`` when the demo packs are seeded; a real
business pack would point its API URLs at HTTP services instead.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from . import config
from .apis import hash_int, open_ro_conn, register_mock_handler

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


def _mock_vehicle_location(params: dict, ds: dict) -> dict:
    plate = (params.get("plate") or "").upper()
    conn = open_ro_conn(ds)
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
    addr, direction = LOCATIONS[hash_int(row["plate_no"], len(LOCATIONS))]
    base_time = config.DATA_AS_OF
    ts = datetime(base_time.year, base_time.month, base_time.day, 14, 20, 0) + timedelta(minutes=hash_int(row["plate_no"] + "t", 180) - 90)
    online = row["online_status"] == "在线"
    return {
        "ok": True,
        "data": {
            "vehicle_id": row["vehicle_id"], "plate_no": row["plate_no"], "vehicle_type": row["vehicle_type"],
            "enterprise_name": row["enterprise_name"], "region_name": row["region_name"],
            "address": addr if online else f"{row['region_name']}（终端离线，最后定位：{addr}）",
            "direction": direction, "speed": float(hash_int(row["plate_no"] + "s", 780) / 10) if online else 0.0,
            "online_status": row["online_status"], "updated_at": ts.strftime("%Y-%m-%d %H:%M:%S"),
            "source": "车载定位平台（模拟）",
        },
    }


def _mock_vehicle_profile(params: dict, ds: dict) -> dict:
    plate = (params.get("plate") or "").upper()
    conn = open_ro_conn(ds)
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
    conn = open_ro_conn(ds)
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
        "contact": ["张建国", "李卫东", "王海涛", "赵永刚", "刘振华"][hash_int(eid, 5)] + "（安全负责人）",
    })
    return {"ok": True, "data": data}


def _mock_driver_profile(params: dict, ds: dict) -> dict:
    plate = (params.get("plate") or "").upper()
    conn = open_ro_conn(ds)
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
    conn = open_ro_conn(ds)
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
    h = hash_int(sid + "traffic", 1000)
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
    conn = open_ro_conn(ds)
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


register_mock_handler("vehicle_location", _mock_vehicle_location)
register_mock_handler("vehicle_profile", _mock_vehicle_profile)
register_mock_handler("enterprise_profile", _mock_enterprise_profile)
register_mock_handler("driver_profile", _mock_driver_profile)
register_mock_handler("store_traffic", _mock_store_traffic)
register_mock_handler("store_profile", _mock_store_profile)
