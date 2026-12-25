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
    with pytest.raises(sql_guard.SqlGuardError) as exc:
        sql_guard.execute_sql(ds, "SELECT load_extension('evil') FROM fact_alarm")
    assert "禁止的函数" in str(exc.value)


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


def test_validate_edge_cases(ds):
    with pytest.raises(sql_guard.SqlGuardError) as e:
        sql_guard.validate_sql("SELECT * FROM (", {"fact_alarm"})
    assert "语法解析失败" in str(e.value)
    with pytest.raises(sql_guard.SqlGuardError) as e:
        sql_guard.validate_sql("SELECT 1; SELECT 2", {"fact_alarm"})
    assert "单条" in str(e.value)
    with pytest.raises(sql_guard.SqlGuardError) as e:
        sql_guard.validate_sql("VALUES (1)", {"fact_alarm"})
    assert "只读查询" in str(e.value)
    with pytest.raises(sql_guard.SqlGuardError) as e:
        sql_guard.validate_sql("SELECT * FROM main.fact_alarm", {"fact_alarm"})
    assert "跨库" in str(e.value)
    with pytest.raises(sql_guard.SqlGuardError) as e:
        sql_guard.validate_sql("SELECT 1", {"fact_alarm"})
    assert "没有识别到任何数据表" in str(e.value)
    with pytest.raises(sql_guard.SqlGuardError) as e:
        sql_guard.validate_sql("SELECT readfile('x') FROM fact_alarm", {"fact_alarm"})
    assert "禁止的函数" in str(e.value)


def test_limit_rewrite_and_keep(ds):
    big = sql_guard.validate_sql("SELECT alarm_id FROM fact_alarm LIMIT 100", {"fact_alarm"}, max_rows=5)
    assert "LIMIT 5" in big["sql"].upper()
    small = sql_guard.validate_sql("SELECT alarm_id FROM fact_alarm LIMIT 2", {"fact_alarm"}, max_rows=5)
    assert small["sql"].strip().upper().endswith("LIMIT 2")
    union = sql_guard.validate_sql("SELECT region_id FROM dim_region UNION SELECT region_id FROM dim_region", {"dim_region"}, max_rows=5)
    assert "LIMIT 5" in union["sql"].upper()
    sub = sql_guard.validate_sql("SELECT * FROM (SELECT alarm_id FROM fact_alarm) t", {"fact_alarm"}, max_rows=5)
    assert sub["tables"] == ["fact_alarm"]


def test_execute_errors_and_clean_values(ds, monkeypatch, tmp_path):
    with pytest.raises(sql_guard.SqlGuardError) as e:
        sql_guard.execute_sql(ds, "SELECT no_such_column FROM fact_alarm")
    assert "SQL 执行失败" in str(e.value)
    with pytest.raises(sql_guard.SqlGuardError) as e:
        sql_guard.execute_sql(ds, "WITH RECURSIVE cnt(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM cnt WHERE x < 100000000) SELECT COUNT(*) FROM cnt, fact_alarm", timeout=1e-6)
    assert "查询超时" in str(e.value)
    missing = {"kind": "sqlite", "location": str(tmp_path / "gone.db")}
    monkeypatch.setattr(sql_guard.datasources, "table_names", lambda d: {"fact_alarm"})
    with pytest.raises(sql_guard.SqlGuardError) as e:
        sql_guard.execute_sql(missing, "SELECT * FROM fact_alarm")
    assert "数据源文件不存在" in str(e.value)
    assert sql_guard._clean_value(b"abc") == "abc"
    assert sql_guard._clean_value(bytearray(b"xyz")) == "xyz"
    assert sql_guard._clean_value(b"\xff") == "\ufffd"
    assert sql_guard._clean_value(float("nan")) is None
    assert sql_guard._clean_value(float("inf")) is None
    assert sql_guard._clean_value(3) == 3


def test_sqlalchemy_execute_fallback(tmp_path):
    import sqlite3

    db = tmp_path / "exec.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE t (id INTEGER, name TEXT)")
    conn.execute("INSERT INTO t VALUES (1, 'a'), (2, 'b')")
    conn.commit()
    conn.close()
    ds = {"kind": "url", "location": f"sqlite:///{db.as_posix()}"}
    res = sql_guard.execute_sql(ds, "SELECT id, name FROM t ORDER BY id", max_rows=1)
    assert res["columns"] == ["id", "name"]
    assert res["rows"] == [[1, "a"]]
    assert res["truncated"] is False
