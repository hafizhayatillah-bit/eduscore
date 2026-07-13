"""
database.py — PostgreSQL + pgvector via SQLAlchemy.
Default: PostgreSQL Docker (eduscore-pgvector).
Override via DATABASE_URL di .env.
"""
import os
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://eduscore:eduscore@localhost:5432/eduscore"
)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

_is_sqlite = DATABASE_URL.startswith("sqlite")
engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    pool_pre_ping=not _is_sqlite,  # validasi koneksi sebelum dipakai; tidak relevan di SQLite
    pool_size=1 if _is_sqlite else 10,
    max_overflow=0 if _is_sqlite else 20,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def init_extensions():
    """Aktifkan pgvector extension di PostgreSQL (dipanggil saat startup)."""
    if not DATABASE_URL.startswith("sqlite"):
        with engine.connect() as conn:
            conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
            conn.commit()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
