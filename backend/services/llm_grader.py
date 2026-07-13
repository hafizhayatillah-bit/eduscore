"""
services/llm_grader.py
AI #3 — Essay Grader menggunakan LLM binary rubric evaluation.

Alur per field:
  retrieve top-k chunks → soal + jawaban + rubrik + materi → LLM (temperature=0) → JSON binary {"kat": 0/1} → skor

5 field di-grade secara paralel via asyncio.gather.
Tiap field retrieve chunks-nya sendiri dengan DB session terpisah (aman paralel).
Fallback ke mock_grade_field jika LLM gagal setelah retry.
"""
import asyncio
import json
import logging
from pydantic import BaseModel, model_validator
from sqlalchemy.orm import Session as DBSession

from ..config import MAX_RETRIES_OUTPUT, TEMPERATURE_GRADE, NETWORK_RETRIES_VALIDATED, RETRIEVAL_TOP_K_GRADER
from ..db.database import SessionLocal
from ..db.models import SecondChanceQuestion
from .mock_data import RUBRIC, FIELDS, MODULES_BY_ID
from .grader import mock_grade_field
from .ingestion import retrieve_chunks
from . import ollama_client

logger = logging.getLogger(__name__)

# ── Konstanta jawaban kosong ──────────────────────────────────────────────────
# Nilai yang dikirim frontend saat mahasiswa tidak mengisi textarea.
# Lihat js/App.js: ta.value.trim() || '(tidak dijawab)'
EMPTY_MARKERS: frozenset = frozenset({"(tidak dijawab)", ""})


def _is_empty_answer(text) -> bool:
    """Return True jika jawaban dianggap kosong/tidak dijawab."""
    if text is None:
        return True
    stripped = str(text).strip()
    return stripped == "" or stripped.lower() in EMPTY_MARKERS


# ── Pydantic schema untuk validasi output LLM ────────────────────────────────

class FieldGradeResult(BaseModel):
    """Hasil grading satu field: binary per kategori + skor kalkulasi."""
    field_key:  str
    score:      float            # 0–100
    binary_raw: dict[str, int]   # {"kategori...": 0|1, ...}
    categories: int
    source:     str = "llm"      # "llm" | "mock_fallback"

    @model_validator(mode="after")
    def validate_binary_values(self) -> "FieldGradeResult":
        for k, v in self.binary_raw.items():
            if v not in (0, 1):
                raise ValueError(f"binary_raw['{k}'] harus 0 atau 1, dapat: {v}")
        return self


# ── Prompt builder ────────────────────────────────────────────────────────────

def _build_grading_prompt(
    field_key: str,
    field_label: str,
    soal_pairs: list[dict],   # [{"soal": "...", "jawaban": "..."}]
    categories: list[str],
    chunks: list[str],
) -> tuple[str, str]:
    """
    Prompt Master yang lebih stabil untuk grading.
    Return (system_prompt, user_prompt) untuk satu field.
    Output LLM harus berupa JSON: {"0": 1, "1": 0, ...} — index sebagai key.
    """
    materi_block = "\n\n---\n\n".join(chunks) if chunks else "Tidak ada materi referensi tambahan."
    materi_section = f"\n\n=== MATERI REFERENSI ===\n{materi_block}" if chunks else ""

    rubrik_lines = [f"{i}. {cat}" for i, cat in enumerate(categories)]
    rubrik_block = "\n".join(rubrik_lines)

    soal_block = ""
    for i, pair in enumerate(soal_pairs, 1):
        jawaban = pair.get("jawaban", "").strip()
        if not jawaban or jawaban.lower() in {"(tidak dijawab)", ""}:
            jawaban_display = "(TIDAK DIJAWAB)"
        else:
            jawaban_display = jawaban[:1500] + "..." if len(jawaban) > 1500 else jawaban

        soal_block += f"\nSoal {i}:\n{pair.get('soal', '')}\n"
        soal_block += f"Jawaban Mahasiswa:\n{jawaban_display}\n"

    system_prompt = f"""Kamu adalah penilai esai yang objektif, teliti, dan konsisten untuk mata kuliah ini.

Tugasmu:
Menilai apakah jawaban mahasiswa memenuhi setiap kategori rubrik (binary: 1 = terpenuhi, 0 = tidak terpenuhi).

Aturan penting:
- Gunakan materi referensi yang diberikan sebagai acuan utama.
- Nilai berdasarkan kualitas, kedalaman, dan ketepatan jawaban.
- Jika jawaban kosong/tidak dijawab → semua kategori bernilai 0.
- Jawab dengan jujur sesuai rubrik, jangan terlalu mudah memberi nilai tinggi.

Output WAJIB berupa JSON valid dengan format berikut:
{{
  "0": 0 atau 1,
  "1": 0 atau 1,
  ...
}}

Jangan tambahkan penjelasan, jangan tambahkan ```json, jangan tambahkan teks apapun di luar JSON.
"""

    user_prompt = f"""Nilai jawaban mahasiswa untuk kompetensi: **{field_label}**

{soal_block}

=== RUBRIK PENILAIAN ({len(categories)} kategori) ===
{rubrik_block}
{materi_section}

Tugas:
Tentukan nilai 0 atau 1 untuk setiap kategori di atas.
Pastikan semua key dari "0" sampai "{len(categories)-1}" ada di JSON.

Output HANYA JSON:
"""

    return system_prompt, user_prompt


