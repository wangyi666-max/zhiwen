"""Builds the built-in business configuration pack for the transport demo.

Everything here is *configuration data* (metrics, dimensions, joins, terms,
examples, API tools, routing policy, roles) - the engine itself contains no
transport-specific logic, which is the core design point of the platform.
"""
from __future__ import annotations

import sqlite3

from .seed_demo import ALARM_TYPES, VEHICLE_TYPES

BRANDS = ["宇通", "金龙", "海格", "比亚迪", "陕汽", "一汽解放", "东风", "福田", "中国重汽", "安凯", "中通", "申龙"]

REGION_ALIASES = {
    "西安": "西安市", "宝鸡": "宝鸡市", "咸阳": "咸阳市", "铜川": "铜川市", "渭南": "渭南市",
    "延安": "延安市", "榆林": "榆林市", "汉中": "汉中市", "安康": "安康市", "商洛": "商洛市",
}

ALARM_TYPE_ALIASES = {
    "超速": "超速行驶", "超速驾驶": "超速行驶",
    "抽烟驾驶": "抽烟", "开车抽烟": "抽烟", "驾车抽烟": "抽烟",
    "打电话": "接打电话", "接打手机": "接打电话", "开车打电话": "接打电话", "拨打接听电话": "接打电话",
    "未系安全带": "不系安全带", "没系安全带": "不系安全带", "不系安全带": "不系安全带",
    "偏离车道": "车道偏离", "前方碰撞": "前向碰撞", "防碰撞": "前向碰撞", "碰撞预警": "前向碰撞",
    "紧急刹车": "急刹车", "急刹": "急刹车",
    "夜间行驶": "夜间禁行", "夜间违规行驶": "夜间禁行",
}

VEHICLE_TYPE_ALIASES = {
    "客车": "长途客车", "长途客运": "长途客车", "长途客运车": "长途客车",
    "旅游大巴": "旅游包车", "大巴": "旅游包车",
    "危化品车": "危化品运输车", "危运车": "危化品运输车", "危货车": "危化品运输车",
    "重货": "重型货车", "货车": "重型货车", "重卡": "重型货车",
}

AGE_ALIASES = {
    "25岁以下": "25岁以下", "25-34岁": "25-34岁", "35-44岁": "35-44岁",
    "45-54岁": "45-54岁", "55岁以上": "55岁及以上", "55岁及以上": "55岁及以上",
}


