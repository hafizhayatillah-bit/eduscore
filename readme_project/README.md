# EduScore — Dokumentasi Proyek

> Dashboard edukasi berbasis AI untuk memantau progres belajar mahasiswa secara per-kompetensi, dilengkapi sistem Second Chance dan rancangan pipeline AI self-hosted.

---

## Daftar Dokumen

| File | Isi |
|---|---|
| **README.md** *(ini)* | Gambaran umum, quick start, struktur folder |
| [01_ARSITEKTUR.md](01_ARSITEKTUR.md) | Arsitektur sistem: layer frontend, backend, AI |
| [02_FRONTEND.md](02_FRONTEND.md) | Detail frontend: JS class diagram, CSS design system, alur render |
| [03_BACKEND.md](03_BACKEND.md) | Detail backend: FastAPI routers, ORM, endpoints lengkap |
| [04_DATA_MODEL.md](04_DATA_MODEL.md) | Struktur data modul, field kompetensi, rubrik binary |
| [05_BUSINESS_RULES.md](05_BUSINESS_RULES.md) | Aturan bisnis: fase, scoring, formula Second Chance |
| [06_AI_ROADMAP.md](06_AI_ROADMAP.md) | Roadmap integrasi AI #1–#4 + pipeline Ollama |

---

## Gambaran Umum

**EduScore** adalah dashboard edtech premium berbasis dark-mode yang memungkinkan mahasiswa memantau progress belajar mereka secara granular — bukan hanya satu nilai akhir, melainkan per-kompetensi (Pemahaman Konsep, Penalaran Logis, Problem Solving, Inovasi, Implementasi).

### Kasus Penggunaan Utama

1. Mahasiswa membuka dashboard → melihat daftar pertemuan kuliah di sidebar.
2. Per pertemuan tersedia **7 tahap flow** berurutan: Materi → Diskusi Pre-Assessment → Soal → Blind Spot → Diskusi Remedial → Second Chance → Hasil Final.
3. Setelah pengerjaan soal, sistem memberi **skor per kompetensi** (berbasis rubrik binary 52 keputusan per pertemuan).
4. Jika nilai rata-rata < 75 (threshold ideal), mahasiswa mendapat kesempatan **Second Chance** untuk meningkatkan nilai di field yang kurang.
5. **Chart** semester, bulanan, dan radar per kompetensi terupdate otomatis menggunakan `bestScores` (final terbaik antara first-try dan SC).

---

## Quick Start

### 1. Jalankan Frontend (tanpa backend)

Buka langsung `index.html` di browser atau gunakan Live Server (VS Code):

```
d:\eduscore\index.html
```

Dashboard berjalan penuh menggunakan data statis dari `js/data.js`. Tidak perlu instalasi apapun.

### 2. Jalankan Backend Mock API

Prasyarat: Python 3.10+

```bash
# Install dependencies (cukup sekali)
cd d:\eduscore
pip install -r backend/requirements.txt

# Jalankan server
python -m uvicorn backend.main:app --reload --port 8000
```

API tersedia di:
- **Base URL:** `http://localhost:8000/api`
- **Docs (Swagger):** `http://localhost:8000/docs`
- **Docs (ReDoc):** `http://localhost:8000/redoc`

Ketika backend berjalan, `js/App.js` otomatis fetch data dari API dan fallback ke `data.js` jika server mati.

---

## Struktur Folder

