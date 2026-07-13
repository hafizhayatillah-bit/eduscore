"""
routers/ingestion.py
Upload PDF materi per pertemuan → ingestion pipeline (chunk + embed → DB).

POST /api/ingest/{module_id}   — upload PDF, proses di background
GET  /api/ingest/{module_id}/status — cek jumlah chunk tersimpan
DELETE /api/ingest/{module_id}  — hapus semua chunk modul (re-ingest)
"""
import logging
from fastapi import APIRouter, HTTPException, UploadFile, File, BackgroundTasks, Depends
from sqlalchemy.orm import Session as DBSession

from ..db.database import get_db
from ..db.models import DocumentChunk, PertemuanDetail, Session as SessionModel
from ..services.mock_data import MODULES_BY_ID
from ..services import ingestion
from ..auth import require_lecturer_key

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/ingest", tags=["ingestion"])

MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB


@router.post("/{module_id}")
async def upload_pdf(
    module_id: int,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: DBSession = Depends(get_db),
    _auth: None = Depends(require_lecturer_key),
):
    """
    Upload PDF materi untuk modul tertentu.
    Proses ingestion (chunk + embed) berjalan di background.
    Saat selesai, chunk lama dihapus dan diganti yang baru.
    """
    if not MODULES_BY_ID.get(module_id):
        raise HTTPException(status_code=404, detail=f"Module {module_id} tidak ditemukan")

    # Guard: tolak re-ingest jika ada sesi aktif (open/grading) untuk modul ini.
    # Menghapus chunks saat sesi sedang berjalan akan memutus konteks RAG grading dan Flaw Tracker.
    active_count = (
        db.query(SessionModel)
        .filter(
            SessionModel.module_id == module_id,
            SessionModel.status.in_(["open", "grading"]),
        )
        .count()
    )
    # if active_count > 0:
    #     raise HTTPException(
    #         status_code=409,
    #         detail=(
    #             f"Re-ingest ditolak: {active_count} sesi aktif ditemukan untuk modul {module_id}. "
    #             "Tunggu sampai semua sesi selesai (status 'done') sebelum re-upload PDF materi."
    #         ),
    #     )

    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="File harus berformat PDF (.pdf)")

    if file.content_type not in ("application/pdf", "application/octet-stream"):
        raise HTTPException(status_code=400, detail="Content-Type harus application/pdf")

    pdf_bytes = await file.read()

    if len(pdf_bytes) == 0:
        raise HTTPException(status_code=400, detail="File PDF kosong")
    if len(pdf_bytes) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"File terlalu besar. Maksimum {MAX_FILE_SIZE // (1024*1024)} MB",
        )

    background_tasks.add_task(ingestion.ingest_pdf, module_id, pdf_bytes)

    # Upsert materi_path di pertemuan_detail agar GET /api/pertemuan bisa return-nya
    materi_path = f"uploads/materi/{module_id}/materi.pdf"
    detail = db.query(PertemuanDetail).filter(PertemuanDetail.module_id == module_id).first()
    if detail is None:
        detail = PertemuanDetail(module_id=module_id)
        db.add(detail)
    detail.materi_path = materi_path
    db.commit()
    logger.info("materi_path upserted: module_id=%s path=%s", module_id, materi_path)

    return {
        "module_id": module_id,
        "filename":  file.filename,
        "size_kb":   round(len(pdf_bytes) / 1024, 1),
        "status":    "processing",
        "message":   "Ingestion berjalan di background. Cek status via GET /api/ingest/{module_id}/status",
    }


@router.get("/{module_id}/status")
def get_ingestion_status(module_id: int, db: DBSession = Depends(get_db)):
    """Cek berapa chunk tersimpan untuk modul ini."""
    if not MODULES_BY_ID.get(module_id):
        raise HTTPException(status_code=404, detail=f"Module {module_id} tidak ditemukan")

    chunk_count = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.module_id == module_id)
        .count()
    )

    has_embedding = (
        db.query(DocumentChunk)
        .filter(
            DocumentChunk.module_id == module_id,
            DocumentChunk.embedding.isnot(None),
        )
        .count()
    )

    return {
        "module_id":    module_id,
        "total_chunks": chunk_count,
        "embedded":     has_embedding,
        "pending_embed": chunk_count - has_embedding,
        "ready":        chunk_count > 0 and has_embedding == chunk_count,
    }


@router.delete("/{module_id}")
def delete_ingestion(module_id: int, db: DBSession = Depends(get_db), _auth: None = Depends(require_lecturer_key)):
    """
    Hapus semua chunk untuk modul ini.
    Gunakan sebelum re-upload PDF baru jika ingin replace manual (bukan via POST).
    Ditolak jika ada sesi aktif agar konteks RAG tidak hilang di tengah grading.
    """
    if not MODULES_BY_ID.get(module_id):
        raise HTTPException(status_code=404, detail=f"Module {module_id} tidak ditemukan")

    # Guard: tolak delete jika ada sesi aktif untuk modul ini
    active_count = (
        db.query(SessionModel)
        .filter(
            SessionModel.module_id == module_id,
            SessionModel.status.in_(["open", "grading"]),
        )
        .count()
    )
    if active_count > 0:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Hapus chunk ditolak: {active_count} sesi aktif ditemukan untuk modul {module_id}. "
                "Selesaikan atau tutup semua sesi terlebih dahulu."
            ),
        )

    deleted = (
        db.query(DocumentChunk)
        .filter(DocumentChunk.module_id == module_id)
        .delete()
    )
    db.commit()

    return {
        "module_id":      module_id,
        "deleted_chunks": deleted,
        "status":         "cleared",
    }
