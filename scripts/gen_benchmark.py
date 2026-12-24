import json
from pathlib import Path

F = "fact_alarm a"
J_R = "LEFT JOIN dim_region r ON r.region_id = a.region_id"
J_E = "LEFT JOIN dim_enterprise e ON e.enterprise_id = a.enterprise_id"
J_V = "LEFT JOIN dim_vehicle v ON v.vehicle_id = a.vehicle_id"
J_D = "LEFT JOIN dim_driver d ON d.driver_id = a.driver_id"
T26 = "a.alarm_time >= '2026-01-01' AND a.alarm_time < '2027-01-01'"
T25 = "a.alarm_time >= '2025-01-01' AND a.alarm_time < '2026-01-01'"
M26 = "m.stat_month >= '2026-01' AND m.stat_month <= '2026-11'"
MF = "fact_vehicle_monthly m"
MV = "LEFT JOIN dim_vehicle v ON v.vehicle_id = m.vehicle_id"
MR = "LEFT JOIN dim_region r ON r.region_id = m.region_id"
MD = "LEFT JOIN dim_driver d ON d.vehicle_id = v.vehicle_id"
RATE = "ROUND(SUM(CASE WHEN a.status = '已处理' THEN 1.0 ELSE 0 END) / COUNT(a.alarm_id) * 100, 2)"
QUARTER = "substr(a.alarm_time, 1, 4) || '-Q' || CAST((CAST(substr(a.alarm_time, 6, 2) AS INTEGER) + 2) / 3 AS TEXT)"

