"""Genericness tests: core engine must stay business-agnostic, and a brand-new
business pack must work end-to-end without touching engine code."""
from __future__ import annotations

import sqlite3
from pathlib import Path

from app import apis, appdb, datasources, engine, pack as pack_mod

CORE_MODULES = [
    "engine.py", "conversation.py", "planner.py", "retrieval.py", "insights.py",
    "apis.py", "sql_guard.py", "llm.py", "pack.py", "evaluation.py",
    "appdb.py", "datasources.py", "config.py",
]
INDUSTRY_TERMS = [
    "交通", "报警", "车辆", "企业", "门店", "零售", "客单价", "两客一危", "驾驶员",
    "地市", "监管", "陕西", "西安", "钟楼", "销售额", "毛利率", "品类", "车牌",
    "客流", "订单", "库存", "维修", "车间", "设备",
]
CORE_HARDCODE_MARKERS = ["PLATE_RE", "ALARM_RE", "_mock_vehicle", "_mock_store", "mock://vehicle", "mock://store"]


def _build_third_pack(tmp_path: Path) -> tuple[str, str]:
    db_path = tmp_path / "demo_maintenance.db"
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE dim_workshop (workshop_id TEXT PRIMARY KEY, workshop_name TEXT, city TEXT);
        CREATE TABLE dim_device (device_id TEXT PRIMARY KEY, device_name TEXT, device_type TEXT, workshop_id TEXT, status TEXT);
        CREATE TABLE fact_repair (repair_id TEXT PRIMARY KEY, device_id TEXT, workshop_id TEXT, repair_date TEXT, repair_type TEXT, cost REAL, duration_hours REAL, status TEXT);
        INSERT INTO dim_workshop VALUES ('W1','一号车间','西安'),('W2','二号车间','宝鸡');
        INSERT INTO dim_device VALUES ('D1','设备A','冲压机','W1','运行'),('D2','设备B','焊接机','W1','停机'),('D3','设备C','包装机','W2','运行');
        INSERT INTO fact_repair VALUES
          ('R1','D1','W1','2025-03-10 09:00:00','大修',1000,8,'已完成'),
          ('R2','D2','W1','2025-05-12 10:00:00','小修',500,4,'已完成'),
          ('R3','D3','W2','2025-07-01 11:00:00','大修',1500,10,'已完成'),
          ('R4','D1','W1','2026-02-15 09:00:00','小修',200,2,'已完成'),
          ('R5','D2','W1','2026-04-20 10:00:00','小修',300,3,'待处理'),
          ('R6','D3','W2','2026-06-10 11:00:00','大修',800,6,'已完成');
        """
    )
    conn.commit()
    conn.close()

    ds_id = datasources.register_datasource(
        "测试数据源 · 设备维保", "sqlite", str(db_path), "第三业务包：设备维保", is_demo=False, ds_id="ds-test-generic"
    )

    def _device_status(params: dict, ds: dict) -> dict:
        device = params.get("device") or ""
        c = sqlite3.connect(ds["location"])
        c.row_factory = sqlite3.Row
        try:
            row = c.execute(
                "SELECT d.device_id, d.device_name, d.status, w.workshop_name FROM dim_device d "
                "LEFT JOIN dim_workshop w ON w.workshop_id = d.workshop_id WHERE d.device_name = ? OR d.device_id = ?",
                (device, device),
            ).fetchone()
        finally:
            c.close()
        if not row:
            return {"ok": False, "error": f"未找到设备：{device}"}
        return {"ok": True, "data": dict(row)}

    apis.register_mock_handler("device_status", _device_status)

    data = {
        "name": "设备维保分析（第三业务包）",
        "version": "1.0.0",
        "description": "零代码接入验证：设备维保工单、费用、时长与车间权限",
        "datasource_id": ds_id,
        "metrics": [
            {"name": "维修工单数", "aliases": ["维修工单数", "工单数"], "description": "维修工单总数", "expression": "COUNT(r.repair_id)", "base_table": "fact_repair", "format": "integer", "unit": "单"},
            {"name": "维修费用", "aliases": ["维修费用", "维修成本"], "description": "维修费用合计", "expression": "SUM(r.cost)", "base_table": "fact_repair", "format": "number", "unit": "元"},
            {"name": "平均维修时长", "aliases": ["平均维修时长", "平均时长"], "description": "平均维修时长", "expression": "ROUND(AVG(r.duration_hours), 2)", "base_table": "fact_repair", "format": "number", "unit": "小时"},
            {"name": "按时完成率", "aliases": ["按时完成率", "完成率"], "description": "已完成工单占比", "expression": "ROUND(SUM(CASE WHEN r.status = '已完成' THEN 1.0 ELSE 0 END) / COUNT(r.repair_id) * 100, 2)", "base_table": "fact_repair", "format": "percent", "unit": "%"},
        ],
        "dimensions": [
            {"name": "车间", "aliases": ["车间"], "column_ref": "w.workshop_name", "kind": "entity", "values": ["一号车间", "二号车间"], "value_aliases": {"一车间": "一号车间"}, "description": "车间", "sort_no": 1},
            {"name": "设备类型", "aliases": ["设备类型", "类型"], "column_ref": "d.device_type", "kind": "category", "values": ["冲压机", "焊接机", "包装机"], "value_aliases": {}, "description": "设备类型", "sort_no": 2},
            {"name": "维修类型", "aliases": ["维修类型", "类型"], "column_ref": "r.repair_type", "kind": "category", "values": ["大修", "小修"], "value_aliases": {}, "description": "维修类型", "sort_no": 3},
            {"name": "城市", "aliases": ["城市"], "column_ref": "w.city", "kind": "category", "values": ["西安", "宝鸡"], "value_aliases": {}, "description": "城市", "sort_no": 4},
            {"name": "设备", "aliases": ["设备"], "column_ref": "d.device_name", "kind": "entity", "values": ["设备A", "设备B", "设备C"], "value_aliases": {}, "description": "设备", "sort_no": 5},
        ],
        "joins": [
            {"alias": "d", "table_name": "dim_device", "join_type": "LEFT JOIN", "on_clause": "d.device_id = {base}.device_id", "base_tables": ["fact_repair"], "sort_no": 1},
            {"alias": "w", "table_name": "dim_workshop", "join_type": "LEFT JOIN", "on_clause": "w.workshop_id = {base}.workshop_id", "base_tables": ["fact_repair"], "sort_no": 2},
        ],
        "tables": [
            {"table_name": "fact_repair", "description": "维修工单事实表", "aliases": ["维修", "工单"]},
            {"table_name": "dim_device", "description": "设备维度表", "aliases": ["设备"]},
            {"table_name": "dim_workshop", "description": "车间维度表", "aliases": ["车间"]},
        ],
        "columns": [
            {"table_name": "fact_repair", "column_name": "cost", "description": "维修费用", "aliases": ["费用"]},
            {"table_name": "fact_repair", "column_name": "repair_date", "description": "维修日期", "aliases": ["日期"]},
            {"table_name": "dim_device", "column_name": "device_name", "description": "设备名称", "aliases": ["设备"]},
            {"table_name": "dim_workshop", "column_name": "workshop_name", "description": "车间名称", "aliases": ["车间"]},
        ],
        "examples": [],
        "apis": [
            {
                "name": "设备状态", "aliases": ["状态", "运行状态"], "description": "查询设备当前运行状态",
                "method": "GET", "url": "mock://device_status?device={device}",
                "params": [{"name": "device", "type": "string", "required": True, "source": "device", "value": "label", "description": "设备名称"}],
                "response_fields": [{"name": "device_name", "desc": "设备"}, {"name": "status", "desc": "运行状态"}, {"name": "workshop_name", "desc": "所属车间"}],
                "deep_link_template": "/sub/device/{device_id}", "enabled": True, "sort_no": 1,
            }
        ],
        "faqs": [
            {"question": "什么是平均维修时长？", "answer": "平均维修时长 = 总维修时长 ÷ 维修工单数，反映单次维修的平均耗时。", "aliases": ["平均维修时长怎么算", "平均维修时长口径"], "sort_no": 1}
        ],
        "routing": {
            "thresholds": {"route": 0.72, "clarify": 0.40},
            "weights": {"alias": 1.0, "rule": 1.0, "example": 0.75, "faq": 0.9, "llm": 1.0},
            "path_priority": ["api", "faq", "metric", "example", "llm_sql"],
            "base_aliases": {"fact_repair": "r"},
            "time_columns": {"fact_repair": {"column": "r.repair_date", "type": "datetime"}},
            "default_metric": "维修费用",
            "detail_order_by": "r.repair_date DESC",
            "detail_columns": [
                {"column_ref": "r.repair_id", "label": "工单号"}, {"column_ref": "d.device_name", "label": "设备"},
                {"column_ref": "w.workshop_name", "label": "车间"}, {"column_ref": "r.repair_date", "label": "日期"},
                {"column_ref": "r.repair_type", "label": "维修类型"}, {"column_ref": "r.cost", "label": "费用"},
            ],
            "rules": [{"id": "R-API-STATUS", "name": "状态类问题优先走业务 API", "when_keywords": ["状态", "运行状态"], "when_path": "api", "priority": 20, "enabled": True}],
            "home_title": "设备维保问数",
            "home_examples": [{"q": "2026年各车间的维修费用", "tag": "指标"}, {"q": "设备A现在状态如何？", "tag": "业务 API"}],
            "entities": [
                {
                    "name": "设备", "table": "dim_device", "id_column": "device_id", "label_column": "device_name",
                    "param_key": "device", "pronouns": ["这个设备", "该设备"], "search_columns": ["device_name"],
                    "filter_column_ref": "d.device_name", "detail_route": "/sub/device/{id}", "description": "设备档案",
                    "display_columns": [{"column": "device_type", "label": "设备类型"}, {"column": "status", "label": "状态"}], "lookups": [],
                },
                {
                    "name": "车间", "table": "dim_workshop", "id_column": "workshop_id", "label_column": "workshop_name",
                    "param_key": "workshop", "pronouns": ["这个车间"], "search_columns": ["workshop_name"],
                    "filter_column_ref": "w.workshop_name", "detail_route": "", "description": "车间档案",
                    "display_columns": [{"column": "city", "label": "城市"}], "lookups": [],
                },
            ],
            "knowledge": [{"id": "k1", "title": "平均维修时长口径", "content": "平均维修时长 = 总维修时长 ÷ 维修工单数。", "tags": ["平均维修时长", "口径"], "source": "设备口径"}],
            "modules": [{"name": "设备台账", "route": "/devices", "keywords": ["台账", "设备列表"], "description": "设备台账"}],
            "diagnose_dimensions": ["维修类型", "车间"],
        },
        "roles": [
            {"id": "all", "name": "全部车间", "description": "可查看全部数据", "row_rules": [], "col_rules": [], "sort_no": 1},
            {"id": "workshop", "name": "一号车间主任", "description": "仅可见一号车间", "row_rules": [{"column_ref": "w.workshop_name", "value": "一号车间", "label": "一号车间"}], "col_rules": [], "sort_no": 2},
        ],
    }
    pack_id = pack_mod.insert_pack(data, pack_id="pack-test-generic", version="1.0.0", is_builtin=False)
    return pack_id, ds_id


def _cleanup_third_pack(pack_id: str, ds_id: str) -> None:
    apis.MOCK_HANDLERS.pop("device_status", None)
    tables = ["pack_metrics", "pack_dimensions", "pack_joins", "pack_terms", "pack_tables", "pack_columns", "pack_examples", "pack_apis", "pack_faqs", "pack_routing", "pack_roles", "pack_versions"]
    with appdb.db() as conn:
        for t in tables:
            conn.execute(f"DELETE FROM {t} WHERE pack_id = ?", (pack_id,))
        conn.execute("DELETE FROM packs WHERE id = ?", (pack_id,))
        conn.execute("DELETE FROM datasources WHERE id = ?", (ds_id,))


import pytest


@pytest.fixture()
def third_pack(tmp_path):
    pack_id, ds_id = _build_third_pack(tmp_path)
    try:
        yield pack_id, ds_id
    finally:
        _cleanup_third_pack(pack_id, ds_id)


def test_core_engine_has_no_industry_hardcoding():
    app_dir = Path(__file__).resolve().parents[1] / "app"
    for name in CORE_MODULES:
        text = (app_dir / name).read_text(encoding="utf-8")
        for term in INDUSTRY_TERMS:
            assert term not in text, f"{name} 仍包含行业词「{term}」"
        for marker in CORE_HARDCODE_MARKERS:
            assert marker not in text, f"{name} 仍包含硬编码标记「{marker}」"


def test_third_pack_metric_faq_entity_api(third_pack):
    pack_id, _ = third_pack
    msg = engine.ask("2026年各车间的维修费用", role_id="all", pack_id=pack_id, persist=False)
    assert msg["status"] == "ok" and msg["path"] == "metric" and msg["engine"] == "local"
    assert msg["columns"] == ["车间", "维修费用"]
    assert msg["rows"] == [["二号车间", 800.0], ["一号车间", 500.0]]

    faq = engine.ask("什么是平均维修时长？", role_id="all", pack_id=pack_id, persist=False)
    assert faq["status"] == "ok" and faq["path"] == "faq"
    assert "总维修时长" in faq["insight"]

    ent = engine.ask("设备A", role_id="all", pack_id=pack_id, persist=False)
    assert ent["result_type"] == "search"
    assert any(b["result_type"] == "entity" and "设备A" in b["title"] for b in ent["trace"]["blocks"])

    api = engine.ask("设备A现在状态如何？", role_id="all", pack_id=pack_id, persist=False)
    assert api["status"] == "ok" and api["path"] == "api" and api["result_type"] == "api"
    labels = [r[0] for r in api["rows"]]
    assert "运行状态" in labels
    assert api["trace"]["api"]["deep_link"] == "/sub/device/D1"

    role = engine.ask("2026年各车间的维修费用", role_id="workshop", pack_id=pack_id, persist=False)
    assert role["status"] == "ok" and role["row_count"] == 1
    assert role["rows"] == [["一号车间", 500.0]]
    assert "w.workshop_name = '一号车间'" in role["sql"]

    why = engine.ask("为什么2026年维修费用下降？", role_id="all", pack_id=pack_id, persist=False)
    assert why["status"] == "ok" and why["path"] == "analysis" and why["result_type"] == "analysis"
    assert "下降" in why["insight"] and why["trace"]["blocks"]

    first = engine.ask("设备A", role_id="all", pack_id=pack_id, persist=True)
    second = engine.ask("它2026年的维修费用", session_id=first["session_id"], role_id="all", pack_id=pack_id, persist=True)
    assert second["status"] == "ok" and second["path"] == "metric"
    assert "d.device_name = '设备A'" in second["sql"]
    assert second["rows"] == [[200.0]]


def test_third_pack_cross_channel_suggestion(third_pack):
    pack_id, _ = third_pack
    msg = engine.ask("什么是平均维修时长？", role_id="province", pack_id="pack-demo", persist=False)
    assert msg["result_type"] == "search"
    assert msg["trace"]["search"]["mode"] == "cross_pack"
    assert msg["trace"]["pack"]["id"] == pack_id
    assert any(b["kind"] == "pack" for b in msg["trace"]["blocks"])
