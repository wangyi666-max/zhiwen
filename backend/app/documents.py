"""Document knowledge base: upload, extract, chunk and index into the catalog.

Supports TXT / Markdown / HTML / CSV / JSON / DOCX / PDF. Each document is
split into overlapping chunks; every chunk becomes a searchable catalog entry
whose link opens the document viewer at the matching chunk.
"""
from __future__ import annotations

import html
import io
import json
import re
import uuid
import zipfile
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from . import appdb, config, tenant as tenant_mod

TEXT_EXTS = {".txt", ".md", ".markdown", ".csv", ".json", ".log", ".yaml", ".yml", ".xml", ".html", ".htm"}
SUPPORTED_EXTS = TEXT_EXTS | {".docx", ".pdf"}


def _now() -> str:
    return appdb.now_iso()


def _tenant() -> str:
    return tenant_mod.current_tenant()


def _split_tags(value: Any) -> list[str]:
    if isinstance(value, list):
        raw = [str(x).strip() for x in value]
    else:
        raw = [x.strip() for x in re.split(r"[,，、;；\n]+", str(value or ""))]
    out: list[str] = []
    for item in raw:
        if item and item not in out:
            out.append(item)
    return out


def _decode_text(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


def _strip_html(text: str) -> str:
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>", "\n", text)
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"[ \t]+", " ", text)


def _extract_docx(data: bytes) -> str:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = [n for n in zf.namelist() if n == "word/document.xml" or re.match(r"word/(header|footer)\d*\.xml$", n)]
            if not names:
                raise ValueError("DOCX 中未找到正文")
            parts: list[str] = []
            for name in ["word/document.xml", *[n for n in names if n != "word/document.xml"]]:
                if name not in zf.namelist():
                    continue
                root = ET.fromstring(zf.read(name))
                ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
                for para in root.iter(ns + "p"):
                    texts = [node.text or "" for node in para.iter(ns + "t")]
                    line = "".join(texts).strip()
                    if line:
                        parts.append(line)
            return "\n".join(parts)
    except zipfile.BadZipFile as exc:
        raise ValueError("DOCX 文件损坏或不是有效的 Word 文档") from exc


def _extract_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except Exception as exc:
        raise ValueError("PDF 解析需要安装 pypdf（pip install pypdf）") from exc
    try:
        reader = PdfReader(io.BytesIO(data))
        pages = [(page.extract_text() or "").strip() for page in reader.pages]
        return "\n\n".join(p for p in pages if p)
    except Exception as exc:
        raise ValueError(f"PDF 解析失败：{exc}") from exc


def extract_text(filename: str, content_type: str, data: bytes) -> str:
    ext = Path(filename or "").suffix.lower()
    if ext == ".docx":
        text = _extract_docx(data)
    elif ext == ".pdf":
        text = _extract_pdf(data)
    elif ext in TEXT_EXTS or (content_type or "").startswith("text/"):
        text = _decode_text(data)
        if ext in (".html", ".htm") or "html" in (content_type or ""):
            text = _strip_html(text)
    else:
        raise ValueError("暂不支持该文件类型；支持 TXT / MD / HTML / CSV / JSON / DOCX / PDF")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise ValueError("文档内容为空或无法提取文本")
    if len(text) > config.DOC_MAX_CHARS:
        text = text[: config.DOC_MAX_CHARS]
    return text


