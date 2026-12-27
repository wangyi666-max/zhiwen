"""Document knowledge base and search operations (2.9.0)."""
from __future__ import annotations

import base64
import io
import zipfile

from fastapi.testclient import TestClient

from app.main import app


def _docx_bytes(text: str) -> bytes:
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>'
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("word/document.xml", xml)
    return buf.getvalue()


def test_document_upload_search_view_delete():
    with TestClient(app) as c:
        created = c.post("/api/documents", json={
            "title": "E2E 知识文档",
            "filename": "e2e-knowledge.md",
            "content_type": "text/markdown",
            "content": "# E2E 知识文档\n\n西安市第一医院 2026 年门诊人次持续增长，本文件用于验证文档知识库全文检索与原文直达。\n\n第二段：药占比口径说明。",
            "category": "测试文档",
            "tags": "E2E,知识库",
        })
        assert created.status_code == 200, created.text
        doc = created.json()
        doc_id = doc["id"]
        assert doc["title"] == "E2E 知识文档"
        assert doc["chunk_count"] >= 1 and doc["char_count"] > 20
        try:
            listed = c.get("/api/documents", params={"q": "E2E 知识文档"})
            assert listed.status_code == 200
            assert any(d["id"] == doc_id for d in listed.json()["documents"])
            detail = c.get(f"/api/documents/{doc_id}")
            assert detail.status_code == 200
            assert detail.json()["chunks"] and "门诊人次" in detail.json()["text"]
            uni = c.get("/api/search/universal", params={"q": "E2E 知识文档", "kind": "document"})
            assert uni.status_code == 200
            items = uni.json()["results"]
            assert any(x["kind"] == "document" and x["title"] == "E2E 知识文档" for x in items)
            hit = next(x for x in items if x["title"] == "E2E 知识文档")
            assert hit["link"].startswith(f"/#/doc/{doc_id}?q=")
            multi = c.get("/api/search/multi", params={"q": "药占比口径说明", "engines": "knowledge", "kind": "document"})
            assert multi.status_code == 200
            assert any(x["title"] == "E2E 知识文档" for x in multi.json()["results"])
            overview = c.get("/api/catalog").json()
            assert overview["stats"]["documents"] >= 1
            assert any(k["id"] == "document" for k in overview["kinds"])
        finally:
            deleted = c.delete(f"/api/documents/{doc_id}")
            assert deleted.status_code == 200
        gone = c.get(f"/api/documents/{doc_id}")
        assert gone.status_code == 404
        after = c.get("/api/search/universal", params={"q": "E2E 知识文档", "kind": "document"})
        assert all(x["title"] != "E2E 知识文档" for x in after.json()["results"])


def test_document_docx_and_unsupported():
    with TestClient(app) as c:
        raw = _docx_bytes("DOCX 知识文档 测试内容 门诊人次")
        created = c.post("/api/documents", json={
            "title": "DOCX 知识文档",
            "filename": "e2e.docx",
            "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "content_base64": base64.b64encode(raw).decode("ascii"),
        })
        assert created.status_code == 200, created.text
        doc_id = created.json()["id"]
        try:
            assert "DOCX 知识文档" in created.json()["text"]
            found = c.get("/api/search/universal", params={"q": "DOCX 知识文档", "kind": "document"})
            assert any(x["title"] == "DOCX 知识文档" for x in found.json()["results"])
        finally:
            c.delete(f"/api/documents/{doc_id}")
        bad = c.post("/api/documents", json={"title": "bad", "filename": "bad.exe", "content_base64": base64.b64encode(b"MZ").decode("ascii")})
        assert bad.status_code == 400


def test_search_analytics_and_click_tracking():
    with TestClient(app) as c:
        q = "E2E 搜索分析词"
        r = c.get("/api/search/multi", params={"q": q, "engines": "keyword"})
        assert r.status_code == 200
        c.get("/api/search/universal", params={"q": q})
        click = c.post("/api/search/click", json={"query": q, "entry_id": "metric:pack-demo:报警总数", "kind": "metric", "title": "报警总数", "link": "/#/chat"})
        assert click.status_code == 200 and click.json()["ok"] is True
        zero = "zzzz-no-such-e2e-query-xyz"
        c.get("/api/search/multi", params={"q": zero, "engines": "keyword"})
        data = c.get("/api/search/analytics", params={"days": 7}).json()
        assert data["total_searches"] >= 3
        assert data["clicks"] >= 1
        assert any(x["query"] == q for x in data["top_queries"])
        assert any(x["query"] == zero for x in data["zero_result_queries"])
        assert any(x["title"] == "报警总数" for x in data["top_clicked"])
        other = c.get("/api/search/analytics", params={"days": 7}, headers={"X-Tenant-Id": "e2e-analytics-other"})
        assert other.status_code == 200
        assert other.json()["total_searches"] == 0


