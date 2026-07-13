"""
services/flaw_tracker.py
AI #4 — Flaw Tracker: analisis blind spot + generate soal Second Chance + insight.

Hanya dijalankan untuk field dengan score < 75.
Pola: 2 prompt kecil per field (decompose then generate):
  Prompt 1 — Diagnosis: identifikasi 1 akar masalah utama (classification, bukan reasoning)
  Prompt 2 — Generate: soal SC + saran belajar spesifik ke akar masalah
"""
import asyncio
import json
import logging
import re
from sqlalchemy.orm import Session as DBSession

from ..config import (
    PASSING_SCORE,
    RETRIEVAL_TOP_K_FLAW,
    TEMPERATURE_GRADE,
    TEMPERATURE_SC,
    NETWORK_RETRIES_VALIDATED,
    MAX_RETRIES_OUTPUT,
)
from ..db.database import SessionLocal
from ..db.models import SecondChanceQuestion, Submission, Question, Session as SessionModel
from ..services.ingestion import retrieve_chunks
from ..services.mock_data import FIELDS, MODULES_BY_ID
from ..services import ollama_client

logger = logging.getLogger(__name__)

# Opsi akar masalah yang bisa dipilih LLM (agar tidak hallucinate)
ROOT_CAUSE_OPTIONS = {
    "a": "Kurang memahami definisi dan konsep dasar",
    "b": "Kurang contoh dan aplikasi nyata",
    "c": "Kurang memahami perbedaan atau relasi antar konsep",
    "d": "Kurang kemampuan analisis dan penalaran mendalam",
    "e": "Kurang kemampuan implementasi atau penerapan praktis",
}

FALLBACK_INSIGHT = {
    "a": "Kamu masih perlu memperkuat pemahaman definisi dan konsep dasar {field_label}.",
    "b": "Kamu memahami konsep {field_label}, tapi perlu lebih banyak melihat contoh penerapannya.",
    "c": "Kamu perlu memperjelas perbedaan dan relasi antar konsep dalam {field_label}.",
    "d": "Kamu perlu melatih kemampuan analisis dan penalaran mendalam terkait {field_label}.",
    "e": "Kamu perlu berlatih menerapkan {field_label} secara praktis, bukan hanya teori.",
}

FALLBACK_SUGGESTION = {
    "a": "Baca ulang definisi dan konsep dasar di materi {module_title}.",
    "b": "Cari 2-3 contoh kasus nyata yang menerapkan {field_label} dalam materi.",
    "c": "Buat tabel perbandingan antar konsep yang mirip di {field_label}.",
    "d": "Latihan soal analisis kasus terkait {field_label} secara bertahap.",
    "e": "Coba simulasikan penerapan {field_label} pada skenario sederhana.",
}

