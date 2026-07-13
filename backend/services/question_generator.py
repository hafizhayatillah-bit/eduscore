"""
services/question_generator.py
AI #2 — Generate 10 soal essay per pertemuan (2 per field × 5 field).

Soal dibuat berdasarkan chunk materi yang sudah diingesti ke vector DB.
Disimpan ke tabel questions setelah generate — tidak di-regenerate ulang.
Fallback ke get_mock_soal() jika LLM gagal atau tidak ada chunks.
"""
import asyncio
import json
import logging
from sqlalchemy.orm import Session as DBSession

from ..config import (
    SOAL_PER_FIELD,
    RETRIEVAL_TOP_K_QUESTIONS,
    TEMPERATURE_GENERATE,
    NETWORK_RETRIES_VALIDATED,
    MAX_RETRIES_OUTPUT,
)
from ..db.database import SessionLocal
from ..db.models import Question
from ..services.mock_data import FIELDS, MODULES_BY_ID, get_mock_soal
from ..services.ingestion import retrieve_chunks
from ..services import ollama_client

logger = logging.getLogger(__name__)

# Target taraf kognitif Bloom Taxonomy per kompetensi
BLOOM_TARGET = {
    "konsep":        "C2 (Memahami) — soal menguji pemahaman konsep dan kemampuan menjelaskan dengan kata sendiri",
    "logis":         "C4 (Menganalisis) — soal menguji kemampuan memecah masalah jadi komponen dan menemukan hubungan logis",
    "solving":       "C3 (Mengaplikasikan) — soal menguji kemampuan menerapkan konsep ke situasi konkret",
    "inovasi":       "C5 (Mengevaluasi/Mencipta) — soal menguji kemampuan menilai, membandingkan, atau mengusulkan solusi baru",
    "implementasi":  "C3 (Mengaplikasikan) — soal menguji kemampuan menerapkan konsep secara praktis",
}

def _build_single_soal_prompt(
    field_key: str,
    field_label: str,
    module_title: str,
    chunks: list[str],
    soal_index: int,
    existing_soal_texts: list[str],
) -> tuple[str, str]:
    """Return (system, user) prompt untuk generate TEPAT 1 soal."""
    materi = "\n\n---\n\n".join(chunks) if chunks else f"Topik: {module_title}"
    bloom_target = BLOOM_TARGET.get(field_key, "C2 (Memahami)")

    system = (
        f"Kamu adalah dosen perguruan tinggi yang merancang soal esai untuk kompetensi '{field_label}'. "
        f"Standar kualitas soal yang WAJIB dipenuhi:\n"
        f"- Target taraf kognitif Bloom Taxonomy: {bloom_target}\n"
        f"- Menguji pemahaman mendalam dan kemampuan analisis, bukan hafalan definisi\n"
        f"- Open-ended: tidak ada satu jawaban benar/salah tunggal\n"
        f"- Sesuai tingkat S1: memerlukan elaborasi, bukan jawaban satu kalimat\n"
        f"- Kontekstual terhadap materi yang diberikan\n"
        f"- Maksimal 3 kalimat (2 kalimat konteks + 1 kalimat pertanyaan inti)\n"
        f"Output HANYA JSON object tunggal {{\"text\": \"...\"}} tanpa teks lain."
    )

    diversity_note = ""
    if existing_soal_texts:
        joined = " | ".join(existing_soal_texts)
        diversity_note = (
            f"\nSoal sebelumnya sudah membahas: {joined}\n"
            f"Buat soal BERBEDA yang menguji aspek LAIN dari kompetensi ini.\n"
        )

    user = (
        f"Buat 1 soal esai (soal ke-{soal_index}) untuk kompetensi '{field_label}' "
        f"pada topik '{module_title}'.\n\n"
        f"Materi referensi:\n{materi}\n\n"
        f"PENTING: Soal WAJIB merujuk pada konsep, istilah, contoh, atau kasus spesifik "
        f"yang ADA di materi referensi di atas. "
        f"DILARANG membuat soal generik yang bisa ditanyakan tanpa membaca materi ini.\n"
        f"{diversity_note}\n"
        f"Output format JSON object tunggal (BUKAN array):\n"
        f'{{\"text\": \"teks soal di sini\"}}'
    )
    return system, user


