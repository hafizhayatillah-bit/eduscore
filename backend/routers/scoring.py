"""
routers/scoring.py
Menangani hasil penilaian dan second chance.

GET  /api/scoring/result/{session_id}                          — ambil field scores + flawData (mock)
POST /api/scoring/second-chance/start                          — buka sesi SC
GET  /api/scoring/second-chance/{sc_session_id}/soal/status    — poll status generate soal SC
GET  /api/scoring/second-chance/{sc_session_id}/soal           — ambil soal SC setelah SUCCESS
POST /api/scoring/second-chance/{sc_session_id}/submit         — submit jawaban SC
"""
import logging
import uuid
from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, Path
from pydantic import BaseModel
from sqlalchemy.orm import Session as DBSession

from ..db.database import get_db
from ..auth import get_current_student
from ..db.models import Session as SessionModel, Score, SecondChanceQuestion, PertemuanDetail
from ..services.mock_data import MODULES_BY_ID, FIELDS
from ..services import flaw_tracker
from ..services.llm_grader import grade_sc_answers

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/scoring", tags=["scoring"])

_UUID_RE = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"

IDEAL = 75  # threshold per field

def _get_first_try_from_db(module_id: int, student_id: str, db: DBSession) -> dict:
    """
    Ambil firstTryScores dari DB: cari sesi soal 'done' terbaru milik student
    untuk module ini, lalu baca Score dengan score_type='first_try'.
    Fallback ke mock_data jika tidak ada di DB.
    """
    soal_session = (
        db.query(SessionModel)
        .filter(
            SessionModel.module_id == module_id,
            SessionModel.student_id == student_id,
            SessionModel.type == "soal",
            SessionModel.status == "done",
        )
        .order_by(SessionModel.closed_at.desc())
        .first()
    )

    if soal_session:
        db_scores = db.query(Score).filter(
            Score.session_id == soal_session.id,
            Score.score_type == "first_try",
        ).all()
        if db_scores:
            return {s.field_key: s.score_value for s in db_scores}

    # Fallback ke mock_data (dev / data lama)
    mod = MODULES_BY_ID.get(module_id)
    return mod.get("firstTryScores") or {} if mod else {}


# ── Helpers ───────────────────────────────────────────────────────────────────


def _build_flaw_data(first_try: dict) -> list[dict]:
    """Filter field di bawah IDEAL untuk flawData."""
    flaws = []
    for f in FIELDS:
        score = first_try.get(f["key"])
        if score is not None and score < IDEAL:
            flaws.append({
                "field":      f["label"],
                "field_key":  f["key"],
                "score":      score,
                "ideal":      IDEAL,
            })
    return flaws


# ── Schemas ───────────────────────────────────────────────────────────────────

class StartSCRequest(BaseModel):
    module_id:  int


class SCAnswerItem(BaseModel):
    soal_id:    str
    field_key:  str
    answer_text: str


