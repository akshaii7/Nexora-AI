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
    CREATE TABLE IF NOT EXISTS rag_documents (
        id SERIAL PRIMARY KEY,
        user_id INTEGER NOT NULL,
        conversation_id INTEGER NOT NULL,
        filename VARCHAR(255) NOT NULL,
        file_hash VARCHAR(64),
        status VARCHAR(20) NOT NULL DEFAULT 'indexing',
        chunks_stored INTEGER NOT NULL DEFAULT 0,
        error_message TEXT,
        created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
        UNIQUE (user_id, conversation_id, filename)
    );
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


def _embed_texts(texts: list[str], batch_size: int = 32) -> list[list[float] | None]:
    if not texts:
        return []
    client = _get_gemini_client()
    if not client:
        return [None] * len(texts)
    out: list[list[float] | None] = []
    for start in range(0, len(texts), batch_size):
        batch = texts[start : start + batch_size]
        try:
            res = client.models.embed_content(model="gemini-embedding-001", contents=batch)
            embeddings = getattr(res, "embeddings", None) or []
            for item in embeddings:
                vals = getattr(item, "values", None)
                out.append(list(vals) if vals else None)
            while len(out) < start + len(batch):
                out.append(None)
        except Exception:
            out.extend([None] * len(batch))
    return out


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return dot / (na * nb)


