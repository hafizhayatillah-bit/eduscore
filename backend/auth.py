"""
auth.py — API key authentication dependencies.

Fase saat ini: shared API key per role (satu key semua mahasiswa, satu key dosen).
Dev mode: jika env var kosong → auth dinonaktifkan, semua request diterima.

Upgrade path ke JWT: ganti isi require_student_key() dan require_lecturer_key()
saja — semua endpoint tidak perlu diubah karena mereka pakai Depends().

Env vars yang dibutuhkan (.env):
    STUDENT_API_KEY   — header X-Student-Token wajib ada jika di-set
    LECTURER_API_KEY  — header X-Lecturer-Token wajib ada jika di-set
"""
import os
import secrets
from fastapi import Depends, Header, HTTPException, status
from dotenv import load_dotenv

load_dotenv()

_STUDENT_KEY  = os.getenv("STUDENT_API_KEY",  "")
_LECTURER_KEY = os.getenv("LECTURER_API_KEY", "")


def require_student_key(
    x_student_token: str | None = Header(default=None),
) -> str:
    """
    Validasi header X-Student-Token.

    - Jika STUDENT_API_KEY tidak di-set di .env → dev mode, semua request lolos,
      return 'student_demo'.
    - Jika STUDENT_API_KEY di-set → header wajib ada dan harus cocok.
    - Gunakan secrets.compare_digest untuk mencegah timing attack.
    """
    if not _STUDENT_KEY:
        # Dev mode — auth dinonaktifkan
        return "student_demo"

    if x_student_token is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Header X-Student-Token wajib disertakan.",
        )

    if not secrets.compare_digest(x_student_token, _STUDENT_KEY):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Token mahasiswa tidak valid.",
        )

    return x_student_token


def require_lecturer_key(
    x_lecturer_token: str | None = Header(default=None),
) -> None:
    """
    Validasi header X-Lecturer-Token untuk endpoint khusus dosen:
    upload PDF, hapus chunk, ingest pipeline.

    - Jika LECTURER_API_KEY tidak di-set → dev mode, lolos.
    - Jika di-set → header wajib ada dan harus cocok.
    """
    if not _LECTURER_KEY:
        return  # dev mode

    if x_lecturer_token is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Header X-Lecturer-Token wajib disertakan.",
        )

    if not secrets.compare_digest(x_lecturer_token, _LECTURER_KEY):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Token dosen tidak valid.",
        )


def get_current_student(_token: str = Depends(require_student_key)) -> str:
    """
    Dependency: validasi token mahasiswa (via require_student_key),
    lalu return student_id aktif.
    Saat ini return 'student_demo' — upgrade ke JWT decode nanti
    tanpa perlu ubah signature endpoint manapun.
    """
    return "student_demo"
