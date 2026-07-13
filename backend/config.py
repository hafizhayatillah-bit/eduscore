"""
backend/config.py
Central configuration — satu-satunya tempat konstanta AI/algoritma dibaca.
Semua nilai bisa di-override via .env tanpa mengubah kode.

Import di service: from ..config import PASSING_SCORE
"""
import os
from dotenv import load_dotenv

load_dotenv()


def _cfg_int(key: str, default: int) -> int:
    val = os.getenv(key, "").strip()
    if not val:
        return default
    try:
        return int(val)
    except ValueError as exc:
        raise ValueError(f"[config] {key}={val!r} bukan integer valid") from exc


def _cfg_float(key: str, default: float) -> float:
    val = os.getenv(key, "").strip()
    if not val:
        return default
    try:
        return float(val)
    except ValueError as exc:
        raise ValueError(f"[config] {key}={val!r} bukan float valid") from exc


# ── Business rules ─────────────────────────────────────────────────────────────
PASSING_SCORE             = _cfg_int("PASSING_SCORE",             75)   # threshold flaw tracker
SOAL_PER_FIELD            = _cfg_int("SOAL_PER_FIELD",            2)    # soal per kompetensi
MAX_HISTORY               = _cfg_int("MAX_HISTORY",               10)   # pesan context discussion

# ── Retrieval ───────────────────────────────────────────────────────────────────
RETRIEVAL_TOP_K_QUESTIONS = _cfg_int("RETRIEVAL_TOP_K_QUESTIONS", 6)    # question_generator, discussion_agent
RETRIEVAL_TOP_K_FLAW      = _cfg_int("RETRIEVAL_TOP_K_FLAW",      3)    # flaw_tracker
RETRIEVAL_TOP_K_GRADER    = _cfg_int("RETRIEVAL_TOP_K_GRADER",    4)    # Card #2 — grader retrieval (slot siap)

# ── Retry ───────────────────────────────────────────────────────────────────────
# Dua nilai dipisah sesuai arsitektur Card #11 (mencegah compound retry explosion):
#   NETWORK_RETRIES           → caller TANPA outer validation loop (discussion_agent, _diagnose_root_cause)
#   NETWORK_RETRIES_VALIDATED → caller DENGAN outer validation loop (llm_grader, question_generator, _generate_sc_content)
NETWORK_RETRIES           = _cfg_int("NETWORK_RETRIES",           3)
NETWORK_RETRIES_VALIDATED = _cfg_int("NETWORK_RETRIES_VALIDATED", 1)
MAX_RETRIES_OUTPUT        = _cfg_int("MAX_RETRIES_OUTPUT",        3)    # validasi output LLM di caller loop

# ── Temperature ─────────────────────────────────────────────────────────────────
TEMPERATURE_GENERATE      = _cfg_float("TEMPERATURE_GENERATE",    0.7)  # soal generation, discussion
TEMPERATURE_GRADE         = _cfg_float("TEMPERATURE_GRADE",        0.0)  # grading (deterministik)
TEMPERATURE_SC            = _cfg_float("TEMPERATURE_SC",           0.5)  # SC content generation
