from app import engine


def test_chitchat_capability():
    msg = engine.ask("你能做什么", role_id="province", persist=False)
    assert msg["path"] == "chitchat"
    assert msg["result_type"] == "chitchat"
    caps = msg["trace"]["capabilities"]
    assert caps["metrics"] == 24
    assert "企业" in caps["entities"] and "车辆" in caps["entities"]
    assert caps["knowledge"] >= 10
    assert "监管大屏" in caps["modules"]


def test_entity_search():
    msg = engine.ask("西安长安客运有限公司", role_id="province", persist=False)
    assert msg["path"] == "search"
    assert msg["result_type"] == "search"
    blocks = msg["trace"]["blocks"]
    entity = next(b for b in blocks if b["kind"] == "entity")
    assert entity["trace"]["entity"]["label"] == "西安长安客运有限公司"
    assert entity["trace"]["entity"]["route"] == "/sub/enterprise/E001"
    assert any(f["label"] == "风险等级" for f in entity["trace"]["entity"]["fields"])


def test_bare_term_search_returns_knowledge_and_metric():
    msg = engine.ask("两客一危", role_id="province", persist=False)
    assert msg["path"] == "search"
    kinds = [b["kind"] for b in msg["trace"]["blocks"]]
    assert "knowledge" in kinds and "metric" in kinds


def test_module_search():
    msg = engine.ask("哪里看监管大屏？", role_id="province", persist=False)
    assert msg["path"] == "search"
    block = msg["trace"]["blocks"][0]
    assert block["kind"] == "module"
    assert block["trace"]["module"]["route"] == "/dashboard"


def test_compound_question():
    msg = engine.ask("查一下陕A00001现在在哪，顺便看看它今年的报警数", role_id="province", persist=False)
    assert msg["path"] == "multi"
    assert msg["result_type"] == "multi"
    blocks = msg["trace"]["blocks"]
    assert len(blocks) == 2
    assert blocks[0]["result_type"] == "api"
    assert blocks[0]["trace"]["api"]["deep_link"] == "/sub/vehicle/V00002"
    assert blocks[1]["result_type"] == "table"
    assert blocks[1]["row_count"] == 1
    assert "陕A00001" in blocks[1]["sql"]


def test_pronoun_followup_after_entity_search():
    first = engine.ask("西安长安客运有限公司", role_id="province")
    second = engine.ask("它2026年的报警总数", session_id=first["session_id"], role_id="province")
    assert second["path"] == "metric"
    assert second["status"] == "ok"
    assert "西安长安客运有限公司" in second["sql"]
    assert second["insight"].count("西安长安客运有限公司") == 1


def test_pronoun_followup_after_api():
    first = engine.ask("陕A00001现在在哪里？", role_id="province")
    second = engine.ask("它今年有几次报警？", session_id=first["session_id"], role_id="province")
    assert second["path"] == "metric"
    assert second["status"] == "ok"
    assert "陕A00001" in second["sql"]


def test_why_analysis():
    msg = engine.ask("为什么2026年报警总数下降？", role_id="province", persist=False)
    assert msg["path"] == "analysis"
    assert msg["result_type"] == "analysis"
    assert "下降" in msg["insight"]
    blocks = msg["trace"]["blocks"]
    assert len(blocks) == 2
    assert blocks[0]["columns"][0] == "报警类型"
    assert blocks[0]["columns"][-1] == "贡献率(%)"


def test_entity_search_respects_row_rules():
    ent = engine.ask("西安秦川危运有限公司", role_id="enterprise", persist=False)
    assert not any(b["kind"] == "entity" for b in (ent.get("trace") or {}).get("blocks") or [])
    city = engine.ask("宝鸡延运危运有限公司", role_id="city", persist=False)
    assert not any(b["kind"] == "entity" for b in (city.get("trace") or {}).get("blocks") or [])
    allowed = engine.ask("西安长安客运有限公司", role_id="city", persist=False)
    assert allowed["path"] == "search"
    assert any(b["kind"] == "entity" for b in allowed["trace"]["blocks"])


def test_retail_pack_answers():
    msg = engine.ask("2026年各品类的销售额", role_id="hq", pack_id="pack-retail", persist=False)
    assert msg["path"] == "metric"
    assert msg["status"] == "ok"
    assert msg["row_count"] == 5
    assert msg["columns"][0] == "品类"


def test_retail_pack_role_row_level():
    msg = engine.ask("2026年各门店的销售额", role_id="store", pack_id="pack-retail", persist=False)
    assert msg["status"] == "ok"
    assert msg["row_count"] == 1
    assert msg["rows"][0][0] == "钟楼店"


def test_retail_pack_api_and_compound():
    msg = engine.ask("查一下钟楼店现在客流多少，顺便看看它今年的销售额", role_id="hq", pack_id="pack-retail", persist=False)
    assert msg["path"] == "multi"
    blocks = msg["trace"]["blocks"]
    assert blocks[0]["result_type"] == "api"
    assert blocks[0]["trace"]["api"]["name"] == "门店实时客流"
    assert blocks[1]["result_type"] == "table"
    assert "钟楼店" in blocks[1]["sql"]


def test_cross_pack_knowledge_suggestion():
    msg = engine.ask("什么是客单价？", role_id="province", persist=False)
    assert msg["path"] == "search"
    assert msg["result_type"] == "search"
    block = msg["trace"]["blocks"][0]
    assert block["kind"] == "pack"
    assert block["trace"]["pack"]["id"] == "pack-retail"
    assert msg["trace"]["search"]["mode"] == "cross_pack"


def test_cross_pack_entity_suggestion():
    msg = engine.ask("钟楼店", role_id="province", persist=False)
    assert msg["path"] == "search"
    block = msg["trace"]["blocks"][0]
    assert block["kind"] == "pack"
    assert block["trace"]["pack"]["id"] == "pack-retail"
    assert any(h["kind"] == "entity" for h in block["trace"]["pack"]["hits"])


def test_definitional_faq_still_works():
    msg = engine.ask("什么是两客一危一重？", role_id="province", persist=False)
    assert msg["path"] == "faq"
    assert "两客一危" in msg["insight"]
