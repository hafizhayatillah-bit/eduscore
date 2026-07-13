"""
routers/pertemuan.py

GET  /api/pertemuan              — daftar pertemuan: skeleton dari MODULES + override dari DB
POST /api/pertemuan/{module_id}  — upsert metadata pertemuan (dosen only; butuh X-Lecturer-Token)

Merge logic:
  - Setiap modul dari MODULES statis menjadi skeleton.
  - Jika ada baris di pertemuan_detail untuk module_id tersebut,
    field title / waktu / materi_path / status yang di-set akan mengoverride.
  - status DB 'in_progress' dikonversi ke 'in-progress' agar cocok dengan frontend.
  - status DB 'empty' atau None → tidak override (pakai nilai statis).
"""
import copy
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session as DBSession

from ..auth import require_lecturer_key
from ..db.database import get_db
from ..db.models import PertemuanDetail, Session as SessionModel, Score
from ..services.mock_data import MODULES, FIELDS

IDEAL = 75  # sama dengan scoring.py

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/pertemuan", tags=["pertemuan"])

# Set valid module ids untuk fast lookup
_VALID_MODULE_IDS = {m["id"] for m in MODULES}

# Status DB → nilai yang dipakai frontend
# 'completed' diterjemahkan ke 'locked' agar UIManager.selectMeeting
# memblokir klik sidebar (guard re-entry tanpa perubahan JS).
_STATUS_MAP = {
    "in_progress": "in-progress",
    "locked":      "locked",
    "completed":   "locked",
}


def _merge(
    module: dict,
    detail: Optional[PertemuanDetail],
    live_score: Optional[dict] = None,
) -> dict:
    """Return salinan modul dengan field dari detail di-overlay (jika ada)."""
    m = copy.copy(module)
    m["materi_path"] = None  # default; overridden below if detail has a value

    # 1. Injeksi skor real dari DB — menggantikan nilai statis MODULES
    if live_score:
        if "firstTryScores" in live_score:
            ft = live_score["firstTryScores"]
            m["firstTryScores"] = ft
            # Hitung flawData agar blind spot tetap muncul setelah page refresh
            m["flawData"] = [
                {"field": f["label"], "field_key": f["key"], "score": ft[f["key"]], "ideal": IDEAL}
                for f in FIELDS
                if ft.get(f["key"]) is not None and ft[f["key"]] < IDEAL
            ]
        if "secondChanceScores" in live_score:
            m["secondChanceScores"] = live_score["secondChanceScores"]
            m["secondChanceTaken"] = True

    # 2. Override metadata dari pertemuan_detail (title, waktu, status, phase)
    if detail is None:
        return m

    if detail.title is not None:
        m["title"] = detail.title
    if detail.waktu is not None:
        m["waktu"] = detail.waktu
    if detail.materi_path is not None:
        m["materi_path"] = detail.materi_path

    # Override status (skip hanya jika None atau 'empty')
    if detail.status and detail.status != "empty":
        m["status"] = _STATUS_MAP.get(detail.status, detail.status)

        # INTERCEPT REFRESH STATE: completed → render 7 kartu read-only collapsed
        if detail.status == "completed":
            m["phase"] = "final"

    # Override phase dari DB (lebih spesifik, override setelah status block)
    if detail.phase:
        m["phase"] = detail.phase

    return m


@router.get("")
def list_pertemuan(db: DBSession = Depends(get_db)):
    """
    Semua pertemuan: data statis MODULES + override dari pertemuan_detail
    + skor real dari tabel scores (via join ke sessions).
    Dipakai frontend sebagai pengganti GET /modules saat load.
    """
    # ── 1. Metadata overrides (pertemuan_detail) ───────────────────────────
    overrides: dict[int, PertemuanDetail] = {
        d.module_id: d for d in db.query(PertemuanDetail).all()
    }

    # ── 2. Real scores: satu join query untuk semua modul sekaligus ────────
    # Ambil (module_id, score_type, field_key, score_value) dari sesi yang done.
    score_rows = (
        db.query(
            SessionModel.module_id,
            Score.score_type,
            Score.field_key,
            Score.score_value,
        )
        .join(Score, Score.session_id == SessionModel.id)
        .filter(SessionModel.status == "done")
        .all()
    )

    # Agregasi ke struktur { module_id: { "firstTryScores": {...}, "secondChanceScores": {...} } }
    live_scores: dict[int, dict] = {}
    for module_id, score_type, field_key, score_value in score_rows:
        entry = live_scores.setdefault(module_id, {})
        if score_type == "second_chance":
            entry.setdefault("secondChanceScores", {})[field_key] = score_value
        else:  # first_try
            entry.setdefault("firstTryScores", {})[field_key] = score_value

    # ── 3. Merge & return ──────────────────────────────────────────────────
    return {
        "modules": [
            _merge(m, overrides.get(m["id"]), live_scores.get(m["id"]))
            for m in MODULES
        ]
    }


class PertemuanUpdate(BaseModel):
    title:       Optional[str] = None
    waktu:       Optional[str] = None
    materi_path: Optional[str] = None
    # Nilai yang diizinkan: empty | in_progress | locked | completed
    status:      Optional[str] = None


_VALID_STATUSES = {"empty", "in_progress", "locked", "completed"}


@router.post("/{module_id}", dependencies=[Depends(require_lecturer_key)])
def upsert_pertemuan(
    module_id: int,
    body: PertemuanUpdate,
    db: DBSession = Depends(get_db),
):
    """
    Upsert metadata pertemuan (dosen only).
    Hanya field yang dikirim (non-null) yang akan diupdate.
    Kirim null untuk field yang ingin dibiarkan tidak berubah.
    """
    if module_id not in _VALID_MODULE_IDS:
        raise HTTPException(status_code=404, detail=f"Module {module_id} tidak ditemukan")

    if body.status is not None and body.status not in _VALID_STATUSES:
        raise HTTPException(
            status_code=422,
            detail=f"status harus salah satu dari: {', '.join(sorted(_VALID_STATUSES))}",
        )

    detail = db.query(PertemuanDetail).filter(PertemuanDetail.module_id == module_id).first()
    if detail is None:
        detail = PertemuanDetail(module_id=module_id)
        db.add(detail)

    if body.title is not None:
        detail.title = body.title
    if body.waktu is not None:
        detail.waktu = body.waktu
    if body.materi_path is not None:
        detail.materi_path = body.materi_path
    if body.status is not None:
        detail.status = body.status

    db.commit()
    db.refresh(detail)
    logger.info("pertemuan_detail upserted: module_id=%s", module_id)
    return {"ok": True, "module_id": module_id}
