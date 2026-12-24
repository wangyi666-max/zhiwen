import pytest

from app import appdb, engine, pack as pack_mod


def test_metric_path():
    msg = engine.ask("2026年各市的报警总数", role_id="province")
    assert msg["status"] == "ok"
    assert msg["path"] == "metric"
    assert msg["engine"] == "local"
    assert msg["row_count"] == 10
    assert msg["chart"]["type"] == "bar"
    assert "西安市" in msg["insight"]
    assert msg["followups"]
    assert msg["trace"]["decision"] == "route"
    assert msg["trace"]["candidates"]


def test_scalar_with_comparison():
    msg = engine.ask("2026年报警总数", role_id="province")
    assert msg["status"] == "ok"
    assert msg["chart"]["type"] == "kpi"
    assert "上年同期" in msg["insight"]


def test_api_path():
    msg = engine.ask("陕A00001现在在哪里？", role_id="province")
    assert msg["status"] == "ok"
    assert msg["path"] == "api"
    assert msg["result_type"] == "api"
    assert msg["trace"]["api"]["deep_link"] == "/sub/vehicle/V00002"
    labels = [r[0] for r in msg["rows"]]
    assert "当前所在位置" in labels


def test_faq_path():
    msg = engine.ask("什么是两客一危一重？", role_id="province")
    assert msg["status"] == "ok"
    assert msg["path"] == "faq"
    assert msg["result_type"] == "faq"
    assert "长途客车" in msg["insight"]


def test_clarify_and_gap():
    msg = engine.ask("2026年各市报警总数环比", role_id="province")
    assert msg["status"] == "clarify"
    assert msg["trace"]["options"]
    with appdb.db() as conn:
        row = conn.execute("SELECT * FROM gaps WHERE question = ?", ("2026年各市报警总数环比",)).fetchone()
    assert row is not None and row["status"] == "open"


def test_refuse_and_gap():
    msg = engine.ask("帮我订一张去北京的机票", role_id="province")
    assert msg["status"] == "refused"
    with appdb.db() as conn:
        row = conn.execute("SELECT * FROM gaps WHERE question = ?", ("帮我订一张去北京的机票",)).fetchone()
    assert row is not None


def test_followup_session():
    first = engine.ask("2026年各市的报警总数", role_id="province")
    second = engine.ask("那按报警类型看呢", session_id=first["session_id"], role_id="province")
    assert second["session_id"] == first["session_id"]
    assert second["status"] == "ok"
    assert second["trace"]["plan"]["followup"] is True
    assert second["columns"][0] == "报警类型"
    assert second["row_count"] == 9


def test_role_row_level_and_masking():
    city = engine.ask("2026年各市的报警总数", role_id="city")
    assert city["row_count"] == 1
    assert city["rows"][0][0] == "西安市"
    ent = engine.ask("2026年11月西安市的疲劳驾驶报警明细", role_id="enterprise")
    assert ent["status"] == "ok"
    assert ent["trace"].get("masked_columns") == ["车牌号"]
    assert all("****" in r[3] for r in ent["rows"])


def test_role_blocks_other_enterprise_api():
    msg = engine.ask("陕G00001现在在哪里？", role_id="enterprise")
    assert msg["status"] == "refused"


def test_restricted_role_never_reuses_example():
    msg = engine.ask("2026年各市的报警总数", role_id="city")
    assert msg["path"] == "metric"
    assert msg["row_count"] == 1
    assert msg["rows"][0][0] == "西安市"
    forced = engine.ask("2026年各市的报警总数", role_id="city", force="example")
    assert forced["status"] == "ok"
    assert forced["row_count"] == 1
    assert forced["rows"][0][0] == "西安市"


def test_feedback_adds_example():
    msg = engine.ask("2026年各市的报警总数", role_id="province")
    before = len(pack_mod.active_pack().examples)
    res = engine.add_feedback(msg["id"], 1, "口径正确", corrected_sql="SELECT r.region_name AS 地市, COUNT(a.alarm_id) AS 报警总数 FROM fact_alarm a JOIN dim_region r ON r.region_id = a.region_id WHERE a.alarm_time >= '2026-01-01' AND a.alarm_time < '2027-01-01' GROUP BY r.region_name ORDER BY 2 DESC")
    assert res["ok"] and res["example_added"] is True
    after = pack_mod.active_pack().examples
    assert len(after) == before + 1
    assert any(e["source"] == "feedback" for e in after)


def test_feedback_rejects_bad_sql():
    from app import sql_guard

    msg = engine.ask("2026年报警总数", role_id="province")
    with pytest.raises(sql_guard.SqlGuardError):
        engine.add_feedback(msg["id"], -1, "", corrected_sql="DROP TABLE fact_alarm")


def test_persist_false_does_not_create_session():
    with appdb.db() as conn:
        before = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    engine.ask("2026年报警总数", role_id="province", persist=False)
    with appdb.db() as conn:
        after = conn.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
    assert after == before