async def _diagnose_root_cause(
    field_key: str,
    field_label: str,
    binary_raw: dict,
    soal_pairs: list[dict] | None = None,
) -> str:
    """
    Prompt 1: Identifikasi 1 akar masalah dari kategori yang gagal menggunakan format JSON murni.
    Return salah satu key dari ROOT_CAUSE_OPTIONS (a–e).
    """
    failed_categories = [cat for cat, val in binary_raw.items() if val == 0]
    if not failed_categories:
        if not binary_raw:
            logger.warning(
                "Field '%s': binary_raw kosong — diagnosis dilewati. "
                "Kemungkinan schema drift dari AI Grader atau score belum tersimpan.",
                field_key,
            )
        else:
            logger.warning(
                "Field '%s': binary_raw ada (%d kategori) tapi semua terpenuhi. "
                "Cek logika filtering score di scoring router.",
                field_key, len(binary_raw),
            )
        return "a"

    failed_list = "\n".join(f"- {cat}" for cat in failed_categories[:8])
    options_list = "\n".join(f"[{k}] {v}" for k, v in ROOT_CAUSE_OPTIONS.items())

    soal_block = ""
    if soal_pairs:
        pairs_text = "\n\n".join(
            f"Soal {i + 1}: {p['soal']}\nJawaban mahasiswa: {p['jawaban']}"
            for i, p in enumerate(soal_pairs)
        )
        soal_block = f"Soal dan jawaban mahasiswa:\n{pairs_text}\n\n"

    # Perbaikan 1: Amankan system prompt ke dalam list messages terpadu
    messages = [
        {
            "role": "system",
            "content": (
                "Kamu adalah analis kompetensi pembelajaran digital. Tugasmu mengidentifikasi "
                "satu akar masalah utama berdasarkan data evaluasi yang diberikan. "
                "Kamu WAJIB merespons menggunakan struktur JSON murni."
            )
        },
        {
            "role": "user",
            "content": (
                f"Kompetensi: {field_label}\n\n"
                f"{soal_block}"
                f"Kategori Rubrik yang GAGAL Dipenuhi:\n{failed_list}\n\n"
                f"Pilihan Opsi Akar Masalah:\n{options_list}\n\n"
                f"Tugas: Pilih satu kode huruf (a/b/c/d/e) yang paling akurat menggambarkan masalah di atas.\n\n"
                f"Format Output JSON:\n"
                f'{{"reasoning": "analisis singkat mengapa memilih opsi tersebut", "root_cause_key": "masukkan_satu_huruf_disini"}}'
            )
        }
    ]

    try:
        # Perbaikan 2: Paksa Ollama mengembalikan struktur JSON yang valid
        raw = await ollama_client.chat(
            messages=messages,
            temperature=TEMPERATURE_GRADE,
            format="json",
        )
        
        parsed = json.loads(raw)
        answer = parsed.get("root_cause_key", "a").lower().strip()
        
        # Jalankan pengecekan validitas key
        if answer in ROOT_CAUSE_OPTIONS:
            logger.debug("Diagnosis '%s' berhasil: key='%s'", field_key, answer)
            return answer
            
        logger.warning("Key '%s' dari LLM tidak ada di ROOT_CAUSE_OPTIONS. Fallback ke 'a'", answer)
        return "a"
        
    except Exception as e:
        logger.warning("Diagnosis root cause '%s' gagal akibat exception, fallback ke 'a'. Error: %s", field_key, e)
        return "a"

async def _generate_sc_content(
    field_key: str,
    field_label: str,
    root_cause_key: str,
    module_title: str,
    chunks: list[str],
    score: float,
    binary_raw: dict,
    soal_pairs: list[dict] | None = None,
) -> dict:
    """
    Prompt 2: Generate soal SC + insight + saran berdasarkan akar masalah.
    Return {"soal_1": str, "soal_2": str, "insight": str, "suggestion": str}.
    """
    root_cause = ROOT_CAUSE_OPTIONS[root_cause_key]
    materi = "\n\n---\n\n".join(chunks[:3]) if chunks else f"Topik: {module_title}"
    failed_rubrics = [k for k, v in binary_raw.items() if v == 0]
    gap = PASSING_SCORE - score

    # Blok jawaban nyata mahasiswa — hanya disertakan jika tersedia
    jawaban_block = ""
    if soal_pairs:
        pairs_text = "\n\n".join(
            f"Soal {i + 1}: {p['soal']}\nJawaban mahasiswa: {p['jawaban']}"
            for i, p in enumerate(soal_pairs)
        )
        jawaban_block = (
            f"=== JAWABAN NYATA MAHASISWA ===\n{pairs_text}\n"
            f"=== AKHIR JAWABAN ===\n\n"
        )

    # Perbaikan 1: Integrasikan system prompt ke dalam satu struktur messages resmi
    messages = [
        {
            "role": "system",
            "content": (
                f"Kamu adalah dosen ahli yang bertugas menyusun evaluasi remedial (Second Chance) "
                f"untuk kompetensi '{field_label}'. Kamu harus menganalisis letak kelemahan argumen "
                f"mahasiswa secara tajam, objektif, dan personal. "
                f"Output WAJIB berupa JSON murni tanpa ada teks pengantar atau penutup."
            )
        },
        {
            "role": "user",
            "content": (
                f"Konteks Evaluasi Mahasiswa:\n"
                f"- Kompetensi: {field_label}\n"
                f"- Akar Masalah Utama: {root_cause}\n"
                f"- Skor Mahasiswa: {score:.0f}/100 (Passing Score Minimum: {PASSING_SCORE}), Gap: {gap:.0f} poin\n"
                f"- Elemen Rubrik yang GAGAL Dipenuhi: {failed_rubrics}\n\n"
                f"{jawaban_block}"
                f"Materi Referensi Utama:\n{materi}\n\n"
                f"Tugas Anda:\n"
                f"1. Buat 2 soal esai targeted ('soal_1' dan 'soal_2') untuk menguji ulang kriteria rubrik yang gagal.\n"
                f"2. Buat 1 kalimat 'insight': Bongkar kelengahan atau miskonsepsi logis dari jawaban nyata mahasiswa di atas. "
                f"Sebutkan konsep konkret apa yang terlewat atau salah dipahami. DILARANG keras menggunakan kalimat template normatif teoretis seperti 'Pelajari materi lagi' atau 'Gunakan rubrik sebagai panduan'!\n"
                f"3. Buat 1 kalimat 'suggestion': Tindakan belajar yang taktis, operasional, dan langsung menargetkan perbaikan celah tersebut.\n\n"
                f"Format Output JSON:\n"
                f'{{"soal_1": "...", "soal_2": "...", "insight": "...", "suggestion": "..."}}'
            )
        }
    ]

    for attempt in range(MAX_RETRIES_OUTPUT):
        try:
            raw = await ollama_client.chat(
                messages=messages,
                temperature=TEMPERATURE_SC,
                format="json",
                max_retries=NETWORK_RETRIES_VALIDATED, # Network retry internal
            )
            parsed = json.loads(raw)
            
            content = {
                "soal_1":     parsed.get("soal_1", "").strip(),
                "soal_2":     parsed.get("soal_2", "").strip(),
                "insight":    parsed.get("insight", "").strip(),
                "suggestion": parsed.get("suggestion", "").strip(),
            }
            
            # Perbaikan 2: Anti-Silent Failure. Cek apakah ada value yang kosong string ("")
            if not all(content.values()):
                raise ValueError("LLM mengembalikan skema JSON valid, namun ada field esensial yang kosong.")
                
            return content
            
        except Exception as e:
            logger.warning(
                "Generate SC content '%s' attempt %d gagal: %s: %s", 
                field_key, attempt + 1, type(e).__name__, repr(e)
            )

    # Fallback jika semua retry habis
    return {
        "soal_1":     f"Jelaskan kembali konsep utama {field_label.lower()} pada topik {module_title}.",
        "soal_2":     f"Berikan contoh penerapan {field_label.lower()} dan analisis kelebihan serta kekurangannya.",
        "insight":    FALLBACK_INSIGHT.get(
            root_cause_key,
            f"Kamu perlu memperkuat kompetensi {field_label}."
        ).format(field_label=field_label),
        "suggestion": FALLBACK_SUGGESTION.get(
            root_cause_key,
            f"Pelajari kembali materi {module_title} dengan fokus pada {field_label.lower()}."
        ).format(field_label=field_label.lower(), module_title=module_title),
    }