def test_synonyms_expand_search_and_cleanup():
    with TestClient(app) as c:
        saved = c.post("/api/search/synonyms", json={"term": "医院", "synonyms": ["医疗机构", "卫生院"]})
        assert saved.status_code == 200, saved.text
        sid = saved.json()["id"]
        try:
            r = c.get("/api/search/universal", params={"q": "医疗机构", "limit": 100})
            assert r.status_code == 200
            titles = [x["title"] for x in r.json()["results"] if x["kind"] == "entity"]
            assert "西安市第一医院" in titles
            listed = c.get("/api/search/synonyms").json()["synonyms"]
            assert any(x["id"] == sid and x["term"] == "医院" for x in listed)
        finally:
            assert c.delete(f"/api/search/synonyms/{sid}").status_code == 200
        after = c.get("/api/search/universal", params={"q": "医疗机构", "limit": 100})
        assert "西安市第一医院" not in [x["title"] for x in after.json()["results"] if x["kind"] == "entity"]


def test_custom_external_source_and_tenant_isolation():
    with TestClient(app) as c:
        saved = c.post("/api/search/extras", json={
            "title": "E2E 自定义来源", "url": "https://example.com/e2e-source",
            "category": "测试分类", "description": "自定义收录来源测试", "tags": "E2E,测试",
        })
        assert saved.status_code == 200, saved.text
        eid = saved.json()["id"]
        try:
            r = c.get("/api/search/universal", params={"q": "E2E 自定义来源", "kind": "external"})
            assert any(x["title"] == "E2E 自定义来源" and x["link"] == "https://example.com/e2e-source" for x in r.json()["results"])
            other = c.get("/api/search/extras", headers={"X-Tenant-Id": "e2e-extra-other"})
            assert other.status_code == 200
            assert all(x["id"] != eid for x in other.json()["extras"])
        finally:
            assert c.delete(f"/api/search/extras/{eid}").status_code == 200
        after = c.get("/api/search/universal", params={"q": "E2E 自定义来源", "kind": "external"})
        assert all(x["title"] != "E2E 自定义来源" for x in after.json()["results"])


def test_pinned_result_first_and_cleanup():
    with TestClient(app) as c:
        saved = c.post("/api/search/pins", json={
            "query": "E2E 置顶词", "title": "E2E 置顶结果", "url": "https://example.com/e2e-pin",
            "description": "运营置顶测试", "position": 0,
        })
        assert saved.status_code == 200, saved.text
        pid = saved.json()["id"]
        try:
            multi = c.get("/api/search/multi", params={"q": "E2E 置顶词", "engines": "keyword"})
            assert multi.status_code == 200
            first = multi.json()["results"][0]
            assert first["title"] == "E2E 置顶结果" and first.get("pinned") is True
            uni = c.get("/api/search/universal", params={"q": "E2E 置顶词"})
            assert uni.json()["results"][0]["title"] == "E2E 置顶结果"
        finally:
            assert c.delete(f"/api/search/pins/{pid}").status_code == 200
        after = c.get("/api/search/multi", params={"q": "E2E 置顶词", "engines": "keyword"})
        assert all(x["title"] != "E2E 置顶结果" for x in after.json()["results"])


def _pdf_bytes(text: str) -> bytes:
    stream = f"BT /F1 12 Tf 20 100 Td ({text}) Tj ET".encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 144] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode("ascii") + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode("ascii") + obj + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode("ascii")
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += f"{off:010d} 00000 n \n".encode("ascii")
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("ascii")
    return bytes(out)


def test_document_formats_and_errors():
    with TestClient(app) as c:
        html = c.post("/api/documents", json={
            "title": "HTML 知识文档", "filename": "e2e.html", "content_type": "text/html",
            "content": "<html><body><h1>HTML 知识文档</h1><script>bad()</script><p>HTML 正文关键词</p></body></html>",
        })
        assert html.status_code == 200, html.text
        assert "HTML 正文关键词" in html.json()["text"] and "bad()" not in html.json()["text"]
        c.delete(f"/api/documents/{html.json()['id']}")
        csv_doc = c.post("/api/documents", json={"title": "CSV 知识文档", "filename": "e2e.csv", "content": "name,value\nE2E CSV 行,1"})
        assert csv_doc.status_code == 200 and "E2E CSV 行" in csv_doc.json()["text"]
        c.delete(f"/api/documents/{csv_doc.json()['id']}")
        json_doc = c.post("/api/documents", json={"title": "JSON 知识文档", "filename": "e2e.json", "content": '{"title":"JSON 正文关键词","value":1}'})
        assert json_doc.status_code == 200 and "JSON 正文关键词" in json_doc.json()["text"]
        c.delete(f"/api/documents/{json_doc.json()['id']}")
        pdf = c.post("/api/documents", json={
            "title": "PDF 知识文档", "filename": "e2e.pdf", "content_type": "application/pdf",
            "content_base64": base64.b64encode(_pdf_bytes("PDF Knowledge Base")).decode("ascii"),
        })
        assert pdf.status_code == 200, pdf.text
        assert "PDF" in pdf.json()["text"]
        c.delete(f"/api/documents/{pdf.json()['id']}")
        assert c.post("/api/documents", json={"title": "empty", "content": "   "}).status_code == 400
        assert c.post("/api/documents", json={"title": "bad64", "filename": "a.txt", "content_base64": "!!!not-base64!!!"}).status_code == 400
        assert c.get("/api/documents/no-such-doc").status_code == 404
        assert c.delete("/api/documents/no-such-doc").status_code == 404
        listed = c.get("/api/documents", params={"category": "不存在的分类"})
        assert listed.status_code == 200 and listed.json()["documents"] == []


