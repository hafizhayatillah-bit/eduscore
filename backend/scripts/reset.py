"""
backend/scripts/reset.py — Reset data sesi untuk keperluan demo / testing.

Cara pakai (jalankan dari root proyek d:\\eduscore, atau dari backend/scripts/):

  python backend/scripts/reset.py --module 4
      Hapus semua data sesi untuk satu pertemuan (module_id=4).
      Meliputi: sessions, submissions, scores, chat_messages,
                questions, second_chance_questions, document_chunks,
                pertemuan_detail.

  python backend/scripts/reset.py --all
      Bersihkan SEMUA tabel sesi (blank slate total).
      Cocok dijalankan sekali sebelum demo.

  python backend/scripts/reset.py --module 4 --dry-run
  python backend/scripts/reset.py --all --dry-run
      Tampilkan jumlah baris yang AKAN dihapus tanpa benar-benar menghapus.
"""

import argparse
import shutil
import sys
from pathlib import Path

# ── Path setup: temukan root proyek (folder yang berisi backend/) ──────────────
_HERE    = Path(__file__).resolve()            # .../backend/scripts/reset.py
_BACKEND = _HERE.parent.parent                 # .../backend/
_ROOT    = _BACKEND.parent                     # .../ (project root)

# Tambahkan root ke sys.path supaya bisa "import backend.db..."
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

# Direktori upload PDF (sama dengan yang dipakai services/ingestion.py)
_UPLOADS_DIR = _BACKEND / "uploads" / "materi"

# Load .env dari root proyek sebelum apapun diimport dari backend
from dotenv import load_dotenv
load_dotenv(_ROOT / ".env")

# Sekarang aman untuk import backend
from sqlalchemy import text
from backend.db.database import engine  # noqa: E402


# ── Tabel yang dikelola (urutan: child dulu, baru parent) ─────────────────────
# Urutan hapus penting untuk menghormati FK constraints yang tidak CASCADE.
# (second_chance_questions dan submissions/scores/chat_messages punya CASCADE
#  dari sessions, tapi kita hapus eksplisit agar bisa menghitung row yang hilang.)

_CHILD_TABLES_SESSION = [
    "second_chance_questions",  # FK → sessions.id  CASCADE
    "submissions",              # FK → sessions.id  CASCADE
    "scores",                   # FK → sessions.id  CASCADE
    "chat_messages",            # FK → sessions.id  CASCADE
    "questions",                # FK → sessions.id  SET NULL (punya module_id sendiri)
]

_ALL_TABLES_ORDERED = [
    "second_chance_questions",
    "submissions",
    "scores",
    "chat_messages",
    "questions",
    "sessions",
    "document_chunks",
    "pertemuan_detail",
]


# ── Helpers ────────────────────────────────────────────────────────────────────

def _count(conn, table: str, where: str = "") -> int:
    sql = f"SELECT COUNT(*) FROM {table}" + (f" WHERE {where}" if where else "")
    return conn.execute(text(sql)).scalar() or 0


def _delete(conn, table: str, where: str = "") -> int:
    """Hapus baris dan return jumlah baris yang dihapus."""
    # Ambil jumlah sebelum delete untuk laporan yang akurat
    n = _count(conn, table, where)
    if n > 0:
        sql = f"DELETE FROM {table}" + (f" WHERE {where}" if where else "")
        conn.execute(text(sql))
    return n


def _fmt(n: int) -> str:
    return f"{n:,}"


# ── Reset satu modul ───────────────────────────────────────────────────────────