def _touch_document_updated_at(user_id: int, conversation_id: int, filename: str) -> None:
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    UPDATE rag_documents
                    SET updated_at = CURRENT_TIMESTAMP
                    WHERE user_id = :uid AND conversation_id = :cid AND filename = :fname
                    """
                ),
                {"uid": user_id, "cid": conversation_id, "fname": filename},
            )
    except Exception:
        pass


def begin_document_indexing(conversation_id: int, filename: str, raw_bytes: bytes, user_id: int = 0) -> dict[str, Any]:
    ensure_rag_table()
    file_hash = hashlib.sha256(raw_bytes).hexdigest()

    with engine.begin() as conn:
        row = conn.execute(
            text(
                """
                SELECT status, file_hash, chunks_stored
                FROM rag_documents
                WHERE user_id = :uid AND conversation_id = :cid AND filename = :fname
                """
            ),
            {"uid": user_id, "cid": conversation_id, "fname": filename},
        ).fetchone()
        if row and row[0] == "ready" and row[1] == file_hash and int(row[2] or 0) > 0:
            return {
                "status": "ready",
                "already_indexed": True,
                "user_id": user_id,
                "conversation_id": conversation_id,
                "filename": filename,
                "chunks_stored": int(row[2]),
            }

        conn.execute(
            text(
                """
                INSERT INTO rag_documents (user_id, conversation_id, filename, file_hash, status, chunks_stored, error_message, updated_at)
                VALUES (:uid, :cid, :fname, :fhash, 'indexing', 0, NULL, CURRENT_TIMESTAMP)
                ON CONFLICT (user_id, conversation_id, filename)
                DO UPDATE SET
                    file_hash = EXCLUDED.file_hash,
                    status = 'indexing',
                    chunks_stored = 0,
                    error_message = NULL,
                    updated_at = CURRENT_TIMESTAMP
                """
            ),
            {"uid": user_id, "cid": conversation_id, "fname": filename, "fhash": file_hash},
        )

    _HAS_DOCS_CACHE.pop((user_id, conversation_id), None)
    return {
        "status": "indexing",
        "already_indexed": False,
        "user_id": user_id,
        "conversation_id": conversation_id,
        "filename": filename,
        "chunks_stored": 0,
    }


def index_document_background(conversation_id: int, filename: str, raw_bytes: bytes, user_id: int = 0) -> dict[str, Any]:
    """Synchronous worker function for FastAPI BackgroundTasks (never blocks asyncio loop)."""
    try:
        return store_document_chunks(
            conversation_id=conversation_id,
            filename=filename,
            raw_bytes=raw_bytes,
            user_id=user_id,
        )
    except Exception as exc:
        err_msg = str(exc)[:300] or "Indexing failed."
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        """
                        UPDATE rag_documents
                        SET status = 'failed', error_message = :err, updated_at = CURRENT_TIMESTAMP
                        WHERE user_id = :uid AND conversation_id = :cid AND filename = :fname
                        """
                    ),
                    {"uid": user_id, "cid": conversation_id, "fname": filename, "err": err_msg},
                )
        except Exception:
            pass
        _HAS_DOCS_CACHE.pop((user_id, conversation_id), None)
        return {
            "status": "failed",
            "user_id": user_id,
            "conversation_id": conversation_id,
            "filename": filename,
            "error": err_msg,
        }


def get_document_statuses(conversation_id: int, user_id: int = 0) -> list[dict[str, Any]]:
    ensure_rag_table()
    with engine.begin() as conn:
        conn.execute(
            text(
                """
                UPDATE rag_documents
                SET status = 'failed',
                    error_message = 'Indexing timed out after 10 minutes. Please re-upload.',
                    updated_at = CURRENT_TIMESTAMP
                WHERE user_id = :uid
                  AND conversation_id = :cid
                  AND status = 'indexing'
                  AND updated_at < (CURRENT_TIMESTAMP - INTERVAL '10 minutes')
                """
            ),
            {"uid": user_id, "cid": conversation_id},
        )
        rows = conn.execute(
            text(
                """
                SELECT filename, status, chunks_stored, error_message
                FROM rag_documents
                WHERE user_id = :uid AND conversation_id = :cid
                ORDER BY created_at ASC, id ASC
                """
            ),
            {"uid": user_id, "cid": conversation_id},
        ).fetchall()
    return [
        {
            "filename": r[0],
            "status": r[1],
            "chunks_stored": int(r[2] or 0),
            "error_message": r[3] or "",
        }
        for r in rows
    ]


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
            with engine.begin() as wconn:
                wconn.execute(
                    text(
                        """
                        INSERT INTO rag_documents (user_id, conversation_id, filename, file_hash, status, chunks_stored, error_message, updated_at)
                        VALUES (:uid, :cid, :fname, :fhash, 'ready', :cnt, NULL, CURRENT_TIMESTAMP)
                        ON CONFLICT (user_id, conversation_id, filename)
                        DO UPDATE SET file_hash = EXCLUDED.file_hash, status = 'ready', chunks_stored = EXCLUDED.chunks_stored, error_message = NULL, updated_at = CURRENT_TIMESTAMP
                        """
                    ),
                    {"uid": user_id, "cid": conversation_id, "fname": filename, "fhash": file_hash, "cnt": int(existing)},
                )
            return {
                "status": "ready",
                "already_indexed": True,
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

    _touch_document_updated_at(user_id, conversation_id, filename)
    vectors = _embed_texts(chunks)

    params_batch = [
        {
            "uid": user_id,
            "cid": conversation_id,
            "fname": filename,
            "idx": idx,
            "content": ch,
            "fhash": file_hash,
            "emb": (json.dumps(vectors[idx]) if idx < len(vectors) and vectors[idx] else None),
        }
        for idx, ch in enumerate(chunks)
    ]

    with engine.begin() as conn:
        conn.execute(
            text("DELETE FROM rag_chunks WHERE user_id = :uid AND conversation_id = :cid AND filename = :fname"),
            {"uid": user_id, "cid": conversation_id, "fname": filename},
        )
        conn.execute(
            text(
                """
                INSERT INTO rag_chunks (user_id, conversation_id, filename, chunk_index, content, file_hash, embedding)
                VALUES (:uid, :cid, :fname, :idx, :content, :fhash, :emb)
                """
            ),
            params_batch,
        )
        conn.execute(
            text(
                """
                INSERT INTO rag_documents (user_id, conversation_id, filename, file_hash, status, chunks_stored, error_message, updated_at)
                VALUES (:uid, :cid, :fname, :fhash, 'ready', :cnt, NULL, CURRENT_TIMESTAMP)
                ON CONFLICT (user_id, conversation_id, filename)
                DO UPDATE SET
                    file_hash = EXCLUDED.file_hash,
                    status = 'ready',
                    chunks_stored = EXCLUDED.chunks_stored,
                    error_message = NULL,
                    updated_at = CURRENT_TIMESTAMP
                """
            ),
            {"uid": user_id, "cid": conversation_id, "fname": filename, "fhash": file_hash, "cnt": len(chunks)},
        )

    _HAS_DOCS_CACHE.pop((user_id, conversation_id), None)
    return {
        "status": "ready",
        "user_id": user_id,
        "conversation_id": conversation_id,
        "filename": filename,
        "chunks_stored": len(chunks),
        "characters_extracted": len(extracted),
        **meta,
    }


def _extract_page_label(content: str, chunk_index: int) -> str:
    pages = re.findall(r"\[Page\s+(\d+)\]", content or "")
    if pages:
        uniq = list(dict.fromkeys(pages))
        if len(uniq) == 1:
            return f"Page {uniq[0]}"
        return f"Pages {uniq[0]}-{uniq[-1]}"
    return f"Chunk {chunk_index + 1}"


def search_document_context(conversation_id: int, query: str, top_k: int = 6, user_id: int = 0) -> dict[str, Any]:
    import time as _time
    MAX_TOTAL_CHUNKS = 12
    cache_key = (user_id, conversation_id)
    now_ts = _time.monotonic()
    cached_has = _HAS_DOCS_CACHE.get(cache_key)
    if cached_has and cached_has[0] > now_ts and not cached_has[1]:
        return {
            "found": False,
            "user_id": user_id,
            "conversation_id": conversation_id,
            "matches": 0,
            "filenames": [],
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
                ORDER BY filename ASC, chunk_index ASC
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
            "filenames": [],
            "context": "",
        }

    # Group rows by filename for balanced per-document retrieval
    by_file: dict[str, list[tuple[str, int, str, Any]]] = {}
    for r in rows:
        by_file.setdefault(r[0], []).append((r[0], r[1], r[2] or "", r[3]))

    filenames = list(by_file.keys())
    num_docs = len(filenames)
    cap = min(MAX_TOTAL_CHUNKS, max(top_k, num_docs * 3))

    # Fast path: if all chunks across all files fit within cap, return them directly without query embedding
    if len(rows) <= cap:
        formatted_parts = [
            f"File: {r[0]} | {_extract_page_label(r[2], r[1])}\n{r[2]}"
            for r in rows
        ]
        return {
            "found": True,
            "conversation_id": conversation_id,
            "filename": filenames[0],
            "filenames": filenames,
            "matches": len(rows),
            "context": "\n\n---\n\n".join(formatted_parts),
        }

    if is_summary:
        per_doc_limit = max(1, cap // num_docs)
        selected_rows = []
        for fname in filenames:
            f_rows = by_file[fname]
            step = max(1, len(f_rows) // per_doc_limit)
            selected_rows.extend(f_rows[::step][:per_doc_limit])
        selected_rows = selected_rows[:cap]
        formatted_parts = [
            f"File: {r[0]} | {_extract_page_label(r[2], r[1])}\n{r[2]}"
            for r in selected_rows
        ]
        return {
            "found": True,
            "conversation_id": conversation_id,
            "filename": filenames[0],
            "filenames": filenames,
            "matches": len(selected_rows),
            "context": "\n\n---\n\n".join(formatted_parts),
        }

    query_vecs = _embed_texts([query or ""])
    q_vec = query_vecs[0] if query_vecs else None

    per_doc_scored: dict[str, list[tuple[float, int, str, str]]] = {}
    seen_contents: set[str] = set()
    for fname, f_rows in by_file.items():
        items: list[tuple[float, int, str, str]] = []
        for r in f_rows:
            c_idx = r[1]
            content = r[2]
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
            items.append((total_score, c_idx, fname, content))
        items.sort(key=lambda item: (-item[0], item[1]))
        per_doc_scored[fname] = items

    # Guarantee top chunks from EACH document first, then fill remaining up to cap
    per_doc_quota = max(1, cap // num_docs)
    chosen: list[tuple[float, int, str, str]] = []
    leftovers: list[tuple[float, int, str, str]] = []
    for fname in filenames:
        f_items = per_doc_scored.get(fname, [])
        chosen.extend(f_items[:per_doc_quota])
        leftovers.extend(f_items[per_doc_quota:])

    if len(chosen) < cap and leftovers:
        leftovers.sort(key=lambda item: (-item[0], item[1]))
        chosen.extend(leftovers[: cap - len(chosen)])

    chosen = chosen[:cap]
    formatted_parts = [
        f"File: {fname} | {_extract_page_label(content, c_idx)}\n{content}"
        for _, c_idx, fname, content in chosen
    ]
    return {
        "found": True,
        "conversation_id": conversation_id,
        "filename": filenames[0],
        "filenames": filenames,
        "matches": len(chosen),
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
            conn.execute(
                text(
                    "DELETE FROM rag_documents WHERE user_id = :uid AND conversation_id = :cid AND filename = :fname"
                ),
                {"uid": user_id, "cid": conversation_id, "fname": filename},
            )
        else:
            res = conn.execute(
                text("DELETE FROM rag_chunks WHERE user_id = :uid AND conversation_id = :cid"),
                {"uid": user_id, "cid": conversation_id},
            )
            conn.execute(
                text("DELETE FROM rag_documents WHERE user_id = :uid AND conversation_id = :cid"),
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
