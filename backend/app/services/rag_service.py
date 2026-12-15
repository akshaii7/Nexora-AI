import hashlib
import io
import json
import math
import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types
from pypdf import PdfReader
from sqlalchemy import text

from app.db.session import engine

BACKEND_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_DIR / ".env", override=False)


def _get_gemini_client() -> genai.Client | None:
    api_key = (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()
    if not api_key:
        return None
    return genai.Client(api_key=api_key)


_RAG_TABLE_READY = False
_HAS_DOCS_CACHE: dict[tuple[int, int], tuple[float, bool]] = {}
_HAS_DOCS_TTL = 30.0


def ensure_rag_table() -> None:
    global _RAG_TABLE_READY
    if _RAG_TABLE_READY:
        return
    ddl = """
    CREATE TABLE IF NOT EXISTS rag_chunks (
        id SERIAL PRIMARY KEY,
        conversation_id INTEGER NOT NULL,
        filename VARCHAR(255) NOT NULL,
        chunk_index INTEGER NOT NULL,
        content TEXT NOT NULL,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    );
    ALTER TABLE rag_chunks ADD COLUMN IF NOT EXISTS file_hash VARCHAR(64);
    ALTER TABLE rag_chunks ADD COLUMN IF NOT EXISTS embedding TEXT;
    ALTER TABLE rag_chunks ADD COLUMN IF NOT EXISTS user_id INTEGER NOT NULL DEFAULT 0;
    CREATE INDEX IF NOT EXISTS idx_rag_chunks_conv_id ON rag_chunks (conversation_id);
    CREATE INDEX IF NOT EXISTS idx_rag_chunks_user_conv ON rag_chunks (user_id, conversation_id);
    """
    with engine.begin() as conn:
        for stmt in [s.strip() for s in ddl.split(";") if s.strip()]:
            conn.execute(text(stmt))
    _RAG_TABLE_READY = True


def _ocr_pdf_with_gemini(raw_bytes: bytes) -> str:
    client = _get_gemini_client()
    if not client:
        return ""
    try:
        resp = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[
                types.Part.from_bytes(data=raw_bytes, mime_type="application/pdf"),
                (
                    "Extract all readable text, headings, tables, numbers, and dates from every page of this PDF "
                    "verbatim. Prefix each page with [Page N]. Do NOT summarize or invent text."
                ),
            ],
            config=types.GenerateContentConfig(temperature=0.0),
        )
        return (getattr(resp, "text", None) or "").strip()
    except Exception:
        return ""


def extract_text_from_upload(filename: str, raw_bytes: bytes) -> tuple[str, dict[str, Any]]:
    ext = os.path.splitext((filename or "").lower())[1]
    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(raw_bytes))
        total_pages = len(reader.pages)
        pages_text: list[str] = []
        empty_pages: list[int] = []
        for idx, page in enumerate(reader.pages, start=1):
            page_txt = (page.extract_text() or "").strip()
            if page_txt:
                pages_text.append(f"[Page {idx}]\n{page_txt}")
            else:
                empty_pages.append(idx)

        used_ocr = False
        if empty_pages and (not pages_text or len(empty_pages) == total_pages or len(empty_pages) > 0):
            ocr_txt = _ocr_pdf_with_gemini(raw_bytes)
            if ocr_txt:
                used_ocr = True
                if not pages_text:
                    return ocr_txt, {"total_pages": total_pages, "empty_pages": empty_pages, "ocr_used": True}
                pages_text.append(f"[OCR Extracted Content for Scanned Pages {empty_pages}]\n{ocr_txt}")

        return "\n\n".join(pages_text).strip(), {
            "total_pages": total_pages,
            "empty_pages": empty_pages,
            "ocr_used": used_ocr,
        }

    if ext in {".txt", ".csv", ".md", ".json", ".log"}:
        return raw_bytes.decode("utf-8", errors="ignore").strip(), {"total_pages": 1, "empty_pages": [], "ocr_used": False}

    raise ValueError(f"Unsupported file type '{ext}'. Please upload PDF, TXT, CSV, or MD.")