```
d:\eduscore\
├── index.html                  # Entry point aplikasi (satu halaman)
│
├── css/                        # Design system modular
│   ├── tokens.css              # CSS custom properties (warna, spacing, radius)
│   ├── base.css                # Reset & tipografi dasar
│   ├── layout.css              # Sidebar + main content + right panel
│   ├── components.css          # Semua komponen UI (cards, badges, buttons, flow)
│   ├── animations.css          # Micro-interactions & transitions
│   └── responsive.css          # Breakpoint mobile/tablet
│
├── js/                         # Logika aplikasi (vanilla JS, ES6 class)
│   ├── data.js                 # Semua data konstanta + helpers (bestScores, totalScore)
│   ├── api.js                  # Fetch wrapper untuk backend API
│   ├── Icons.js                # SVG icon registry
│   ├── MeetingPanel.js         # Renderer flow 7-tahap per pertemuan
│   ├── ChartsManager.js        # Chart.js: line + bar + radar
│   ├── WidgetsManager.js       # KPI cards, insight carousel, notes
│   ├── UIManager.js            # Koordinator tab, sidebar, header
│   └── App.js                  # Bootstrap root + global delegates
│
├── backend/                    # FastAPI mock API
│   ├── main.py                 # App entry point + CORS + router mount
│   ├── requirements.txt        # Python dependencies
│   ├── .env                    # Konfigurasi lokal (tidak di-commit)
│   ├── .env.example            # Template konfigurasi
│   ├── db/
│   │   ├── database.py         # SQLAlchemy engine + SessionLocal + get_db()
│   │   └── models.py           # ORM: Session, Submission, Score
│   ├── routers/
│   │   ├── modules.py          # GET /api/modules, GET /api/modules/{id}
│   │   ├── sessions.py         # POST /api/sessions/discussion/*, GET/POST soal & submit
│   │   └── scoring.py          # GET /api/scoring/result, POST second-chance/*
│   └── services/
│       ├── mock_data.py        # Mirror data.js: MODULES, FIELDS, RUBRIC, soal generator
│       ├── grader.py           # Mock binary grader (deterministik)
│       └── ollama_client.py    # Stub Ollama (raise NotImplementedError)
│
├── readme_project/             # ← Dokumentasi ini
│   ├── README.md
│   ├── 01_ARSITEKTUR.md
│   ├── 02_FRONTEND.md
│   ├── 03_BACKEND.md
│   ├── 04_DATA_MODEL.md
│   ├── 05_BUSINESS_RULES.md
│   └── 06_AI_ROADMAP.md
│
├── NEXT_IMPROVEMENTS.md        # Daftar fitur siap diimplementasikan berikutnya
└── eduscore.db                 # SQLite database (dibuat otomatis saat server jalan)
```

---

## Tech Stack

| Layer | Teknologi |
|---|---|
| **Frontend** | HTML5, Vanilla JS (ES6 class), CSS3 custom properties |
| **Charts** | Chart.js v4.4.4 (CDN) |
| **Font** | Inter (Google Fonts) |
| **Backend** | Python 3.10+, FastAPI 0.136+, Uvicorn 0.46+ |
| **ORM** | SQLAlchemy 2.0 |
| **Database (dev)** | SQLite (file `eduscore.db`) |
| **Database (prod)** | PostgreSQL + pgvector *(rencana)* |
| **AI (rencana)** | Ollama self-hosted (llama3) |
| **Build tool** | — *(tidak ada, tidak perlu)* |

---

## Status Fase Saat Ini

| Komponen | Status |
|---|---|
| Frontend dashboard | ✅ Selesai |
| Data model pipeline-ready | ✅ Selesai |
| CSS design system | ✅ Selesai |
| Mock API backend | ✅ Selesai |
| Grader mock (deterministik) | ✅ Selesai |
| Ollama client stub | ✅ Selesai (stub) |
| Fitur H-1 | 🔲 Direncanakan |
| Pra-UTS/UAS | 🔲 Direncanakan |
| AI #1 — Discussion Agent | 🔲 Direncanakan |
| AI #2 — Question Generator | 🔲 Direncanakan |
| AI #3 — Essay Grader | 🔲 Direncanakan |
| AI #4 — Flaw Tracker | 🔲 Direncanakan |

Lihat [NEXT_IMPROVEMENTS.md](../NEXT_IMPROVEMENTS.md) dan [06_AI_ROADMAP.md](06_AI_ROADMAP.md) untuk detail rencana pengembangan.
