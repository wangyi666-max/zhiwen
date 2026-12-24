"""Aggregated data for the supervision big-screen page (demo host app)."""
from __future__ import annotations

from . import config, datasources, sql_guard


def _q(ds: dict, sql: str):
    return sql_guard.execute_sql(ds, sql)["rows"]


def build_dashboard(ds: dict) -> dict:
    as_of = config.DATA_AS_OF
    month = as_of.strftime("%Y-%m")
    month_start = as_of.replace(day=1).isoformat()
    next_month = "2026-12-01"
    kpi_rows = _q(
        ds,
        f"""
        SELECT
          (SELECT COUNT(*) FROM dim_vehicle) AS vehicle_total,
          (SELECT COUNT(*) FROM dim_enterprise) AS enterprise_total,
          (SELECT COUNT(*) FROM dim_driver) AS driver_total,
          (SELECT COUNT(*) FROM fact_alarm WHERE alarm_time >= '{month_start}' AND alarm_time < '{next_month}') AS month_alarms,
          (SELECT ROUND(SUM(CASE WHEN status = '已处理' THEN 1.0 ELSE 0 END) / COUNT(*) * 100, 2) FROM fact_alarm WHERE alarm_time >= '{month_start}' AND alarm_time < '{next_month}') AS month_handle_rate,
          (SELECT ROUND(SUM(alarm_count) * 1000.0 / SUM(mileage_km), 2) FROM fact_vehicle_monthly WHERE stat_month = '{month}') AS month_km_alarm,
          (SELECT ROUND(AVG(online_rate), 2) FROM fact_vehicle_monthly WHERE stat_month = '{month}') AS month_online_rate,
          (SELECT COUNT(DISTINCT vehicle_id) FROM fact_vehicle_monthly WHERE stat_month = '{month}' AND risk_score >= 80) AS month_high_risk
        """,
    )[0]
    kpis = {
        "vehicle_total": kpi_rows[0], "enterprise_total": kpi_rows[1], "driver_total": kpi_rows[2],
        "month_alarms": kpi_rows[3], "month_handle_rate": kpi_rows[4], "month_km_alarm": kpi_rows[5],
        "month_online_rate": kpi_rows[6], "month_high_risk": kpi_rows[7],
    }
    monthly = _q(
        ds,
        """
        SELECT substr(alarm_time, 1, 7) AS month, COUNT(*) AS alarms,
               ROUND(SUM(CASE WHEN status = '已处理' THEN 1.0 ELSE 0 END) / COUNT(*) * 100, 2) AS handle_rate
        FROM fact_alarm WHERE alarm_time >= '2025-12-01' AND alarm_time < '2026-12-01'
        GROUP BY 1 ORDER BY 1
        """,
    )
    regions = _q(
        ds,
        """
        SELECT r.region_name AS name, COUNT(*) AS value
        FROM fact_alarm a JOIN dim_region r ON r.region_id = a.region_id
        WHERE a.alarm_time >= '2026-01-01' AND a.alarm_time < '2027-01-01'
        GROUP BY 1 ORDER BY 2 DESC
        """,
    )
    alarm_types = _q(
        ds,
        """
        SELECT alarm_type AS name, COUNT(*) AS value
        FROM fact_alarm WHERE alarm_time >= '2026-01-01' AND alarm_time < '2027-01-01'
        GROUP BY 1 ORDER BY 2 DESC
        """,
    )
    vehicle_types = _q(
        ds,
        """
        SELECT v.vehicle_type AS name, ROUND(SUM(m.alarm_count) * 1000.0 / SUM(m.mileage_km), 2) AS value
        FROM fact_vehicle_monthly m JOIN dim_vehicle v ON v.vehicle_id = m.vehicle_id
        WHERE m.stat_month >= '2026-01' AND m.stat_month <= '2026-11'
        GROUP BY 1 ORDER BY 2 DESC
        """,
    )
    top_enterprises = _q(
        ds,
        """
        SELECT e.enterprise_name AS name, COUNT(*) AS value
        FROM fact_alarm a JOIN dim_enterprise e ON e.enterprise_id = a.enterprise_id
        WHERE a.alarm_time >= '2026-01-01' AND a.alarm_time < '2027-01-01'
        GROUP BY 1 ORDER BY 2 DESC LIMIT 8
        """,
    )
    recent = _q(
        ds,
        """
        SELECT a.alarm_time, r.region_name, e.enterprise_name, v.plate_no, a.alarm_type, a.alarm_level, a.status
        FROM fact_alarm a
        JOIN dim_region r ON r.region_id = a.region_id
        JOIN dim_enterprise e ON e.enterprise_id = a.enterprise_id
        JOIN dim_vehicle v ON v.vehicle_id = a.vehicle_id
        ORDER BY a.alarm_time DESC LIMIT 8
        """,
    )
    return {
        "as_of": as_of.isoformat(), "month": month, "kpis": kpis,
        "monthly_trend": [{"month": r[0], "alarms": r[1], "handle_rate": r[2]} for r in monthly],
        "region_ranking": [{"name": r[0], "value": r[1]} for r in regions],
        "alarm_type_share": [{"name": r[0], "value": r[1]} for r in alarm_types],
        "vehicle_type_km_alarm": [{"name": r[0], "value": r[1]} for r in vehicle_types],
        "top_enterprises": [{"name": r[0], "value": r[1]} for r in top_enterprises],
        "recent_alarms": [
            {"time": r[0], "region": r[1], "enterprise": r[2], "plate": r[3], "type": r[4], "level": r[5], "status": r[6]} for r in recent
        ],
    }