def chunk_text(full_text: str, words_per_chunk: int = 500, overlap_words: int = 80) -> list[str]:
    normalized = re.sub(r"[ \t]+", " ", full_text)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
    if not normalized:
        return []

    words = normalized.split(" ")
    if len(words) <= words_per_chunk:
        return [normalized]

    chunks: list[str] = []
    step = max(1, words_per_chunk - overlap_words)
    for start in range(0, len(words), step):
        part = " ".join(words[start : start + words_per_chunk]).strip()
        if part:
            chunks.append(part)
        if start + words_per_chunk >= len(words):
            break
    return chunks


def _embed_texts(texts: list[str]) -> list[list[float] | None]:
    if not texts:
        return []
    client = _get_gemini_client()
    if not client:
        return [None] * len(texts)
    try:
        res = client.models.embed_content(model="gemini-embedding-001", contents=texts)
        embeddings = getattr(res, "embeddings", None) or []
        out: list[list[float] | None] = []
        for item in embeddings:
            vals = getattr(item, "values", None)
            out.append(list(vals) if vals else None)
        while len(out) < len(texts):
            out.append(None)
        return out
    except Exception:
        return [None] * len(texts)


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def store_document_chunks(conversation_id: int, filename: str, raw_bytes: bytes, user_id: int = 0) -> dict[str, Any]:
    ensure_rag_table()
    file_hash = hashlib.sha256(raw_bytes).hexdigest()

    with engine.connect() as conn:
        existing = conn.execute(
            text(
                "SELECT COUNT(*) FROM rag_chunks WHERE user_id = :uid AND conversation_id = :cid AND filename = :fname AND file_hash = :fhash"
            ),
            {"uid": user_id, "cid": conversation_id, "fname": filename, "fhash": file_hash},
        ).scalar()
        if existing and int(existing) > 0:
            return {
                "status": "already_indexed",
                "user_id": user_id,
                "conversation_id": conversation_id,
                "filename": filename,
                "chunks_stored": int(existing),
                "characters_extracted": 0,
            }

    extracted, meta = extract_text_from_upload(filename, raw_bytes)
    if not extracted:
        raise ValueError("No readable text could be extracted from the uploaded file (it may be an unreadable scan).")

    chunks = chunk_text(extracted)
    if not chunks:
        raise ValueError("Document text was empty after chunking.")

    vectors = _embed_texts(chunks)

    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM rag_chunks WHERE user_id = :uid AND conversation_id = :cid AND filename = :fname"),
            {"uid": user_id, "cid": conversation_id, "fname": filename},
        )
        for idx, ch in enumerate(chunks):
            vec_json = json.dumps(vectors[idx]) if idx < len(vectors) and vectors[idx] else None
            conn.execute(
                text(
                    """
                    INSERT INTO rag_chunks (user_id, conversation_id, filename, chunk_index, content, file_hash, embedding)
                    VALUES (:uid, :cid, :fname, :idx, :content, :fhash, :emb)
                    """
                ),
                {
                    "uid": user_id,
                    "cid": conversation_id,
                    "fname": filename,
                    "idx": idx,
                    "content": ch,
                    "fhash": file_hash,
                    "emb": vec_json,
                },
            )

    _HAS_DOCS_CACHE.pop((user_id, conversation_id), None)
    return {
        "status": "indexed",
        "user_id": user_id,
        "conversation_id": conversation_id,
        "filename": filename,
        "chunks_stored": len(chunks),
        "characters_extracted": len(extracted),
        **meta,
    }