def _chunks(text: str) -> list[str]:
    size = max(200, int(config.DOC_CHUNK_SIZE))
    overlap = max(0, min(int(config.DOC_CHUNK_OVERLAP), size // 2))
    paras = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    chunks: list[str] = []
    cur = ""
    for para in paras:
        if len(cur) + len(para) + 1 <= size:
            cur = (cur + "\n" + para).strip()
            continue
        if cur:
            chunks.append(cur)
            cur = ""
        if len(para) <= size:
            cur = para
            continue
        start = 0
        while start < len(para):
            chunks.append(para[start:start + size])
            if start + size >= len(para):
                break
            start += max(1, size - overlap)
    if cur:
        chunks.append(cur)
    return chunks or [text[:size]]


def create_document(
    *,
    title: str = "",
    filename: str = "",
    content_type: str = "",
    data: bytes | None = None,
    content: str | None = None,
    category: str = "",
    tags: Any = None,
    pack_id: str = "",
    uploaded_by: str = "",
) -> dict[str, Any]:
    if data is None:
        data = str(content or "").encode("utf-8")
        filename = filename or "pasted.txt"
        content_type = content_type or "text/plain"
    if not data:
        raise ValueError("文档内容不能为空")
    if len(data) > config.DOC_MAX_MB * 1024 * 1024:
        raise ValueError(f"文件超过大小限制（{config.DOC_MAX_MB} MB）")
    clean_filename = Path(filename or "document.txt").name
    text = extract_text(clean_filename, content_type, data)
    clean_title = str(title or "").strip() or Path(clean_filename).stem or "未命名文档"
    clean_tags = _split_tags(tags)
    chunks = _chunks(text)
    doc_id = "doc-" + uuid.uuid4().hex[:10]
    now = _now()
    with appdb.db() as conn:
        conn.execute(
            "INSERT INTO documents(id, title, filename, content_type, size, category, tags_json, pack_id, text, char_count, chunk_count, uploaded_by, created_at, updated_at, tenant_id) "
            "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (doc_id, clean_title, clean_filename, content_type or "", len(data), str(category or "通用文档").strip(), json.dumps(clean_tags, ensure_ascii=False), str(pack_id or ""), text, len(text), len(chunks), str(uploaded_by or ""), now, now, _tenant()),
        )
        conn.executemany(
            "INSERT INTO document_chunks(document_id, chunk_no, text, char_count) VALUES(?, ?, ?, ?)",
            [(doc_id, i + 1, chunk, len(chunk)) for i, chunk in enumerate(chunks)],
        )
    return get_document(doc_id, include_chunks=False)


def _row_to_doc(row: Any, *, include_text: bool = False) -> dict[str, Any]:
    out = {
        "id": row["id"], "title": row["title"], "filename": row["filename"], "content_type": row["content_type"],
        "size": int(row["size"] or 0), "category": row["category"] or "通用文档",
        "tags": json.loads(row["tags_json"] or "[]"), "pack_id": row["pack_id"] or "",
        "char_count": int(row["char_count"] or 0), "chunk_count": int(row["chunk_count"] or 0),
        "uploaded_by": row["uploaded_by"] or "", "created_at": row["created_at"], "updated_at": row["updated_at"],
    }
    if include_text:
        out["text"] = row["text"] or ""
    return out


def list_documents(query: str = "", category: str = "", limit: int = 100) -> dict[str, Any]:
    sql = "SELECT * FROM documents WHERE tenant_id = ?"
    args: list[Any] = [_tenant()]
    if category:
        sql += " AND category = ?"
        args.append(category)
    if query:
        like = f"%{query.strip()}%"
        sql += " AND (title LIKE ? OR filename LIKE ? OR text LIKE ? OR tags_json LIKE ?)"
        args.extend([like, like, like, like])
    sql += " ORDER BY created_at DESC LIMIT ?"
    args.append(max(1, min(int(limit or 100), 500)))
    with appdb.db() as conn:
        rows = conn.execute(sql, args).fetchall()
        total = conn.execute("SELECT COUNT(*) FROM documents WHERE tenant_id = ?", (_tenant(),)).fetchone()[0]
    docs = []
    for r in rows:
        item = _row_to_doc(r)
        text = r["text"] or ""
        item["snippet"] = re.sub(r"\s+", " ", text)[:160]
        docs.append(item)
    return {"total": int(total), "documents": docs}


def get_document(doc_id: str, *, include_chunks: bool = True) -> dict[str, Any]:
    with appdb.db() as conn:
        row = conn.execute("SELECT * FROM documents WHERE id = ? AND tenant_id = ?", (doc_id, _tenant())).fetchone()
        if not row:
            raise KeyError("文档不存在")
        doc = _row_to_doc(row, include_text=True)
        if include_chunks:
            chunks = conn.execute(
                "SELECT chunk_no, text, char_count FROM document_chunks WHERE document_id = ? ORDER BY chunk_no",
                (doc_id,),
            ).fetchall()
            doc["chunks"] = [{"chunk_no": c["chunk_no"], "text": c["text"], "char_count": c["char_count"]} for c in chunks]
    return doc


def delete_document(doc_id: str) -> bool:
    with appdb.db() as conn:
        row = conn.execute("SELECT id FROM documents WHERE id = ? AND tenant_id = ?", (doc_id, _tenant())).fetchone()
        if not row:
            return False
        conn.execute("DELETE FROM document_chunks WHERE document_id = ?", (doc_id,))
        conn.execute("DELETE FROM documents WHERE id = ? AND tenant_id = ?", (doc_id, _tenant()))
    return True


def stats() -> dict[str, int]:
    with appdb.db() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS documents, COALESCE(SUM(chunk_count), 0) AS chunks, COALESCE(SUM(char_count), 0) AS chars FROM documents WHERE tenant_id = ?",
            (_tenant(),),
        ).fetchone()
    return {"documents": int(row["documents"] or 0), "chunks": int(row["chunks"] or 0), "chars": int(row["chars"] or 0)}


def catalog_entries() -> list[dict[str, Any]]:
    with appdb.db() as conn:
        docs = conn.execute("SELECT * FROM documents WHERE tenant_id = ? ORDER BY created_at DESC", (_tenant(),)).fetchall()
        if not docs:
            return []
        chunks = conn.execute(
            "SELECT c.document_id, c.chunk_no, c.text FROM document_chunks c JOIN documents d ON d.id = c.document_id WHERE d.tenant_id = ? ORDER BY c.document_id, c.chunk_no",
            (_tenant(),),
        ).fetchall()
    by_doc: dict[str, list[Any]] = {}
    for c in chunks:
        by_doc.setdefault(c["document_id"], []).append(c)
    entries: list[dict[str, Any]] = []
    for d in docs:
        tags = json.loads(d["tags_json"] or "[]")
        base_tags = tags + [d["category"] or "通用文档", "文档", "知识库", d["filename"] or ""]
        doc_chunks = by_doc.get(d["id"]) or []
        if not doc_chunks:
            doc_chunks = [{"chunk_no": 1, "text": d["text"] or ""}]
        for c in doc_chunks:
            entries.append({
                "id": f"document:{d['id']}:{c['chunk_no']}",
                "kind": "document",
                "kind_label": "文档",
                "title": d["title"],
                "snippet": c["text"],
                "pack_id": d["pack_id"] or "",
                "scenario": "文档知识库",
                "category": d["category"] or "通用文档",
                "tags": [t for t in base_tags if t],
                "link": f"/#/doc/{d['id']}",
                "link_type": "internal",
                "action": "open",
                "question": "",
                "meta": {
                    "document_id": d["id"], "chunk_no": c["chunk_no"], "filename": d["filename"],
                    "size": int(d["size"] or 0), "char_count": int(d["char_count"] or 0),
                    "chunk_count": int(d["chunk_count"] or 0),
                },
            })
    return entries