def vehicle_detail(ds: dict, vehicle_id: str) -> dict | None:
    rows = _q(
        ds,
        f"""
        SELECT v.vehicle_id, v.plate_no, v.vehicle_type, v.brand, v.online_status, v.install_date,
               e.enterprise_id, e.enterprise_name, e.industry_type, e.credit_level, e.risk_level,
               r.region_name, r.area, d.driver_id, d.driver_name, d.gender, d.age, d.age_group, d.driving_years
        FROM dim_vehicle v
        JOIN dim_enterprise e ON e.enterprise_id = v.enterprise_id
        JOIN dim_region r ON r.region_id = v.region_id
        LEFT JOIN dim_driver d ON d.vehicle_id = v.vehicle_id
        WHERE v.vehicle_id = '{vehicle_id}'
        """,
    )
    if not rows:
        return None
    r = rows[0]
    vehicle = {
        "vehicle_id": r[0], "plate_no": r[1], "vehicle_type": r[2], "brand": r[3], "online_status": r[4], "install_date": r[5],
        "enterprise_id": r[6], "enterprise_name": r[7], "industry_type": r[8], "credit_level": r[9], "risk_level": r[10],
        "region_name": r[11], "area": r[12],
        "driver": {"driver_id": r[13], "driver_name": r[14], "gender": r[15], "age": r[16], "age_group": r[17], "driving_years": r[18]},
    }
    alarms = _q(
        ds,
        f"""
        SELECT alarm_time, alarm_type, alarm_level, speed, status, handle_minutes
        FROM fact_alarm WHERE vehicle_id = '{vehicle_id}' ORDER BY alarm_time DESC LIMIT 10
        """,
    )
    monthly = _q(
        ds,
        f"""
        SELECT stat_month, mileage_km, online_rate, alarm_count, risk_score
        FROM fact_vehicle_monthly WHERE vehicle_id = '{vehicle_id}' ORDER BY stat_month DESC LIMIT 6
        """,
    )
    return {
        "vehicle": vehicle,
        "recent_alarms": [{"time": a[0], "type": a[1], "level": a[2], "speed": a[3], "status": a[4], "handle_minutes": a[5]} for a in alarms],
        "monthly": [{"month": m[0], "mileage_km": m[1], "online_rate": m[2], "alarm_count": m[3], "risk_score": m[4]} for m in reversed(monthly)],
    }


def enterprise_detail(ds: dict, enterprise_id: str) -> dict | None:
    rows = _q(
        ds,
        f"""
        SELECT e.enterprise_id, e.enterprise_name, e.industry_type, e.credit_level, e.risk_level, r.region_name, r.area
        FROM dim_enterprise e JOIN dim_region r ON r.region_id = e.region_id WHERE e.enterprise_id = '{enterprise_id}'
        """,
    )
    if not rows:
        return None
    r = rows[0]
    counts = _q(
        ds,
        f"""
        SELECT (SELECT COUNT(*) FROM dim_vehicle WHERE enterprise_id = '{enterprise_id}'),
               (SELECT COUNT(*) FROM dim_driver WHERE enterprise_id = '{enterprise_id}'),
               (SELECT COUNT(*) FROM fact_alarm WHERE enterprise_id = '{enterprise_id}' AND alarm_time >= '2026-01-01' AND alarm_time < '2027-01-01'),
               (SELECT ROUND(SUM(CASE WHEN status = '已处理' THEN 1.0 ELSE 0 END) / COUNT(*) * 100, 2) FROM fact_alarm WHERE enterprise_id = '{enterprise_id}' AND alarm_time >= '2026-01-01' AND alarm_time < '2027-01-01')
        """,
    )[0]
    monthly = _q(
        ds,
        f"""
        SELECT substr(alarm_time, 1, 7) AS m, COUNT(*) FROM fact_alarm
        WHERE enterprise_id = '{enterprise_id}' AND alarm_time >= '2026-01-01' AND alarm_time < '2027-01-01'
        GROUP BY 1 ORDER BY 1
        """,
    )
    types = _q(
        ds,
        f"""
        SELECT alarm_type, COUNT(*) FROM fact_alarm
        WHERE enterprise_id = '{enterprise_id}' AND alarm_time >= '2026-01-01' AND alarm_time < '2027-01-01'
        GROUP BY 1 ORDER BY 2 DESC
        """,
    )
    vehicles = _q(
        ds,
        f"""
        SELECT vehicle_id, plate_no, vehicle_type, online_status FROM dim_vehicle WHERE enterprise_id = '{enterprise_id}' ORDER BY vehicle_id LIMIT 12
        """,
    )
    return {
        "enterprise": {"enterprise_id": r[0], "enterprise_name": r[1], "industry_type": r[2], "credit_level": r[3], "risk_level": r[4], "region_name": r[5], "area": r[6]},
        "stats": {"vehicle_count": counts[0], "driver_count": counts[1], "alarm_2026": counts[2], "handle_rate_2026": counts[3]},
        "monthly": [{"month": m[0], "alarms": m[1]} for m in monthly],
        "alarm_types": [{"name": t[0], "value": t[1]} for t in types],
        "vehicles": [{"vehicle_id": v[0], "plate_no": v[1], "vehicle_type": v[2], "online_status": v[3]} for v in vehicles],
    }
