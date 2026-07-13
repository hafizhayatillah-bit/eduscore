"""
test_flaw_tracker.py — Isolated unit test untuk _process_field() di flaw_tracker.py.

Jalankan dari root project:
    python test_flaw_tracker.py

Pastikan backend sudah punya koneksi ke PostgreSQL (DATABASE_URL di .env)
dan Ollama sudah running (untuk diagnosis + generate).
"""
import asyncio
import sys
import os
from unittest.mock import patch

# Force UTF-8 output di Windows
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# Force UTF-8 output di Windows
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# ── Setup path agar relative import package backend bisa jalan ───────────────
sys.path.insert(0, os.path.dirname(__file__))
os.chdir(os.path.dirname(__file__))

# Load .env sebelum import apapun dari backend
from dotenv import load_dotenv
load_dotenv()

# ── Logging setup ─────────────────────────────────────────────────────────────
import logging
logging.basicConfig(
    level=logging.DEBUG,
    format="%(levelname)s:%(name)s: %(message)s"
)
logging.getLogger("eduscore.rag").setLevel(logging.DEBUG)

# ── Import target ──────────────────────────────────────────────────────────────
from backend.db.database import SessionLocal
from backend.services import flaw_tracker
from backend.services.flaw_tracker import (
    _process_field,
    ROOT_CAUSE_OPTIONS,
)
from backend.services import ingestion as _ingestion

# ── Mock data ──────────────────────────────────────────────────────────────────
MOCK_FIELD_KEY   = "konsep"
MOCK_SCORE       = 45.0
MOCK_BINARY_RAW  = {"0": 0, "1": 0, "2": 1, "3": 0, "4": 1}
MOCK_MODULE_ID   = 5
MOCK_MODULE_TITLE = "Cyber Security"
MOCK_SC_SESSION_ID = "test-sc-999"

# ── Intercept retrieve_chunks untuk log query aktual ─────────────────────────
_captured = {
    "root_cause_key": None,
    "retrieve_query": None,
    "chunks": [],
}

_original_retrieve = _ingestion.retrieve_chunks

async def _patched_retrieve(query: str, module_id: int, db, top_k: int = 5):
    _captured["retrieve_query"] = query
    result = await _original_retrieve(query=query, module_id=module_id, db=db, top_k=top_k)
    _captured["chunks"] = result
    return result

# ── Intercept _diagnose_root_cause untuk log hasilnya ────────────────────────
_original_diagnose = flaw_tracker._diagnose_root_cause

async def _patched_diagnose(field_key, field_label, binary_raw):
    result = await _original_diagnose(field_key, field_label, binary_raw)
    _captured["root_cause_key"] = result
    return result


async def main():
    print("\n" + "="*60)
    print("  TEST: _process_field() — Flaw Tracker")
    print("="*60)
    print(f"  field_key    : {MOCK_FIELD_KEY}")
    print(f"  score        : {MOCK_SCORE}/100  (gap: {75 - MOCK_SCORE} poin)")
    print(f"  binary_raw   : {MOCK_BINARY_RAW}")
    print(f"  module_id    : {MOCK_MODULE_ID} ({MOCK_MODULE_TITLE})")
    print(f"  sc_session_id: {MOCK_SC_SESSION_ID}")
    print("="*60 + "\n")

    db = SessionLocal()
    try:
        with patch.object(flaw_tracker, "_diagnose_root_cause", _patched_diagnose), \
             patch.object(_ingestion, "retrieve_chunks", _patched_retrieve):

            questions = await _process_field(
                field_key=MOCK_FIELD_KEY,
                score=MOCK_SCORE,
                binary_raw=MOCK_BINARY_RAW,
                module_id=MOCK_MODULE_ID,
                module_title=MOCK_MODULE_TITLE,
                sc_session_id=MOCK_SC_SESSION_ID,
                db_for_retrieval=db,
            )

    finally:
        db.close()

    # ── Print hasil ───────────────────────────────────────────────────────────
    rck = _captured["root_cause_key"]
    print("\n--- DIAGNOSIS ---")
    print(f"  root_cause_key : '{rck}'")
    print(f"  root_cause     : {ROOT_CAUSE_OPTIONS.get(rck, '(tidak diketahui)')}")

    print("\n--- RETRIEVE CHUNKS ---")
    print(f"  query           : {_captured['retrieve_query']}")
    print(f"  chunks retrieved: {len(_captured['chunks'])}")
    for i, chunk in enumerate(_captured["chunks"], 1):
        preview = chunk[:100].replace("\n", " ")
        print(f"  [{i}] {preview}...")

    print("\n--- GENERATED CONTENT ---")
    for q in questions:
        print(f"\n  soal_index : {q.soal_index}")
        print(f"  content    : {q.content}")
        if q.soal_index == 1:
            print(f"\n  insight    : {q.insight}")
            print(f"  suggestion : {q.suggestion}")

    print("\n" + "="*60)
    print("  TEST SELESAI")
    print("="*60 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
