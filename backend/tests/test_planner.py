import pytest

from app import datasources, pack, planner, sql_guard


@pytest.fixture(scope="module")
def ctx():
    p = pack.active_pack()
    ds = datasources.get_datasource(p.datasource_id)
    return p, ds


def run(p, ds, q, role="province", last_plan=None):
    plan = planner.plan_question(p, q, last_plan)
    sql = planner.compile_plan(p, plan, p.role(role))
    return plan, sql, sql_guard.execute_sql(ds, sql)


def test_group_by_region(ctx):
    p, ds = ctx
    plan, sql, res = run(p, ds, "2026年各市的报警总数")
    assert plan["metrics"] == ["报警总数"]
    assert plan["dimensions"] == ["地市"]
    assert plan["time"]["start"] == "2026-01-01"
    assert res["row_count"] == 10
    assert res["columns"] == ["地市", "报警总数"]


def test_trend_month(ctx):
    p, ds = ctx
    plan, sql, res = run(p, ds, "按月统计2026年报警总数")
    assert plan["granularity"] == "month"
    assert res["row_count"] == 11
    assert res["rows"][0][0] == "2026-01"


def test_quarter(ctx):
    p, ds = ctx
    plan, sql, res = run(p, ds, "2025年各季度报警总数")
    assert plan["granularity"] == "quarter"
    assert [r[0] for r in res["rows"]] == ["2025-Q1", "2025-Q2", "2025-Q3", "2025-Q4"]


def test_filters_and_terms(ctx):
    p, ds = ctx
    plan, sql, res = run(p, ds, "2026年已处理的疲劳驾驶报警数")
    assert "a.alarm_type = '疲劳驾驶'" in sql
    assert "a.status = '已处理'" in sql
    plan2, sql2, _ = run(p, ds, "2026年两客一危车辆的报警总数")
    assert "v.vehicle_type IN ('长途客车', '旅游包车', '危化品运输车')" in sql2


def test_top_n_and_order(ctx):
    p, ds = ctx
    plan, sql, res = run(p, ds, "2026年报警总数最少的3个地市")
    assert plan["top_n"] == 3 and plan["order"] == "asc"
    assert res["row_count"] == 3
    plan2, sql2, res2 = run(p, ds, "2026年处理率最高的5个企业")
    assert plan2["top_n"] == 5
    assert res2["row_count"] == 5


def test_share_and_multi_metric(ctx):
    p, ds = ctx
    plan, sql, res = run(p, ds, "2026年各市的报警总数和处理率")
    assert plan["metrics"] == ["报警总数", "处理率"]
    assert res["columns"] == ["地市", "报警总数", "处理率"]


def test_detail(ctx):
    p, ds = ctx
    plan, sql, res = run(p, ds, "2026年11月西安市的疲劳驾驶报警明细")
    assert plan["detail"] is True
    assert res["row_count"] == 20
    assert "车牌号" in res["columns"]


def test_monthly_base_metrics(ctx):
    p, ds = ctx
    plan, sql, res = run(p, ds, "2026年各车辆类型的千公里报警数")
    assert plan["base_table"] == "fact_vehicle_monthly"
    assert res["row_count"] == 4
    assert all(r[1] > 0 for r in res["rows"])


def test_relative_time(ctx):
    p, ds = ctx
    plan, sql, res = run(p, ds, "近3个月的报警总数")
    assert plan["time"]["start"] == "2026-09-01"
    assert plan["time"]["end"] == "2026-12-01"


def test_followup_inherits_context(ctx):
    p, ds = ctx
    plan1, _, _ = run(p, ds, "2026年各市的报警总数")
    plan2 = planner.plan_question(p, "那按报警类型看呢", plan1)
    assert plan2["followup"] is True
    assert plan2["metrics"] == ["报警总数"]
    assert plan2["dimensions"] == ["报警类型"]
    assert plan2["time"]["start"] == "2026-01-01"
    plan3 = planner.plan_question(p, "只看西安市", plan2)
    assert any("西安市" in f["sql"] for f in plan3["filters"])
    assert plan3["dimensions"] == ["报警类型"]
    plan4 = planner.plan_question(p, "那按月看呢", plan3)
    assert plan4["granularity"] == "month"
    assert plan4["dimensions"] == []


def test_role_row_rule_injected(ctx):
    p, ds = ctx
    plan, sql, res = run(p, ds, "2026年各市的报警总数", role="city")
    assert "r.region_name = '西安市'" in sql
    assert res["row_count"] == 1
    assert res["rows"][0][0] == "西安市"


def test_unsupported_modifier_lowers_confidence(ctx):
    p, ds = ctx
    plan = planner.plan_question(p, "2026年各市报警总数环比")
    assert plan["confidence"] < 0.72


def test_unknown_question_low_confidence(ctx):
    p, ds = ctx
    plan = planner.plan_question(p, "帮我订一张去北京的机票")
    assert plan["confidence"] < 0.4
    assert plan["metrics"] == []
