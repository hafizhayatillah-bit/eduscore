import io
import re
import asyncio
import logging
import math
import pdfplumber
from pathlib import Path
from sqlalchemy import text

from ..db.database import SessionLocal
from ..db.models import DocumentChunk
from . import ollama_client

logger = logging.getLogger("eduscore.rag")

# ── KONFIGURASI PIPELINE ──────────────────────────────────────────────────
CHUNK_SIZE    = 1200
CHUNK_OVERLAP = 250
EMBED_BATCH   = 5
# Direktori penyimpanan PDF materi (dibuat otomatis saat upload pertama)
_BACKEND_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR   = _BACKEND_DIR / "uploads" / "materi"
# ── Guard: modul yang sedang aktif di-ingest (race condition soft-lock) ──────
_ingesting_modules: set[int] = set()


def extract_text_from_pdf(pdf_bytes: bytes) -> str:
    """Ekstrak seluruh teks dari PDF (bytes)."""
    text_parts = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            t = page.extract_text()
            if t:
                text_parts.append(t.strip())
    return "\n\n".join(text_parts)


def split_into_chunks(text: str) -> list[str]:
    """
    Split teks menjadi chunk dengan batas kalimat yang utuh.
    Aman dari ranjau dokumen termasuk penomoran multi-digit (Pasal 11, Bab 105).
    """
    sentence_boundary = re.compile(
        r'(?<!\b[A-Z])'
        r'(?<!\bDr)(?<!\bProf)'
        r'(?<!\bPT)(?<!\bCV)'
        r'(?<!\b\d)'
        r'(?<!\b\d{2})'
        r'(?<!\b\d{3})'
        r'(?<=[.!?])'
        r'\s+'
    )

    sentences = sentence_boundary.split(text)

    chunks = []
    current_chunk = []
    current_length = 0

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue

        sentence_len = len(sentence)

        # Fail-safe: kalimat raksasa yang melebihi CHUNK_SIZE
        if sentence_len > CHUNK_SIZE:
            if current_chunk:
                chunks.append(" ".join(current_chunk))
                current_chunk = []
                current_length = 0
            start = 0
            while start < sentence_len:
                end = start + CHUNK_SIZE
                chunks.append(sentence[start:end].strip())
                start += CHUNK_SIZE - CHUNK_OVERLAP
            continue

        if current_length + sentence_len + (1 if current_chunk else 0) <= CHUNK_SIZE:
            current_chunk.append(sentence)
            current_length += sentence_len + (1 if len(current_chunk) > 1 else 0)
        else:
            chunks.append(" ".join(current_chunk))

            # Overlap berbasis kalimat utuh
            overlap_chunk = []
            overlap_len = 0
            for s in reversed(current_chunk):
                if overlap_len + len(s) + (1 if overlap_chunk else 0) <= CHUNK_OVERLAP:
                    overlap_chunk.insert(0, s)
                    overlap_len += len(s) + 1
                else:
                    break

            current_chunk = overlap_chunk + [sentence]
            current_length = sum(len(s) for s in current_chunk) + len(current_chunk) - 1

    if current_chunk:
        chunks.append(" ".join(current_chunk))

    return chunks


async def _embed_with_semaphore(sem: asyncio.Semaphore, chunk_text: str, idx: int) -> tuple[int, list[float] | None]:
    """Worker dengan Semaphore + Soft Fail (kembalikan None jika Ollama timeout/gagal)."""
    async with sem:
        try:
            vec = await ollama_client.embed(chunk_text)
            return idx, vec
        except Exception as e:
            logger.error("Gagal embed chunk idx [%d]: %s", idx, e)
            return idx, None