def test_document_tenant_isolation():
    headers = {"X-Tenant-Id": "e2e-doc-tenant"}
    with TestClient(app) as c:
        created = c.post("/api/documents", json={"title": "租户文档", "filename": "t.txt", "content": "租户隔离文档内容"}, headers=headers)
        assert created.status_code == 200, created.text
        doc_id = created.json()["id"]
        try:
            assert c.get("/api/documents", params={"q": "租户文档"}).json()["documents"] == []
            assert c.get(f"/api/documents/{doc_id}").status_code == 404
            assert c.delete(f"/api/documents/{doc_id}").status_code == 404
            assert any(d["id"] == doc_id for d in c.get("/api/documents", headers=headers).json()["documents"])
        finally:
            assert c.delete(f"/api/documents/{doc_id}", headers=headers).status_code == 200


def test_search_ops_update_disable_and_validation():
    with TestClient(app) as c:
        syn = c.post("/api/search/synonyms", json={"term": "医院", "synonyms": "医疗机构"})
        assert syn.status_code == 200
        sid = syn.json()["id"]
        updated = c.post("/api/search/synonyms", json={"id": sid, "term": "医院", "synonyms": ["医疗机构", "卫生院"], "enabled": False})
        assert updated.status_code == 200 and updated.json()["enabled"] is False and len(updated.json()["synonyms"]) == 2
        disabled = c.get("/api/search/universal", params={"q": "医疗机构", "limit": 100})
        assert "西安市第一医院" not in [x["title"] for x in disabled.json()["results"] if x["kind"] == "entity"]
        assert c.post("/api/search/synonyms", json={"term": "", "synonyms": "x"}).status_code == 400
        assert c.post("/api/search/synonyms", json={"term": "x", "synonyms": ""}).status_code == 400
        assert c.post("/api/search/synonyms", json={"id": 999999, "term": "x", "synonyms": "y"}).status_code == 404
        assert c.delete(f"/api/search/synonyms/{sid}").status_code == 200
        assert c.delete(f"/api/search/synonyms/{sid}").status_code == 404

        extra = c.post("/api/search/extras", json={"title": "E2E 更新收录", "url": "https://example.com/old", "tags": ["a"]})
        assert extra.status_code == 200
        eid = extra.json()["id"]
        upd = c.post("/api/search/extras", json={"id": eid, "title": "E2E 更新收录 2", "url": "https://example.com/new", "tags": "b,c", "enabled": False})
        assert upd.status_code == 200 and upd.json()["title"] == "E2E 更新收录 2" and upd.json()["enabled"] is False
        hidden = c.get("/api/search/universal", params={"q": "E2E 更新收录 2", "kind": "external"})
        assert all(x["title"] != "E2E 更新收录 2" for x in hidden.json()["results"])
        assert c.post("/api/search/extras", json={"title": "bad", "url": "ftp://x"}).status_code == 400
        assert c.post("/api/search/extras", json={"id": "no-such", "title": "x", "url": "https://example.com"}).status_code == 404
        assert c.delete(f"/api/search/extras/{eid}").status_code == 200
        assert c.delete(f"/api/search/extras/{eid}").status_code == 404

        pin = c.post("/api/search/pins", json={"query": "E2E 内部置顶", "title": "E2E 内部入口", "url": "/#/scenarios", "enabled": False})
        assert pin.status_code == 200
        pid = pin.json()["id"]
        hidden_pin = c.get("/api/search/multi", params={"q": "E2E 内部置顶", "engines": "keyword"})
        assert all(x["title"] != "E2E 内部入口" for x in hidden_pin.json()["results"])
        upd_pin = c.post("/api/search/pins", json={"id": pid, "query": "E2E 内部置顶", "title": "E2E 内部入口 2", "url": "/#/scenarios", "enabled": True})
        assert upd_pin.status_code == 200 and upd_pin.json()["enabled"] is True
        shown = c.get("/api/search/multi", params={"q": "E2E 内部置顶", "engines": "keyword"})
        first = shown.json()["results"][0]
        assert first["title"] == "E2E 内部入口 2" and first["kind"] == "module" and first["link"] == "/#/scenarios"
        assert c.post("/api/search/pins", json={"query": "x", "title": "x", "url": "ftp://x"}).status_code == 400
        assert c.post("/api/search/pins", json={"id": 999999, "query": "x", "title": "x", "url": "https://example.com"}).status_code == 404
        assert c.delete(f"/api/search/pins/{pid}").status_code == 200
        assert c.delete(f"/api/search/pins/{pid}").status_code == 404
        assert c.post("/api/search/click", json={}).json()["ok"] is True