def search_document_context(conversation_id: int, query: str, top_k: int = 6, user_id: int = 0) -> dict[str, Any]:
    import time as _time
    cache_key = (user_id, conversation_id)
    now_ts = _time.monotonic()
    cached_has = _HAS_DOCS_CACHE.get(cache_key)
    if cached_has and cached_has[0] > now_ts and not cached_has[1]:
        return {
            "found": False,
            "user_id": user_id,
            "conversation_id": conversation_id,
            "matches": 0,
            "context": "",
        }

    ensure_rag_table()
    terms = [t.lower() for t in re.findall(r"[\w]{2,}", query or "", flags=re.UNICODE)]
    is_summary = any(w in (query or "").lower() for w in ("summary", "summarize", "overview", "entire", "whole document"))

    with engine.connect() as conn:
        rows = conn.execute(
            text(
                """
                SELECT filename, chunk_index, content, embedding
                FROM rag_chunks
                WHERE user_id = :uid AND conversation_id = :cid
                ORDER BY chunk_index ASC
                """
            ),
            {"uid": user_id, "cid": conversation_id},
        ).fetchall()

    _HAS_DOCS_CACHE[cache_key] = (now_ts + _HAS_DOCS_TTL, bool(rows))

    if not rows:
        return {
            "found": False,
            "user_id": user_id,
            "conversation_id": conversation_id,
            "matches": 0,
            "context": "",
        }

    if is_summary and len(rows) > top_k:
        max_summary_chunks = min(12, len(rows))
        step = max(1, len(rows) // max_summary_chunks)
        selected_rows = rows[::step][:max_summary_chunks]
        formatted_parts = [
            f"Source: {r[0]} (Chunk {r[1] + 1})\n{r[2]}"
            for r in selected_rows
        ]
        return {
            "found": True,
            "conversation_id": conversation_id,
            "filename": selected_rows[0][0],
            "matches": len(selected_rows),
            "context": "\n\n---\n\n".join(formatted_parts),
        }

    query_vecs = _embed_texts([query or ""])
    q_vec = query_vecs[0] if query_vecs else None

    scored: list[tuple[float, int, str, str]] = []
    seen_contents: set[str] = set()
    for r in rows:
        fname = r[0]
        c_idx = r[1]
        content = r[2] or ""
        if content in seen_contents:
            continue
        seen_contents.add(content)

        kw_score = float(sum(content.lower().count(term) for term in terms)) if terms else 0.0
        sem_score = 0.0
        if q_vec and r[3]:
            try:
                c_vec = json.loads(r[3])
                sem_score = _cosine_similarity(q_vec, c_vec)
            except Exception:
                sem_score = 0.0
        total_score = sem_score * 10.0 + min(kw_score, 10.0) * 0.35
        scored.append((total_score, c_idx, fname, content))

    scored.sort(key=lambda item: (-item[0], item[1]))
    top_items = scored[:top_k]

    formatted_parts = [
        f"Source: {fname} (Chunk {c_idx + 1})\n{content}"
        for _, c_idx, fname, content in top_items
    ]
    return {
        "found": True,
        "conversation_id": conversation_id,
        "filename": top_items[0][2],
        "matches": len(top_items),
        "context": "\n\n---\n\n".join(formatted_parts),
    }


def delete_document_chunks(conversation_id: int, user_id: int = 0, filename: str | None = None) -> dict[str, Any]:
    ensure_rag_table()
    with engine.begin() as conn:
        if filename:
            res = conn.execute(
                text(
                    "DELETE FROM rag_chunks WHERE user_id = :uid AND conversation_id = :cid AND filename = :fname"
                ),
                {"uid": user_id, "cid": conversation_id, "fname": filename},
            )
        else:
            res = conn.execute(
                text("DELETE FROM rag_chunks WHERE user_id = :uid AND conversation_id = :cid"),
                {"uid": user_id, "cid": conversation_id},
            )
        deleted = res.rowcount or 0
    _HAS_DOCS_CACHE.pop((user_id, conversation_id), None)
    return {
        "status": "deleted",
        "user_id": user_id,
        "conversation_id": conversation_id,
        "filename": filename,
        "chunks_deleted": deleted,
    }