async def ingest_pdf(module_id: int, pdf_bytes: bytes) -> int:
    """
    Pipeline ingestion: PDF bytes → simpan ke disk → chunks → embeddings → simpan DB.
    Session DB dikelola internal agar aman dipanggil via BackgroundTasks.
    Soft-fail: chunk yang gagal di-embed disimpan dengan embedding=None.
    Return jumlah chunk yang tersimpan.
    """
    _ingesting_modules.add(module_id)
    try:
        # ── Simpan PDF ke disk (overwrite jika sudah ada) ─────────────────────
        module_upload_dir = UPLOAD_DIR / str(module_id)
        module_upload_dir.mkdir(parents=True, exist_ok=True)
        pdf_path = module_upload_dir / "materi.pdf"
        pdf_path.write_bytes(pdf_bytes)  # overwrite otomatis jika file sudah ada
        logger.info("PDF disimpan: %s (%d bytes)", pdf_path, len(pdf_bytes))

        text_data = await asyncio.to_thread(extract_text_from_pdf, pdf_bytes)
        if not text_data.strip():
            return 0

        chunks = split_into_chunks(text_data)
        if not chunks:
            return 0

        sem = asyncio.Semaphore(EMBED_BATCH)
        tasks = [_embed_with_semaphore(sem, chunk, idx) for idx, chunk in enumerate(chunks)]
        results = await asyncio.gather(*tasks)

        embeddings_map = {idx: vec for idx, vec in results}

        db = SessionLocal()
        try:
            db.query(DocumentChunk).filter(DocumentChunk.module_id == module_id).delete()

            chunks_to_save = [
                DocumentChunk(
                    module_id=module_id,
                    chunk_idx=idx,
                    content=chunk_text,
                    embedding=embeddings_map.get(idx),
                )
                for idx, chunk_text in enumerate(chunks)
            ]
            db.bulk_save_objects(chunks_to_save)
            db.commit()
            return len(chunks)
        except Exception as e:
            db.rollback()
            logger.critical("Database write gagal pada module_id %d: %s", module_id, e)
            raise
        finally:
            db.close()
    finally:
        _ingesting_modules.discard(module_id)


async def retrieve_chunks(query: str, module_id: int, db, top_k: int = 5) -> list[str]:
    """Vector search dengan DEBUG logging untuk memantau kualitas similarity score."""
    if module_id in _ingesting_modules:
        logger.warning(
            "retrieve_chunks: module %s sedang di-reingest, "
            "menunggu 2 detik sebelum retry sekali...", module_id
        )
        await asyncio.sleep(2)
        if module_id in _ingesting_modules:
            logger.error(
                "retrieve_chunks: module %s MASIH di-reingest setelah "
                "menunggu — return chunks kosong untuk hindari data corrupt",
                module_id
            )
            return []

    import os

    logger.debug("=== RAG RETRIEVE DEBUG ===")
    logger.debug("  query    : %s", query)
    logger.debug("  module_id: %d", module_id)
    logger.debug("  top_k    : %d", top_k)

    query_vec = await ollama_client.embed(query)
    db_url = os.getenv("DATABASE_URL", "")

    if not db_url.startswith("sqlite"):
        result = db.execute(
            text("""
                SELECT chunk_idx, (1 - (embedding <=> CAST(:vec AS vector))) AS similarity, content
                FROM document_chunks
                WHERE module_id = :module_id AND embedding IS NOT NULL
                ORDER BY embedding <=> CAST(:vec AS vector)
                LIMIT :k
            """),
            {"module_id": module_id, "vec": str(query_vec), "k": top_k},
        ).fetchall()

        logger.debug("  chunks retrieved (pgvector): %d", len(result))
        for row in result:
            logger.debug("  [%d] similarity=%.4f | %s…", row[0], row[1], row[2][:80].replace("\n", " "))
        logger.debug("=== END RAG DEBUG ===")
        return [row[2] for row in result]

    # ── SQLite fallback ────────────────────────────────────────────────────
    chunks = db.query(DocumentChunk).filter(
        DocumentChunk.module_id == module_id,
        DocumentChunk.embedding.isnot(None),
    ).all()

    if not chunks:
        logger.warning("  chunks retrieved (sqlite): 0 — tidak ada chunk ber-embedding")
        logger.debug("=== END RAG DEBUG ===")
        return []

    def cosine_similarity(a: list[float], b: list[float]) -> float:
        dot   = sum(x * y for x, y in zip(a, b))
        mag_a = math.sqrt(sum(x * x for x in a))
        mag_b = math.sqrt(sum(x * x for x in b))
        if mag_a == 0 or mag_b == 0:
            return 0.0
        return dot / (mag_a * mag_b)

    scored = [
        (cosine_similarity(query_vec, c.embedding), c.chunk_idx, c.content)
        for c in chunks
    ]
    scored.sort(key=lambda x: x[0], reverse=True)

    logger.debug("  chunks retrieved (sqlite): %d", len(scored[:top_k]))
    for score, idx, content in scored[:top_k]:
        logger.debug("  [%d] similarity=%.4f | %s…", idx, score, content[:80].replace("\n", " "))
    logger.debug("=== END RAG DEBUG ===")

    return [content for _, _, content in scored[:top_k]]

