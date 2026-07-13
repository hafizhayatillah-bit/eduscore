# ⚙️ Arsitektur Backend — EduScore

Dokumen ini menjelaskan struktur backend FastAPI EduScore:
direktori, file, endpoint, dan database schema.

---

## Stack Backend

| Komponen | Detail |
|---|---|
| **Framework** | FastAPI 0.136+ |
| **Server** | Uvicorn dengan `--reload` untuk development |
| **Database** | PostgreSQL 17 + pgvector 0.8.2 (Docker) |
| **ORM** | SQLAlchemy 2.0 (sync engine, `psycopg2`) |
| **Validation** | Pydantic v2 |
| **PDF Parsing** | pdfplumber |
| **HTTP Client** | httpx (async) |
| **Config** | python-dotenv, file `.env` |

**Jalankan backend:**
```bash
cd d:\eduscore
python -m uvicorn backend.main:app --reload --port 8000
```

---

## Struktur Direktori

```
backend/
├── main.py                  ← Entry point FastAPI, lifespan, CORS, router registration
├── requirements.txt         ← Dependensi Python
├── .env                     ← Konfigurasi environment (DATABASE_URL, OLLAMA_*)
│
├── db/
│   ├── database.py          ← SQLAlchemy engine, SessionLocal, Base, init_extensions()
│   └── models.py            ← ORM models semua tabel
│
├── routers/
│   ├── modules.py           ← Endpoint modul & upload PDF
│   ├── sessions.py          ← Endpoint lifecycle sesi (diskusi, soal, submit)
│   └── scoring.py           ← Endpoint grading, hasil nilai, Second Chance
│
└── services/
    ├── ollama_client.py     ← HTTP client ke Ollama
    ├── ingestion.py         ← Pipeline PDF ingestion + vector search
    ├── discussion_agent.py  ← AI #1 — Discussion Agent
    ├── question_generator.py← AI #2 — Question Generator
    ├── llm_grader.py        ← AI #3 — LLM Grader
    ├── grader.py            ← Mock grader (fallback)
    ├── flaw_tracker.py      ← AI #4 — Flaw Tracker
    └── mock_data.py         ← Data statis: MODULES, FIELDS, RUBRIC, get_mock_soal()
```

---

## File Detail

### `main.py`

Entry point aplikasi. Tanggung jawab:

- Load `.env` dan setup CORS dari `CORS_ORIGINS`
- Setup logging: level WARNING global, `eduscore.rag` level DEBUG
- `lifespan()`: jalankan `init_extensions()` (aktifkan pgvector) + `create_all()` (buat tabel)
- Register router: `/api/modules`, `/api/sessions`, `/api/scoring`

---

### `db/database.py`

```python
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://eduscore:eduscore@localhost:5432/eduscore")
engine       = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
```

- `init_extensions()` — jalankan `CREATE EXTENSION IF NOT EXISTS vector` di PostgreSQL
- `get_db()` — FastAPI dependency, yield session lalu close

---

### `db/models.py`

ORM models semua tabel. Semua timestamp menggunakan `DateTime(timezone=True)` + `lambda: datetime.now(timezone.utc)`:

| Model | Tabel | Deskripsi |
|---|---|---|
| `Session` | `sessions` | Satu sesi per mahasiswa per pertemuan (diskusi/soal/SC) |
| `Submission` | `submissions` | Jawaban mahasiswa per soal |
| `Score` | `scores` | Skor per field, hasil AI #3 |
| `ChatMessage` | `chat_messages` | Riwayat chat Discussion Agent |
| `DocumentChunk` | `document_chunks` | Chunk teks PDF + embedding vector |
| `Question` | `questions` | Soal esai hasil AI #2 |
| `SecondChanceQuestion` | `second_chance_questions` | Soal SC hasil AI #4 |

**Kolom embedding:**
```python
def _embedding_column():
    if _USE_PGVECTOR:
        return Column(Vector(768), nullable=True)   # pgvector
    return Column(JSON, nullable=True)              # SQLite fallback
```

---

## Routers & Endpoints

### `routers/modules.py` — `/api/modules`