cases = [
    ("2026年报警总数", f'SELECT COUNT(a.alarm_id) AS "报警总数" FROM {F} WHERE {T26}', "metric", "指标计算", "基础"),
    ("2026年各市的报警总数", f'SELECT r.region_name AS "地市", COUNT(a.alarm_id) AS "报警总数" FROM {F} {J_R} WHERE {T26} GROUP BY r.region_name ORDER BY 2 DESC', "metric", "维度分组", "基础"),
    ("按月统计2026年报警总数", f'SELECT substr(a.alarm_time, 1, 7) AS "月份", COUNT(a.alarm_id) AS "报警总数" FROM {F} WHERE {T26} GROUP BY 1 ORDER BY 1', "metric", "时间趋势", "基础"),
    ("2025年各季度报警总数", f'SELECT {QUARTER} AS "季度", COUNT(a.alarm_id) AS "报警总数" FROM {F} WHERE {T25} GROUP BY 1 ORDER BY 1', "metric", "时间趋势", "进阶"),
    ("2026年西安市的报警总数", f'SELECT COUNT(a.alarm_id) AS "报警总数" FROM {F} {J_R} WHERE {T26} AND r.region_name = \'西安市\'', "metric", "条件筛选", "基础"),
    ("2026年危化品运输车的报警总数", f'SELECT COUNT(a.alarm_id) AS "报警总数" FROM {F} {J_V} WHERE {T26} AND v.vehicle_type = \'危化品运输车\'', "metric", "条件筛选", "基础"),
    ("2026年一级报警数", f'SELECT SUM(CASE WHEN a.alarm_level = \'一级\' THEN 1 ELSE 0 END) AS "一级报警数" FROM {F} WHERE {T26}', "metric", "指标计算", "基础"),
    ("2026年已处理的疲劳驾驶报警数", f'SELECT COUNT(a.alarm_id) AS "报警总数" FROM {F} WHERE {T26} AND a.alarm_type = \'疲劳驾驶\' AND a.status = \'已处理\'', "metric", "条件筛选", "基础"),
    ("2026年报警总数最多的5个企业", f'SELECT e.enterprise_name AS "企业", COUNT(a.alarm_id) AS "报警总数" FROM {F} {J_E} WHERE {T26} GROUP BY e.enterprise_name ORDER BY 2 DESC LIMIT 5', "metric", "排名 TopN", "基础"),
    ("2026年处理率最高的5个企业", f'SELECT e.enterprise_name AS "企业", {RATE} AS "处理率" FROM {F} {J_E} WHERE {T26} GROUP BY e.enterprise_name ORDER BY 2 DESC LIMIT 5', "metric", "排名 TopN", "进阶"),
    ("2026年报警总数最少的3个地市", f'SELECT r.region_name AS "地市", COUNT(a.alarm_id) AS "报警总数" FROM {F} {J_R} WHERE {T26} GROUP BY r.region_name ORDER BY 2 ASC LIMIT 3', "metric", "排名 TopN", "基础"),
    ("2026年各报警类型的占比", f'SELECT a.alarm_type AS "报警类型", COUNT(a.alarm_id) AS "报警总数" FROM {F} WHERE {T26} GROUP BY a.alarm_type ORDER BY 2 DESC', "metric", "占比构成", "基础"),
    ("2026年各车辆类型的报警占比", f'SELECT v.vehicle_type AS "车辆类型", COUNT(a.alarm_id) AS "报警总数" FROM {F} {J_V} WHERE {T26} GROUP BY v.vehicle_type ORDER BY 2 DESC', "metric", "占比构成", "基础"),
    ("2026年各市的平均在线率", f'SELECT r.region_name AS "地市", ROUND(AVG(m.online_rate), 2) AS "平均在线率" FROM {MF} {MR} WHERE {M26} GROUP BY r.region_name ORDER BY 2 DESC', "metric", "指标计算", "基础"),
    ("2026年各车辆类型的千公里报警数", f'SELECT v.vehicle_type AS "车辆类型", ROUND(SUM(m.alarm_count) * 1000.0 / SUM(m.mileage_km), 2) AS "千公里报警数" FROM {MF} {MV} WHERE {M26} GROUP BY v.vehicle_type ORDER BY 2 DESC', "metric", "指标计算", "进阶"),
    ("2026年总里程", f'SELECT ROUND(SUM(m.mileage_km), 1) AS "总里程" FROM {MF} WHERE {M26}', "metric", "指标计算", "基础"),
    ("2026年高风险企业的报警总数", f'SELECT COUNT(a.alarm_id) AS "报警总数" FROM {F} {J_E} WHERE {T26} AND e.risk_level = \'高风险\'', "metric", "条件筛选", "进阶"),
    ("2026年不同性别的报警总数", f'SELECT d.gender AS "性别", COUNT(a.alarm_id) AS "报警总数" FROM {F} {J_D} WHERE {T26} GROUP BY d.gender ORDER BY 2 DESC', "metric", "维度分组", "基础"),
    ("2026年关中地区的报警总数", f'SELECT COUNT(a.alarm_id) AS "报警总数" FROM {F} {J_R} WHERE {T26} AND r.area = \'关中\'', "metric", "条件筛选", "基础"),
    ("2026年两客一危车辆的报警总数", f'SELECT COUNT(a.alarm_id) AS "报警总数" FROM {F} {J_V} WHERE {T26} AND v.vehicle_type IN (\'长途客车\', \'旅游包车\', \'危化品运输车\')', "metric", "业务术语", "进阶"),
    ("2026年11月西安市的疲劳驾驶报警明细", f'SELECT a.alarm_id AS "报警编号", r.region_name AS "地市", e.enterprise_name AS "企业", v.plate_no AS "车牌号", v.vehicle_type AS "车型", d.driver_name AS "驾驶员", a.alarm_type AS "报警类型", a.alarm_level AS "报警等级", a.alarm_time AS "报警时间", a.speed AS "车速", a.status AS "处理状态" FROM {F} {J_V} {J_E} {J_R} {J_D} WHERE a.alarm_time >= \'2026-11-01\' AND a.alarm_time < \'2026-12-01\' AND r.region_name = \'西安市\' AND a.alarm_type = \'疲劳驾驶\' ORDER BY a.alarm_time DESC LIMIT 20', "metric", "明细查询", "进阶"),
    ("2026年11月每天的报警总数", f'SELECT substr(a.alarm_time, 1, 10) AS "日期", COUNT(a.alarm_id) AS "报警总数" FROM {F} WHERE a.alarm_time >= \'2026-11-01\' AND a.alarm_time < \'2026-12-01\' GROUP BY 1 ORDER BY 1', "metric", "时间趋势", "进阶"),
    ("2026年各品牌的报警总数前5", f'SELECT v.brand AS "品牌", COUNT(a.alarm_id) AS "报警总数" FROM {F} {J_V} WHERE {T26} GROUP BY v.brand ORDER BY 2 DESC LIMIT 5', "metric", "排名 TopN", "基础"),
    ("2026年各市的平均风险评分", f'SELECT r.region_name AS "地市", ROUND(AVG(m.risk_score), 1) AS "平均风险评分" FROM {MF} {MR} WHERE {M26} GROUP BY r.region_name ORDER BY 2 DESC', "metric", "指标计算", "基础"),
    ("2026年各市的报警总数和处理率", f'SELECT r.region_name AS "地市", COUNT(a.alarm_id) AS "报警总数", {RATE} AS "处理率" FROM {F} {J_R} WHERE {T26} GROUP BY r.region_name ORDER BY 2 DESC', "metric", "多指标", "进阶"),
    ("近3个月的报警总数", f'SELECT COUNT(a.alarm_id) AS "报警总数" FROM {F} WHERE a.alarm_time >= \'2026-09-01\' AND a.alarm_time < \'2026-12-01\'', "metric", "时间筛选", "进阶"),
    ("2026年各报警来源的报警数", f'SELECT a.source AS "报警来源", COUNT(a.alarm_id) AS "报警总数" FROM {F} WHERE {T26} GROUP BY a.source ORDER BY 2 DESC', "metric", "维度分组", "基础"),
    ("2026年各车辆类型的高风险车辆数", f'SELECT v.vehicle_type AS "车辆类型", COUNT(DISTINCT CASE WHEN m.risk_score >= 80 THEN m.vehicle_id END) AS "高风险车辆数" FROM {MF} {MV} WHERE {M26} GROUP BY v.vehicle_type ORDER BY 2 DESC', "metric", "指标计算", "进阶"),
    ("2026年各年龄段的驾驶员数", f'SELECT d.age_group AS "年龄段", COUNT(DISTINCT d.driver_id) AS "驾驶员数" FROM {MF} {MV} {MD} WHERE {M26} GROUP BY d.age_group ORDER BY 2 DESC', "metric", "维度分组", "进阶"),
    ("2026年各处理状态的报警占比", f'SELECT a.status AS "处理状态", COUNT(a.alarm_id) AS "报警总数" FROM {F} WHERE {T26} GROUP BY a.status ORDER BY 2 DESC', "metric", "占比构成", "基础"),
    ("陕A00001现在在哪里？", "", "api", "API 工具", "基础"),
    ("陕A00001的车辆档案", "", "api", "API 工具", "基础"),
    ("查询企业档案：西安长安客运有限公司", "", "api", "API 工具", "基础"),
    ("什么是两客一危一重？", "", "faq", "知识问答", "基础"),
    ("每千公里平均报警数怎么计算？", "", "faq", "知识问答", "基础"),
]
out = [{"question": q, "expected_sql": s, "expected_path": p, "category": c, "difficulty": d} for q, s, p, c, d in cases]
target = Path(__file__).resolve().parents[1] / "backend" / "app" / "benchmark.json"
target.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
print(len(out), "cases ->", target)
