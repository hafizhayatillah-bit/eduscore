"""
routers/modules.py — GET /api/modules, GET /api/modules/:id
Fase mock: return data dari mock_data.py.
Fase produksi: query DB + join scores terbaru per mahasiswa.

Upload PDF: POST /api/ingest/{module_id}  (lihat routers/ingestion.py)
"""
from fastapi import APIRouter, HTTPException
from ..services.mock_data import MODULES, MODULES_BY_ID

router = APIRouter(prefix="/modules", tags=["modules"])


@router.get("")
def list_modules():
    """Semua modul — untuk sidebar & daftar pertemuan."""
    return {"modules": MODULES}


@router.get("/{module_id}")
def get_module(module_id: int):
    """Detail satu modul termasuk phase, scores, flawData."""
    mod = MODULES_BY_ID.get(module_id)
    if not mod:
        raise HTTPException(status_code=404, detail=f"Module {module_id} not found")
    return mod
