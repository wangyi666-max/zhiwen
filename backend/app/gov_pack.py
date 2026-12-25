"""Fourth built-in business pack: 12345 government hotline operations."""
from __future__ import annotations

import sqlite3

from .seed_gov import CATEGORIES, CHANNELS, DEPARTMENTS, DISTRICTS, STATUSES, URGENCIES


def build_gov_pack(conn: sqlite3.Connection | None = None) -> dict:
    district_names = [d[1] for d in DISTRICTS]
    district_types = sorted({d[3] for d in DISTRICTS})
    dept_names = [p[1] for p in DEPARTMENTS]
    dept_categories = sorted({p[2] for p in DEPARTMENTS})

    metrics = [
        dict(name="工单数", aliases=["工单数", "工单量", "工单总数", "诉求量", "来电量"], description="12345 热线工单总数", expression="COUNT(t.ticket_id)", base_table="fact_ticket", format="integer", unit="单", sort_no=1),
        dict(name="已办结工单数", aliases=["已办结工单数", "办结工单数", "办结量"], description="状态为已办结的工单数", expression="SUM(CASE WHEN t.status = '已办结' THEN 1 ELSE 0 END)", base_table="fact_ticket", format="integer", unit="单", sort_no=2),
        dict(name="按时办结率", aliases=["按时办结率", "按期办结率", "办结率"], description="按期办结工单占已办结工单的比例", expression="ROUND(SUM(CASE WHEN t.status = '已办结' AND t.is_overdue = 0 THEN 1.0 ELSE 0 END) / NULLIF(SUM(CASE WHEN t.status = '已办结' THEN 1 ELSE 0 END), 0) * 100, 2)", base_table="fact_ticket", format="percent", unit="%", sort_no=3),
        dict(name="平均办理时长", aliases=["平均办理时长", "平均处理时长", "办理时长"], description="已办结工单的平均办理时长（小时）", expression="ROUND(AVG(CASE WHEN t.status = '已办结' THEN t.handle_hours END), 2)", base_table="fact_ticket", format="number", unit="小时", sort_no=4),
        dict(name="满意度", aliases=["满意度", "群众满意度", "满意率"], description="已办结工单满意度（1-5 分折算为百分制）", expression="ROUND(AVG(CASE WHEN t.status = '已办结' THEN t.satisfaction END) * 20, 2)", base_table="fact_ticket", format="percent", unit="%", sort_no=5),
        dict(name="逾期工单数", aliases=["逾期工单数", "超期工单数", "逾期数"], description="超过办理时限的工单数", expression="SUM(CASE WHEN t.is_overdue = 1 THEN 1 ELSE 0 END)", base_table="fact_ticket", format="integer", unit="单", sort_no=6),
        dict(name="重复投诉数", aliases=["重复投诉数", "重复工单数", "重复投诉"], description="重复投诉工单数", expression="SUM(CASE WHEN t.is_repeat = 1 THEN 1 ELSE 0 END)", base_table="fact_ticket", format="integer", unit="单", sort_no=7),
        dict(name="紧急工单数", aliases=["紧急工单数", "紧急工单", "加急工单数"], description="紧急或特急工单数", expression="SUM(CASE WHEN t.urgency IN ('紧急', '特急') THEN 1 ELSE 0 END)", base_table="fact_ticket", format="integer", unit="单", sort_no=8),
        dict(name="办理中工单数", aliases=["办理中工单数", "在办工单数", "办理中"], description="状态为办理中的工单数", expression="SUM(CASE WHEN t.status = '办理中' THEN 1 ELSE 0 END)", base_table="fact_ticket", format="integer", unit="单", sort_no=9),
        dict(name="按期办结工单数", aliases=["按期办结工单数", "按时办结工单数"], description="按期办结的工单数", expression="SUM(CASE WHEN t.status = '已办结' AND t.is_overdue = 0 THEN 1 ELSE 0 END)", base_table="fact_ticket", format="integer", unit="单", sort_no=10),
        dict(name="特急工单数", aliases=["特急工单数", "特急工单"], description="紧急程度为特急的工单数", expression="SUM(CASE WHEN t.urgency = '特急' THEN 1 ELSE 0 END)", base_table="fact_ticket", format="integer", unit="单", sort_no=11),
        dict(name="承办部门数", aliases=["承办部门数", "部门数", "涉及部门数"], description="有工单的承办部门数", expression="COUNT(DISTINCT t.dept_id)", base_table="fact_ticket", format="integer", unit="个", sort_no=12),
    ]

    dimensions = [
        dict(name="区县", aliases=["区县", "区", "县", "区域", "区县名称"], column_ref="d.district_name", kind="entity", values=district_names, value_aliases={"雁塔": "雁塔区", "碑林": "碑林区", "莲湖": "莲湖区", "未央": "未央区", "长安": "长安区", "高新": "高新区", "经开": "经开区", "曲江": "曲江新区", "浐灞": "浐灞生态区", "港务区": "国际港务区"}, description="区县名称", sort_no=1),
        dict(name="承办部门", aliases=["承办部门", "部门", "办理部门", "责任部门"], column_ref="p.dept_name", kind="entity", values=dept_names, value_aliases={"交通局": "市交通局", "市场监管局": "市市场监管局", "住建局": "市住建局", "教育局": "市教育局", "卫健委": "市卫健委", "城管局": "市城管局", "人社局": "市人社局", "生态环境局": "市生态环境局", "公安局": "市公安局", "水务局": "市水务局"}, description="承办部门名称", sort_no=2),
        dict(name="部门类别", aliases=["部门类别", "部门类型"], column_ref="p.category", kind="category", values=dept_categories, value_aliases={}, description="承办部门业务类别", sort_no=3),
        dict(name="工单类型", aliases=["工单类型", "诉求类型", "问题类型", "类别"], column_ref="t.category", kind="category", values=CATEGORIES, value_aliases={}, description="工单诉求类型", sort_no=4),
        dict(name="渠道", aliases=["渠道", "来源渠道", "诉求渠道"], column_ref="t.channel", kind="category", values=CHANNELS, value_aliases={}, description="电话/微信/APP/网站/现场", sort_no=5),
        dict(name="紧急程度", aliases=["紧急程度", "紧急级别", "优先级"], column_ref="t.urgency", kind="category", values=URGENCIES, value_aliases={}, description="一般/紧急/特急", sort_no=6),
        dict(name="工单状态", aliases=["工单状态", "办理状态", "状态"], column_ref="t.status", kind="category", values=STATUSES, value_aliases={}, description="已办结/办理中/已退回", sort_no=7),
        dict(name="区县类型", aliases=["区县类型", "区域类型"], column_ref="d.area_type", kind="category", values=district_types, value_aliases={}, description="城区/郊区/开发区/新区", sort_no=8),
    ]

    joins = [
        dict(alias="d", table_name="dim_district", join_type="LEFT JOIN", on_clause="d.district_id = {base}.district_id", base_tables=["fact_ticket"], sort_no=1),
        dict(alias="p", table_name="dim_department", join_type="LEFT JOIN", on_clause="p.dept_id = {base}.dept_id", base_tables=["fact_ticket"], sort_no=2),
    ]

    terms = [
        dict(name="紧急工单", aliases=["紧急工单", "加急工单"], description="紧急程度为紧急或特急的工单", apply_kind="filter", apply_value="t.urgency IN ('紧急', '特急')", sort_no=1),
        dict(name="特急工单", aliases=["特急工单"], description="紧急程度为特急的工单", apply_kind="filter", apply_value="t.urgency = '特急'", sort_no=2),
        dict(name="逾期工单", aliases=["逾期工单", "超期工单"], description="超过办理时限的工单", apply_kind="filter", apply_value="t.is_overdue = 1", sort_no=3),
        dict(name="重复投诉", aliases=["重复投诉", "重复工单"], description="重复投诉的工单", apply_kind="filter", apply_value="t.is_repeat = 1", sort_no=4),
        dict(name="已办结", aliases=["已办结", "已办结工单"], description="状态为已办结的工单", apply_kind="filter", apply_value="t.status = '已办结'", sort_no=5),
        dict(name="办理中", aliases=["办理中", "在办工单"], description="状态为办理中的工单", apply_kind="filter", apply_value="t.status = '办理中'", sort_no=6),
    ]

    examples = [
        dict(question="2026年各区县的工单数", sql="SELECT d.district_name AS \"区县\", COUNT(t.ticket_id) AS \"工单数\" FROM fact_ticket t LEFT JOIN dim_district d ON d.district_id = t.district_id WHERE t.created_date >= '2026-01-01' AND t.created_date < '2027-01-01' GROUP BY 1 ORDER BY 2 DESC", path="sql", verified=True, source="manual"),
        dict(question="2026年各承办部门的工单数", sql="SELECT p.dept_name AS \"承办部门\", COUNT(t.ticket_id) AS \"工单数\" FROM fact_ticket t LEFT JOIN dim_department p ON p.dept_id = t.dept_id WHERE t.created_date >= '2026-01-01' AND t.created_date < '2027-01-01' GROUP BY 1 ORDER BY 2 DESC", path="sql", verified=True, source="manual"),
        dict(question="2026年各工单类型的工单数", sql="SELECT t.category AS \"工单类型\", COUNT(t.ticket_id) AS \"工单数\" FROM fact_ticket t WHERE t.created_date >= '2026-01-01' AND t.created_date < '2027-01-01' GROUP BY 1 ORDER BY 2 DESC", path="sql", verified=True, source="manual"),
        dict(question="2026年满意度最高的5个部门", sql="SELECT p.dept_name AS \"承办部门\", ROUND(AVG(CASE WHEN t.status = '已办结' THEN t.satisfaction END) * 20, 2) AS \"满意度\" FROM fact_ticket t LEFT JOIN dim_department p ON p.dept_id = t.dept_id WHERE t.created_date >= '2026-01-01' AND t.created_date < '2027-01-01' GROUP BY 1 ORDER BY 2 DESC LIMIT 5", path="sql", verified=True, source="manual"),
        dict(question="按月统计2026年工单数", sql="SELECT substr(t.created_date, 1, 7) AS \"月份\", COUNT(t.ticket_id) AS \"工单数\" FROM fact_ticket t WHERE t.created_date >= '2026-01-01' AND t.created_date < '2027-01-01' GROUP BY 1 ORDER BY 1", path="sql", verified=True, source="manual"),
        dict(question="2026年各渠道的工单数", sql="SELECT t.channel AS \"渠道\", COUNT(t.ticket_id) AS \"工单数\" FROM fact_ticket t WHERE t.created_date >= '2026-01-01' AND t.created_date < '2027-01-01' GROUP BY 1 ORDER BY 2 DESC", path="sql", verified=True, source="manual"),
    ]

    apis = [
        dict(
            name="工单进度查询", aliases=["工单进度", "进度查询", "处理到哪", "办到哪", "到哪了", "工单状态", "进度"], description="按工单号查询当前办理状态、承办部门与办理时长",
            method="GET", url="mock://ticket_status?ticket_no={ticket_no}",
            params=[{"name": "ticket_no", "type": "string", "required": True, "source": "ticket_no", "value": "label", "description": "工单号，如 T20260001"}],
            response_fields=[
                {"name": "ticket_id", "desc": "工单号"}, {"name": "status", "desc": "办理状态"},
                {"name": "dept_name", "desc": "承办部门"}, {"name": "district_name", "desc": "区县"},
                {"name": "category", "desc": "工单类型"}, {"name": "urgency", "desc": "紧急程度"},
                {"name": "created_date", "desc": "受理时间"}, {"name": "handle_hours", "desc": "办理时长(小时)"},
                {"name": "satisfaction", "desc": "满意度(1-5)"},
            ],
            deep_link_template="", enabled=True, sort_no=1,
        ),
        dict(
            name="部门值班信息", aliases=["部门值班", "值班信息", "值班电话", "今日工单"], description="查询承办部门值班电话、值班人员与今日在办工单",
            method="GET", url="mock://dept_duty?dept={dept}",
            params=[{"name": "dept", "type": "string", "required": True, "source": "dept", "value": "label", "description": "承办部门名称，如 市交通局"}],
            response_fields=[
                {"name": "dept_name", "desc": "承办部门"}, {"name": "category", "desc": "部门类别"},
                {"name": "contact", "desc": "值班电话"}, {"name": "on_duty_person", "desc": "值班人员"},
                {"name": "today_open_tickets", "desc": "今日在办工单数"},
            ],
            deep_link_template="", enabled=True, sort_no=2,
        ),
    ]

    faqs = [
        dict(question="什么是按时办结率？", answer="按时办结率 = 按期办结的工单数 ÷ 已办结工单数 × 100%。其中「按期」指办理时长未超过该工单紧急程度对应的办理时限。", aliases=["按时办结率怎么算", "按时办结率口径", "按期办结率怎么算"], sort_no=1),
        dict(question="满意度怎么计算？", answer="满意度按已办结工单的 1–5 分评价折算为百分制：满意度 = 已办结工单平均分 × 20，满分为 100%。", aliases=["满意度口径", "满意度怎么算", "满意率怎么计算"], sort_no=2),
        dict(question="逾期工单怎么定义？", answer="逾期工单指已办结但实际办理时长超过办理时限的工单；一般工单时限 72 小时、紧急 24 小时、特急 8 小时。", aliases=["逾期工单定义", "什么是逾期工单", "超期工单怎么定义"], sort_no=3),
    ]

    routing = {
        "thresholds": {"route": 0.72, "clarify": 0.40},
        "weights": {"alias": 1.0, "rule": 1.0, "example": 0.75, "faq": 0.9, "llm": 1.0},
        "use_llm_when_low_confidence": True,
        "llm_insight": False,
        "path_priority": ["api", "faq", "metric", "example", "llm_sql"],
        "base_aliases": {"fact_ticket": "t"},
        "time_columns": {"fact_ticket": {"column": "t.created_date", "type": "datetime"}},
        "default_metric": "工单数",
        "default_top_n": {},
        "detail_order_by": "t.created_date DESC",
        "detail_columns": [
            {"column_ref": "t.ticket_id", "label": "工单号"}, {"column_ref": "t.created_date", "label": "受理时间"},
            {"column_ref": "d.district_name", "label": "区县"}, {"column_ref": "p.dept_name", "label": "承办部门"},
            {"column_ref": "t.category", "label": "工单类型"}, {"column_ref": "t.channel", "label": "渠道"},
            {"column_ref": "t.urgency", "label": "紧急程度"}, {"column_ref": "t.status", "label": "状态"},
            {"column_ref": "t.handle_hours", "label": "办理时长"}, {"column_ref": "t.satisfaction", "label": "满意度"},
        ],
        "rules": [
            {"id": "R-API-PROGRESS", "name": "工单进度类问题优先走业务 API", "when_keywords": ["进度", "处理到哪", "办到哪", "到哪了", "工单状态"], "when_path": "api", "priority": 20, "enabled": True, "note": "工单实时进度不在分析库里，直接路由到工单进度接口"},
            {"id": "R-API-DUTY", "name": "部门值班类问题优先走业务 API", "when_keywords": ["值班", "值班电话", "值班信息"], "when_path": "api", "priority": 20, "enabled": True, "note": "值班信息来自部门值班接口"},
        ],
        "home_title": "政务服务热线问数",
        "home_subtitle": "同一个引擎，换一个业务配置包就是 12345 政务服务热线分析：指标、区县、部门、工单、接口、知识全部来自配置，引擎代码不改一行。",
        "home_hint": "试试：2026年各区县的工单数 / 2026年按时办结率 / 查一下工单 T20260001 的进度 / 什么是按时办结率",
        "home_examples": [
            {"q": "2026年各区县的工单数", "tag": "指标 · 分组"},
            {"q": "2026年各承办部门的工单数", "tag": "部门 · 分组"},
            {"q": "2026年满意度最高的5个部门", "tag": "排名 TopN"},
            {"q": "2026年按时办结率", "tag": "指标 · 比率"},
            {"q": "按月统计2026年工单数", "tag": "趋势"},
            {"q": "2026年各工单类型的工单数", "tag": "诉求类型"},
            {"q": "雁塔区", "tag": "实体检索 · 区县"},
            {"q": "查一下工单 T20260001 的进度", "tag": "业务 API"},
            {"q": "什么是按时办结率？", "tag": "知识问答"},
            {"q": "分析2026年工单数变化原因", "tag": "归因分析"},
        ],
        "entities": [
            {
                "name": "区县", "table": "dim_district", "id_column": "district_id", "label_column": "district_name",
                "param_key": "district", "pronouns": ["这个区县", "该区县", "这个区"],
                "search_columns": ["district_name", "area_type"], "filter_column_ref": "d.district_name",
                "detail_route": "", "description": "区县档案：人口、区域类型",
                "display_columns": [{"column": "population", "label": "常住人口(万)"}, {"column": "area_type", "label": "区域类型"}],
                "lookups": [],
            },
            {
                "name": "承办部门", "table": "dim_department", "id_column": "dept_id", "label_column": "dept_name",
                "param_key": "dept", "pronouns": ["这个部门", "该部门"],
                "search_columns": ["dept_name", "category"], "filter_column_ref": "p.dept_name",
                "detail_route": "", "description": "承办部门档案：业务类别、联系电话",
                "display_columns": [{"column": "category", "label": "部门类别"}, {"column": "contact", "label": "联系电话"}],
                "lookups": [],
            },
            {
                "name": "工单", "table": "fact_ticket", "id_column": "ticket_id", "label_column": "ticket_id",
                "param_key": "ticket_no", "pronouns": ["这个工单", "该工单"], "pattern": r"T\d{6,}",
                "search_columns": ["ticket_id"], "filter_column_ref": "t.ticket_id",
                "detail_route": "", "description": "工单进度：状态、类型、紧急程度、受理时间",
                "display_columns": [
                    {"column": "status", "label": "状态"}, {"column": "category", "label": "工单类型"},
                    {"column": "urgency", "label": "紧急程度"}, {"column": "created_date", "label": "受理时间"},
                ],
                "lookups": [],
            },
        ],
        "knowledge": [
            {"id": "gk1", "title": "按时办结率口径", "content": "按时办结率 = 按期办结的工单数 ÷ 已办结工单数 × 100%。一般工单办理时限 72 小时、紧急 24 小时、特急 8 小时；超过时限办结记为逾期。", "tags": ["按时办结率", "口径"], "source": "热线口径"},
            {"id": "gk2", "title": "满意度口径", "content": "满意度按已办结工单的 1–5 分评价折算为百分制：满意度 = 已办结工单平均分 × 20，满分为 100%。", "tags": ["满意度", "口径"], "source": "热线口径"},
            {"id": "gk3", "title": "逾期与重复投诉定义", "content": "逾期工单指已办结但实际办理时长超过办理时限的工单；重复投诉指同一诉求在短期内重复提交的工单（is_repeat = 1）。", "tags": ["逾期工单", "重复投诉", "口径"], "source": "热线口径"},
            {"id": "gk4", "title": "政务服务热线演示数据范围", "content": "本演示库为合成数据，包含 10 个区县、10 个承办部门、约 3,000 条 12345 热线工单，时间范围 2025-01 至 2026-11，数据截至 2026-11-30。", "tags": ["数据范围", "演示数据", "政务服务"], "source": "演示说明"},
        ],
        "modules": [
            {"name": "智能搜索", "route": "/chat", "keywords": ["搜索", "问数", "对话", "问答"], "description": "对话式搜索与问数工作台"},
            {"name": "管理后台", "route": "/admin", "keywords": ["后台", "管理", "配置", "指标配置", "维度配置"], "description": "业务配置包、指标、维度、术语、路由、角色与评测管理"},
            {"name": "效果评测", "route": "/admin/eval", "keywords": ["评测", "准确率", "基准", "测试"], "description": "闭卷基准，执行准确率与路由准确率"},
            {"name": "方案架构", "route": "/arch", "keywords": ["架构", "方案", "设计", "原理"], "description": "总体架构、核心链路与配置包说明"},
        ],
        "diagnose_dimensions": ["工单类型", "区县", "承办部门", "渠道"],
    }

    roles = [
        dict(id="all", name="全部区县", description="可查看全部区县数据", row_rules=[], col_rules=[], sort_no=1),
        dict(id="yanta", name="雁塔区专员", description="仅可见雁塔区数据（行级权限示例）", row_rules=[{"column_ref": "d.district_name", "value": "雁塔区", "label": "雁塔区"}], col_rules=[], sort_no=2),
        dict(id="admin", name="系统管理员", description="全量数据与后台管理权限", row_rules=[], col_rules=[], sort_no=3),
    ]

    return {
        "meta": {"name": "政务服务热线分析（12345）", "version": "1.0.0", "description": "第四个内置业务配置包：10 个区县、10 个承办部门、约 3,000 条热线工单；验证同一引擎服务政务热线场景"},
        "metrics": metrics, "dimensions": dimensions, "joins": joins, "terms": terms,
        "tables": [
            {"table_name": "fact_ticket", "description": "12345 热线工单事实表", "aliases": ["工单", "热线", "诉求"]},
            {"table_name": "dim_district", "description": "区县维度表", "aliases": ["区县"]},
            {"table_name": "dim_department", "description": "承办部门维度表", "aliases": ["部门"]},
        ],
        "columns": [
            {"table_name": "fact_ticket", "column_name": "ticket_id", "description": "工单号", "aliases": ["工单号"]},
            {"table_name": "fact_ticket", "column_name": "created_date", "description": "受理时间", "aliases": ["日期"]},
            {"table_name": "fact_ticket", "column_name": "category", "description": "工单类型", "aliases": ["类型"]},
            {"table_name": "fact_ticket", "column_name": "satisfaction", "description": "满意度(1-5)", "aliases": ["满意度"]},
            {"table_name": "dim_district", "column_name": "district_name", "description": "区县名称", "aliases": ["区县"]},
            {"table_name": "dim_department", "column_name": "dept_name", "description": "承办部门", "aliases": ["部门"]},
        ],
        "examples": examples, "apis": apis, "faqs": faqs, "routing": routing, "roles": roles,
    }