def reset_module(module_id: int, dry_run: bool) -> None:
    verb = "[DRY-RUN]" if dry_run else "[DELETE]"
    print(f"\n{'='*55}")
    print(f"  Reset module_id = {module_id}  {'(dry-run)' if dry_run else ''}")
    print(f"{'='*55}")

    with engine.connect() as conn:
        # 1. Kumpulkan session_ids yang akan kena dampak
        rows = conn.execute(
            text("SELECT id FROM sessions WHERE module_id = :mid"),
            {"mid": module_id},
        ).fetchall()
        session_ids = [r[0] for r in rows]

        if not session_ids:
            print(f"  Tidak ada sesi ditemukan untuk module_id={module_id}.")
        else:
            # Bangun klausa IN yang aman — session_id berupa UUID string
            quoted = ", ".join(f"'{sid}'" for sid in session_ids)
            in_clause = f"({quoted})"

            table_wheres = {
                "second_chance_questions": f"sc_session_id IN {in_clause}",
                "submissions":             f"session_id IN {in_clause}",
                "scores":                  f"session_id IN {in_clause}",
                "chat_messages":           f"session_id IN {in_clause}",
                "questions":               f"module_id = {module_id}",
            }

            for table in _CHILD_TABLES_SESSION:
                where = table_wheres[table]
                n = _count(conn, table, where)
                if dry_run:
                    print(f"  {verb} {table:<30} {_fmt(n)} baris")
                else:
                    n = _delete(conn, table, where)
                    print(f"  {verb} {table:<30} {_fmt(n)} baris dihapus")

        # 2. Sessions sendiri
        n = _count(conn, "sessions", f"module_id = {module_id}")
        if dry_run:
            print(f"  {verb} {'sessions':<30} {_fmt(n)} baris")
        else:
            n = _delete(conn, "sessions", f"module_id = {module_id}")
            print(f"  {verb} {'sessions':<30} {_fmt(n)} baris dihapus")

        # 3. document_chunks
        n = _count(conn, "document_chunks", f"module_id = {module_id}")
        if dry_run:
            print(f"  {verb} {'document_chunks':<30} {_fmt(n)} baris")
        else:
            n = _delete(conn, "document_chunks", f"module_id = {module_id}")
            print(f"  {verb} {'document_chunks':<30} {_fmt(n)} baris dihapus")

        # 4. pertemuan_detail
        n = _count(conn, "pertemuan_detail", f"module_id = {module_id}")
        if dry_run:
            print(f"  {verb} {'pertemuan_detail':<30} {_fmt(n)} baris")
        else:
            n = _delete(conn, "pertemuan_detail", f"module_id = {module_id}")
            print(f"  {verb} {'pertemuan_detail':<30} {_fmt(n)} baris dihapus")

        if not dry_run:
            conn.commit()
            print(f"\n  ✓ Module {module_id} berhasil di-reset.")
        else:
            print(f"\n  (Tidak ada yang dihapus — ini dry-run)")
    # ── Hapus folder upload PDF modul ini ────────────────────────────────
    module_upload_dir = _UPLOADS_DIR / str(module_id)
    if module_upload_dir.exists():
        if dry_run:
            print(f"  [DRY-RUN] {str(module_upload_dir):<45} (folder dihapus)")
        else:
            try:
                shutil.rmtree(module_upload_dir)
                print(f"  [DELETE]  {str(module_upload_dir):<45} (folder dihapus)")
            except Exception as exc:
                print(f"  [WARN]    Gagal hapus folder upload: {exc}")
    else:
        print(f"  [SKIP]    Folder upload tidak ditemukan: {module_upload_dir}")

# ── Reset semua tabel ──────────────────────────────────────────────────────────

def reset_all(dry_run: bool) -> None:
    verb = "[DRY-RUN]" if dry_run else "[DELETE]"
    print(f"\n{'='*55}")
    print(f"  Reset ALL  {'(dry-run)' if dry_run else ''}")
    print(f"{'='*55}")

    with engine.connect() as conn:
        total = 0
        for table in _ALL_TABLES_ORDERED:
            n = _count(conn, table)
            total += n
            if dry_run:
                print(f"  {verb} {table:<30} {_fmt(n)} baris")
            else:
                if n > 0:
                    conn.execute(text(f"DELETE FROM {table}"))
                print(f"  {verb} {table:<30} {_fmt(n)} baris dihapus")

        if not dry_run:
            conn.commit()
            print(f"\n  ✓ Semua tabel berhasil dikosongkan. Total: {_fmt(total)} baris.")
        else:
            print(f"\n  Total yang AKAN dihapus: {_fmt(total)} baris (ini dry-run)")
    # ── Hapus seluruh folder upload PDF ───────────────────────────────────
    if _UPLOADS_DIR.exists():
        if dry_run:
            pdf_count = sum(1 for _ in _UPLOADS_DIR.rglob("*.pdf"))
            print(f"  [DRY-RUN] {str(_UPLOADS_DIR):<45} ({pdf_count} PDF dihapus)")
        else:
            try:
                shutil.rmtree(_UPLOADS_DIR)
                print(f"  [DELETE]  {str(_UPLOADS_DIR):<45} (semua PDF dihapus)")
            except Exception as exc:
                print(f"  [WARN]    Gagal hapus folder upload: {exc}")
    else:
        print(f"  [SKIP]    Folder upload tidak ditemukan: {_UPLOADS_DIR}")

# ── Entry point ────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(
        description="Reset data sesi EduScore untuk demo / testing.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument(
        "--module", type=int, metavar="MODULE_ID",
        help="Hapus semua data untuk satu pertemuan (module_id).",
    )
    group.add_argument(
        "--all", action="store_true",
        help="Bersihkan SEMUA tabel sesi (blank slate total).",
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Tampilkan jumlah baris yang akan dihapus tanpa benar-benar menghapus.",
    )

    args = parser.parse_args()

    if args.module is not None:
        reset_module(args.module, dry_run=args.dry_run)
    else:
        if not args.dry_run:
            confirm = input(
                "\n  ⚠  Ini akan menghapus SEMUA data sesi dari DB.\n"
                "  Ketik 'ya' untuk melanjutkan: "
            ).strip().lower()
            if confirm != "ya":
                print("  Dibatalkan.")
                sys.exit(0)
        reset_all(dry_run=args.dry_run)


if __name__ == "__main__":
    main()
