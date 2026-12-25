import sqlite3
from pathlib import Path

from app import config, datasources, pack


def test_datasource_crud_and_paths():
    ds_id = datasources.register_datasource("临时数据源", "sqlite", "data/demo.db", "desc")
    try:
        ds = datasources.get_datasource(ds_id)
        assert ds["name"] == "临时数据源" and ds["is_demo"] == 0
        assert any(d["id"] == ds_id for d in datasources.list_datasources())
        assert datasources.sqlite_path(ds) == config.ROOT_DIR / "data/demo.db"
        abs_ds = {"location": str(Path(config.ROOT_DIR) / "data" / "demo.db")}
        assert datasources.sqlite_path(abs_ds) == Path(abs_ds["location"])
        # upsert keeps same id
        again = datasources.register_datasource("改名数据源", "sqlite", "data/demo.db", "d2", ds_id=ds_id)
        assert again == ds_id
        assert datasources.get_datasource(ds_id)["name"] == "改名数据源"
    finally:
        datasources.delete_datasource(ds_id)
    assert datasources.get_datasource(ds_id) is None
    assert datasources.get_datasource("ds-not-exist") is None


def test_demo_datasource_introspect():
    p = pack.active_pack()
    ds = datasources.get_datasource(p.datasource_id)
    tables = datasources.introspect(ds)
    names = {t["table_name"] for t in tables}
    assert "fact_alarm" in names and "dim_region" in names
    fact = next(t for t in tables if t["table_name"] == "fact_alarm")
    assert fact["row_count"] > 0
    assert any(c["name"] == "alarm_id" and c["pk"] for c in fact["columns"])
    assert "fact_alarm" in datasources.table_names(ds)
    # demo datasource cannot be deleted
    datasources.delete_datasource(ds["id"])
    assert datasources.get_datasource(ds["id"]) is not None


def test_sqlite_introspect_edge_cases(tmp_path):
    db = tmp_path / "edge.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE t1 (id INTEGER PRIMARY KEY, name TEXT, payload BLOB)")
    conn.execute("INSERT INTO t1(name, payload) VALUES ('a', X'0102'), ('b', NULL)")
    conn.execute("CREATE VIEW broken_view AS SELECT * FROM missing_table")
    conn.commit()
    conn.close()
    ds_id = datasources.register_datasource("边界库", "sqlite", str(db))
    try:
        tables = datasources.introspect(datasources.get_datasource(ds_id))
        by_name = {t["table_name"]: t for t in tables}
        assert by_name["t1"]["row_count"] == 2
        cols = {c["name"]: c for c in by_name["t1"]["columns"]}
        assert cols["id"]["pk"] is True
        assert cols["payload"]["sample_values"] == []
        assert by_name["broken_view"]["row_count"] == 0
    finally:
        datasources.delete_datasource(ds_id)


def test_sqlalchemy_fallback(tmp_path):
    db = tmp_path / "sa.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, title TEXT NOT NULL)")
    conn.execute("INSERT INTO items(title) VALUES ('x'), ('y')")
    conn.commit()
    conn.close()
    ds = {"kind": "url", "location": f"sqlite:///{db.as_posix()}"}
    tables = datasources.introspect(ds)
    assert len(tables) == 1
    t = tables[0]
    assert t["table_name"] == "items" and t["row_count"] == 2
    cols = {c["name"]: c for c in t["columns"]}
    assert cols["id"]["pk"] is True
    assert cols["title"]["notnull"] is True
    assert datasources.table_names(ds) == {"items"}


def test_table_names_returns_empty_on_error(tmp_path):
    ds = {"kind": "sqlite", "location": str(tmp_path / "missing.db")}
    assert datasources.table_names(ds) == set()