async def _process_field(
    field_key: str,
    score: float,
    binary_raw: dict,
    module_id: int,
    module_title: str,
    sc_session_id: str,
    soal_pairs: list[dict],     # Perbaikan 1: Terima data soal_pairs yang sudah di-fetch di awal
    db_retrieval: DBSession,    # Perbaikan 2: Terima satu session DB shareable khusus untuk RAG
) -> list[SecondChanceQuestion]:
    """
    Proses satu field: diagnosis → retrieve → generate → return model objects.
    Fungsi ini sekarang murni async tanpa membuat overhead koneksi database baru.
    """
    field_label = next((f["label"] for f in FIELDS if f["key"] == field_key), field_key)
    logger.debug("[%s] _process_field MULAI — sc_session=%s score=%.1f", field_key, sc_session_id, score)

    # ── Step 0: Validasi Konteks Jawaban ────────────────────────────────────────
    # Tidak ada operasi DB di sini. Data dibaca langsung dari memori argument.
    if not soal_pairs:
        logger.debug("[%s] Step 0: Tidak ada konteks jawaban nyata (menggunakan mode generik)", field_key)
    else:
        logger.debug("[%s] Step 0 SELESAI: %d soal_pairs siap digunakan.", field_key, len(soal_pairs))

    # ── Step 1: Diagnosis root cause ────────────────────────────────────────────
    logger.debug("[%s] Step 1: _diagnose_root_cause MULAI", field_key)
    root_cause_key = await _diagnose_root_cause(field_key, field_label, binary_raw, soal_pairs)
    logger.debug("[%s] Step 1 SELESAI: root_cause_key='%s'", field_key, root_cause_key)

    # ── Step 2: Retrieve chunks (RAG) ───────────────────────────────────────────
    logger.debug("[%s] Step 2: retrieve_chunks MULAI (module_id=%d)", field_key, module_id)
    try:
        # Menggunakan session database shareable yang dilempar dari parent function
        chunks = await retrieve_chunks(
            query=f"{field_label} {ROOT_CAUSE_OPTIONS.get(root_cause_key, '')} {module_title}",
            module_id=module_id,
            db=db_retrieval,
            top_k=RETRIEVAL_TOP_K_FLAW,
        )
        logger.debug("[%s] Step 2 SELESAI: %d chunks ditemukan.", field_key, len(chunks))
    except Exception as exc:
        logger.warning(
            "[%s] Step 2 GAGAL: retrieve_chunks: %s: %s — lanjut tanpa konteks RAG.",
            field_key, type(exc).__name__, repr(exc),
        )
        chunks = []

    # ── Step 3: Generate SC content ─────────────────────────────────────────────
    logger.debug("[%s] Step 3: _generate_sc_content MULAI (soal_pairs=%d)", field_key, len(soal_pairs))
    content = await _generate_sc_content(
        field_key, field_label, root_cause_key, module_title, chunks, score, binary_raw,
        soal_pairs=soal_pairs,
    )
    logger.debug(
        "[%s] Step 3 SELESAI: soal_1=%d chars, soal_2=%d chars, insight=%d chars",
        field_key,
        len(content.get("soal_1", "")),
        len(content.get("soal_2", "")),
        len(content.get("insight", "")),
    )

    logger.debug("[%s] _process_field SELESAI — 2 soal SC siap di-insert", field_key)
    return [
        SecondChanceQuestion(
            sc_session_id=sc_session_id,
            field_key=field_key,
            soal_index=1,
            content=content["soal_1"],
            insight=content["insight"],
            suggestion=content["suggestion"],
            source="llm",
        ),
        SecondChanceQuestion(
            sc_session_id=sc_session_id,
            field_key=field_key,
            soal_index=2,
            content=content["soal_2"],
            insight=content["insight"],
            suggestion=content["suggestion"],
            source="llm",
        ),
    ]


