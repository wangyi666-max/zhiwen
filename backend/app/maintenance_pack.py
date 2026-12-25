"""Third built-in business pack: manufacturing equipment maintenance."""
from __future__ import annotations

import sqlite3

from .seed_maintenance import DEVICES, FAULT_TYPES, STATUSES, WORKSHOPS


def build_maintenance_pack(conn: sqlite3.Connection | None = None) -> dict:
    workshop_names = [w[1] for w in WORKSHOPS]
    cities = sorted({w[2] for w in WORKSHOPS})
    device_names = [d[1] for d in DEVICES]
    device_types = sorted({d[2] for d in DEVICES})
    device_statuses = sorted({d[4] for d in DEVICES})
    manufacturers = sorted({d[6] for d in DEVICES})

    metrics = [
        dict(name="维修工单数", aliases=["维修工单数", "工单数", "维修单数", "维修次数"], description="维修工单总数", expression="COUNT(r.repair_id)", base_table="fact_repair", format="integer", unit="单", sort_no=1),
        dict(name="维修费用", aliases=["维修费用", "维修成本", "维修总费用", "维修花费"], description="维修费用合计（元）", expression="SUM(r.cost)", base_table="fact_repair", format="number", unit="元", sort_no=2),
        dict(name="平均维修时长", aliases=["平均维修时长", "平均维修时间", "单次维修时长"], description="平均每次维修耗时（小时）", expression="ROUND(AVG(r.duration_hours), 2)", base_table="fact_repair", format="number", unit="小时", sort_no=3),
        dict(name="平均停机时长", aliases=["平均停机时长", "平均停机时间", "停机时长"], description="平均每次维修造成的停机时长（小时）", expression="ROUND(AVG(r.downtime_hours), 2)", base_table="fact_repair", format="number", unit="小时", sort_no=4),
        dict(name="维修完成率", aliases=["维修完成率", "工单完成率", "完成率"], description="已完成工单占全部工单的比例", expression="ROUND(SUM(CASE WHEN r.status = '已完成' THEN 1.0 ELSE 0 END) / NULLIF(COUNT(r.repair_id), 0) * 100, 2)", base_table="fact_repair", format="percent", unit="%", sort_no=5),
        dict(name="待处理工单数", aliases=["待处理工单数", "待处理工单", "待处理数"], description="状态为待处理的工单数", expression="SUM(CASE WHEN r.status = '待处理' THEN 1 ELSE 0 END)", base_table="fact_repair", format="integer", unit="单", sort_no=6),
        dict(name="大修费用", aliases=["大修费用", "大修成本"], description="大修工单的费用合计（元）", expression="SUM(CASE WHEN r.repair_type = '大修' THEN r.cost ELSE 0 END)", base_table="fact_repair", format="number", unit="元", sort_no=7),
        dict(name="平均单次维修费用", aliases=["平均单次维修费用", "单次维修费用", "平均维修费用"], description="维修费用 ÷ 维修工单数", expression="ROUND(AVG(r.cost), 2)", base_table="fact_repair", format="decimal", unit="元", sort_no=8),
        dict(name="单台设备维修费用", aliases=["单台设备维修费用", "设备平均维修费用", "台均维修费用"], description="维修费用 ÷ 有维修记录的设备数", expression="ROUND(SUM(r.cost) * 1.0 / NULLIF(COUNT(DISTINCT r.device_id), 0), 2)", base_table="fact_repair", format="decimal", unit="元", sort_no=9),
        dict(name="故障设备数", aliases=["故障设备数", "维修设备数", "涉及设备数"], description="有大修或小修记录的设备数", expression="COUNT(DISTINCT CASE WHEN r.repair_type IN ('大修', '小修') THEN r.device_id END)", base_table="fact_repair", format="integer", unit="台", sort_no=10),
        dict(name="保养工单数", aliases=["保养工单数", "保养次数", "保养数"], description="保养类工单数", expression="SUM(CASE WHEN r.repair_type = '保养' THEN 1 ELSE 0 END)", base_table="fact_repair", format="integer", unit="单", sort_no=11),
        dict(name="设备总数", aliases=["设备总数", "设备数量", "在册设备数"], description="有维修记录的设备数", expression="COUNT(DISTINCT d.device_id)", base_table="fact_repair", format="integer", unit="台", sort_no=12),
    ]

    dimensions = [
        dict(name="车间", aliases=["车间", "车间名称"], column_ref="w.workshop_name", kind="entity", values=workshop_names, value_aliases={"一车间": "一号车间", "二车间": "二号车间", "三车间": "三号车间", "四车间": "四号车间"}, description="车间名称", sort_no=1),
        dict(name="城市", aliases=["城市", "地市", "地区"], column_ref="w.city", kind="category", values=cities, value_aliases={"西安市": "西安", "宝鸡市": "宝鸡", "咸阳市": "咸阳", "渭南市": "渭南"}, description="车间所在城市", sort_no=2),
        dict(name="设备类型", aliases=["设备类型", "设备类别", "机型"], column_ref="d.device_type", kind="category", values=device_types, value_aliases={}, description="设备类型", sort_no=3),
        dict(name="设备", aliases=["设备", "设备名称", "机台"], column_ref="d.device_name", kind="entity", values=device_names, value_aliases={}, description="设备名称", sort_no=4),
        dict(name="维修类型", aliases=["维修类型", "维修类别", "工单类型"], column_ref="r.repair_type", kind="category", values=["大修", "小修", "保养"], value_aliases={}, description="大修/小修/保养", sort_no=5),
        dict(name="故障类型", aliases=["故障类型", "故障类别", "故障原因"], column_ref="r.fault_type", kind="category", values=FAULT_TYPES, value_aliases={}, description="故障类型", sort_no=6),
        dict(name="工单状态", aliases=["工单状态", "维修状态", "处理状态"], column_ref="r.status", kind="category", values=STATUSES, value_aliases={}, description="已完成/待处理/进行中", sort_no=7),
        dict(name="设备状态", aliases=["设备状态", "运行状态"], column_ref="d.status", kind="category", values=device_statuses, value_aliases={}, description="运行/停机/检修", sort_no=8),
    ]

    joins = [
        dict(alias="d", table_name="dim_device", join_type="LEFT JOIN", on_clause="d.device_id = {base}.device_id", base_tables=["fact_repair"], sort_no=1),
        dict(alias="w", table_name="dim_workshop", join_type="LEFT JOIN", on_clause="w.workshop_id = {base}.workshop_id", base_tables=["fact_repair"], sort_no=2),
    ]

    terms = [
        dict(name="大修", aliases=["大修", "大修工单"], description="维修类型为大修的工单", apply_kind="filter", apply_value="r.repair_type = '大修'", sort_no=1),
        dict(name="小修", aliases=["小修", "小修工单"], description="维修类型为小修的工单", apply_kind="filter", apply_value="r.repair_type = '小修'", sort_no=2),
        dict(name="保养", aliases=["保养", "保养工单", "维护保养"], description="维修类型为保养的工单", apply_kind="filter", apply_value="r.repair_type = '保养'", sort_no=3),
        dict(name="待处理", aliases=["待处理", "待处理工单"], description="状态为待处理的工单", apply_kind="filter", apply_value="r.status = '待处理'", sort_no=4),
        dict(name="已完成", aliases=["已完成", "已完成工单"], description="状态为已完成的工单", apply_kind="filter", apply_value="r.status = '已完成'", sort_no=5),
    ]

    examples = [
        dict(question="2026年各车间的维修费用", sql="SELECT w.workshop_name AS \"车间\", SUM(r.cost) AS \"维修费用\" FROM fact_repair r LEFT JOIN dim_workshop w ON w.workshop_id = r.workshop_id WHERE r.repair_date >= '2026-01-01' AND r.repair_date < '2027-01-01' GROUP BY 1 ORDER BY 2 DESC", path="sql", verified=True, source="manual"),
        dict(question="2026年各设备类型的维修工单数", sql="SELECT d.device_type AS \"设备类型\", COUNT(r.repair_id) AS \"维修工单数\" FROM fact_repair r LEFT JOIN dim_device d ON d.device_id = r.device_id WHERE r.repair_date >= '2026-01-01' AND r.repair_date < '2027-01-01' GROUP BY 1 ORDER BY 2 DESC", path="sql", verified=True, source="manual"),
        dict(question="2026年维修费用最高的5台设备", sql="SELECT d.device_name AS \"设备\", SUM(r.cost) AS \"维修费用\" FROM fact_repair r LEFT JOIN dim_device d ON d.device_id = r.device_id WHERE r.repair_date >= '2026-01-01' AND r.repair_date < '2027-01-01' GROUP BY 1 ORDER BY 2 DESC LIMIT 5", path="sql", verified=True, source="manual"),
        dict(question="按月统计2026年维修费用", sql="SELECT substr(r.repair_date, 1, 7) AS \"月份\", SUM(r.cost) AS \"维修费用\" FROM fact_repair r WHERE r.repair_date >= '2026-01-01' AND r.repair_date < '2027-01-01' GROUP BY 1 ORDER BY 1", path="sql", verified=True, source="manual"),
        dict(question="2026年各故障类型的维修费用", sql="SELECT r.fault_type AS \"故障类型\", SUM(r.cost) AS \"维修费用\" FROM fact_repair r WHERE r.repair_date >= '2026-01-01' AND r.repair_date < '2027-01-01' GROUP BY 1 ORDER BY 2 DESC", path="sql", verified=True, source="manual"),
        dict(question="2026年大修的维修费用", sql="SELECT SUM(r.cost) AS \"维修费用\" FROM fact_repair r WHERE r.repair_date >= '2026-01-01' AND r.repair_date < '2027-01-01' AND r.repair_type = '大修'", path="sql", verified=True, source="manual"),
    ]

    apis = [
        dict(
            name="设备状态", aliases=["设备状态", "运行状态", "现在状态", "状态如何", "设备现在"], description="查询设备当前运行状态、所属车间与未结工单",
            method="GET", url="mock://device_status?device={device}",
            params=[{"name": "device", "type": "string", "required": True, "source": "device", "value": "label", "description": "设备名称，如 冲压机A"}],
            response_fields=[
                {"name": "device_name", "desc": "设备"}, {"name": "device_type", "desc": "设备类型"},
                {"name": "workshop_name", "desc": "所属车间"}, {"name": "status", "desc": "运行状态"},
                {"name": "manufacturer", "desc": "厂商"}, {"name": "install_date", "desc": "安装日期"},
                {"name": "last_repair_date", "desc": "最近维修日期"}, {"name": "open_orders", "desc": "未结工单数"},
            ],
            deep_link_template="", enabled=True, sort_no=1,
        ),
        dict(
            name="设备档案", aliases=["设备档案", "设备信息", "设备资料", "设备详情"], description="查询设备基础档案与 2026 年维修概况",
            method="GET", url="mock://device_profile?device={device}",
            params=[{"name": "device", "type": "string", "required": True, "source": "device", "value": "label", "description": "设备名称，如 冲压机A"}],
            response_fields=[
                {"name": "device_name", "desc": "设备"}, {"name": "device_type", "desc": "设备类型"},
                {"name": "workshop_name", "desc": "所属车间"}, {"name": "city", "desc": "城市"},
                {"name": "status", "desc": "运行状态"}, {"name": "manufacturer", "desc": "厂商"},
                {"name": "install_date", "desc": "安装日期"}, {"name": "repair_count_2026", "desc": "2026年维修次数"},
                {"name": "repair_cost_2026", "desc": "2026年维修费用(元)"},
            ],
            deep_link_template="", enabled=True, sort_no=2,
        ),
    ]

    faqs = [
        dict(question="什么是维修完成率？", answer="维修完成率 = 状态为「已完成」的工单数 ÷ 全部维修工单数 × 100%，用于衡量维修工单的闭环处理情况。", aliases=["维修完成率怎么算", "维修完成率口径", "工单完成率怎么算"], sort_no=1),
        dict(question="平均维修时长怎么算？", answer="平均维修时长 = 全部维修工单的维修时长合计 ÷ 维修工单数，单位为小时；它反映单次维修的平均耗时。", aliases=["平均维修时长口径", "平均维修时长怎么计算"], sort_no=2),
        dict(question="大修和小修怎么区分？", answer="本演示包按维修类型字段区分：大修指设备主要部件或整机修复，费用与耗时较高；小修指局部故障修复；保养指预防性维护。", aliases=["大修小修区别", "维修类型怎么分"], sort_no=3),
    ]

    routing = {
        "thresholds": {"route": 0.72, "clarify": 0.40},
        "weights": {"alias": 1.0, "rule": 1.0, "example": 0.75, "faq": 0.9, "llm": 1.0},
        "use_llm_when_low_confidence": True,
        "llm_insight": False,
        "path_priority": ["api", "faq", "metric", "example", "llm_sql"],
        "base_aliases": {"fact_repair": "r"},
        "time_columns": {"fact_repair": {"column": "r.repair_date", "type": "datetime"}},
        "default_metric": "维修费用",
        "default_top_n": {},
        "detail_order_by": "r.repair_date DESC",
        "detail_columns": [
            {"column_ref": "r.repair_id", "label": "工单号"}, {"column_ref": "r.repair_date", "label": "日期"},
            {"column_ref": "d.device_name", "label": "设备"}, {"column_ref": "w.workshop_name", "label": "车间"},
            {"column_ref": "r.repair_type", "label": "维修类型"}, {"column_ref": "r.fault_type", "label": "故障类型"},
            {"column_ref": "r.cost", "label": "费用"}, {"column_ref": "r.duration_hours", "label": "维修时长"},
            {"column_ref": "r.status", "label": "状态"},
        ],
        "rules": [
            {"id": "R-API-STATUS", "name": "设备状态类问题优先走业务 API", "when_keywords": ["状态", "运行状态", "现在", "当前", "停机", "检修"], "when_path": "api", "priority": 20, "enabled": True, "note": "设备实时状态不在分析库里，直接路由到设备状态接口"},
        ],
        "home_title": "设备维保问数",
        "home_subtitle": "同一个引擎，换一个业务配置包就是制造业设备维保分析：指标、车间、设备、工单、接口、知识全部来自配置，引擎代码不改一行。",
        "home_hint": "试试：2026年各车间的维修费用 / 冲压机A现在状态如何 / 什么是维修完成率 / 查一下冲压机A",
        "home_examples": [
            {"q": "2026年各车间的维修费用", "tag": "指标 · 分组"},
            {"q": "2026年各设备类型的维修工单数", "tag": "设备类型 · 分组"},
            {"q": "2026年维修费用最高的5台设备", "tag": "排名 TopN"},
            {"q": "按月统计2026年维修费用", "tag": "趋势"},
            {"q": "2026年各故障类型的维修费用", "tag": "故障 · 分组"},
            {"q": "冲压机A现在状态如何？", "tag": "业务 API"},
            {"q": "冲压机A", "tag": "实体检索 · 设备"},
            {"q": "分析2026年维修费用变化原因", "tag": "归因分析"},
            {"q": "什么是维修完成率？", "tag": "知识问答"},
            {"q": "查一下冲压机A现在状态如何，顺便看看它今年的维修费用", "tag": "复合问题"},
        ],
        "entities": [
            {
                "name": "设备", "table": "dim_device", "id_column": "device_id", "label_column": "device_name",
                "param_key": "device", "pronouns": ["这个设备", "该设备", "这台设备"],
                "search_columns": ["device_name", "device_type", "manufacturer"], "filter_column_ref": "d.device_name",
                "detail_route": "", "description": "设备档案：类型、车间、状态、厂商",
                "display_columns": [
                    {"column": "device_type", "label": "设备类型"}, {"column": "status", "label": "状态"},
                    {"column": "manufacturer", "label": "厂商"}, {"column": "install_date", "label": "安装日期"},
                ],
                "lookups": [],
            },
            {
                "name": "车间", "table": "dim_workshop", "id_column": "workshop_id", "label_column": "workshop_name",
                "param_key": "workshop", "pronouns": ["这个车间", "该车间"],
                "search_columns": ["workshop_name", "city"], "filter_column_ref": "w.workshop_name",
                "detail_route": "", "description": "车间档案：城市、负责人",
                "display_columns": [{"column": "city", "label": "城市"}, {"column": "manager", "label": "负责人"}],
                "lookups": [],
            },
        ],
        "knowledge": [
            {"id": "mk1", "title": "维修完成率口径", "content": "维修完成率 = 状态为「已完成」的工单数 ÷ 全部维修工单数 × 100%。该指标用于衡量维修工单的闭环处理情况，数值越高说明未结工单越少。", "tags": ["维修完成率", "口径"], "source": "设备口径"},
            {"id": "mk2", "title": "平均维修时长口径", "content": "平均维修时长 = 全部维修工单的维修时长合计 ÷ 维修工单数，单位为小时；平均停机时长 = 全部工单的停机时长合计 ÷ 维修工单数。", "tags": ["平均维修时长", "平均停机时长", "口径"], "source": "设备口径"},
            {"id": "mk3", "title": "大修、小修与保养定义", "content": "大修指设备主要部件或整机修复，费用与耗时较高；小修指局部故障修复；保养指预防性维护。三者通过维修类型字段区分。", "tags": ["大修", "小修", "保养", "口径"], "source": "设备口径"},
            {"id": "mk4", "title": "设备维保演示数据范围", "content": "本演示库为合成数据，包含 4 个车间（西安、宝鸡、咸阳、渭南）、24 台设备、6 类设备、约 1,400 条维修工单，时间范围 2025-01 至 2026-11，数据截至 2026-11-30。", "tags": ["数据范围", "演示数据", "设备维保"], "source": "演示说明"},
        ],
        "modules": [
            {"name": "智能搜索", "route": "/chat", "keywords": ["搜索", "问数", "对话", "问答"], "description": "对话式搜索与问数工作台"},
            {"name": "管理后台", "route": "/admin", "keywords": ["后台", "管理", "配置", "指标配置", "维度配置"], "description": "业务配置包、指标、维度、术语、路由、角色与评测管理"},
            {"name": "效果评测", "route": "/admin/eval", "keywords": ["评测", "准确率", "基准", "测试"], "description": "闭卷基准，执行准确率与路由准确率"},
            {"name": "方案架构", "route": "/arch", "keywords": ["架构", "方案", "设计", "原理"], "description": "总体架构、核心链路与配置包说明"},
        ],
        "diagnose_dimensions": ["维修类型", "车间", "设备类型", "故障类型"],
    }

    roles = [
        dict(id="all", name="全部车间", description="可查看全部车间数据", row_rules=[], col_rules=[], sort_no=1),
        dict(id="workshop1", name="一号车间主任", description="仅可见一号车间数据（行级权限示例）", row_rules=[{"column_ref": "w.workshop_name", "value": "一号车间", "label": "一号车间"}], col_rules=[], sort_no=2),
        dict(id="admin", name="系统管理员", description="全量数据与后台管理权限", row_rules=[], col_rules=[], sort_no=3),
    ]

    return {
        "meta": {"name": "设备维保分析（制造业）", "version": "1.0.0", "description": "第三个内置业务配置包：4 个车间、24 台设备、约 1,400 条维修工单；验证同一引擎服务制造业设备维保场景"},
        "metrics": metrics, "dimensions": dimensions, "joins": joins, "terms": terms,
        "tables": [
            {"table_name": "fact_repair", "description": "维修工单事实表", "aliases": ["维修", "工单", "维修记录"]},
            {"table_name": "dim_device", "description": "设备维度表", "aliases": ["设备", "机台"]},
            {"table_name": "dim_workshop", "description": "车间维度表", "aliases": ["车间"]},
        ],
        "columns": [
            {"table_name": "fact_repair", "column_name": "cost", "description": "维修费用（元）", "aliases": ["费用", "维修费用"]},
            {"table_name": "fact_repair", "column_name": "repair_date", "description": "维修日期", "aliases": ["日期"]},
            {"table_name": "fact_repair", "column_name": "repair_type", "description": "维修类型", "aliases": ["维修类型"]},
            {"table_name": "fact_repair", "column_name": "fault_type", "description": "故障类型", "aliases": ["故障类型"]},
            {"table_name": "dim_device", "column_name": "device_name", "description": "设备名称", "aliases": ["设备"]},
            {"table_name": "dim_workshop", "column_name": "workshop_name", "description": "车间名称", "aliases": ["车间"]},
        ],
        "examples": examples, "apis": apis, "faqs": faqs, "routing": routing, "roles": roles,
    }
