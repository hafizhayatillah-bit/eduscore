# Arsitektur Sistem — EduScore

## Diagram Layer

```
┌──────────────────────────────────────────────────────────────────┐
│                         BROWSER (Client)                         │
│                                                                  │
│  index.html                                                      │
│  ┌──────────┐  ┌────────────┐  ┌──────────────┐  ┌──────────┐  │
│  │ data.js  │  │  api.js    │  │  Icons.js    │  │  CSS     │  │
│  │ (konstan)│  │  (fetch    │  │  (SVG reg.)  │  │  sistem  │  │
│  │          │  │   wrapper) │  │              │  │          │  │
│  └────┬─────┘  └─────┬──────┘  └──────────────┘  └──────────┘  │
│       │              │                                           │
│  ┌────▼──────────────▼──────────────────────────────────────┐   │
│  │                      App.js (Bootstrap)                   │   │
│  │  ┌─────────────┐  ┌──────────────┐  ┌────────────────┐  │   │
│  │  │MeetingPanel │  │ChartsManager │  │WidgetsManager  │  │   │
│  │  │(flow 7 step)│  │(Chart.js)    │  │(KPI, insights) │  │   │
│  │  └─────────────┘  └──────────────┘  └────────────────┘  │   │
│  │                        UIManager                          │   │
│  └───────────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────┬───────────────┘
                                                   │ HTTP (fetch)
                                  ┌────────────────▼───────────────┐
                                  │        FastAPI Backend          │
                                  │                                  │
                                  │  ┌──────────────────────────┐  │
                                  │  │        main.py           │  │
                                  │  │  CORS + Router Mount     │  │
                                  │  └──────┬──────┬────────────┘  │
                                  │         │      │               │
                                  │  ┌──────▼──┐ ┌─▼──────────┐   │
                                  │  │modules  │ │ sessions   │   │
                                  │  │.py      │ │ .py        │   │
                                  │  └──────┬──┘ └─┬──────────┘   │
                                  │         │      │               │
                                  │  ┌──────▼──────▼──────────┐   │
                                  │  │       scoring.py        │   │
                                  │  └──────────┬──────────────┘   │
                                  │             │                   │
                                  │  ┌──────────▼──────────────┐   │
                                  │  │       Services           │   │
                                  │  │  mock_data.py            │   │
                                  │  │  grader.py (mock)        │   │
                                  │  │  ollama_client.py (stub) │   │
                                  │  └──────────┬───────────────┘   │
                                  │             │                   │
                                  │  ┌──────────▼───────────────┐  │
                                  │  │   SQLite (eduscore.db)   │  │
                                  │  │  sessions / submissions   │  │
                                  │  │  scores                  │  │
                                  │  └──────────────────────────┘  │
                                  └──────────────────────────────────┘
                                                   │ (rencana produksi)
                                  ┌────────────────▼───────────────┐
                                  │     Ollama (self-hosted)        │
                                  │     llama3 — port 11434         │
                                  │  AI #1 Discussion Agent         │
                                  │  AI #2 Question Generator       │
                                  │  AI #3 Essay Grader             │
                                  │  AI #4 Flaw Tracker             │
                                  └─────────────────────────────────┘
```

---

## Tiga Layer Utama

### Layer 1 — Frontend (Stateless)

- **Tidak ada build tool** — tidak ada webpack, vite, atau npm. Cukup buka `index.html`.
- Semua JS di-load secara berurutan sesuai dependency graph:

```
data.js → api.js → Icons.js → MeetingPanel.js → ChartsManager.js
       → WidgetsManager.js → UIManager.js → App.js
```

- **Graceful degradation**: jika backend mati, `App.js` fallback ke data lokal dari `data.js` — dashboard tetap berjalan penuh.
- Semua state UI ada di memori (tidak ada localStorage state yang krusial).

### Layer 2 — Backend Mock (FastAPI)

- **Fase mock**: Semua data dari `backend/services/mock_data.py` (mirror data.js). DB digunakan untuk menyimpan sesi dan jawaban.
- **Fase produksi**: Ganti `mock_data.py` dengan query DB nyata + AI output.
- Database SQLite untuk development, PostgreSQL + pgvector untuk production.
- CORS dikonfigurasi via `.env` — mendukung `null` origin (buka `index.html` langsung dari file system).

### Layer 3 — AI (Direncanakan)

- Ollama berjalan lokal (`http://localhost:11434`) — tidak perlu koneksi internet.
- 4 fungsi AI terpisah dengan tanggung jawab berbeda (lihat [06_AI_ROADMAP.md](06_AI_ROADMAP.md)).
- **Prinsip desain**: AI hanya output keputusan binary (0/1 per rubrik kategori) — backend yang menghitung angka. Ini memastikan AI tidak "mengarang nilai".

---

## Prinsip Desain Arsitektur

| Prinsip | Implementasi |
|---|---|
| **Graceful degradation** | Frontend bekerja tanpa backend |
| **Single source of truth** | Semua data di `data.js`; backend mirror di `mock_data.py` |
| **Pipeline-ready** | Field `materiH1`, `rangkumanPath`, `ingestionStatus` sudah ada, tinggal diaktifkan |
| **AI tidak menghitung angka** | LLM output binary → backend agregasi ke skor numerik |
| **No build tools** | Tidak ada bundler — mudah dibuka, diedit, di-debug langsung |
| **Dark mode only** | Token warna terpusat di `tokens.css` |

---

## Alur Data Lengkap (Fase Mock)

```
Browser load index.html
    │
    ├── data.js loaded → MODULES, FIELDS, COURSE_INFO tersedia di global scope
    ├── api.js loaded  → Api object tersedia di global scope
    │
    └── App.js DOMContentLoaded
            │
            ├── new App()
            │     ├── new MeetingPanel(MODULES, FIELDS)
            │     ├── new ChartsManager(...)
            │     ├── new WidgetsManager(KPI_DATA)
            │     └── new UIManager(...)
            │
            └── app.init()  [async]
                    │
                    ├── Api.getModules()
                    │     ├── ✅ Backend ada → gunakan data dari API
                    │     └── ❌ Backend mati → fallback ke MODULES lokal
                    │
                    ├── ui.renderMeetingNav(modules) → sidebar
                    ├── widgets.renderKPI()          → KPI cards
                    └── ui.selectMeeting(active.id)  → render flow panel
```