async def run_flaw_tracker(
    sc_session_id: str,
    module_id: int,
    flaw_fields: list[dict],
    original_session_id: str | None = None,
) -> int:
    """
    Jalankan Flaw Tracker untuk semua field < 75 secara paralel.
    flaw_fields: [{"field_key": str, "score": float, "binary_raw": dict}, ...]

    Session DB dibuat sendiri agar aman dipanggil via BackgroundTasks.
    Return jumlah soal SC yang tersimpan.
    """
    mod = MODULES_BY_ID.get(module_id)
    module_title = mod.get("title", f"Modul {module_id}") if mod else f"Modul {module_id}"

    db: DBSession = SessionLocal()
    db_retrieval: DBSession = SessionLocal()  # Perbaikan 1: Session khusus terisolasi untuk RAG Chunks
    
    try:
        # Hapus soal SC lama untuk session ini
        db.query(SecondChanceQuestion).filter(
            SecondChanceQuestion.sc_session_id == sc_session_id
        ).delete()
        db.commit()

        # Set soal_status → PROCESSING segera setelah soal lama dihapus
        db.query(SessionModel).filter(
            SessionModel.id == sc_session_id
        ).update({"soal_status": "PROCESSING"})
        db.commit()

        # ── OPTIMASASI UTAMA: BULK FETCH DATA SEBELUM LOOP CONCURRENT ──
        bulk_soal_pairs: dict[str, list[dict]] = {}
        if original_session_id:
            logger.debug(
                "[flaw_tracker] Bulk fetch dimulai — original_session_id=%s, module_id=%d",
                original_session_id, module_id,
            )
            try:
                # Tarik semua data submission dan soal sekaligus (hanya 2 query ke DB)
                subs = (
                    db.query(Submission)
                    .filter(Submission.session_id == original_session_id)
                    .order_by(Submission.id)
                    .all()
                )
                qs = (
                    db.query(Question)
                    .filter(Question.session_id == original_session_id)
                    .all()
                )

                logger.debug(
                    "[flaw_tracker] Raw fetch: %d submissions, %d questions untuk session %s",
                    len(subs), len(qs), original_session_id,
                )

                # ── FIX UTAMA: q_map dibangun dengan composite key penuh ──────────
                # Format identik dengan Submission.soal_id yang dikirim frontend:
                #   "{module_id}_{field_key}_{soal_index}"  e.g. "3_konsep_1"
                # Eliminasi kebutuhan rsplit parsing yang rapuh sepenuhnya.
                q_map: dict[str, str] = {
                    f"{q.module_id}_{q.field_key}_{q.soal_index}": q.content
                    for q in qs
                }

                if not q_map:
                    logger.warning(
                        "[flaw_tracker] q_map KOSONG — tidak ada Question di DB "
                        "untuk session_id='%s'. Pastikan AI #2 question_generator "
                        "berhasil menyimpan soal sebelum flaw_tracker dipanggil. "
                        "soal text akan kosong untuk semua pair.",
                        original_session_id,
                    )
                else:
                    logger.debug(
                        "[flaw_tracker] q_map berhasil dibangun: %d entries. Keys: %s",
                        len(q_map), sorted(q_map.keys()),
                    )

                # ── Pair submission → soal via direct key lookup (zero parsing) ──
                miss_count = 0
                for sub in subs:
                    fk = sub.field_key
                    if fk not in bulk_soal_pairs:
                        bulk_soal_pairs[fk] = []

                    soal_text = q_map.get(sub.soal_id, "")
                    if not soal_text:
                        miss_count += 1
                        logger.warning(
                            "[flaw_tracker] MISS: soal_id='%s' field='%s' tidak "
                            "ditemukan di q_map. soal text kosong untuk entry ini. "
                            "Available keys: %s",
                            sub.soal_id, fk, sorted(q_map.keys()),
                        )

                    bulk_soal_pairs[fk].append({
                        "soal":    soal_text,
                        "jawaban": sub.answer_text,
                    })

                # ── Summary per field ────────────────────────────────────────────
                for fk_log, pairs in bulk_soal_pairs.items():
                    filled = sum(1 for p in pairs if p.get("soal"))
                    logger.debug(
                        "[flaw_tracker] field='%s': %d pairs total, "
                        "%d dengan soal text terisi, %d kosong.",
                        fk_log, len(pairs), filled, len(pairs) - filled,
                    )

                if miss_count:
                    logger.warning(
                        "[flaw_tracker] Total %d/%d submission tidak terpasangkan "
                        "dengan soal dari DB. Periksa format soal_id di tabel "
                        "submissions vs Question(module_id, field_key, soal_index).",
                        miss_count, len(subs),
                    )
                else:
                    logger.debug(
                        "[flaw_tracker] Bulk fetch selesai tanpa miss. "
                        "Fields terpetakan: %s",
                        list(bulk_soal_pairs.keys()),
                    )

            except Exception as e:
                logger.error(
                    "[flaw_tracker] Bulk fetch GAGAL untuk session %s: %s: %s — "
                    "flaw tracker akan berjalan tanpa konteks soal.",
                    original_session_id, type(e).__name__, repr(e),
                )
        else:
            logger.warning(
                "[flaw_tracker] original_session_id tidak tersedia (None) — "
                "soal_pairs akan kosong untuk semua field. "
                "LLM tidak akan memiliki konteks jawaban nyata mahasiswa."
            )

        # ── VALIDASI & SPAWN TASKS PER FIELD ────────────────────────────────────
        tasks = []
        for f in flaw_fields:
            fk = f["field_key"]
            binary_raw = f.get("binary_raw")
            if binary_raw is None:
                logger.warning(
                    "[flaw_tracker] field '%s' tidak memiliki key 'binary_raw' — "
                    "kemungkinan schema drift di upstream. Fallback ke {}.",
                    fk,
                )
                binary_raw = {}

            field_pairs = bulk_soal_pairs.get(fk, [])
            filled_pairs = [p for p in field_pairs if p.get("soal")]

            if not field_pairs:
                logger.warning(
                    "[flaw_tracker] field='%s': soal_pairs KOSONG []. "
                    "Tidak ada submission untuk field ini atau original_session_id "
                    "tidak valid. LLM akan berjalan tanpa konteks jawaban.",
                    fk,
                )
            elif not filled_pairs:
                logger.warning(
                    "[flaw_tracker] field='%s': soal_pairs memiliki %d entries "
                    "tapi SEMUA soal text kosong. q_map kosong atau soal_id mismatch. "
                    "LLM hanya memiliki teks jawaban tanpa konteks soal.",
                    fk, len(field_pairs),
                )
            else:
                logger.debug(
                    "[flaw_tracker] field='%s': %d/%d pairs valid (soal+jawaban) "
                    "siap dikirim ke LLM.",
                    fk, len(filled_pairs), len(field_pairs),
                )

            tasks.append(
                _process_field(
                    field_key=fk,
                    score=f["score"],
                    binary_raw=binary_raw,
                    module_id=module_id,
                    module_title=module_title,
                    sc_session_id=sc_session_id,
                    soal_pairs=field_pairs,
                    db_retrieval=db_retrieval,
                )
            )
            
        all_results = await asyncio.gather(*tasks, return_exceptions=True)

        saved = 0
        for i, field_questions in enumerate(all_results):
            fk = flaw_fields[i]["field_key"]
            
            if isinstance(field_questions, Exception):
                fl = next((fd["label"] for fd in FIELDS if fd["key"] == fk), fk)
                logger.warning(
                    "[flaw_tracker] field '%s' gagal — fallback ke soal generik. Error: %s: %s",
                    fk, type(field_questions).__name__, repr(field_questions),
                )
                field_questions = [
                    SecondChanceQuestion(
                        sc_session_id=sc_session_id,
                        field_key=fk,
                        soal_index=1,
                        content=f"Jelaskan kembali konsep utama {fl.lower()} pada topik {module_title}.",
                        insight=f"Kamu perlu memperkuat kompetensi {fl}.",
                        suggestion=f"Pelajari kembali materi {module_title} dengan fokus pada {fl.lower()}.",
                        source="mock_fallback",
                    ),
                    SecondChanceQuestion(
                        sc_session_id=sc_session_id,
                        field_key=fk,
                        soal_index=2,
                        content=f"Berikan contoh penerapan {fl.lower()} dan analisis kelebihan serta kekurangannya.",
                        insight=f"Kamu perlu memperkuat kompetensi {fl}.",
                        suggestion=f"Pelajari kembali materi {module_title} dengan fokus pada {fl.lower()}.",
                        source="mock_fallback",
                    ),
                ]
            for q in field_questions:
                db.add(q)
                saved += 1
        db.commit()
        logger.info("[flaw_tracker] %d soal SC disimpan untuk sc_session %s.", saved, sc_session_id)

        # Set soal_status → SUCCESS
        db.query(SessionModel).filter(
            SessionModel.id == sc_session_id
        ).update({"soal_status": "SUCCESS"})
        db.commit()

        return saved

    except Exception as e:
        db.rollback()
        logger.error("[flaw_tracker] Gagal untuk sc_session %s: %s: %s", sc_session_id, type(e).__name__, repr(e))
        try:
            db.query(SessionModel).filter(
                SessionModel.id == sc_session_id
            ).update({"soal_status": "FAILED"})
            db.commit()
        except Exception:
            logger.warning("[flaw_tracker] Gagal set soal_status FAILED untuk sc_session %s", sc_session_id)
        raise
    finally:
        # Perbaikan 3: Pastikan kedua session ditutup dengan aman untuk mencegah leak koneksi
        db.close()
        db_retrieval.close()