def _build_generator_prompt(
    field_key: str,
    field_label: str,
    module_title: str,
    chunks: list[str],
) -> tuple[str, str]:
    """Return (system, user) prompt untuk generate 2 soal satu field."""
    materi = "\n\n---\n\n".join(chunks) if chunks else f"Topik: {module_title}"
    bloom_target = BLOOM_TARGET.get(field_key, "C2 (Memahami)")

    
    system = (
        f"Kamu adalah dosen perguruan tinggi yang merancang soal esai untuk kompetensi '{field_label}'. "
        f"Standar kualitas soal yang WAJIB dipenuhi:\n"
        f"- Target taraf kognitif Bloom Taxonomy: {bloom_target}\n"
        f"- Menguji pemahaman mendalam dan kemampuan analisis, bukan hafalan definisi\n"
        f"- Open-ended: tidak ada satu jawaban benar/salah tunggal\n"
        f"- Sesuai tingkat S1: memerlukan elaborasi, bukan jawaban satu kalimat\n"
        f"- Kontekstual terhadap materi yang diberikan\n"
        f"- SETIAP soal individual maksimal 3 kalimat (2 kalimat konteks + "
        f"1 kalimat pertanyaan inti). Constraint ini berlaku UNTUK MASING-MASING "
        f"dari {SOAL_PER_FIELD} soal yang diminta, BUKAN gabungan keduanya.\n"
        f"- WAJIB hasilkan TEPAT {SOAL_PER_FIELD} soal — array dengan "
        f"{SOAL_PER_FIELD} elemen, tidak kurang tidak lebih.\n"
        f"Output HANYA JSON array tanpa teks lain."
    )
    user = (
        f"Buat {SOAL_PER_FIELD} soal esai untuk kompetensi '{field_label}' "
        f"pada topik '{module_title}'.\n\n"
        f"Materi referensi:\n{materi}\n\n"
        f"PENTING: Soal WAJIB merujuk pada konsep, istilah, contoh, atau kasus spesifik "
        f"yang ADA di materi referensi di atas. "
        f"DILARANG membuat soal generik yang bisa ditanyakan tanpa membaca materi ini.\n\n"
        f"INGAT: Array di bawah ini HARUS berisi {SOAL_PER_FIELD} object, "
        f"satu untuk tiap soal. JANGAN hanya return 1 object.\n\n"
        f"Output format JSON array (CONTOH dengan {SOAL_PER_FIELD} elemen):\n"
        f'[{{"index": 1, "text": "..."}}, {{"index": 2, "text": "..."}}]'
    )
    return system, user


async def _generate_single_soal(
    field_key: str,
    field_label: str,
    module_title: str,
    chunks: list[str],
    soal_index: int,
    existing_soal_texts: list[str],
) -> str | None:
    """
    Generate TEPAT 1 soal via 1 LLM call.
    Return teks soal (str) atau None kalau gagal setelah retry.
    """
    system, user = _build_single_soal_prompt(
        field_key, field_label, module_title, chunks, soal_index, existing_soal_texts
    )
    for attempt in range(MAX_RETRIES_OUTPUT):
        try:
            raw = await ollama_client.chat(
                messages=[{"role": "user", "content": user}],
                system=system,
                temperature=TEMPERATURE_GENERATE,
                format="json",
                max_retries=NETWORK_RETRIES_VALIDATED,
            )
            parsed = json.loads(raw)
            if isinstance(parsed, dict):
                text = (
                    parsed.get("text") or parsed.get("soal") or parsed.get("content")
                    or parsed.get("question") or parsed.get("pertanyaan") or ""
                )
            elif isinstance(parsed, str):
                text = parsed
            else:
                raise ValueError(f"Output bukan object atau string: {type(parsed).__name__}")
            if not text or not text.strip():
                raise ValueError("Field 'text' kosong")
            return text.strip()
        except Exception as e:
            logger.warning(
                "Generate soal '%s' index %d attempt %d gagal: %s: %s",
                field_key, soal_index, attempt + 1, type(e).__name__, repr(e),
            )
    return None


