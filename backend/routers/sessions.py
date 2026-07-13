"""
routers/sessions.py
Menangani lifecycle sesi: diskusi, soal, submit jawaban, chat AI.

POST /api/sessions/discussion/start   — buka sesi diskusi
POST /api/sessions/discussion/close   — tutup diskusi, trigger soal
GET  /api/sessions/{session_id}/soal  — ambil 10 soal
GET  /api/sessions/{session_id}/soal/status — poll status generate soal (IDLE|PROCESSING|SUCCESS|FAILED)
POST /api/sessions/{session_id}/submit — submit semua jawaban
POST /api/sessions/{session_id}/chat   — kirim pesan ke Discussion Agent
GET  /api/sessions/{session_id}/history — ambil history chat
"""
import uuid
import logging
import json
from datetime import datetime, timezone
from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks, Path
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session as DBSession

from ..db.database import get_db, SessionLocal
from ..auth import get_current_student
from ..db.models import Session as SessionModel, Submission, Score, ChatMessage, DocumentChunk, SecondChanceQuestion, PertemuanDetail
from ..services.mock_data import MODULES_BY_ID, get_mock_soal
from ..services import llm_grader, question_generator, discussion_agent, flaw_tracker
from ..config import PASSING_SCORE

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sessions", tags=["sessions"])

VALID_DISCUSSION_TYPES = {"diskusi1", "diskusi2"}

_UUID_RE = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"


# ── Schemas ──────────────────────────────────────────────────────────────────

class StartDiscussionRequest(BaseModel):
    module_id:  int
    type:       str   # diskusi1 | diskusi2


class CloseDiscussionRequest(BaseModel):
    session_id: str


class AnswerItem(BaseModel):
    soal_id:     str
    field_key:   str
    answer_text: str = Field(..., min_length=1, max_length=10000)


class SubmitRequest(BaseModel):
    answers: list[AnswerItem]


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=5000)
    flaw_data: list[dict] | None = None   # inject blind spot untuk diskusi2


# ── Endpoints ─────────────────────────────────────────────────────────────────

@router.post("/discussion/start")
def start_discussion(
    req: StartDiscussionRequest,
    db: DBSession = Depends(get_db),
    student_id: str = Depends(get_current_student),
):
    """Buka sesi diskusi AI #1. Return session_id untuk referensi frontend."""
    mod = MODULES_BY_ID.get(req.module_id)
    if not mod:
        raise HTTPException(status_code=404, detail="Module not found")
    if req.type not in VALID_DISCUSSION_TYPES:
        raise HTTPException(status_code=400, detail=f"Invalid type. Use: {VALID_DISCUSSION_TYPES}")

    session_id = str(uuid.uuid4())
    session = SessionModel(
        id=session_id,
        module_id=req.module_id,
        student_id=student_id,
        type=req.type,
        status="open",
    )
    db.add(session)
    db.commit()

    return {
        "session_id": session_id,
        "module_id":  req.module_id,
        "type":       req.type,
        "status":     "open",
        # TODO: saat AI #1 aktif, inject context_chunks dari vector DB di sini
        "ai_context": "mock — AI #1 belum aktif",
    }