def build_demo_pack(conn: sqlite3.Connection) -> dict:
    enterprises = conn.execute("SELECT enterprise_name, short_name, region_id, industry_type FROM dim_enterprise ORDER BY enterprise_id").fetchall()
    ent_names = [e[0] for e in enterprises]
    ent_aliases = {e[1]: e[0] for e in enterprises if e[1]}
    regions = conn.execute("SELECT region_name FROM dim_region ORDER BY region_id").fetchall()
    region_names = [r[0] for r in regions]

    alert_types = [a[0] for a in ALARM_TYPES]
    vehicle_types = [v[0] for v in VEHICLE_TYPES]

    metrics = [
        # --- alarm fact metrics (base: fact_alarm) ---
        dict(name="报警总数", aliases=["报警总数", "报警量", "报警数", "报警数量", "报警次数", "告警数", "告警总数", "告警量", "报警条数", "报警事件数"], description="报警事件总数（起）", expression="COUNT(a.alarm_id)", base_table="fact_alarm", format="integer", unit="起"),
        dict(name="一级报警数", aliases=["一级报警数", "一级报警数量", "严重报警数", "一级告警数"], description="报警等级为一级（严重）的报警数量", expression="SUM(CASE WHEN a.alarm_level = '一级' THEN 1 ELSE 0 END)", base_table="fact_alarm", format="integer", unit="起"),
        dict(name="二级报警数", aliases=["二级报警数", "二级报警数量"], description="报警等级为二级的报警数量", expression="SUM(CASE WHEN a.alarm_level = '二级' THEN 1 ELSE 0 END)", base_table="fact_alarm", format="integer", unit="起"),
        dict(name="三级报警数", aliases=["三级报警数", "三级报警数量"], description="报警等级为三级的报警数量", expression="SUM(CASE WHEN a.alarm_level = '三级' THEN 1 ELSE 0 END)", base_table="fact_alarm", format="integer", unit="起"),
        dict(name="已处理报警数", aliases=["已处理报警数", "已处理数", "已处理量", "处理数"], description="处理状态为已处理的报警数量", expression="SUM(CASE WHEN a.status = '已处理' THEN 1 ELSE 0 END)", base_table="fact_alarm", format="integer", unit="起"),
        dict(name="待处理报警数", aliases=["待处理报警数", "待处理数", "待处理量", "未处理报警数", "未处理数"], description="处理状态为待处理的报警数量", expression="SUM(CASE WHEN a.status = '待处理' THEN 1 ELSE 0 END)", base_table="fact_alarm", format="integer", unit="起"),
        dict(name="误报数", aliases=["误报数", "误报量", "误报报警数"], description="被标记为误报的报警数量", expression="SUM(CASE WHEN a.status = '误报' THEN 1 ELSE 0 END)", base_table="fact_alarm", format="integer", unit="起"),
        dict(name="处理率", aliases=["处理率", "报警处理率"], description="处理率 = 已处理报警数 ÷ 报警总数 × 100%", expression="ROUND(SUM(CASE WHEN a.status = '已处理' THEN 1.0 ELSE 0 END) / NULLIF(COUNT(a.alarm_id), 0) * 100, 2)", base_table="fact_alarm", format="percent", unit="%"),
        dict(name="处置率", aliases=["处置率", "闭环率"], description="处置率 = (已处理 + 已忽略 + 误报) ÷ 报警总数 × 100%", expression="ROUND(SUM(CASE WHEN a.status IN ('已处理', '已忽略', '误报') THEN 1.0 ELSE 0 END) / NULLIF(COUNT(a.alarm_id), 0) * 100, 2)", base_table="fact_alarm", format="percent", unit="%"),
        dict(name="误报率", aliases=["误报率"], description="误报率 = 误报数 ÷ 报警总数 × 100%", expression="ROUND(SUM(CASE WHEN a.status = '误报' THEN 1.0 ELSE 0 END) / NULLIF(COUNT(a.alarm_id), 0) * 100, 2)", base_table="fact_alarm", format="percent", unit="%"),
        dict(name="平均处理时长", aliases=["平均处理时长", "平均处理时间", "处理时长", "平均处置时长", "平均处理分钟数"], description="已处理/已忽略/误报报警的平均处理时长（分钟，不含待处理）", expression="ROUND(AVG(a.handle_minutes), 1)", base_table="fact_alarm", format="decimal", unit="分钟"),
        dict(name="报警车辆数", aliases=["报警车辆数", "涉及车辆数", "报警车辆", "涉事车辆数"], description="发生报警的去重车辆数", expression="COUNT(DISTINCT a.vehicle_id)", base_table="fact_alarm", format="integer", unit="辆"),
        dict(name="报警驾驶员数", aliases=["报警驾驶员数", "涉及驾驶员数", "报警司机数"], description="发生报警的去重驾驶员数", expression="COUNT(DISTINCT a.driver_id)", base_table="fact_alarm", format="integer", unit="人"),
        dict(name="涉及企业数", aliases=["涉及企业数", "报警企业数"], description="涉及报警的去重企业数", expression="COUNT(DISTINCT a.enterprise_id)", base_table="fact_alarm", format="integer", unit="家"),
        # --- monthly vehicle facts (base: fact_vehicle_monthly) ---
        dict(name="总里程", aliases=["总里程", "行驶里程", "累计里程", "里程数", "里程"], description="车辆月度行驶里程合计", expression="ROUND(SUM(m.mileage_km), 1)", base_table="fact_vehicle_monthly", format="km", unit="公里"),
        dict(name="平均在线率", aliases=["平均在线率", "在线率", "车辆在线率"], description="车辆月度在线率的平均值（%）", expression="ROUND(AVG(m.online_rate), 2)", base_table="fact_vehicle_monthly", format="percent", unit="%"),
        dict(name="平均在线时长", aliases=["平均在线时长", "在线时长"], description="车辆月度在线时长的平均值（小时）", expression="ROUND(AVG(m.online_hours), 1)", base_table="fact_vehicle_monthly", format="decimal", unit="小时"),
        dict(name="高风险车辆数", aliases=["高风险车辆数", "高风险车辆", "高风险车", "风险车辆数"], description="统计期内月风险评分≥80 的去重车辆数", expression="COUNT(DISTINCT CASE WHEN m.risk_score >= 80 THEN m.vehicle_id END)", base_table="fact_vehicle_monthly", format="integer", unit="辆"),
        dict(name="平均风险评分", aliases=["平均风险评分", "风险评分", "平均风险分", "风险分数"], description="车辆月度风险评分（0-100）的平均值", expression="ROUND(AVG(m.risk_score), 1)", base_table="fact_vehicle_monthly", format="decimal", unit="分"),
        dict(name="千公里报警数", aliases=["千公里报警数", "每千公里平均报警数", "千公里平均报警数", "千公里报警率"], description="千公里报警数 = 报警总数 ÷ 总里程(公里) × 1000", expression="ROUND(SUM(m.alarm_count) * 1000.0 / NULLIF(SUM(m.mileage_km), 0), 2)", base_table="fact_vehicle_monthly", format="decimal", unit="起/千公里"),
        dict(name="车辆数", aliases=["车辆数", "车辆总数", "车辆数量", "在管车辆数", "管理车辆数"], description="去重车辆数", expression="COUNT(DISTINCT m.vehicle_id)", base_table="fact_vehicle_monthly", format="integer", unit="辆"),
        dict(name="在线车辆数", aliases=["在线车辆数", "当前在线车辆", "在线车数"], description="终端当前状态为在线的车辆数", expression="COUNT(DISTINCT CASE WHEN v.online_status = '在线' THEN m.vehicle_id END)", base_table="fact_vehicle_monthly", format="integer", unit="辆"),
        dict(name="企业数", aliases=["企业数", "企业总数", "企业数量"], description="去重企业数", expression="COUNT(DISTINCT m.enterprise_id)", base_table="fact_vehicle_monthly", format="integer", unit="家"),
        dict(name="驾驶员数", aliases=["驾驶员数", "驾驶员总数", "司机数"], description="去重驾驶员数", expression="COUNT(DISTINCT d.driver_id)", base_table="fact_vehicle_monthly", format="integer", unit="人"),
    ]

    dimensions = [
        dict(name="地市", aliases=["地市", "城市", "地区", "区域", "市", "市州", "地市州"], column_ref="r.region_name", kind="category", values=region_names, value_aliases=REGION_ALIASES, description="陕西省 10 个地市", sort_no=1),
        dict(name="片区", aliases=["片区", "大区", "板块"], column_ref="r.area", kind="category", values=["关中", "陕北", "陕南"], value_aliases={}, description="关中 / 陕北 / 陕南三大片区", sort_no=2),
        dict(name="企业", aliases=["企业", "公司", "运输企业", "企业名称"], column_ref="e.enterprise_name", kind="entity", values=ent_names, value_aliases=ent_aliases, description="运输企业", sort_no=3),
        dict(name="企业类型", aliases=["企业类型", "行业类型", "行业", "业务类型"], column_ref="e.industry_type", kind="category", values=["道路客运", "旅游客运", "危化品运输", "普通货运"], value_aliases={"客运企业": "道路客运", "旅游客运企业": "旅游客运", "危运企业": "危化品运输", "货运企业": "普通货运"}, description="企业所属行业类型", sort_no=4),
        dict(name="信用等级", aliases=["信用等级", "信用评级", "信用级别"], column_ref="e.credit_level", kind="category", values=["AA", "A", "B", "C", "D"], value_aliases={"AA级": "AA", "A级": "A", "B级": "B", "C级": "C", "D级": "D"}, description="企业信用评级", sort_no=5),
        dict(name="风险等级", aliases=["风险等级", "风险级别"], column_ref="e.risk_level", kind="category", values=["低风险", "中风险", "高风险"], value_aliases={}, description="企业风险等级", sort_no=6),
        dict(name="车辆类型", aliases=["车辆类型", "车型", "车类", "车辆种类"], column_ref="v.vehicle_type", kind="category", values=vehicle_types, value_aliases=VEHICLE_TYPE_ALIASES, description="长途客车 / 旅游包车 / 危化品运输车 / 重型货车", sort_no=7),
        dict(name="品牌", aliases=["品牌", "车辆品牌", "厂商"], column_ref="v.brand", kind="category", values=BRANDS, value_aliases={}, description="车辆品牌", sort_no=8),
        dict(name="在线状态", aliases=["在线状态", "上线状态"], column_ref="v.online_status", kind="category", values=["在线", "离线"], value_aliases={}, description="终端在线状态", sort_no=9),
        dict(name="性别", aliases=["性别", "驾驶员性别", "司机性别"], column_ref="d.gender", kind="category", values=["男", "女"], value_aliases={"男性": "男", "女性": "女", "男驾驶员": "男", "女驾驶员": "女", "男性驾驶员": "男", "女性驾驶员": "女", "男司机": "男", "女司机": "女"}, description="驾驶员性别", sort_no=10),
        dict(name="年龄段", aliases=["年龄段", "年龄区间", "年龄分布"], column_ref="d.age_group", kind="category", values=["25岁以下", "25-34岁", "35-44岁", "45-54岁", "55岁及以上"], value_aliases=AGE_ALIASES, description="驾驶员年龄段", sort_no=11),
        dict(name="报警类型", aliases=["报警类型", "报警种类", "警情类型", "违章类型", "报警类别"], column_ref="a.alarm_type", kind="category", values=alert_types, value_aliases=ALARM_TYPE_ALIASES, description="主动安全报警类型", sort_no=12),
        dict(name="报警等级", aliases=["报警等级", "报警级别", "警情等级"], column_ref="a.alarm_level", kind="category", values=["一级", "二级", "三级"], value_aliases={"一级报警": "一级", "二级报警": "二级", "三级报警": "三级", "严重报警": "一级"}, description="报警等级：一级最严重", sort_no=13),
        dict(name="处理状态", aliases=["处理状态", "处置状态", "报警状态", "工单状态"], column_ref="a.status", kind="category", values=["已处理", "待处理", "已忽略", "误报"], value_aliases={"未处理": "待处理", "未处理报警": "待处理"}, description="报警处理状态", sort_no=14),
        dict(name="报警来源", aliases=["报警来源", "数据来源", "来源"], column_ref="a.source", kind="category", values=["车载终端", "平台巡查"], value_aliases={"终端": "车载终端", "巡查": "平台巡查"}, description="报警数据来源", sort_no=15),
    ]

    joins = [
        dict(alias="v", table_name="dim_vehicle", join_type="LEFT JOIN", on_clause="v.vehicle_id = {base}.vehicle_id", base_tables=[], sort_no=1),
        dict(alias="e", table_name="dim_enterprise", join_type="LEFT JOIN", on_clause="e.enterprise_id = {base}.enterprise_id", base_tables=[], sort_no=2),
        dict(alias="r", table_name="dim_region", join_type="LEFT JOIN", on_clause="r.region_id = {base}.region_id", base_tables=[], sort_no=3),
        dict(alias="d", table_name="dim_driver", join_type="LEFT JOIN", on_clause="d.driver_id = {base}.driver_id", base_tables=["fact_alarm"], sort_no=4),
        dict(alias="d", table_name="dim_driver", join_type="LEFT JOIN", on_clause="d.vehicle_id = v.vehicle_id", base_tables=["fact_vehicle_monthly"], sort_no=5),
    ]

    terms = [
        dict(name="两客一危", aliases=["两客一危", "两客一危车辆", "两客一危车"], description="长途客车、旅游包车、危化品运输车三类重点营运车辆", apply_kind="filter", apply_value="v.vehicle_type IN ('长途客车', '旅游包车', '危化品运输车')", sort_no=1),
        dict(name="两客一危一重", aliases=["两客一危一重", "重点营运车辆", "重点车辆"], description="长途客车、旅游包车、危化品运输车、重型货车四类重点营运车辆", apply_kind="filter", apply_value="v.vehicle_type IN ('长途客车', '旅游包车', '危化品运输车', '重型货车')", sort_no=2),
        dict(name="客运车辆", aliases=["客运车辆", "客运车"], description="长途客车与旅游包车", apply_kind="filter", apply_value="v.vehicle_type IN ('长途客车', '旅游包车')", sort_no=3),
        dict(name="高风险企业", aliases=["高风险企业", "高风险运输企业"], description="风险等级为高风险的企业", apply_kind="filter", apply_value="e.risk_level = '高风险'", sort_no=4),
        dict(name="严重报警", aliases=["严重报警", "重大报警"], description="报警等级为一级的报警", apply_kind="filter", apply_value="a.alarm_level = '一级'", sort_no=5),
        dict(name="未处理报警", aliases=["未处理报警", "待办报警"], description="处理状态为待处理的报警", apply_kind="filter", apply_value="a.status = '待处理'", sort_no=6),
        dict(name="近期", aliases=["近期"], description="默认统计口径为最近30天", apply_kind="time", apply_value="last_30_days", sort_no=7),
    ]

    tables = [
        dict(table_name="fact_alarm", description="报警事实表：每条主动安全报警事件一行（含车辆、驾驶员、企业、地市、类型、等级、时间、处理状态、处理时长）", aliases=["报警", "报警事件", "告警"]),
        dict(table_name="fact_vehicle_monthly", description="车辆月度事实表：每车每月一行（里程、在线时长、在线率、报警数、风险评分）", aliases=["车辆月度", "月度车辆"]),
        dict(table_name="dim_vehicle", description="车辆维度表：车牌号、车辆类型、所属企业、所属地市、品牌、终端在线状态", aliases=["车辆", "车辆档案"]),
        dict(table_name="dim_enterprise", description="企业维度表：运输企业、所属地市、行业类型、信用等级、风险等级", aliases=["企业", "运输企业"]),
        dict(table_name="dim_region", description="地市维度表：陕西省 10 个地市及所属片区（关中/陕北/陕南）", aliases=["地市", "片区"]),
        dict(table_name="dim_driver", description="驾驶员维度表：姓名、性别、年龄、年龄段、驾龄、所属企业与绑定车辆", aliases=["驾驶员", "司机"]),
    ]

    columns = [
        ("fact_alarm", "alarm_id", "报警编号（主键）", ["报警编号"]),
        ("fact_alarm", "alarm_type", "报警类型：疲劳驾驶 / 超速行驶 / 抽烟 / 接打电话 / 不系安全带 / 车道偏离 / 前向碰撞 / 急刹车 / 夜间禁行", ["报警类型"]),
        ("fact_alarm", "alarm_level", "报警等级：一级（严重）/ 二级 / 三级", ["报警等级"]),
        ("fact_alarm", "alarm_time", "报警时间，格式 YYYY-MM-DD HH:MM:SS；时间筛选请用 alarm_time >= '起始日' AND alarm_time < '结束日次日'", ["报警时间"]),
        ("fact_alarm", "speed", "报警时刻车速（km/h）", ["车速"]),
        ("fact_alarm", "status", "处理状态：已处理 / 待处理 / 已忽略 / 误报", ["处理状态"]),
        ("fact_alarm", "handle_minutes", "处理时长（分钟），待处理为 NULL", ["处理时长"]),
        ("fact_alarm", "handle_time", "处理完成时间", ["处理时间"]),
        ("fact_alarm", "source", "报警来源：车载终端 / 平台巡查", ["来源"]),
        ("fact_vehicle_monthly", "stat_month", "统计月份，格式 YYYY-MM", ["统计月份"]),
        ("fact_vehicle_monthly", "mileage_km", "当月行驶里程（公里）", ["里程"]),
        ("fact_vehicle_monthly", "online_hours", "当月终端在线时长（小时）", ["在线时长"]),
        ("fact_vehicle_monthly", "online_rate", "当月在线率（%）= 在线时长 ÷ 当月总时长 × 100", ["在线率"]),
        ("fact_vehicle_monthly", "alarm_count", "当月报警总数", ["月报警数"]),
        ("fact_vehicle_monthly", "risk_score", "当月风险评分（0-100），≥80 视为高风险", ["风险评分"]),
        ("dim_vehicle", "plate_no", "车牌号，如 陕A00001", ["车牌号", "车牌"]),
        ("dim_vehicle", "vehicle_type", "车辆类型：长途客车 / 旅游包车 / 危化品运输车 / 重型货车", ["车辆类型"]),
        ("dim_vehicle", "brand", "车辆品牌", ["品牌"]),
        ("dim_vehicle", "online_status", "终端在线状态：在线 / 离线", ["在线状态"]),
        ("dim_enterprise", "enterprise_name", "运输企业全称", ["企业名称"]),
        ("dim_enterprise", "industry_type", "企业行业类型：道路客运 / 旅游客运 / 危化品运输 / 普通货运", ["行业类型"]),
        ("dim_enterprise", "credit_level", "企业信用等级：AA / A / B / C / D", ["信用等级"]),
        ("dim_enterprise", "risk_level", "企业风险等级：低风险 / 中风险 / 高风险", ["风险等级"]),
        ("dim_region", "region_name", "地市名称，如 西安市", ["地市"]),
        ("dim_region", "area", "所属片区：关中 / 陕北 / 陕南", ["片区"]),
        ("dim_driver", "driver_name", "驾驶员姓名", ["驾驶员"]),
        ("dim_driver", "gender", "驾驶员性别：男 / 女", ["性别"]),
        ("dim_driver", "age", "驾驶员年龄", ["年龄"]),
        ("dim_driver", "age_group", "驾驶员年龄段：25岁以下 / 25-34岁 / 35-44岁 / 45-54岁 / 55岁及以上", ["年龄段"]),
        ("dim_driver", "driving_years", "驾龄（年）", ["驾龄"]),
    ]

    examples = [
        dict(question="2026年各市的报警总数", sql="SELECT r.region_name AS 地市, COUNT(a.alarm_id) AS 报警总数 FROM fact_alarm a LEFT JOIN dim_region r ON r.region_id = a.region_id WHERE a.alarm_time >= '2026-01-01' AND a.alarm_time < '2027-01-01' GROUP BY r.region_name ORDER BY 报警总数 DESC", path="metric"),
        dict(question="按月统计2026年报警总数", sql="SELECT substr(a.alarm_time, 1, 7) AS 月份, COUNT(a.alarm_id) AS 报警总数 FROM fact_alarm a WHERE a.alarm_time >= '2026-01-01' AND a.alarm_time < '2027-01-01' GROUP BY 月份 ORDER BY 月份", path="metric"),
        dict(question="2026年各报警类型的占比", sql="SELECT a.alarm_type AS 报警类型, COUNT(a.alarm_id) AS 报警总数 FROM fact_alarm a WHERE a.alarm_time >= '2026-01-01' AND a.alarm_time < '2027-01-01' GROUP BY a.alarm_type ORDER BY 报警总数 DESC", path="metric"),
        dict(question="2026年处理率最高的5个企业", sql="SELECT e.enterprise_name AS 企业, ROUND(SUM(CASE WHEN a.status = '已处理' THEN 1.0 ELSE 0 END) / COUNT(a.alarm_id) * 100, 2) AS 处理率 FROM fact_alarm a LEFT JOIN dim_enterprise e ON e.enterprise_id = a.enterprise_id WHERE a.alarm_time >= '2026-01-01' AND a.alarm_time < '2027-01-01' GROUP BY e.enterprise_name ORDER BY 处理率 DESC LIMIT 5", path="metric"),
        dict(question="各车辆类型的千公里报警数", sql="SELECT v.vehicle_type AS 车辆类型, ROUND(SUM(m.alarm_count) * 1000.0 / SUM(m.mileage_km), 2) AS 千公里报警数 FROM fact_vehicle_monthly m LEFT JOIN dim_vehicle v ON v.vehicle_id = m.vehicle_id GROUP BY v.vehicle_type ORDER BY 千公里报警数 DESC", path="metric"),
        dict(question="2026年各市的平均在线率", sql="SELECT r.region_name AS 地市, ROUND(AVG(m.online_rate), 2) AS 平均在线率 FROM fact_vehicle_monthly m LEFT JOIN dim_region r ON r.region_id = m.region_id WHERE m.stat_month >= '2026-01' AND m.stat_month <= '2026-11' GROUP BY r.region_name ORDER BY 平均在线率 DESC", path="metric"),
        dict(question="西安市高风险企业的报警数", sql="SELECT e.enterprise_name AS 企业, COUNT(a.alarm_id) AS 报警总数 FROM fact_alarm a LEFT JOIN dim_enterprise e ON e.enterprise_id = a.enterprise_id LEFT JOIN dim_region r ON r.region_id = a.region_id WHERE r.region_name = '西安市' AND e.risk_level = '高风险' GROUP BY e.enterprise_name ORDER BY 报警总数 DESC", path="metric"),
        dict(question="列出2026年11月西安市的疲劳驾驶报警明细", sql="SELECT a.alarm_id AS 报警编号, r.region_name AS 地市, e.enterprise_name AS 企业, v.plate_no AS 车牌号, v.vehicle_type AS 车型, d.driver_name AS 驾驶员, a.alarm_type AS 报警类型, a.alarm_level AS 报警等级, a.alarm_time AS 报警时间, a.speed AS 车速, a.status AS 处理状态 FROM fact_alarm a LEFT JOIN dim_vehicle v ON v.vehicle_id = a.vehicle_id LEFT JOIN dim_enterprise e ON e.enterprise_id = a.enterprise_id LEFT JOIN dim_region r ON r.region_id = a.region_id LEFT JOIN dim_driver d ON d.driver_id = a.driver_id WHERE a.alarm_time >= '2026-11-01' AND a.alarm_time < '2026-12-01' AND r.region_name = '西安市' AND a.alarm_type = '疲劳驾驶' ORDER BY a.alarm_time DESC LIMIT 20", path="sql"),
    ]

    apis = [
        dict(
            name="车辆实时位置", aliases=["实时位置", "在哪里", "在哪", "当前位置", "位置", "定位", "实时定位"],
            description="查询车辆当前实时位置、车速与终端在线状态（来自车载定位平台）",
            method="GET", url="mock://vehicle_location?plate={plate}",
            params=[{"name": "plate", "type": "string", "required": True, "source": "plate", "value": "label", "description": "车牌号，如 陕A00001"}],
            response_fields=[{"name": "plate_no", "desc": "车牌号"}, {"name": "address", "desc": "当前所在位置"}, {"name": "speed", "desc": "当前车速(km/h)"}, {"name": "direction", "desc": "行驶方向"}, {"name": "online_status", "desc": "终端在线状态"}, {"name": "updated_at", "desc": "定位更新时间"}],
            deep_link_template="/sub/vehicle/{vehicle_id}", enabled=1, sort_no=1,
        ),
        dict(
            name="车辆档案", aliases=["车辆档案", "车辆信息", "车辆详情", "车辆基本情况", "这辆车的信息", "车辆资料"],
            description="查询车辆档案：车牌、车型、所属企业、驾驶员、终端安装时间等",
            method="GET", url="mock://vehicle_profile?plate={plate}",
            params=[{"name": "plate", "type": "string", "required": True, "source": "plate", "value": "label", "description": "车牌号"}],
            response_fields=[{"name": "plate_no", "desc": "车牌号"}, {"name": "vehicle_type", "desc": "车辆类型"}, {"name": "brand", "desc": "品牌"}, {"name": "enterprise_name", "desc": "所属企业"}, {"name": "region_name", "desc": "所属地市"}, {"name": "driver_name", "desc": "主驾驾驶员"}, {"name": "install_date", "desc": "终端安装日期"}, {"name": "online_status", "desc": "终端状态"}],
            deep_link_template="/sub/vehicle/{vehicle_id}", enabled=1, sort_no=2,
        ),
        dict(
            name="企业档案", aliases=["企业档案", "企业信息", "企业详情", "企业基本情况", "企业资料", "企业简介"],
            description="查询运输企业档案：负责人、车辆数、驾驶员数、信用与风险等级、近30天报警概况",
            method="GET", url="mock://enterprise_profile?enterprise_id={enterprise_id}",
            params=[{"name": "enterprise_id", "type": "string", "required": True, "source": "enterprise", "value": "id", "description": "企业ID或企业名称"}],
            response_fields=[{"name": "enterprise_name", "desc": "企业名称"}, {"name": "region_name", "desc": "所属地市"}, {"name": "industry_type", "desc": "行业类型"}, {"name": "credit_level", "desc": "信用等级"}, {"name": "risk_level", "desc": "风险等级"}, {"name": "vehicle_count", "desc": "在管车辆数"}, {"name": "driver_count", "desc": "驾驶员数"}, {"name": "alarm_30d", "desc": "近30天报警数"}, {"name": "contact", "desc": "安全负责人"}],
            deep_link_template="/sub/enterprise/{enterprise_id}", enabled=1, sort_no=3,
        ),
        dict(
            name="驾驶员档案", aliases=["驾驶员信息", "司机信息", "驾驶员档案", "司机档案", "驾驶员是谁", "司机是谁"],
            description="按车牌查询车辆绑定驾驶员信息：姓名、性别、年龄、驾龄",
            method="GET", url="mock://driver_profile?plate={plate}",
            params=[{"name": "plate", "type": "string", "required": True, "source": "plate", "value": "label", "description": "车牌号"}],
            response_fields=[{"name": "driver_name", "desc": "驾驶员姓名"}, {"name": "gender", "desc": "性别"}, {"name": "age", "desc": "年龄"}, {"name": "driving_years", "desc": "驾龄"}, {"name": "plate_no", "desc": "绑定车辆"}, {"name": "enterprise_name", "desc": "所属企业"}],
            deep_link_template="/sub/vehicle/{vehicle_id}", enabled=1, sort_no=4,
        ),
    ]

    faqs = [
        dict(question="什么是两客一危一重？", answer="“两客一危一重”是指长途客车、旅游包车、危化品运输车和重型货车四类重点营运车辆，是道路运输安全监管的重点对象。", aliases=["两客一危一重是什么", "两客一危是什么", "两客一危一重指什么"], sort_no=1),
        dict(question="每千公里平均报警数怎么计算？", answer="千公里报警数 = 报警总数 ÷ 总里程（公里）× 1000，用于横向比较不同地区、车型、企业的安全水平，数值越低说明驾驶行为越规范。", aliases=["千公里报警数怎么算", "千公里报警数口径"], sort_no=2),
        dict(question="处理率和处置率有什么区别？", answer="处理率 = 已处理报警数 ÷ 报警总数，衡量警情被处理的占比；处置率 =（已处理 + 已忽略 + 误报）÷ 报警总数，衡量警情是否完成闭环。", aliases=["处理率口径", "处置率口径"], sort_no=3),
    ]

    routing = {
        "thresholds": {"route": 0.72, "clarify": 0.40},
        "weights": {"alias": 1.0, "rule": 1.0, "example": 0.75, "faq": 0.9, "llm": 1.0},
        "use_llm_when_low_confidence": True,
        "llm_insight": False,
        "path_priority": ["api", "faq", "metric", "example", "llm_sql"],
        "base_aliases": {"fact_alarm": "a", "fact_vehicle_monthly": "m"},
        "time_columns": {
            "fact_alarm": {"column": "a.alarm_time", "type": "datetime"},
            "fact_vehicle_monthly": {"column": "m.stat_month", "type": "month"},
        },
        "default_metric": "报警总数",
        "default_top_n": {"企业": 10},
        "detail_order_by": "a.alarm_time DESC",
        "detail_columns": [
            {"column_ref": "a.alarm_id", "label": "报警编号"},
            {"column_ref": "r.region_name", "label": "地市"},
            {"column_ref": "e.enterprise_name", "label": "企业"},
            {"column_ref": "v.plate_no", "label": "车牌号"},
            {"column_ref": "v.vehicle_type", "label": "车型"},
            {"column_ref": "d.driver_name", "label": "驾驶员"},
            {"column_ref": "a.alarm_type", "label": "报警类型"},
            {"column_ref": "a.alarm_level", "label": "报警等级"},
            {"column_ref": "a.alarm_time", "label": "报警时间"},
            {"column_ref": "a.speed", "label": "车速"},
            {"column_ref": "a.status", "label": "处理状态"},
        ],
        "rules": [
            {"id": "R-API-REALTIME", "name": "实时定位类问题优先走业务 API", "when_keywords": ["实时", "定位", "在哪里", "在哪", "当前位置"], "when_path": "api", "priority": 20, "enabled": True, "note": "涉及实时数据，语义层与数据库里没有，直接路由到业务系统接口"},
            {"id": "R-DETAIL-SQL", "name": "明细清单类问题优先走受控 SQL", "when_keywords": ["明细", "列表", "列出", "清单"], "when_path": "sql", "priority": 10, "enabled": True, "note": "明细类问题返回记录列表，不走指标聚合"},
        ],
        "home_title": "问数据、查业务、找知识",
        "home_subtitle": "一个入口，同时检索指标、企业车辆、业务接口、知识文档和功能入口；支持多轮追问、复合问题与归因分析。",
        "home_hint": "输入问题、企业/车辆名称、业务知识或功能名称，例如：2026年各市的报警总数 / 西安长安客运 / 哪里看大屏",
        "home_examples": [
            {"q": "2026年各市的报警总数", "tag": "指标 · 分组"},
            {"q": "2026年处理率最高的5个企业", "tag": "排名 TopN"},
            {"q": "2026年各报警类型的占比", "tag": "占比构成"},
            {"q": "陕A00001现在在哪里？", "tag": "业务 API · 深链"},
            {"q": "西安长安客运有限公司", "tag": "实体检索 · 企业"},
            {"q": "两客一危", "tag": "综合搜索 · 知识 + 指标"},
            {"q": "查一下陕A00001现在在哪，顺便看看它今年的报警数", "tag": "复合问题"},
            {"q": "为什么2026年报警总数下降？", "tag": "归因分析"},
            {"q": "哪里看监管大屏？", "tag": "功能导航"},
        ],
        "entities": [
            {
                "name": "企业", "table": "dim_enterprise", "id_column": "enterprise_id", "label_column": "enterprise_name",
                "param_key": "enterprise", "pronouns": ["这个企业", "该公司", "这家企业", "这家公司"],
                "search_columns": ["enterprise_name", "short_name"], "filter_column_ref": "e.enterprise_name",
                "detail_route": "/sub/enterprise/{id}", "description": "运输企业档案：行业类型、信用等级、风险等级与所属地市",
                "display_columns": [
                    {"column": "short_name", "label": "简称"},
                    {"column": "industry_type", "label": "行业类型"},
                    {"column": "credit_level", "label": "信用等级"},
                    {"column": "risk_level", "label": "风险等级"},
                ],
                "lookups": [{"column": "region_id", "label": "所属地市", "table": "dim_region", "key": "region_id", "value": "region_name"}],
            },
            {
                "name": "车辆", "table": "dim_vehicle", "id_column": "vehicle_id", "label_column": "plate_no",
                "param_key": "plate", "pronouns": ["这辆车", "该车"], "followup_question": "它现在在哪里？",
                "pattern": "^[京津沪渝冀豫云辽黑湘皖鲁新苏浙赣鄂桂甘晋蒙陕吉闽贵粤青藏川宁琼][A-Za-z][A-Za-z0-9]{4,6}$",
                "search_columns": ["plate_no"], "filter_column_ref": "v.plate_no",
                "detail_route": "/sub/vehicle/{id}", "description": "重点营运车辆档案：车型、品牌、所属企业与终端状态",
                "display_columns": [
                    {"column": "vehicle_type", "label": "车辆类型"},
                    {"column": "brand", "label": "品牌"},
                    {"column": "online_status", "label": "终端状态"},
                    {"column": "install_date", "label": "安装日期"},
                ],
                "lookups": [
                    {"column": "enterprise_id", "label": "所属企业", "table": "dim_enterprise", "key": "enterprise_id", "value": "enterprise_name"},
                    {"column": "region_id", "label": "所属地市", "table": "dim_region", "key": "region_id", "value": "region_name"},
                ],
            },
        ],
        "knowledge": [
            {"id": "k1", "title": "「两客一危一重」的定义与监管范围", "content": "「两客一危一重」是指长途客车、旅游包车、危化品运输车和重型货车四类重点营运车辆。陕西省对四类车辆实施动态监控、报警处置和企业分级分类监管，重点考核报警处理率、千公里报警数、终端在线率等指标。", "tags": ["两客一危", "两客一危一重", "定义", "监管范围"], "source": "政策口径"},
            {"id": "k2", "title": "报警分级与处置时限", "content": "报警分为一级（严重）、二级（较重）、三级（一般）。一级报警（如疲劳驾驶、超速、夜间禁行）要求企业 30 分钟内响应、24 小时内处理闭环；二级报警要求 2 小时内响应；三级报警按日清零。处理率 = 已处理报警数 ÷ 报警总数。", "tags": ["报警等级", "一级报警", "处置时限", "处理率"], "source": "监管规范"},
            {"id": "k3", "title": "千公里报警数口径", "content": "千公里报警数 = 报警总数 ÷ 总里程（公里）× 1000，用于横向比较不同地区、车型、企业的安全水平，数值越低说明驾驶行为越规范。", "tags": ["千公里报警数", "口径", "考核"], "source": "指标口径"},
            {"id": "k4", "title": "处理率、处置率、误报率的区别", "content": "处理率 = 已处理 ÷ 报警总数；处置率 =（已处理 + 已忽略 + 误报）÷ 报警总数；误报率 = 误报 ÷ 报警总数。处理率衡量警情被处理的占比，处置率衡量是否完成闭环。", "tags": ["处理率", "处置率", "误报率", "口径"], "source": "指标口径"},
            {"id": "k5", "title": "高风险企业与高风险车辆判定", "content": "高风险企业按近 30 天报警总量、一级报警占比、处理率、终端在线率综合评定；高风险车辆按月度风险评分 ≥ 80 分判定。高风险企业和高风险车辆是监管重点，建议提高检查频次。", "tags": ["高风险企业", "高风险车辆", "风险评分", "判定规则"], "source": "监管规范"},
            {"id": "k6", "title": "终端在线率与动态监控考核", "content": "终端在线率 = 在线车辆数 ÷ 在管车辆数（或按在线时长占比计算）。陕西省要求重点营运车辆终端在线率不低于 90%，离线超过 24 小时需企业说明原因并整改。", "tags": ["在线率", "终端在线", "动态监控", "考核"], "source": "监管规范"},
            {"id": "k7", "title": "演示数据范围与截至日", "content": "本演示库为合成数据，覆盖陕西省 10 个地市、60 家运输企业、1,500 辆重点营运车辆、1,500 名驾驶员，时间范围 2025-01 至 2026-11，数据截至 2026-11-30。", "tags": ["数据范围", "数据截至", "演示数据"], "source": "演示说明"},
        ],
        "modules": [
            {"name": "监管大屏", "route": "/dashboard", "keywords": ["大屏", "看板", "态势", "总览", "驾驶舱"], "description": "陕西省「两客一危一重」安全监测运行态势大屏"},
            {"name": "智能搜索", "route": "/chat", "keywords": ["搜索", "问数", "对话", "问答"], "description": "对话式搜索与问数工作台"},
            {"name": "管理后台", "route": "/admin", "keywords": ["后台", "管理", "配置", "指标配置", "维度配置"], "description": "业务配置包、指标、维度、术语、路由、角色与评测管理"},
            {"name": "效果评测", "route": "/admin/eval", "keywords": ["评测", "准确率", "基准", "测试"], "description": "35 题闭卷基准，执行准确率与路由准确率"},
            {"name": "审计与缺口", "route": "/admin/logs", "keywords": ["审计", "日志", "缺口", "反馈"], "description": "问数审计日志、能力缺口与用户反馈"},
            {"name": "方案架构", "route": "/arch", "keywords": ["架构", "方案", "设计", "原理"], "description": "总体架构、核心链路与配置包说明"},
        ],
        "actions": [
            {
                "name": "notify_enterprise", "title": "发送企业预警通知", "risk": "medium", "approval_required": True,
                "description": "向指定运输企业发送安全预警通知（写操作，需管理员审批后执行，可回滚审计）",
                "roles": ["province", "admin"], "handler": "mock://notify_enterprise",
                "params": [
                    {"name": "enterprise", "type": "string", "required": True, "desc": "企业名称"},
                    {"name": "message", "type": "string", "required": True, "max_length": 500, "desc": "通知内容"},
                ],
            },
            {
                "name": "create_followup_task", "title": "创建督办工单", "risk": "high", "approval_required": True,
                "description": "为高风险企业创建督办工单（高风险写操作，仅管理员可申请与审批）",
                "roles": ["admin"], "handler": "mock://create_followup_task",
                "params": [
                    {"name": "enterprise", "type": "string", "required": True, "desc": "企业名称"},
                    {"name": "title", "type": "string", "required": True, "max_length": 200, "desc": "工单标题"},
                    {"name": "due_date", "type": "string", "required": False, "desc": "截止日期"},
                ],
            },
        ],
        "diagnose_dimensions": ["报警类型", "地市", "报警等级", "车辆类型"],
    }

    enterprise_role_ent = ent_names[0] if ent_names else "西安市长安客运有限公司"
    roles = [
        dict(id="province", name="省厅监管员", description="可查看全省数据", row_rules=[], col_rules=[], sort_no=1),
        dict(id="city", name="地市监管员（西安市）", description="仅可见西安市数据（行级权限示例）", row_rules=[{"column_ref": "r.region_name", "value": "西安市", "label": "西安市"}], col_rules=[], sort_no=2),
        dict(id="enterprise", name="企业安全员（示例企业）", description="仅可见本企业数据，车牌号脱敏（行级 + 列级权限示例）", row_rules=[{"column_ref": "e.enterprise_name", "value": enterprise_role_ent, "label": enterprise_role_ent}], col_rules=[{"column": "plate_no", "action": "mask", "label": "车牌号脱敏"}], sort_no=3),
        dict(id="admin", name="系统管理员", description="全量数据与后台管理权限", row_rules=[], col_rules=[], sort_no=4),
    ]

    return {
        "meta": {"name": "陕西省两客一危一重安全监测", "version": "1.0.0", "description": "面向道路运输安全监管的演示配置包：6 张表、24 个指标、15 个维度、7 条术语规则、4 个业务 API、3 条知识问答"},
        "metrics": metrics, "dimensions": dimensions, "joins": joins, "terms": terms,
        "tables": tables, "columns": [dict(table_name=t, column_name=c, description=d, aliases=a) for t, c, d, a in columns],
        "examples": examples, "apis": apis, "faqs": faqs, "routing": routing, "roles": roles,
    }
