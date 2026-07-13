"""
main.py — FastAPI app entry point.

Jalankan:
    cd d:\\eduscore\\backend
    python -m uvicorn main:app --reload --host 0.0.0.0 --port 8000

API docs: http://localhost:8000/docs
"""
import os
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

from .db.database import engine, init_extensions
from .db import models  # noqa: F401 — pastikan model ter-register sebelum create_all
from .db.database import Base
from .routers import modules, sessions, scoring, ingestion, pertemuan

load_dotenv()

# ── DEBUG logging untuk RAG retrieval ────────────────────────────────────────
logging.basicConfig(level=logging.WARNING)
logging.getLogger("eduscore.rag").setLevel(logging.DEBUG)

# ── CORS ──────────────────────────────────────────────────────────────────────
_cors_env = os.getenv("CORS_ORIGINS", "http://127.0.0.1:5500,http://localhost:5500")
CORS_ORIGINS: list[str] = [o.strip() for o in _cors_env.split(",")]


# ── Lifespan (create tables on startup) ───────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    init_extensions()               # CREATE EXTENSION IF NOT EXISTS vector
    Base.metadata.create_all(bind=engine)
    yield


# ── App ───────────────────────────────────────────────────────────────────────
app = FastAPI(
    title="EduScore API (Mock)",
    description=(
        "Mock backend untuk EduScore dashboard. "
        "Fase mock: data dari mock_data.py. "
        "Fase produksi: integrasikan Ollama (AI #1–#4) + PostgreSQL + pgvector."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(modules.router,    prefix="/api")
app.include_router(sessions.router,   prefix="/api")
app.include_router(scoring.router,    prefix="/api")
app.include_router(ingestion.router,  prefix="/api")
app.include_router(pertemuan.router,  prefix="/api")


@app.get("/", tags=["health"])
def health():
    return {"status": "ok", "app": "EduScore Mock API", "version": "0.1.0"}

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Sementara izinkan semua origin untuk isolasi masalah
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)