async def _generate_field_questions(
    field: dict,
    module_id: int,
    module_title: str,
    session_id: str,
) -> list[dict]:
    """
    Generate 2 soal untuk satu field.
    Membuat DB session sendiri untuk retrieval agar aman dipanggil paralel.
    Return list of {"field_key", "soal_index", "content", "source"}.
    """
    field_key   = field["key"]
    field_label = field["label"]

    # Buat session terpisah per coroutine — hindari race condition shared session
    db_retrieval = SessionLocal()
    try:
        chunks = await retrieve_chunks(
            query=f"{field_label}: konsep, penerapan, dan analisis dalam konteks {module_title}",
            module_id=module_id,
            db=db_retrieval,
            top_k=RETRIEVAL_TOP_K_QUESTIONS,
        )
    except Exception:
        chunks = []
    finally:
        db_retrieval.close()

    results = []
    for soal_idx in range(1, SOAL_PER_FIELD + 1):
        existing_texts = [r["content"] for r in results]
        soal_text = await _generate_single_soal(
            field_key, field_label, module_title, chunks, soal_idx, existing_texts
        )
        if soal_text:
            results.append({
                "field_key":  field_key,
                "soal_index": soal_idx,
                "content":    soal_text,
                "source":     "llm",
            })

    if len(results) == SOAL_PER_FIELD:
        return results
    logger.warning("Field '%s' fallback ke mock soal.", field_key)
    mock = [s for s in get_mock_soal(module_id) if s["field_key"] == field_key]
    return [
        {
            "field_key":  field_key,
            "soal_index": i + 1,
            "content":    s["content"],
            "source":     "mock_fallback",
        }
        for i, s in enumerate(mock[:SOAL_PER_FIELD])
    ]


async def generate_questions(module_id: int, session_id: str) -> int:
    """
    Generate 10 soal (5 field × 2) untuk satu pertemuan dan simpan ke DB.
    Hapus soal lama untuk session ini sebelum generate baru.
    Return jumlah soal yang berhasil disimpan.

    Session DB dibuat sendiri agar aman dipanggil via BackgroundTasks.
    """
    mod = MODULES_BY_ID.get(module_id)
    if not mod:
        logger.error("generate_questions: module_id %s tidak ditemukan.", module_id)
        return 0

    module_title = mod.get("title", f"Modul {module_id}")

    db: DBSession = SessionLocal()
    try:
        # Generate semua field paralel dulu — baru hapus data lama setelah semua berhasil
        tasks = [
            _generate_field_questions(field, module_id, module_title, session_id)
            for field in FIELDS
        ]
        all_results = await asyncio.gather(*tasks, return_exceptions=True)

        # Hapus soal lama HANYA setelah generate sukses — atomic replace
        db.query(Question).filter(Question.session_id == session_id).delete()

        saved = 0
        for i, field_results in enumerate(all_results):
            if isinstance(field_results, Exception):
                logger.warning(
                    "generate_questions: field '%s' gagal — fallback ke mock. Error: %s: %s",
                    FIELDS[i]["key"], type(field_results).__name__, repr(field_results),
                )
                mock = [s for s in get_mock_soal(module_id) if s["field_key"] == FIELDS[i]["key"]]
                field_results = [
                    {
                        "field_key":  s["field_key"],
                        "soal_index": j + 1,
                        "content":    s["content"],
                        "source":     "mock_fallback",
                    }
                    for j, s in enumerate(mock[:SOAL_PER_FIELD])
                ]
            for item in field_results:
                db.add(Question(
                    module_id=module_id,
                    session_id=session_id,
                    field_key=item["field_key"],
                    soal_index=item["soal_index"],
                    content=item["content"],
                    source=item["source"],
                ))
                saved += 1

        db.commit()
        logger.info("generate_questions: %d soal disimpan untuk session %s.", saved, session_id)
        return saved

    except Exception as e:
        db.rollback()
        logger.error("generate_questions gagal untuk session %s: %s", session_id, e)
        raise
    finally:
        db.close()


def get_questions_from_db(session_id: str, db: DBSession) -> list[dict]:
    """
    Ambil soal dari DB untuk satu session.
    Return format yang kompatibel dengan get_mock_soal().
    """
    questions = (
        db.query(Question)
        .filter(Question.session_id == session_id)
        .order_by(Question.field_key, Question.soal_index)
        .all()
    )
    return [
        {
            "soal_id":    f"{q.module_id}_{q.field_key}_{q.soal_index}",
            "soal_index": q.soal_index,
            "field_key":  q.field_key,
            "content":    q.content,
            "source":     q.source,
        }
        for q in questions
    ]