@router.post("/discussion/close")
def close_discussion(req: CloseDiscussionRequest, background_tasks: BackgroundTasks, db: DBSession = Depends(get_db)):
    """
    Tutup sesi diskusi. Jika tipe diskusi1: otomatis buka sesi soal + trigger AI #2 question generator.
    """
    session = db.get(SessionModel, req.session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status != "open":
        raise HTTPException(status_code=400, detail="Session already closed")

    session.status    = "closed"
    session.closed_at = datetime.now(timezone.utc)
    db.commit()

    response: dict = {"session_id": req.session_id, "status": "closed"}

    # Setelah diskusi1 ditutup → otomatis buat sesi soal
    if session.type == "diskusi1":
        soal_session_id = str(uuid.uuid4())
        soal_session = SessionModel(
            id=soal_session_id,
            module_id=session.module_id,
            student_id=session.student_id,
            type="soal",
            status="open",
            soal_status="PROCESSING",  # set sebelum background task jalan agar polling langsung valid
        )
        db.add(soal_session)
        db.commit()
        response["soal_session_id"] = soal_session_id
        response["soal_ready"]      = True
        # Fire AI #2 question generator di background via wrapper (zombie-state safe)
        background_tasks.add_task(_run_question_generation, session.module_id, soal_session_id)

    return response


@router.get("/{session_id}/soal/status")
def get_soal_status(
    session_id: str = Path(..., pattern=_UUID_RE),
    db: DBSession = Depends(get_db),
):
    """
    Poll status generate soal AI #2.
    Frontend harus polling endpoint ini sampai SUCCESS sebelum GET /{session_id}/soal.

    soal_status state machine:
      IDLE        — generate belum pernah dipicu
      PROCESSING  — AI #2 sedang jalan di background; lanjutkan polling
      SUCCESS     — soal siap; panggil GET /{session_id}/soal
      FAILED      — generate gagal total; tampilkan tombol retry
    """
    session = db.get(SessionModel, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.type != "soal":
        raise HTTPException(status_code=400, detail="Session type bukan soal")

    return {
        "session_id":  session_id,
        "soal_status": session.soal_status,
    }


# Di dalam routers/sessions.py

@router.get("/{session_id}/soal")
def get_soal(session_id: str = Path(..., pattern=_UUID_RE), db: DBSession = Depends(get_db)):
    session = db.get(SessionModel, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
        
    # FIX GUARD: Izinkan tipe 'soal' dan 'second-chance'
    if session.type not in ("soal", "second-chance"):
        raise HTTPException(status_code=400, detail="Session type tidak mendukung pengambilan soal")

    # Jika tipe second-chance, ambil dari tabel SecondChanceQuestion
    if session.type == "second-chance":
        sc_questions = (
            db.query(SecondChanceQuestion)
            .filter(SecondChanceQuestion.sc_session_id == session_id)
            .all()
        )
        # Format ke bentuk list dict agar match dengan struktur schema frontend
        soal = [
            {
                "soal_id": q.id, # atau field token unik soal lo
                "field_key": q.field_key,
                "content": q.question_text, # Sesuaikan kolom tabel SecondChanceQuestion lo
            }
            for q in sc_questions
        ]
    else:
        # Jalur reguler untuk sesi soal biasa
        soal = question_generator.get_questions_from_db(session_id, db)
        if not soal:
            soal = get_mock_soal(session.module_id)

    is_submitted = session.status in ("grading", "done")
    # ... sisa logika submission review di bawahnya biarkan tetap sama ...
    answers: dict[str, str] = {}
    if is_submitted:
        submissions = (
            db.query(Submission)
            .filter(Submission.session_id == session_id)
            .all()
        )
        answers = {s.soal_id: s.answer_text for s in submissions}

    return {
        "session_id":   session_id,
        "module_id":    session.module_id,
        "total":        len(soal),
        "soal":         soal,
        "answers":      answers,
        "is_submitted": is_submitted,
    }


@router.post("/{session_id}/submit")
def submit_answers(session_id: str = Path(..., pattern=_UUID_RE), req: SubmitRequest = ..., background_tasks: BackgroundTasks = ..., db: DBSession = Depends(get_db)):
    """
    Submit semua jawaban sekaligus. Jawaban tidak bisa diedit setelah submit.
    Trigger AI #3 grading sebagai background task.
    """
    session = db.get(SessionModel, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.status != "open":
        raise HTTPException(status_code=400, detail="Session sudah ditutup atau sudah disubmit")
    if session.type not in {"soal", "second-chance"}:
        raise HTTPException(status_code=400, detail="Session type tidak mendukung submit jawaban")

    # Ambil teks soal untuk inject ke prompt LLM
    # Prioritas: DB (LLM-generated) → mock fallback
    from ..services import question_generator as _qg
    db_soal = _qg.get_questions_from_db(session_id, db)
    soal_map = {s["soal_id"]: s["content"] for s in db_soal}
    if not soal_map:
        soal_map = {s["soal_id"]: s["content"] for s in get_mock_soal(session.module_id)}

    # Simpan semua jawaban
    submissions_data = []
    for ans in req.answers:
        db.add(Submission(
            session_id=session_id,
            soal_id=ans.soal_id,
            field_key=ans.field_key,
            answer_text=ans.answer_text,
        ))
        submissions_data.append({
            "soal_id":    ans.soal_id,
            "field_key":  ans.field_key,
            "soal_text":  soal_map.get(ans.soal_id, ""),
            "answer_text": ans.answer_text,
        })

    session.status    = "grading"
    session.closed_at = datetime.now(timezone.utc)

    # Snapshot jumlah chunk materi PDF yang tersedia saat ini.
    # Nilai ini menjadi bukti permanen bahwa grading berjalan dengan/tanpa RAG context.
    # Jika 0, Flaw Tracker tidak bisa mengambil materi referensi dan akan fallback ke generik.
    chunk_count = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.module_id == session.module_id)
        .count()
    )
    session.material_chunk_count = chunk_count
    if chunk_count == 0:
        logger.warning(
            "submit_answers: session %s module_id=%s tidak memiliki chunk materi PDF. "
            "Grading berjalan tanpa RAG context — Second Chance tidak akan memiliki materi referensi.",
            session_id, session.module_id,
        )

    db.commit()

    # Fire LLM grading di background — tidak block response
    background_tasks.add_task(
        _run_grading,
        session_id,
        session.module_id,
        submissions_data,
    )

    return {
        "session_id":   session_id,
        "status":       "grading",
        "answer_count": len(req.answers),
        "message":      "Jawaban diterima. Grading AI berjalan di background. Polling GET /scoring/result/:session_id",
    }


# ── Background question generation task ─────────────────────────────────────

async def _run_question_generation(module_id: int, soal_session_id: str) -> None:
    """
    Wrapper zombie-state-safe untuk AI #2 question generator.
    Menjamin soal_status SELALU di-update ke SUCCESS atau FAILED via finally —
    tidak pernah stuck di PROCESSING meskipun Ollama crash di tengah jalan.
    """
    new_status = "FAILED"   # default pessimistic — dioverride jika generate berhasil
    saved = 0
    try:
        saved = await question_generator.generate_questions(module_id, soal_session_id)
        new_status = "SUCCESS" if saved > 0 else "FAILED"
    except Exception as e:
        logger.error("Question generation gagal untuk session %s: %s", soal_session_id, e)
    finally:
        # Update soal_status di DB — blok finally menjamin ini selalu jalan
        db: DBSession = SessionLocal()
        try:
            sess = db.get(SessionModel, soal_session_id)
            if sess:
                sess.soal_status = new_status
                db.commit()
            logger.info(
                "Question generation selesai untuk session %s: soal_status=%s, soal=%d",
                soal_session_id, new_status, saved,
            )
        except Exception as db_exc:
            logger.error("Gagal update soal_status untuk session %s: %s", soal_session_id, db_exc)
        finally:
            db.close()


# ── Background grading task ───────────────────────────────────────────────────

async def _run_grading(session_id: str, module_id: int, submissions_data: list[dict]) -> None:
    """
    Linear pipeline: AI #3 → Stage-1 commit → AI #4 → Stage-2 commit.

    Stage 1 — AI #3 grading + SC placeholder:
      Simpan scores, insert placeholder SC row (jika ada flaw), lalu db.commit().
      Parent session masih "grading" → frontend tetap loading.

    Stage 2 — AI #4 flaw tracker (synchronous, non-critical):
      Await run_flaw_tracker langsung (bukan background task) sehingga blind spot
      sudah terisi sebelum status menjadi "done".

    Stage 2 commit — finalize:
      Re-fetch parent session, set status="done", db.commit() terakhir.
    """
    db: DBSession = SessionLocal()
    try:
        # ── STAGE 1: AI #3 grading ────────────────────────────────────────────
        results = await llm_grader.grade_all_fields(
            submissions=submissions_data,
            module_id=module_id,
            session_id=session_id,
        )

        for field_key, result in results.items():
            db.add(Score(
                session_id=session_id,
                field_key=field_key,
                score_type="first_try",
                score_value=result.score,
                binary_raw=result.binary_raw,
            ))

        # Persist phase='graded' ke DB agar refresh tidak kehilangan state
        detail = db.get(PertemuanDetail, module_id)
        if detail is None:
            detail = PertemuanDetail(module_id=module_id)
            db.add(detail)
        detail.phase = "graded"

        # Tangkap student_id sebelum session expire setelah commit
        session = db.get(SessionModel, session_id)
        student_id: str | None = session.student_id if session else None

        # ── Prepare SC placeholder jika ada field di bawah passing score ─────
        flaw_fields = [
            {"field_key": fk, "score": res.score, "binary_raw": res.binary_raw or {}}
            for fk, res in results.items()
            if res.score < PASSING_SCORE
        ]
        pre_sc_id: str | None = None
        if flaw_fields and student_id:
            pre_sc_id = str(uuid.uuid4())
            db.add(SessionModel(
                id=pre_sc_id,
                module_id=module_id,
                student_id=student_id,
                type="second-chance",
                status="pending",
            ))

        # Stage-1 commit: scores + SC placeholder tersimpan; parent masih "grading"
        db.commit()
        logger.info(
            "Stage-1 commit selesai untuk session %s — %d scores, pre_sc_id=%s",
            session_id, len(results), pre_sc_id,
        )

        # ── STAGE 2: AI #4 Flaw Tracker (synchronous, non-critical) ─────────
        if pre_sc_id and flaw_fields:
            try:
                logger.info(
                    "Menjalankan AI #4 flaw tracker: %d flaw fields → pre_sc=%s (session=%s)",
                    len(flaw_fields), pre_sc_id, session_id,
                )
                await flaw_tracker.run_flaw_tracker(
                    pre_sc_id,
                    module_id,
                    flaw_fields,
                    session_id,
                )
            except Exception as ft_exc:
                logger.warning(
                    "AI #4 flaw tracker gagal untuk session %s: %s — "
                    "skor AI #3 aman, blind spot mungkin kosong.",
                    session_id, ft_exc,
                )

        # ── Stage-2 commit: set parent session ke "done" ──────────────────────
        # Re-fetch karena transaksi sebelumnya sudah di-commit (session object expired)
        session = db.get(SessionModel, session_id)
        if session:
            session.status = "done"
        db.commit()
        logger.info("Grading pipeline selesai untuk session %s — status=done", session_id)

    except Exception as e:
        db.rollback()
        logger.error("Grading gagal untuk session %s: %s", session_id, e)
        try:
            session = db.get(SessionModel, session_id)
            if session:
                session.status = "error"
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


# ── Discussion Agent endpoints ─────────────────────────────────────────────────

@router.post("/{session_id}/chat")
async def send_chat(session_id: str = Path(..., pattern=_UUID_RE), req: ChatRequest = ..., db: DBSession = Depends(get_db)):
    """
    Kirim pesan ke AI #1 Discussion Agent.
    Hanya bisa saat session type diskusi1/diskusi2 dan status open.
    """
    session = db.get(SessionModel, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.type not in VALID_DISCUSSION_TYPES:
        raise HTTPException(status_code=400, detail="Session bukan tipe diskusi")
    if session.status != "open":
        raise HTTPException(status_code=400, detail="Sesi diskusi sudah ditutup")

    mod = MODULES_BY_ID.get(session.module_id)
    if not mod:
        raise HTTPException(status_code=404, detail="Module not found")

    if not req.message.strip():
        raise HTTPException(status_code=400, detail="Pesan tidak boleh kosong")

    answer = await discussion_agent.chat(
        session_id=session_id,
        module_id=session.module_id,
        module_title=mod.get("title", ""),
        user_message=req.message.strip(),
        db=db,
        flaw_data=req.flaw_data,
    )

    return {
        "session_id": session_id,
        "role":       "assistant",
        "content":    answer,
    }


@router.get("/{session_id}/history")
def get_chat_history(
    session_id: str = Path(..., pattern=_UUID_RE),
    limit: int = 50,
    offset: int = 0,
    db: DBSession = Depends(get_db),
):
    """Ambil pesan chat untuk satu sesi diskusi. Default: 50 pesan terbaru (offset=0)."""
    if limit < 1 or limit > 200:
        raise HTTPException(status_code=400, detail="limit harus antara 1–200")
    if offset < 0:
        raise HTTPException(status_code=400, detail="offset tidak boleh negatif")

    session = db.get(SessionModel, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.type not in VALID_DISCUSSION_TYPES:
        raise HTTPException(status_code=400, detail="Session bukan tipe diskusi")

    total = db.query(ChatMessage).filter(ChatMessage.session_id == session_id).count()

    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at)
        .offset(offset)
        .limit(limit)
        .all()
    )
    return {
        "session_id": session_id,
        "total":      total,
        "limit":      limit,
        "offset":     offset,
        "messages": [
            {
                "id":         m.id,
                "role":       m.role,
                "content":    m.content,
                "created_at": m.created_at.isoformat(),
            }
            for m in messages
        ],
    }


@router.post("/{session_id}/chat/stream")
async def stream_chat(session_id: str = Path(..., pattern=_UUID_RE), req: ChatRequest = ..., db: DBSession = Depends(get_db)):
    """
    SSE streaming chat dengan Discussion Agent.
    Response: text/event-stream — token dikirim bertahap saat LLM generate.
    Frontend: pakai EventSource atau fetch dengan ReadableStream.
    """
    session = db.get(SessionModel, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    if session.type not in VALID_DISCUSSION_TYPES:
        raise HTTPException(status_code=400, detail="Session bukan tipe diskusi")
    if session.status != "open":
        raise HTTPException(status_code=400, detail="Sesi diskusi sudah ditutup")
    if not req.message.strip():
        raise HTTPException(status_code=400, detail="Pesan tidak boleh kosong")

    mod = MODULES_BY_ID.get(session.module_id)
    if not mod:
        raise HTTPException(status_code=404, detail="Module not found")

    # Retrieve chunks dan bangun context sebelum streaming
    from ..services.ingestion import retrieve_chunks
    from ..services import ollama_client
    from ..services.discussion_agent import _build_system_prompt

    try:
        chunks = await retrieve_chunks(
            query=req.message.strip(),
            module_id=session.module_id,
            db=db,
            top_k=6,
        )
    except Exception:
        chunks = []

    system = _build_system_prompt(mod.get("title", ""), chunks, req.flaw_data)

    history_rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(10)
        .all()
    )
    messages = [{"role": r.role, "content": r.content} for r in reversed(history_rows)]
    messages.append({"role": "user", "content": req.message.strip()})

    # Simpan pesan user terlebih dahulu
    db.add(ChatMessage(session_id=session_id, role="user", content=req.message.strip()))
    db.commit()

    async def event_generator():
        full_answer = []
        try:
            async for token in ollama_client.chat_stream(messages, system):
                full_answer.append(token)
                # SSE format: "data: <json>\n\n"
                yield f"data: {json.dumps({'token': token})}\n\n"

            # Simpan jawaban lengkap ke DB setelah streaming selesai
            answer_text = "".join(full_answer)
            save_db: DBSession = db
            save_db.add(ChatMessage(session_id=session_id, role="assistant", content=answer_text))
            save_db.commit()

            # Kirim event [DONE]
            yield f"data: {json.dumps({'done': True})}\n\n"

        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control":               "no-cache",
            "X-Accel-Buffering":           "no",
            "Access-Control-Allow-Origin": "*",
        },
    )