# ── Single field grader dengan retry ─────────────────────────────────────────

async def _grade_field(
    field_key: str,
    soal_pairs: list[dict],
    module_id: int,
    session_id: str,
) -> FieldGradeResult:
    """
    Grade satu field. Retrieve top-k chunks relevan dulu, lalu retry MAX_RETRY kali
    jika output LLM tidak valid JSON.
    Fallback ke mock_grade_field jika semua retry habis.
    """
    categories = RUBRIC.get(field_key, [])
    field_label = next((f["label"] for f in FIELDS if f["key"] == field_key), field_key)

    if not categories:
        return FieldGradeResult(
            field_key=field_key, score=0, binary_raw={}, categories=0, source="llm"
        )

    # ── Short-circuit: semua jawaban di field ini kosong → skip LLM ─────────
    if all(_is_empty_answer(pair.get("jawaban")) for pair in soal_pairs):
        binary_raw = {cat: 0 for cat in categories}
        logger.info("Field '%s' auto_empty — semua jawaban kosong, skip LLM.", field_key)
        return FieldGradeResult(
            field_key=field_key,
            score=0.0,
            binary_raw=binary_raw,
            categories=len(categories),
            source="auto_empty",
        )

    # Retrieve chunks — DB session tersendiri agar aman dipanggil paralel
    module_title = MODULES_BY_ID.get(module_id, {}).get("title", f"Modul {module_id}")
    db_retrieval = SessionLocal()
    try:
        chunks = await retrieve_chunks(
            query=f"{field_label} dalam konteks {module_title}",
            module_id=module_id,
            db=db_retrieval,
            top_k=RETRIEVAL_TOP_K_GRADER,
        )
    except Exception:
        chunks = []
    finally:
        db_retrieval.close()

    system, user = _build_grading_prompt(field_key, field_label, soal_pairs, categories, chunks)

    for attempt in range(MAX_RETRIES_OUTPUT):
        try:
            raw = await ollama_client.chat(
                messages=[{"role": "user", "content": user}],
                system=system,
                temperature=TEMPERATURE_GRADE,
                format="json",
                max_retries=NETWORK_RETRIES_VALIDATED,   # network retry di ollama_client; loop ini untuk validasi output
            )

            parsed = json.loads(raw.strip())

            # Validasi: harus punya key 0 s/d len(categories)-1
            binary_raw: dict[str, int] = {}
            expected_keys = {str(i) for i in range(len(categories))}

            for i, cat in enumerate(categories):
                key_str = str(i)
                val = parsed.get(key_str)

                if val is None:
                    val = parsed.get(i)  # fallback integer key

                if val not in (0, 1):
                    try:
                        val = int(val)
                    except (TypeError, ValueError):
                        val = 0

                binary_raw[cat] = 1 if val == 1 else 0

            if len(binary_raw) != len(categories):
                raise ValueError("Jumlah kategori tidak lengkap")

            unexpected = set(parsed.keys()) - expected_keys
            if unexpected:
                logger.warning("Unexpected keys in LLM output: %s", unexpected)

            n_fulfilled = sum(binary_raw.values())
            score = round((n_fulfilled / len(categories)) * 100, 1)

            return FieldGradeResult(
                field_key=field_key,
                score=score,
                binary_raw=binary_raw,
                categories=len(categories),
                source="llm",
            )

        except Exception as e:
            logger.warning(
                "Grade field '%s' attempt %d/%d gagal: %s: %s",
                field_key, attempt + 1, MAX_RETRIES_OUTPUT, type(e).__name__, repr(e),
            )
            if attempt == MAX_RETRIES_OUTPUT - 1:
                break

    # ── Fallback ke mock grader ───────────────────────────────────────────────
    logger.warning("Field '%s' fallback ke mock_grade_field.", field_key)
    mock = mock_grade_field(module_id, session_id, field_key)
    return FieldGradeResult(
        field_key=field_key,
        score=mock["score"],
        binary_raw=mock["binary_raw"],
        categories=mock["categories"],
        source="mock_fallback",
    )


