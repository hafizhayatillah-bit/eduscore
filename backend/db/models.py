"""
models.py — SQLAlchemy ORM models.
Schema minimal untuk fase mock. Siap di-extend untuk AI pipeline.
"""
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey, JSON
from sqlalchemy.orm import relationship
from .database import Base, DATABASE_URL

# Dibaca dari DATABASE_URL yang sudah di-load via load_dotenv() di database.py
_USE_PGVECTOR = not DATABASE_URL.startswith("sqlite")


class Session(Base):
    """Satu sesi per mahasiswa per pertemuan (diskusi / soal / SC)."""
    __tablename__ = "sessions"

    id          = Column(String, primary_key=True)   # UUID
    module_id   = Column(Integer, nullable=False)
    student_id  = Column(String, default="student_demo")
    type        = Column(String, nullable=False)     # diskusi1 | soal | diskusi2 | second-chance
    status      = Column(String, default="open")     # open | closed | grading | done
    soal_status = Column(String, default="IDLE", server_default="IDLE")  # IDLE | PROCESSING | SUCCESS | FAILED
    created_at  = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    closed_at   = Column(DateTime(timezone=True), nullable=True)
    # Snapshot jumlah chunk materi PDF yang tersedia saat mahasiswa submit jawaban.
    # None  → belum pernah di-snapshot (sesi diskusi / sesi lama)
    # 0     → submit terjadi tapi tidak ada chunk → grading tanpa RAG context
    # >0    → chunk tersedia saat grading; Second Chance bisa menggunakan RAG
    material_chunk_count = Column(Integer, nullable=True)

    submissions = relationship("Submission",            back_populates="session", cascade="all, delete")
    scores      = relationship("Score",                 back_populates="session", cascade="all, delete")
    messages    = relationship("ChatMessage",           back_populates="session", cascade="all, delete")
    questions   = relationship("Question",              back_populates="session")
    sc_questions = relationship("SecondChanceQuestion", back_populates="session", cascade="all, delete")


class Submission(Base):
    """Jawaban mahasiswa per soal."""
    __tablename__ = "submissions"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    session_id   = Column(String, ForeignKey("sessions.id"), nullable=False)
    soal_id      = Column(String, nullable=False)     # e.g. "3_konsep_1"
    field_key    = Column(String, nullable=False)     # e.g. "konsep"
    answer_text  = Column(Text, nullable=False)
    submitted_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    session = relationship("Session", back_populates="submissions")


class Score(Base):
    """
    Skor per field per session.
    score_type: 'first_try' | 'second_chance'
    Saat AI Grader aktif: binary_raw (JSON string) disimpan untuk audit.
    """
    __tablename__ = "scores"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    session_id  = Column(String, ForeignKey("sessions.id"), nullable=False)
    field_key   = Column(String, nullable=False)      # e.g. "konsep"
    score_type  = Column(String, nullable=False)      # first_try | second_chance
    score_value = Column(Float,  nullable=True)       # 0–100
    binary_raw  = Column(JSON,   nullable=True)       # {"cat_0":1,"cat_1":0,...} — isi AI Grader
    created_at  = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    session = relationship("Session", back_populates="scores")


class ChatMessage(Base):
    """
    Satu pesan dalam sesi diskusi (AI #1 Discussion Agent).
    role: 'user' | 'assistant'
    """
    __tablename__ = "chat_messages"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    session_id  = Column(String, ForeignKey("sessions.id"), nullable=False)
    role        = Column(String, nullable=False)   # user | assistant
    content     = Column(Text,   nullable=False)
    created_at  = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    session = relationship("Session", back_populates="messages")


def _embedding_column():
    """Pilih tipe kolom embedding: Vector(768) untuk pgvector, JSON untuk SQLite."""
    if _USE_PGVECTOR:
        from pgvector.sqlalchemy import Vector
        return Column(Vector(768), nullable=True)
    return Column(JSON, nullable=True)


class DocumentChunk(Base):
    """
    Satu chunk teks dari PDF materi per pertemuan.
    PostgreSQL: embedding = Vector(768) via pgvector.
    SQLite fallback: embedding = JSON list[float].
    """
    __tablename__ = "document_chunks"

    id          = Column(Integer, primary_key=True, autoincrement=True)
    module_id   = Column(Integer, nullable=False, index=True)
    chunk_idx   = Column(Integer, nullable=False)
    content     = Column(Text,    nullable=False)
    embedding   = _embedding_column()
    created_at  = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Question(Base):
    """
    Soal essay yang digenerate AI #2 per pertemuan per field.
    Disimpan setelah generate agar tidak di-regenerate setiap kali mahasiswa buka.
    """
    __tablename__ = "questions"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    module_id    = Column(Integer, nullable=False, index=True)
    session_id   = Column(String,  ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True)
    field_key    = Column(String,  nullable=False)   # konsep | logis | solving | inovasi | implementasi
    soal_index   = Column(Integer, nullable=False)   # 1 atau 2 (2 soal per field)
    content      = Column(Text,    nullable=False)
    source       = Column(String,  default="llm")    # "llm" | "mock_fallback"
    generated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    session = relationship("Session", back_populates="questions")


class SecondChanceQuestion(Base):
    """
    Soal Second Chance yang digenerate AI #4 (Flaw Tracker) per field < 75.
    """
    __tablename__ = "second_chance_questions"

    id           = Column(Integer, primary_key=True, autoincrement=True)
    sc_session_id = Column(String, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False)
    field_key    = Column(String,  nullable=False)
    soal_index   = Column(Integer, nullable=False)
    content      = Column(Text,    nullable=False)
    insight      = Column(Text,    nullable=True)    # AI #4 insight untuk field ini
    suggestion   = Column(Text,    nullable=True)    # saran belajar dari AI #4
    source       = Column(String,  default="llm")
    generated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    session = relationship("Session", back_populates="sc_questions")


class PertemuanDetail(Base):
    """
    Metadata per-pertemuan yang bisa diedit dosen: title, waktu, status override.
    module_id adalah PK — satu baris per pertemuan, upsert-friendly.
    Hanya field yang di-set dosen yang mengoverride nilai statis dari MODULES.
    """
    __tablename__ = "pertemuan_detail"

    module_id   = Column(Integer, primary_key=True)
    title       = Column(String,  nullable=True)    # override judul pertemuan
    waktu       = Column(String,  nullable=True)    # jadwal tampil, e.g. "Selasa, 7 Jan 10:00"
    materi_path = Column(String,  nullable=True)    # path/nama file PDF (info saja, bukan storage)
    status      = Column(String,  nullable=True)    # empty | in_progress | locked | completed
    phase       = Column(String,  nullable=True)    # override phase: materi | diskusi1 | soal | graded | second-chance | final
    updated_at  = Column(DateTime(timezone=True),
                         default=lambda: datetime.now(timezone.utc),
                         onupdate=lambda: datetime.now(timezone.utc))
