"""Second built-in business pack: retail operations. Same engine, different pack."""
from __future__ import annotations

import sqlite3

from .seed_retail import PRODUCTS, STORES


def build_retail_pack(conn: sqlite3.Connection | None = None) -> dict:
    store_names = [s[1] for s in STORES]
    cities = sorted({s[2] for s in STORES})
    store_types = sorted({s[4] for s in STORES})
    product_names = [p[1] for p in PRODUCTS]
    categories = sorted({p[2] for p in PRODUCTS})
    brands = sorted({p[3] for p in PRODUCTS})

    metrics = [
        dict(name="销售额", aliases=["销售额", "营收", "销售收入", "销售金额", "GMV", "营业额"], description="含税销售额合计（元）", expression="SUM(f.amount)", base_table="fact_sales", format="number", unit="元", sort_no=1),
        dict(name="订单数", aliases=["订单数", "订单量", "单量", "订单总数", "成交单数"], description="去重订单数", expression="COUNT(DISTINCT f.order_id)", base_table="fact_sales", format="integer", unit="单", sort_no=2),
        dict(name="销量", aliases=["销量", "销售数量", "件数", "卖出多少件"], description="销售件数合计", expression="SUM(f.quantity)", base_table="fact_sales", format="integer", unit="件", sort_no=3),
        dict(name="客单价", aliases=["客单价", "平均客单价", "每单金额", "单均消费"], description="销售额 ÷ 订单数", expression="ROUND(SUM(f.amount) * 1.0 / NULLIF(COUNT(DISTINCT f.order_id), 0), 2)", base_table="fact_sales", format="decimal", unit="元", sort_no=4),
        dict(name="毛利额", aliases=["毛利额", "毛利", "毛利润"], description="销售额 - 成本", expression="ROUND(SUM(f.amount - f.cost), 2)", base_table="fact_sales", format="number", unit="元", sort_no=5),
        dict(name="毛利率", aliases=["毛利率", "毛利占比"], description="毛利额 ÷ 销售额 × 100%", expression="ROUND(SUM(f.amount - f.cost) * 100.0 / NULLIF(SUM(f.amount), 0), 2)", base_table="fact_sales", format="percent", unit="%", sort_no=6),
        dict(name="会员销售占比", aliases=["会员销售占比", "会员占比", "会员销售比例"], description="会员订单销售额 ÷ 总销售额 × 100%", expression="ROUND(SUM(CASE WHEN f.member_flag = 1 THEN f.amount ELSE 0 END) * 100.0 / NULLIF(SUM(f.amount), 0), 2)", base_table="fact_sales", format="percent", unit="%", sort_no=7),
        dict(name="促销销售占比", aliases=["促销销售占比", "促销占比", "促销比例"], description="促销订单销售额 ÷ 总销售额 × 100%", expression="ROUND(SUM(CASE WHEN f.promotion = 1 THEN f.amount ELSE 0 END) * 100.0 / NULLIF(SUM(f.amount), 0), 2)", base_table="fact_sales", format="percent", unit="%", sort_no=8),
        dict(name="商品数", aliases=["商品数", "商品数量", "SKU数", "在售商品数"], description="有销售记录的商品数", expression="COUNT(DISTINCT f.product_id)", base_table="fact_sales", format="integer", unit="个", sort_no=9),
        dict(name="门店数", aliases=["门店数", "门店数量", "在营门店数"], description="有销售记录的门店数", expression="COUNT(DISTINCT f.store_id)", base_table="fact_sales", format="integer", unit="家", sort_no=10),
    ]

    dimensions = [
        dict(name="门店", aliases=["门店", "店", "门店名称", "店铺"], column_ref="s.store_name", kind="entity", values=store_names, value_aliases={}, description="门店名称", sort_no=1),
        dict(name="城市", aliases=["城市", "地市", "地区"], column_ref="s.city", kind="category", values=cities, value_aliases={"西安市": "西安", "咸阳市": "咸阳", "宝鸡市": "宝鸡", "渭南市": "渭南", "延安市": "延安"}, description="门店所在城市", sort_no=2),
        dict(name="门店类型", aliases=["门店类型", "店型"], column_ref="s.store_type", kind="category", values=store_types, value_aliases={}, description="旗舰店/标准店/社区店", sort_no=3),
        dict(name="品类", aliases=["品类", "品类名称", "类别", "商品品类"], column_ref="p.category", kind="category", values=categories, value_aliases={}, description="商品品类", sort_no=4),
        dict(name="商品", aliases=["商品", "商品名称", "产品", "单品"], column_ref="p.product_name", kind="entity", values=product_names, value_aliases={}, description="商品名称", sort_no=5),
        dict(name="渠道", aliases=["渠道", "销售渠道", "下单渠道"], column_ref="f.channel", kind="category", values=["到店", "外卖", "小程序"], value_aliases={}, description="到店/外卖/小程序", sort_no=6),
        dict(name="品牌", aliases=["品牌", "商品品牌"], column_ref="p.brand", kind="category", values=brands, value_aliases={}, description="商品品牌", sort_no=7),
    ]

    joins = [
        dict(alias="s", table_name="dim_store", join_type="LEFT JOIN", on_clause="s.store_id = {base}.store_id", base_tables=[], sort_no=1),
        dict(alias="p", table_name="dim_product", join_type="LEFT JOIN", on_clause="p.product_id = {base}.product_id", base_tables=[], sort_no=2),
    ]

    terms = [
        dict(name="大单", aliases=["大单", "大额订单"], description="单笔金额不低于 500 元的订单", apply_kind="filter", apply_value="f.amount >= 500", sort_no=1),
        dict(name="促销商品", aliases=["促销商品", "促销", "打折商品"], description="参与促销活动的订单", apply_kind="filter", apply_value="f.promotion = 1", sort_no=2),
        dict(name="会员", aliases=["会员", "会员订单", "会员消费"], description="会员订单", apply_kind="filter", apply_value="f.member_flag = 1", sort_no=3),
    ]

    examples = [
        dict(question="2026年各品类的销售额", sql="SELECT p.category AS \"品类\", SUM(f.amount) AS \"销售额\" FROM fact_sales f LEFT JOIN dim_product p ON p.product_id = f.product_id WHERE f.sale_date >= '2026-01-01' AND f.sale_date < '2027-01-01' GROUP BY 1 ORDER BY 2 DESC", path="sql", verified=True, source="manual"),
        dict(question="2026年销售额最高的5个门店", sql="SELECT s.store_name AS \"门店\", SUM(f.amount) AS \"销售额\" FROM fact_sales f LEFT JOIN dim_store s ON s.store_id = f.store_id WHERE f.sale_date >= '2026-01-01' AND f.sale_date < '2027-01-01' GROUP BY 1 ORDER BY 2 DESC LIMIT 5", path="sql", verified=True, source="manual"),
        dict(question="2026年各渠道的订单数", sql="SELECT f.channel AS \"渠道\", COUNT(DISTINCT f.order_id) AS \"订单数\" FROM fact_sales f WHERE f.sale_date >= '2026-01-01' AND f.sale_date < '2027-01-01' GROUP BY 1 ORDER BY 2 DESC", path="sql", verified=True, source="manual"),
    ]

    apis = [
        dict(
            name="门店实时客流", aliases=["实时客流", "客流", "排队", "现在多少人", "门店客流"], description="查询门店当前客流、排队人数与今日销售额",
            method="GET", url="mock://store_traffic?store={store}",
            params=[{"name": "store", "type": "string", "required": True, "source": "store", "value": "label", "description": "门店名称，如 钟楼店"}],
            response_fields=[
                {"name": "store_name", "desc": "门店"}, {"name": "city", "desc": "城市"},
                {"name": "current_customers", "desc": "当前客流(人)"}, {"name": "queue_length", "desc": "排队人数"},
                {"name": "today_sales", "desc": "今日销售额(元)"}, {"name": "updated_at", "desc": "更新时间"},
            ],
            deep_link_template="", enabled=True, sort_no=1,
        ),
        dict(
            name="门店档案", aliases=["门店档案", "门店信息", "门店资料", "门店详情"], description="查询门店基础档案与 2026 年经营概况",
            method="GET", url="mock://store_profile?store={store}",
            params=[{"name": "store", "type": "string", "required": True, "source": "store", "value": "label", "description": "门店名称，如 钟楼店"}],
            response_fields=[
                {"name": "store_name", "desc": "门店"}, {"name": "city", "desc": "城市"}, {"name": "area", "desc": "区域"},
                {"name": "store_type", "desc": "门店类型"}, {"name": "open_date", "desc": "开业日期"}, {"name": "manager", "desc": "店长"},
                {"name": "sales_2026", "desc": "2026年销售额(元)"}, {"name": "orders_2026", "desc": "2026年订单数"},
            ],
            deep_link_template="", enabled=True, sort_no=2,
        ),
    ]

    faqs = [
        dict(question="什么是客单价？", answer="客单价 = 销售额 ÷ 订单数，反映平均每笔订单的消费金额。", aliases=["客单价是什么", "客单价怎么算", "客单价口径"], sort_no=1),
        dict(question="会员销售占比怎么算？", answer="会员销售占比 = 会员订单销售额 ÷ 总销售额 × 100%，用于衡量会员消费对整体销售的贡献。", aliases=["会员销售占比口径", "会员占比怎么算"], sort_no=2),
        dict(question="大单是怎么定义的？", answer="本演示包将单笔金额不低于 500 元的订单定义为「大单」，对应术语规则 f.amount >= 500。", aliases=["大单定义", "什么是大单"], sort_no=3),
    ]

    routing = {
        "thresholds": {"route": 0.72, "clarify": 0.40},
        "weights": {"alias": 1.0, "rule": 1.0, "example": 0.75, "faq": 0.9, "llm": 1.0},
        "use_llm_when_low_confidence": True,
        "llm_insight": False,
        "path_priority": ["api", "faq", "metric", "example", "llm_sql"],
        "base_aliases": {"fact_sales": "f"},
        "time_columns": {"fact_sales": {"column": "f.sale_date", "type": "datetime"}},
        "default_metric": "销售额",
        "default_top_n": {},
        "detail_order_by": "f.sale_date DESC",
        "detail_columns": [
            {"column_ref": "f.sale_id", "label": "小票号"}, {"column_ref": "f.sale_date", "label": "日期"},
            {"column_ref": "s.store_name", "label": "门店"}, {"column_ref": "p.product_name", "label": "商品"},
            {"column_ref": "p.category", "label": "品类"}, {"column_ref": "f.channel", "label": "渠道"},
            {"column_ref": "f.quantity", "label": "数量"}, {"column_ref": "f.amount", "label": "金额"},
            {"column_ref": "f.member_flag", "label": "是否会员"}, {"column_ref": "f.promotion", "label": "是否促销"},
        ],
        "rules": [
            {"id": "R-API-TRAFFIC", "name": "实时客流类问题优先走业务 API", "when_keywords": ["实时", "客流", "排队", "现在", "当前"], "when_path": "api", "priority": 20, "enabled": True, "note": "实时客流不在分析库里，直接路由到门店客流接口"},
        ],
        "home_title": "问数据、查业务、找知识",
        "home_subtitle": "同一个引擎，换一个业务配置包就是零售经营分析：指标、门店、商品、接口、知识全部来自配置，引擎代码不改一行。",
        "home_hint": "试试：2026年各品类的销售额 / 钟楼店现在客流多少 / 什么是客单价 / 查一下钟楼店",
        "home_examples": [
            {"q": "2026年各品类的销售额", "tag": "指标 · 分组"},
            {"q": "2026年销售额最高的5个门店", "tag": "排名 TopN"},
            {"q": "2026年各渠道的订单数", "tag": "渠道 · 分组"},
            {"q": "按月看2026年销售额趋势", "tag": "趋势"},
            {"q": "钟楼店现在客流多少？", "tag": "业务 API"},
            {"q": "钟楼店", "tag": "实体检索 · 门店"},
            {"q": "分析2026年销售额变化原因", "tag": "归因分析"},
            {"q": "什么是客单价？", "tag": "知识问答"},
            {"q": "查一下钟楼店现在客流多少，顺便看看它今年的销售额", "tag": "复合问题"},
        ],
        "entities": [
            {
                "name": "门店", "table": "dim_store", "id_column": "store_id", "label_column": "store_name",
                "param_key": "store", "pronouns": ["这个门店", "这家门店"],
                "search_columns": ["store_name", "city"], "filter_column_ref": "s.store_name",
                "detail_route": "", "description": "门店档案：城市、区域、门店类型、店长",
                "display_columns": [
                    {"column": "city", "label": "城市"}, {"column": "area", "label": "区域"},
                    {"column": "store_type", "label": "门店类型"}, {"column": "manager", "label": "店长"},
                    {"column": "open_date", "label": "开业日期"},
                ],
                "lookups": [],
            },
            {
                "name": "商品", "table": "dim_product", "id_column": "product_id", "label_column": "product_name",
                "param_key": "product", "pronouns": ["这个商品", "该商品"],
                "search_columns": ["product_name", "category", "brand"], "filter_column_ref": "p.product_name",
                "detail_route": "", "description": "商品档案：品类、品牌、单价",
                "display_columns": [
                    {"column": "category", "label": "品类"}, {"column": "brand", "label": "品牌"},
                    {"column": "unit_price", "label": "单价(元)"},
                ],
                "lookups": [],
            },
        ],
        "knowledge": [
            {"id": "rk1", "title": "客单价与毛利率口径", "content": "客单价 = 销售额 ÷ 订单数；毛利率 =（销售额 - 成本）÷ 销售额 × 100%。客单价反映平均每单消费，毛利率反映盈利能力，两者结合用于评估门店经营质量。", "tags": ["客单价", "毛利率", "口径"], "source": "经营口径"},
            {"id": "rk2", "title": "会员销售占比口径", "content": "会员销售占比 = 会员订单销售额 ÷ 总销售额 × 100%。会员订单指下单时会员标识为 1 的订单，该指标用于衡量会员运营对整体销售的贡献。", "tags": ["会员销售占比", "会员", "口径"], "source": "经营口径"},
            {"id": "rk3", "title": "大单与促销口径", "content": "大单指单笔金额不低于 500 元的订单；促销订单指参与促销活动的订单（promotion = 1）。促销销售占比 = 促销订单销售额 ÷ 总销售额 × 100%。", "tags": ["大单", "促销", "口径"], "source": "经营口径"},
            {"id": "rk4", "title": "零售演示数据范围", "content": "本演示库为合成数据，包含 12 家门店（西安、咸阳、宝鸡、渭南、延安）、30 个商品、5 个品类、约 3 万条销售明细，时间范围 2025-01 至 2026-11，数据截至 2026-11-30。", "tags": ["数据范围", "演示数据", "零售"], "source": "演示说明"},
        ],
        "modules": [
            {"name": "智能搜索", "route": "/chat", "keywords": ["搜索", "问数", "对话", "问答"], "description": "对话式搜索与问数工作台"},
            {"name": "管理后台", "route": "/admin", "keywords": ["后台", "管理", "配置", "指标配置", "维度配置"], "description": "业务配置包、指标、维度、术语、路由、角色与评测管理"},
            {"name": "效果评测", "route": "/admin/eval", "keywords": ["评测", "准确率", "基准", "测试"], "description": "闭卷基准，执行准确率与路由准确率"},
            {"name": "方案架构", "route": "/arch", "keywords": ["架构", "方案", "设计", "原理"], "description": "总体架构、核心链路与配置包说明"},
        ],
        "diagnose_dimensions": ["品类", "门店", "渠道", "城市"],
    }

    roles = [
        dict(id="hq", name="总部运营", description="可查看全部门店数据", row_rules=[], col_rules=[], sort_no=1),
        dict(id="store", name="钟楼店店长", description="仅可见钟楼店数据（行级权限示例）", row_rules=[{"column_ref": "s.store_name", "value": "钟楼店", "label": "钟楼店"}], col_rules=[], sort_no=2),
        dict(id="admin", name="系统管理员", description="全量数据与后台管理权限", row_rules=[], col_rules=[], sort_no=3),
    ]

    return {
        "meta": {"name": "零售经营分析（通用性示例）", "version": "1.0.0", "description": "第二个业务配置包：12 家门店、30 个商品、约 3 万条销售明细；用于验证「换包即换业务」"},
        "metrics": metrics, "dimensions": dimensions, "joins": joins, "terms": terms,
        "tables": [
            {"table_name": "fact_sales", "description": "销售明细事实表", "aliases": ["销售", "订单", "小票"]},
            {"table_name": "dim_store", "description": "门店维度表", "aliases": ["门店"]},
            {"table_name": "dim_product", "description": "商品维度表", "aliases": ["商品"]},
        ],
        "columns": [
            {"table_name": "fact_sales", "column_name": "amount", "description": "销售金额（元）", "aliases": ["金额", "销售额"]},
            {"table_name": "fact_sales", "column_name": "sale_date", "description": "销售日期", "aliases": ["日期"]},
            {"table_name": "fact_sales", "column_name": "channel", "description": "销售渠道", "aliases": ["渠道"]},
            {"table_name": "dim_store", "column_name": "store_name", "description": "门店名称", "aliases": ["门店"]},
            {"table_name": "dim_product", "column_name": "category", "description": "商品品类", "aliases": ["品类"]},
        ],
        "examples": examples, "apis": apis, "faqs": faqs, "routing": routing, "roles": roles,
    }
