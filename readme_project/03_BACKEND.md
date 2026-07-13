# Backend — Detail Implementasi

## Struktur Folder

```
backend/
├── main.py              # Entry point: FastAPI app + CORS + router mount + lifespan
├── requirements.txt     # Python dependencies
├── .env                 # Konfigurasi lokal (tidak di-commit ke Git)
├── .env.example         # Template .env untuk onboarding
├── __init__.py
│
├── db/
│   ├── __init__.py
│   ├── database.py      # SQLAlchemy engine, SessionLocal, Base, get_db()
│   └── models.py        # ORM models: Session, Submission, Score
│
├── routers/
│   ├── __init__.py
│   ├── modules.py       # GET /api/modules, GET /api/modules/{id}
│   ├── sessions.py      # Lifecycle sesi diskusi + soal
│   └── scoring.py       # Hasil penilaian + second chance
│
└── services/
    ├── __init__.py
    ├── mock_data.py     # Mirror data.js: MODULES, FIELDS, RUBRIC
    ├── grader.py        # Mock binary grader (deterministik, seeded)
    └── ollama_client.py # Stub Ollama — raise NotImplementedError
```

---

## Cara Menjalankan

```bash
cd d:\eduscore

# Install dependencies (cukup sekali)
pip install -r backend/requirements.txt

# Development (auto-reload saat file berubah)
python -m uvicorn backend.main:app --reload --port 8000

# Production (tanpa reload, host semua interface)
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000 --workers 4
```

---

## Konfigurasi `.env`

```env
DATABASE_URL=sqlite:///./eduscore.db
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3
CORS_ORIGINS=http://127.0.0.1:5500,http://localhost:5500,null
```

`null` di `CORS_ORIGINS` diperlukan karena browser mengirim `Origin: null` saat membuka `index.html` langsung dari file system (protocol `file://`).

---

## Endpoints Lengkap

### Modules

| Method | Path | Deskripsi |
|---|---|---|
| `GET` | `/api/modules` | Semua modul — digunakan App.js sebagai pengganti MODULES lokal |
| `GET` | `/api/modules/{id}` | Detail satu modul: phase, firstTryScores, flawData, insights |

**Response `GET /api/modules`:**
```json
{
  "modules": [
    {
      "id": 1,
      "type": "regular",
      "meeting": "Pertemuan 1",
      "title": "Pengenalan HTML & CSS Dasar",
      "status": "completed",
      "phase": "final",
      "progress": 100,
      "firstTryScores": { "konsep": 88, "logis": 92, "solving": 90, "inovasi": 85, "implementasi": 95 },
      "secondChanceScores": null,
      "secondChanceTaken": false
    },
    ...
  ]
}
```

---

### Sessions — Lifecycle Sesi

| Method | Path | Deskripsi |
|---|---|---|
| `POST` | `/api/sessions/discussion/start` | Buka sesi diskusi |
| `POST` | `/api/sessions/discussion/close` | Tutup diskusi; jika diskusi1 → auto-buat soal session |
| `GET`  | `/api/sessions/{session_id}/soal` | Ambil 10 soal untuk sesi soal aktif |
| `POST` | `/api/sessions/{session_id}/submit` | Submit semua jawaban sekaligus |

**Request `POST /api/sessions/discussion/start`:**
```json
{
  "module_id": 3,
  "type": "diskusi1",
  "student_id": "student_demo"
}
```

**Response:**
```json
{
  "session_id": "uuid-...",
  "module_id": 3,
  "type": "diskusi1",
  "status": "open",
  "ai_context": "mock — AI #1 belum aktif"
}
```

**Response `POST /api/sessions/discussion/close`** (saat diskusi1):
```json
{
  "session_id": "uuid-diskusi",
  "status": "closed",
  "soal_session_id": "uuid-soal",
  "soal_ready": true
}
```

**Response `GET /api/sessions/{id}/soal`:**
```json
{
  "session_id": "uuid-soal",
  "module_id": 3,
  "total": 10,
  "soal": [
    { "id": "3_konsep_1", "field": "konsep", "field_label": "Pemahaman Konsep", "index": 1, "text": "..." },
    { "id": "3_konsep_2", "field": "konsep", "field_label": "Pemahaman Konsep", "index": 2, "text": "..." },
    ...
  ]
}
```

**Request `POST /api/sessions/{id}/submit`:**
```json
{
  "answers": [
    { "soal_id": "3_konsep_1", "field_key": "konsep", "answer_text": "Jawaban mahasiswa..." },
    ...
  ]
}
```

---

### Scoring

