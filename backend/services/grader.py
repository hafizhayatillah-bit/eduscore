"""
services/grader.py
Mock binary grader — returns plausible seeded scores per field.

Fase mock: hasil deterministik berdasarkan (module_id, session_id, field_key).
Fase produksi: replace dengan LLM binary rubric evaluation (AI #3).

Binary rubric per field (total 52 kategori):
  konsep:        10 kategori × 10 pts = 100 pts
  logis:         10 kategori × 10 pts = 100 pts
  solving:       12 kategori × (100/12) pts ≈ 100 pts
  inovasi:        8 kategori × 12.5 pts = 100 pts
  implementasi:  12 kategori × (100/12) pts ≈ 100 pts
"""
import hashlib
from ..services.mock_data import RUBRIC, FIELDS


def _seed_int(module_id: int, session_id: str, field_key: str) -> int:
    """Deterministik seed dari kombinasi inputs."""
    raw = f"{module_id}:{session_id}:{field_key}"
    return int(hashlib.md5(raw.encode()).hexdigest(), 16)


def mock_grade_field(module_id: int, session_id: str, field_key: str) -> dict:
    """
    Mock binary grading untuk satu field.
    Return: {"score": float, "binary_raw": dict, "categories": int}
    
    Fase produksi: kirim jawaban ke LLM → parse binary (0/1) per kategori.
    """
    categories = RUBRIC.get(field_key, [])
    if not categories:
        return {"score": 0, "binary_raw": {}, "categories": 0}

    seed     = _seed_int(module_id, session_id, field_key)
    n        = len(categories)
    pts_each = 100 / n  # poin per kategori

    # Pseudo-random binary dari seed: ~60-90% kategori terpenuhi
    binary_raw: dict[str, int] = {}
    total_pts = 0.0
    for i, cat in enumerate(categories):
        # Setiap kategori: bit ke-i dari seed menentukan 0/1
        bit   = (seed >> i) & 1
        # Tambahkan bias: pastikan kira-kira 70% terpenuhi untuk realism
        score = 1 if (i + seed) % 10 < 7 else 0
        binary_raw[cat] = score
        total_pts += score * pts_each

    return {
        "score":      round(total_pts, 1),
        "binary_raw": binary_raw,
        "categories": n,
    }


def mock_grade_all_fields(module_id: int, session_id: str) -> dict:
    """
    Grade semua 5 field sekaligus. Return dict {field_key: {"score", "binary_raw"}}.
    
    Fase produksi: 5 parallel async LLM calls, satu per field.
    """
    results = {}
    for f in FIELDS:
        key = f["key"]
        results[key] = mock_grade_field(module_id, session_id, key)
    return results
