import pytest

from app import datasources, pack, sql_guard


@pytest.fixture(scope="module")
def ds():
    p = pack.active_pack()
    return datasources.get_datasource(p.datasource_id)


def test_select_ok(ds):
    res = sql_guard.execute_sql(ds, "SELECT COUNT(*) AS c FROM fact_alarm")
    assert res["row_count"] == 1
    assert res["rows"][0][0] > 50000


@pytest.mark.parametrize(
    "sql",
    [
        "DELETE FROM fact_alarm",
        "UPDATE fact_alarm SET status = '误报'",
        "DROP TABLE fact_alarm",
        "INSERT INTO dim_region VALUES ('R99','测试','关中')",
        "PRAGMA table_info(fact_alarm)",
        "ATTACH DATABASE 'x.db' AS x",
        "SELECT 1; DROP TABLE fact_alarm",
        "CREATE TABLE hack (id int)",
    ],
)
def test_blocks_unsafe_statements(ds, sql):
    with pytest.raises(sql_guard.SqlGuardError):
        sql_guard.execute_sql(ds, sql)


def test_blocks_unknown_table(ds):
    with pytest.raises(sql_guard.SqlGuardError) as exc:
        sql_guard.execute_sql(ds, "SELECT * FROM secret_salaries")
    assert "未登记" in str(exc.value)


def test_blocks_banned_function(ds):
    with pytest.raises(sql_guard.SqlGuardError):
        sql_guard.execute_sql(ds, "SELECT load_extension('evil')")


def test_auto_limit(ds):
    res = sql_guard.execute_sql(ds, "SELECT alarm_id FROM fact_alarm", max_rows=5)
    assert res["row_count"] == 5
    assert "LIMIT 5" in res["sql"].upper()


def test_cte_allowed(ds):
    res = sql_guard.execute_sql(ds, "WITH t AS (SELECT region_id, COUNT(*) AS c FROM fact_alarm GROUP BY region_id) SELECT COUNT(*) FROM t")
    assert res["rows"][0][0] == 10


def test_validate_rejects_empty(ds):
    with pytest.raises(sql_guard.SqlGuardError):
        sql_guard.validate_sql("", {"fact_alarm"})