def get_sc_questions_from_db(
    sc_session_id: str, 
    db: DBSession, 
    field_key: str | None = None
) -> list[dict]:
    """
    Ambil soal SC dari DB. 
    Mendukung filter per field_key spesifik ATAU mengambil seluruh soal dalam satu sesi 
    sekaligus (bulk fetch) untuk mencegah N+1 query problem.
    """
    # Buat query dasar berdasarkan sc_session_id
    query = db.query(SecondChanceQuestion).filter(
        SecondChanceQuestion.sc_session_id == sc_session_id
    )
    
    # Jika field_key disediakan, tambahkan filternya. Jika None, ambil semua field.
    if field_key:
        query = query.filter(SecondChanceQuestion.field_key == field_key)
        
    questions = query.order_by(
        SecondChanceQuestion.field_key, 
        SecondChanceQuestion.soal_index
    ).all()
    
    return [
        {
            "id":            q.id,  # Perbaikan 1: Sertakan ID asli database untuk mempermudah tracking saat mahasiswa submit
            "soal_id":       f"sc_{sc_session_id}_{q.field_key}_{q.soal_index}", # Tetap dipertahankan untuk kebutuhan interface frontend
            "field_key":     q.field_key,
            "soal_index":    q.soal_index,
            "content":       q.content,
            "insight":       q.insight,
            "suggestion":    q.suggestion,
            "source":        q.source,
        }
        for q in questions
    ]