| Method | Path | Deskripsi |
|---|---|---|
| `GET` | `/api/modules` | Daftar semua modul + phase + scores |
| `GET` | `/api/modules/{id}` | Detail satu modul |
| `POST` | `/api/modules/{id}/upload` | Upload PDF materi → trigger ingestion background task |
| `GET` | `/api/modules/{id}/chunks` | Status chunks: total, embedded, ready |

**Upload flow:**
```
POST /upload → simpan file sementara → BackgroundTask: ingest_pdf() → return 200
```

---

### `routers/sessions.py` — `/api/sessions`

| Method | Path | Deskripsi |
|---|---|---|
| `POST` | `/api/sessions/discussion/start` | Buat session diskusi, trigger generate soal background |
| `POST` | `/api/sessions/discussion/close` | Tutup session diskusi |
| `POST` | `/api/sessions/{id}/chat` | Kirim pesan chat ke Discussion Agent |
| `GET` | `/api/sessions/{id}/chat/history` | Ambil riwayat chat |
| `GET` | `/api/sessions/{id}/soal` | Ambil daftar soal (dari DB atau mock) |
| `POST` | `/api/sessions/{id}/submit` | Submit jawaban → trigger grading background |

**Submit flow:**
```
POST /submit
  → simpan Submission ke DB
  → session.status = "grading"
  → BackgroundTask: _run_grading()
      → llm_grader.grade_all_fields()
      → simpan Score
      → session.status = "done"
```

---

### `routers/scoring.py` — `/api/scoring`

| Method | Path | Deskripsi |
|---|---|---|
| `GET` | `/api/scoring/result/{session_id}` | Hasil grading: scores, flawData, avg, sc_eligible |
| `POST` | `/api/scoring/second-chance/start` | Mulai Second Chance → trigger Flaw Tracker |
| `GET` | `/api/scoring/second-chance/{sc_session_id}/soal` | Ambil soal SC |
| `POST` | `/api/scoring/second-chance/{sc_session_id}/submit` | Submit jawaban SC |

**Second Chance flow:**
```
POST /second-chance/start
  → buat Session type="second-chance"
  → BackgroundTask: run_flaw_tracker()
      → AI #4 per field lemah
      → simpan SecondChanceQuestion
```

---

## Database Schema (Ringkas)

```sql
sessions            (id UUID, module_id, student_id, type, status, created_at, closed_at)
submissions         (id, session_id→sessions, soal_id, field_key, answer_text, submitted_at)
scores              (id, session_id→sessions, field_key, score_type, score_value, binary_raw, created_at)
chat_messages       (id, session_id→sessions, role, content, created_at)
document_chunks     (id, module_id, chunk_idx, content, embedding Vector(768), created_at)
questions           (id, module_id, session_id→sessions, field_key, soal_index, content, source, generated_at)
second_chance_questions (id, sc_session_id→sessions, field_key, soal_index, content, insight, suggestion, source)
```

**Status flow session:**
```
open → grading → done
              ↘ error
```

**Phase flow modul:**
```
locked → materi → diskusi1 → soal → graded → second-chance → final
```

---

## Environment Variables (`.env`)

```env
DATABASE_URL=postgresql+psycopg2://eduscore:eduscore@localhost:5432/eduscore
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=qwen2.5:14b
OLLAMA_EMBED_MODEL=nomic-embed-text
CORS_ORIGINS=http://127.0.0.1:5500,http://localhost:5500,null
```

---

## `services/mock_data.py`

Single source of truth untuk data statis selama fase mock:

- `FIELDS` — 5 field kompetensi: konsep, logis, solving, inovasi, implementasi
- `RUBRIC` — kategori binary rubric per field (52 total)
- `MODULES` — array data semua pertemuan (id, title, phase, scores, dll)
- `MODULES_BY_ID` — dict lookup `{id: module}`
- `get_mock_soal(module_id)` — return 10 soal placeholder jika AI #2 tidak tersedia

---

## `services/ollama_client.py`

Wrapper semua komunikasi ke Ollama:

| Fungsi | Endpoint Ollama | Keterangan |
|---|---|---|
| `chat(messages, system, temperature, format)` | `POST /api/chat` | Non-streaming, timeout 120s |
| `chat_stream(messages, system, temperature)` | `POST /api/chat` (stream=True) | Async generator, yield token |
| `embed(text)` | `POST /api/embeddings` | Return `list[float]` 768 dim, timeout 60s |