class SCSubmitRequest(BaseModel):
    answers: list[SCAnswerItem]


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.get("/result/{session_id}")
def get_result(session_id: str = Path(..., pattern=_UUID_RE), db: DBSession = Depends(get_db)):
    """
    Ambil hasil penilaian setelah grading selesai.
    Baca dari tabel scores (hasil AI #3). Jika belum ada, return status grading.
    """
    session = db.get(SessionModel, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Cek apakah grading sudah selesai
    if session.status == "grading":
        return {"session_id": session_id, "status": "grading", "message": "Grading masih berjalan."}
    if session.status == "error":
        return {"session_id": session_id, "status": "error", "message": "Grading gagal."}

    # Ambil scores dari DB
    db_scores = db.query(Score).filter(
        Score.session_id == session_id,
        Score.score_type == "first_try",
    ).all()

    if not db_scores:
        # Fallback ke mock jika tidak ada scores di DB (session lama / dev mode)
        mod = MODULES_BY_ID.get(session.module_id)
        first_try = mod.get("firstTryScores") or {} if mod else {}
    else:
        first_try = {s.field_key: s.score_value for s in db_scores}

    # Cek apakah ada skor Second Chance (sesi SC yang sudah done untuk module+student ini)
    sc_session = (
        db.query(SessionModel)
        .filter(
            SessionModel.module_id  == session.module_id,
            SessionModel.student_id == session.student_id,
            SessionModel.type       == "second-chance",
            SessionModel.status     == "done",
        )
        .order_by(SessionModel.closed_at.desc())
        .first()
    )
    sc_scores: dict = {}
    if sc_session:
        sc_rows = db.query(Score).filter(
            Score.session_id == sc_session.id,
            Score.score_type == "second_chance",
        ).all()
        sc_scores = {s.field_key: s.score_value for s in sc_rows}

    # Skor efektif per field: second_chance menimpa first_try jika tersedia
    effective_scores = {
        fk: sc_scores[fk] if fk in sc_scores else ft_val
        for fk, ft_val in first_try.items()
    }

    flaw_data  = _build_flaw_data(first_try)
    ft_scored  = [v for v in first_try.values() if v is not None]
    ft_avg     = round(sum(ft_scored) / len(ft_scored), 1) if ft_scored else None
    eff_scored = [v for v in effective_scores.values() if v is not None]
    avg        = round(sum(eff_scored) / len(eff_scored), 2) if eff_scored else None

    # Ambil insights dari DB (hasil AI #4 Flaw Tracker) jika ada
    sc_insights = {}
    if flaw_data:
        for flaw in flaw_data:
            fk = flaw["field_key"]
            sc_q = (
                db.query(SecondChanceQuestion)
                .filter(
                    SecondChanceQuestion.field_key == fk,
                )
                .join(SessionModel, SessionModel.id == SecondChanceQuestion.sc_session_id)
                .filter(
                    SessionModel.module_id == session.module_id,
                    SessionModel.student_id == session.student_id,
                )
                .order_by(SecondChanceQuestion.generated_at.desc())
                .first()
            )
            if sc_q and sc_q.insight:
                sc_insights[fk] = {"insight": sc_q.insight, "suggestion": sc_q.suggestion}

    # Merge insights ke flaw_data
    for flaw in flaw_data:
        info = sc_insights.get(flaw["field_key"], {})
        flaw["insight"]    = info.get("insight")
        flaw["suggestion"] = info.get("suggestion")

    return {
        "session_id":           session_id,
        "module_id":            session.module_id,
        "status":               session.status,
        "firstTryScores":       first_try,
        "avg":                  avg,
        "flawData":             flaw_data,
        "sc_eligible":          ft_avg is not None and ft_avg < IDEAL,
        # material_chunk_count > 0 berarti materi PDF terikat saat grading berlangsung;
        # None berarti session lama (sebelum fitur ini ditambahkan).
        "material_chunk_count": session.material_chunk_count,
    }


@router.post("/second-chance/start")
def start_second_chance(
    req: StartSCRequest,
    background_tasks: BackgroundTasks,
    db: DBSession = Depends(get_db),
    student_id: str = Depends(get_current_student),
):
    """
    Buka sesi Second Chance. Hanya bisa jika avg firstTry < 75.
    Return: session_id SC + daftar field yang mendapat soal baru.
    """
    mod = MODULES_BY_ID.get(req.module_id)
    if not mod:
        raise HTTPException(status_code=404, detail="Module not found")

    first_try = _get_first_try_from_db(req.module_id, student_id, db)
    scored    = [v for v in first_try.values() if v is not None]
    avg       = sum(scored) / len(scored) if scored else None

    if avg is None or avg >= IDEAL:
        raise HTTPException(
            status_code=400,
            detail=f"Tidak eligible SC. Avg = {avg}, threshold = {IDEAL}."
        )

    targeted_fields = _build_flaw_data(first_try)
    if not targeted_fields:
        raise HTTPException(status_code=400, detail="Tidak ada field di bawah ideal.")

    # ── Cek pre-generated SC session dari fase grading (AI #4 sudah jalan di background) ──
    pre_sc = (
        db.query(SessionModel)
        .filter(
            SessionModel.module_id  == req.module_id,
            SessionModel.student_id == student_id,
            SessionModel.type       == "second-chance",
            SessionModel.status     == "pending",
        )
        .order_by(SessionModel.created_at.desc())
        .first()
    )
    if pre_sc:
        pre_sc.status = "open"
        db.commit()
        logger.info(
            "start_second_chance: menggunakan pre-generated SC session %s "
            "untuk module_id=%s student_id=%s",
            pre_sc.id, req.module_id, student_id,
        )
        return {
            "sc_session_id":   pre_sc.id,
            "module_id":       req.module_id,
            "fields_targeted": targeted_fields,
            "status":          "open",
            "message":         "Sesi SC dibuka. Soal SC sudah siap dari fase grading.",
        }

    # ── Fallback: pre-SC belum ada, buat session baru + fire flaw tracker ──────────
    logger.warning(
        "start_second_chance: tidak ada pre-SC session untuk module_id=%s student_id=%s — "
        "fallback ke generate on-demand.",
        req.module_id, student_id,
    )
    sc_session_id = str(uuid.uuid4())
    sc_session = SessionModel(
        id=sc_session_id,
        module_id=req.module_id,
        student_id=student_id,
        type="second-chance",
        status="open",
    )
    db.add(sc_session)
    db.commit()

    # Ambil original soal session sekali — sumber tunggal untuk submission & soal
    # Pola sama dengan _get_first_try_from_db agar konsisten antar field.
    soal_session = (
        db.query(SessionModel)
        .filter(
            SessionModel.module_id  == req.module_id,
            SessionModel.student_id == student_id,
            SessionModel.type       == "soal",
            SessionModel.status     == "done",
        )
        .order_by(SessionModel.closed_at.desc())
        .first()
    )
    original_session_id: str | None = soal_session.id if soal_session else None
    if not original_session_id:
        logger.warning(
            "start_second_chance: soal session (done) tidak ditemukan untuk "
            "module_id=%s student_id=%s — soal_pairs di flaw tracker akan kosong.",
            req.module_id, student_id,
        )

    # Siapkan flaw_fields dengan binary_raw dari scores DB untuk flaw tracker
    flaw_fields_for_tracker = []
    for flaw in targeted_fields:
        fk = flaw["field_key"]
        score_row = (
            db.query(Score)
            .join(SessionModel, SessionModel.id == Score.session_id)
            .filter(
                SessionModel.module_id == req.module_id,
                SessionModel.student_id == student_id,
                SessionModel.type == "soal",
                Score.field_key == fk,
                Score.score_type == "first_try",
            )
            .order_by(Score.created_at.desc())
            .first()
        )
        binary_raw = score_row.binary_raw if score_row and score_row.binary_raw else {}
        if not binary_raw:
            logger.warning(
                "binary_raw kosong untuk field '%s' (module_id=%s, student_id=%s): %s. "
                "Diagnosis root cause di flaw_tracker akan fallback ke 'a' (generik) — "
                "kemungkinan schema drift dari AI Grader atau grading belum dijalankan.",
                fk, req.module_id, student_id,
                "score_row tidak ditemukan" if not score_row else "score_row.binary_raw None/kosong",
            )
        flaw_fields_for_tracker.append({
            "field_key":  fk,
            "score":      flaw["score"],
            "binary_raw": binary_raw,
        })

    # Fire AI #4 Flaw Tracker di background
    background_tasks.add_task(
        flaw_tracker.run_flaw_tracker,
        sc_session_id,
        req.module_id,
        flaw_fields_for_tracker,
        original_session_id,
    )

    return {
        "sc_session_id":   sc_session_id,
        "module_id":       req.module_id,
        "fields_targeted": targeted_fields,
        "status":          "open",
        "message":         "Sesi SC dibuka. Soal SC sedang digenerate oleh AI #4.",
    }


@router.get("/second-chance/{sc_session_id}/soal/status")
def get_sc_soal_status(
    sc_session_id: str = Path(..., pattern=_UUID_RE),
    db: DBSession = Depends(get_db),
):
    """
    Poll status generate soal SC (AI #4 Flaw Tracker).
    Frontend harus polling endpoint ini sampai SUCCESS sebelum GET soal SC.

    soal_status state machine:
      IDLE        — generate belum pernah dipicu
      PROCESSING  — AI #4 sedang jalan di background; lanjutkan polling
      SUCCESS     — soal SC siap; panggil endpoint get soal SC
      FAILED      — generate gagal; tampilkan pesan error
    """
    session = db.get(SessionModel, sc_session_id)
    if not session:
        raise HTTPException(status_code=404, detail="SC session not found")

    return {
        "sc_session_id": sc_session_id,
        "soal_status":   session.soal_status,
    }


@router.post("/second-chance/{sc_session_id}/submit")
async def submit_second_chance(
    sc_session_id: str = Path(..., pattern=_UUID_RE),
    req: SCSubmitRequest = ...,
    db: DBSession = Depends(get_db),
):
    """
    Submit jawaban SC. Grade via AI #3 rubrik binary + formula 2/3+1/3.

    Per field yang di-remedial (di-attempt DAN ft_score < IDEAL):
      skor_soal_remedial = (kategori_lulus / total_kategori) × 100
      skor_akhir         = round(((2 × ft_score) + skor_soal_remedial) / 3, 2)

    Field yang tidak di-remedial (tidak di-attempt atau ft_score >= IDEAL):
      skor_akhir = ft_score (tidak berubah)
    """
    session = db.get(SessionModel, sc_session_id)
    if not session:
        raise HTTPException(status_code=404, detail="SC session not found")
    if session.type != "second-chance":
        raise HTTPException(status_code=400, detail="Session bukan tipe second-chance")
    if session.status != "open":
        raise HTTPException(status_code=400, detail="SC session sudah ditutup")

    first_try = _get_first_try_from_db(session.module_id, session.student_id, db)
    sc_fields = {ans.field_key for ans in req.answers}

    # ── Filter: hanya answer yang field-nya di bawah IDEAL yang perlu di-grade ──
    answers_to_grade = [
        ans for ans in req.answers
        if first_try.get(ans.field_key) is not None
        and first_try[ans.field_key] < IDEAL
    ]

    sc_questions = (
    db.query(SecondChanceQuestion)
    .filter(SecondChanceQuestion.sc_session_id == sc_session_id)
    .all()
    )
    field_to_full_soal_id = {}
    for q in sc_questions:
        field_to_full_soal_id[q.field_key] = f"sc_{sc_session_id}_{q.field_key}_{q.soal_index}"

    for ans in answers_to_grade:
        full_id = field_to_full_soal_id.get(ans.field_key)
        if full_id:
            ans.soal_id = full_id
        else:
            logger.warning(
                "submit_second_chance: soal_id fallback untuk field %s", ans.field_key
            )
            ans.soal_id = f"sc_{sc_session_id}_{ans.field_key}_0"
    
    # Panggil sekali — grade_sc_answers() menjalankan semua field paralel di dalamnya
    graded: dict = {}
    if answers_to_grade:
        graded = await grade_sc_answers(
            answers=answers_to_grade,
            sc_session_id=sc_session_id,
            module_id=session.module_id,
            db=db,
        )

    
    # ── Hitung skor_akhir per field ────────────────────────────────────────────
    sc_scores       = {}
    remedial_detail = {}

    for f in FIELDS:
        key      = f["key"]
        ft_score = first_try.get(key)
        if ft_score is None:
            sc_scores[key] = None
            continue

        if key in sc_fields and ft_score < IDEAL:
            result = graded.get(key)
            if result is not None:
                binary_raw         = result.binary_raw
                kategori_lulus     = sum(binary_raw.values())
                total_kategori     = len(binary_raw)
                skor_soal_remedial = round(
                    (kategori_lulus / total_kategori) * 100, 2
                ) if total_kategori > 0 else 0.0
                skor_akhir = round(((2 * ft_score) + skor_soal_remedial) / 3, 2)
                sc_scores[key]       = skor_akhir
                remedial_detail[key] = {
                    "kategori_lulus":     kategori_lulus,
                    "total_kategori":     total_kategori,
                    "skor_soal_remedial": skor_soal_remedial,
                }
            else:
                # grading di-skip (soal tidak ditemukan di DB atau field inconsistency)
                logger.warning(
                    "submit_second_chance: grading diskip untuk field '%s' sc_session=%s "
                    "— fallback ke ft_score.",
                    key, sc_session_id,
                )
                sc_scores[key] = ft_score
        else:
            sc_scores[key] = ft_score  # tidak di-remedial

    # ── Simpan SC scores ke DB ───────────────────────────────────────────────
    for key, val in sc_scores.items():
        if val is not None:
            db.add(Score(
                session_id=sc_session_id,
                field_key=key,
                score_type="second_chance",
                score_value=val,
            ))

    session.status = "done"

    # Persist phase='final' ke DB agar refresh tidak kehilangan state
    detail = db.get(PertemuanDetail, session.module_id)
    if detail is None:
        detail = PertemuanDetail(module_id=session.module_id)
        db.add(detail)
    detail.phase = "final"

    db.commit()

    scored    = [v for v in sc_scores.values() if v is not None]
    sc_avg    = round(sum(scored) / len(scored), 1) if scored else None
    ft_scored = [v for v in first_try.values() if v is not None]
    ft_avg    = round(sum(ft_scored) / len(ft_scored), 1) if ft_scored else None

    return {
        "sc_session_id":      sc_session_id,
        "module_id":          session.module_id,
        "firstTryScores":     first_try,
        "secondChanceScores": sc_scores,
        "remedial_detail":    remedial_detail,
        "firstTryAvg":        ft_avg,
        "secondChanceAvg":    sc_avg,
        "secondChanceTaken":  True,
    }


@router.get("/second-chance/{sc_session_id}/soal")
def get_sc_soal(
    sc_session_id: str = Path(..., pattern=_UUID_RE),
    db: DBSession = Depends(get_db),
):
    """
    Ambil soal SC yang sudah digenerate AI #4 (Flaw Tracker).
    Dipanggil frontend setelah polling soal/status mendeteksi SUCCESS.
    """
    session = db.get(SessionModel, sc_session_id)
    if not session:
        raise HTTPException(status_code=404, detail="SC session not found")

    questions = (
        db.query(SecondChanceQuestion)
        .filter(SecondChanceQuestion.sc_session_id == sc_session_id)
        .order_by(SecondChanceQuestion.field_key, SecondChanceQuestion.soal_index)
        .all()
    )

    return {
        "sc_session_id": sc_session_id,
        "soal": [
            {
                "field_key":  q.field_key,
                "soal_index": q.soal_index,
                "content":    q.content,
            }
            for q in questions
        ],
    }