# ── Grade semua 5 field secara paralel ───────────────────────────────────────

async def grade_all_fields(
    submissions: list[dict],
    module_id: int,
    session_id: str,
) -> dict[str, FieldGradeResult]:
    """
    Grade semua field secara paralel (5 LLM call sekaligus via asyncio.gather).

    submissions: list of {soal_id, field_key, soal_text, answer_text}
    Return: {field_key: FieldGradeResult}
    """
    # Kelompokkan soal+jawaban per field
    by_field: dict[str, list[dict]] = {}
    for sub in submissions:
        fk = sub["field_key"]
        by_field.setdefault(fk, []).append({
            "soal":    sub.get("soal_text", ""),
            "jawaban": sub.get("answer_text", ""),
        })

    # Jalankan semua field paralel
    tasks = [
        _grade_field(fk, pairs, module_id, session_id)
        for fk, pairs in by_field.items()
    ]
    results: list[FieldGradeResult] = await asyncio.gather(*tasks)

    return {r.field_key: r for r in results}


# ── SC Grader ──────────────────────────────────────────────────────────────────────────

async def grade_sc_answers(
    answers: list,          # list[SCAnswerItem] — didefinisikan di scoring.py
    sc_session_id: str,
    module_id: int,
    db: DBSession,
) -> dict[str, FieldGradeResult]:
    """
    Grade jawaban Second Chance menggunakan rubrik binary yang sama dengan first-try.

    soal_id format dari frontend: "sc_{sc_session_id}_{field_key}_{soal_index}"
    - field_key diambil dari SCAnswerItem.field_key langsung (bukan di-parse dari soal_id)
    - soal_index di-parse dari akhir soal_id (rsplit '_' 1) untuk lookup
      SecondChanceQuestion.content sebagai teks soal yang dikirim ke LLM.

    Jika soal tidak ditemukan di DB untuk suatu field, field tersebut diskip
    (log warning) tanpa menghentikan grading field lain.

    Return: {field_key: FieldGradeResult} — konsisten dengan grade_all_fields()
    """
    # ── Bangun soal_pairs per field ──────────────────────────────────────────────
    by_field: dict[str, list[dict]] = {}

    for ans in answers:
        fk      = ans.field_key
        soal_id = ans.soal_id

        # Parse soal_index dari akhir soal_id (last segment setelah underscore)
        try:
            soal_index = int(soal_id.rsplit('_', 1)[-1])
        except (ValueError, AttributeError) as e:
            logger.warning(
                "[grade_sc_answers] Gagal parse soal_index dari soal_id='%s' field='%s': "
                "%s: %s — field ini diskip.",
                soal_id, fk, type(e).__name__, repr(e),
            )
            continue

        # Lookup teks soal dari SecondChanceQuestion
        try:
            sc_q = (
                db.query(SecondChanceQuestion)
                .filter(
                    SecondChanceQuestion.sc_session_id == sc_session_id,
                    SecondChanceQuestion.field_key     == fk,
                    SecondChanceQuestion.soal_index    == soal_index,
                )
                .first()
            )
            if sc_q is None:
                logger.warning(
                    "[grade_sc_answers] SecondChanceQuestion tidak ditemukan untuk "
                    "sc_session_id='%s' field_key='%s' soal_index=%d — field ini diskip.",
                    sc_session_id, fk, soal_index,
                )
                continue
            soal_text = sc_q.content
        except Exception as e:
            logger.warning(
                "[grade_sc_answers] Gagal query SecondChanceQuestion untuk "
                "sc_session_id='%s' field_key='%s': %s: %s — field ini diskip.",
                sc_session_id, fk, type(e).__name__, repr(e),
            )
            continue

        by_field.setdefault(fk, []).append({
            "soal":    soal_text,
            "jawaban": ans.answer_text,
        })

    if not by_field:
        logger.warning(
            "[grade_sc_answers] Tidak ada field valid untuk di-grade (sc_session=%s).",
            sc_session_id,
        )
        return {}

    # ── Grade semua field paralel ─────────────────────────────────────────────────
    tasks = [
        _grade_field(fk, pairs, module_id, sc_session_id)
        for fk, pairs in by_field.items()
    ]
    raw_results: list = await asyncio.gather(*tasks, return_exceptions=True)

    graded: dict[str, FieldGradeResult] = {}
    for fk, result in zip(by_field.keys(), raw_results):
        if isinstance(result, Exception):
            logger.warning(
                "[grade_sc_answers] _grade_field gagal untuk field '%s': %s: %s — field diskip.",
                fk, type(result).__name__, repr(result),
            )
            continue
        graded[fk] = result

    return graded