| Method | Path | Deskripsi |
|---|---|---|
| `GET`  | `/api/scoring/result/{session_id}` | Hasil penilaian + flawData |
| `POST` | `/api/scoring/second-chance/start` | Buka sesi Second Chance |
| `POST` | `/api/scoring/second-chance/{sc_session_id}/submit` | Submit jawaban SC |

**Response `GET /api/scoring/result/{id}`:**
```json
{
  "session_id": "uuid-soal",
  "module_id": 3,
  "firstTryScores": { "konsep": 62, "logis": 65, "solving": 60, "inovasi": null, "implementasi": null },
  "avg": 62.3,
  "flawData": [
    { "field": "Pemahaman Konsep", "field_key": "konsep", "score": 62, "ideal": 75 },
    { "field": "Penalaran Logis",  "field_key": "logis",  "score": 65, "ideal": 75 }
  ],
  "sc_eligible": true
}
```

**Response `POST /api/scoring/second-chance/{id}/submit`:**
```json
{
  "sc_session_id": "uuid-sc",
  "module_id": 3,
  "firstTryScores":     { "konsep": 62, "logis": 65, "solving": 60, ... },
  "secondChanceScores": { "konsep": 68.4, "logis": 71.5, "solving": 66, ... },
  "bonus_per_field":    { "konsep": 6.2, "logis": 6.5, "solving": 6.0 },
  "firstTryAvg": 62.3,
  "secondChanceAvg": 68.6,
  "secondChanceTaken": true
}
```

---

## ORM Models (`db/models.py`)

### `Session`
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | String (UUID) | Primary key |
| `module_id` | Integer | FK ke modul |
| `student_id` | String | Default `"student_demo"` |
| `type` | String | `diskusi1` \| `diskusi2` \| `soal` \| `second-chance` |
| `status` | String | `open` \| `closed` \| `grading` \| `done` |
| `created_at` | DateTime | Auto-fill |
| `closed_at` | DateTime | Nullable |

### `Submission`
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | Integer | Auto-increment |
| `session_id` | String | FK ke Session |
| `soal_id` | String | e.g. `"3_konsep_1"` |
| `field_key` | String | e.g. `"konsep"` |
| `answer_text` | Text | Jawaban essay mahasiswa |
| `submitted_at` | DateTime | Auto-fill |

### `Score`
| Kolom | Tipe | Keterangan |
|---|---|---|
| `id` | Integer | Auto-increment |
| `session_id` | String | FK ke Session |
| `field_key` | String | e.g. `"konsep"` |
| `score_type` | String | `first_try` \| `second_chance` |
| `score_value` | Float | 0–100 |
| `binary_raw` | Text (JSON) | `{"cat_0":1,"cat_1":0,...}` — diisi AI #3 |
| `created_at` | DateTime | Auto-fill |

---

## Services

### `mock_data.py`

Mirror lengkap dari `data.js`. Berisi:
- `FIELDS` — 5 field kompetensi
- `RUBRIC` — dict berisi list kategori binary per field (total 52 kategori)
- `MODULES` — 11 modul (sama persis dengan `data.js`)
- `MODULES_BY_ID` — dict id → modul untuk lookup O(1)
- `get_mock_soal(module_id)` — generate 10 soal placeholder (2 per field)

### `grader.py`

Mock grader yang **deterministik** (seeded). Untuk input yang sama selalu menghasilkan skor yang sama — penting untuk testing.

```python
# Seed dari kombinasi module_id + session_id + field_key
def _seed_int(module_id, session_id, field_key) -> int

# Grade satu field → {"score": float, "binary_raw": dict}
def mock_grade_field(module_id, session_id, field_key) -> dict

# Grade semua 5 field sekaligus
def mock_grade_all_fields(module_id, session_id) -> dict
```

Distribusi mock: ~70% kategori binary terpenuhi per field → menghasilkan skor sekitar 60–80.

### `ollama_client.py`

Stub yang raise `NotImplementedError`. Kode produksi sudah ditulis tapi di-comment. Cara aktivasi:
1. Install Ollama: `https://ollama.com`
2. Pull model: `ollama pull llama3`
3. Uncomment blok `import httpx` dan fungsi `async def chat()` di file ini.

---

## Catatan Keamanan

- `DATABASE_URL` dan variabel sensitif lain disimpan di `.env` — **jangan commit `.env` ke Git**
- `.env.example` tersedia sebagai template tanpa nilai sensitif
- CORS dibatasi ke origin yang sudah dikenal (dikonfigurasi via env)
- Input request divalidasi oleh Pydantic model — tidak ada raw SQL
- SQLAlchemy ORM digunakan — bebas SQL injection
