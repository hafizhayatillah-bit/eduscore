# 🖥️ Arsitektur Frontend — EduScore

Dokumen ini menjelaskan struktur frontend EduScore:
file HTML, JavaScript, CSS, dan alur interaksi antar komponen.

---

## Stack Frontend

| Komponen | Detail |
|---|---|
| **Rendering** | Vanilla JS — tidak ada framework |
| **HTML** | Single-page: `index.html` |
| **CSS** | Modular, 6 file terpisah per concern |
| **State** | In-memory (class properties + `localStorage` untuk persistensi) |
| **API** | `fetch()` via wrapper `Api` object di `api.js` |
| **Charts** | Chart.js (CDN) |
| **Icons** | Inline SVG via `Icons.js` |
| **Dev Server** | `python -m http.server 5500` |

---

## Struktur File

```
eduscore/
├── index.html               ← Shell HTML: layout, semua panel, chat drawer
│
├── js/
│   ├── data.js              ← Konstanta: MODULES, FIELDS, KPI_DATA, COURSE_INFO
│   ├── api.js               ← HTTP client: wrapper fetch ke FastAPI backend
│   ├── App.js               ← Root class + semua global event handler
│   ├── UIManager.js         ← Navigasi sidebar, meeting selection, tab switching
│   ├── MeetingPanel.js      ← Render kartu flow pembelajaran per pertemuan
│   ├── ModulesRenderer.js   ← Render accordion modul & Second Chance section
│   ├── ChartsManager.js     ← Render & update semua chart (Chart.js)
│   ├── WidgetsManager.js    ← Render KPI cards & widget statistik
│   └── Icons.js             ← Koleksi SVG icon sebagai JS string constants
│
└── css/
    ├── tokens.css           ← CSS custom properties (design tokens)
    ├── base.css             ← Reset, typography, scrollbar global
    ├── layout.css           ← Grid layout utama: sidebar, main, panel kanan
    ├── components.css       ← Semua komponen UI: card, badge, chat, form, dll
    ├── animations.css       ← Keyframe animations & transition utilities
    └── responsive.css       ← Media queries & breakpoint adaptations
```

---

## Detail File JavaScript

### `data.js` — Static Data Layer

Single source of truth untuk data frontend. Dipakai saat backend tidak tersedia (fallback).

**Exports (global constants):**
```javascript
MODULES          // Array semua pertemuan (id, title, phase, scores, flawData, ...)
FIELDS           // 5 field kompetensi: konsep, logis, solving, inovasi, implementasi
COURSE_INFO      // Info mata kuliah: nama, semester, dosen
KPI_DATA         // Data untuk KPI widget cards
MEETING_PROGRESS // Data chart progress pertemuan
MONTHLY_PERF     // Data chart performa bulanan
COMPETENCY_CHART // Data radar chart kompetensi
SC_ITEMS         // Data Second Chance items
```

**Phase values yang valid:**
```
locked → materi → diskusi1 → soal → graded → second-chance → final
```

---

### `api.js` — HTTP Client

Wrapper semua komunikasi ke backend FastAPI. Semua fungsi return `Promise`.

**Konfigurasi:**
```javascript
const API_BASE = localStorage.getItem('EDUSCORE_API_BASE') || 'http://127.0.0.1:8000/api'
```

**Fungsi tersedia:**

| Fungsi | Method + Path | Keterangan |
|---|---|---|
| `Api.getModules()` | `GET /modules` | Daftar semua modul dari backend |
| `Api.getModule(id)` | `GET /modules/{id}` | Detail satu modul |
| `Api.uploadPdf(moduleId, file, onProgress)` | `POST /modules/{id}/upload` | XHR dengan progress callback |
| `Api.getChunksStatus(moduleId)` | `GET /modules/{id}/chunks` | Status ingestion |
| `Api.startDiscussion(moduleId)` | `POST /sessions/discussion/start` | Buka sesi diskusi |
| `Api.closeDiscussion(sessionId)` | `POST /sessions/discussion/close` | Tutup sesi diskusi |
| `Api.sendChat(sessionId, message)` | `POST /sessions/{id}/chat` | Kirim pesan ke Discussion Agent |
| `Api.getChatHistory(sessionId)` | `GET /sessions/{id}/chat/history` | Riwayat chat |
| `Api.getSoal(sessionId)` | `GET /sessions/{id}/soal` | Ambil daftar soal |
| `Api.submitAnswers(sessionId, answers)` | `POST /sessions/{id}/submit` | Submit jawaban |
| `Api.getResult(sessionId)` | `GET /scoring/result/{id}` | Hasil grading |

---

### `App.js` — Root & Event Handlers

Kelas `App` sebagai bootstrapper + semua global event handler function.

**Dependency graph:**
```
App
├── MeetingPanel(MODULES, FIELDS)
├── ChartsManager(MEETING_PROGRESS, MONTHLY_PERF, COMPETENCY_CHART)
├── WidgetsManager(KPI_DATA)
└── UIManager(charts, widgets, MODULES, panel)
```

**Inisialisasi:**
```javascript
async init()
  → _loadModules()          // fetch dari API, fallback ke MODULES dari data.js
  → renderMeetingNav()      // build sidebar
  → renderKPI()             // widget cards
  → renderCharts()          // Chart.js
  → auto-select meeting     // buka pertemuan terakhir in-progress
```

**State global:**
```javascript
const _soal = { moduleId, sessionId }

const _chat = {
  sessionId,
  moduleId,
  moduleTitle,
  type,           // 'diskusi1' | 'diskusi2'
  sending,        // boolean
  messages [],    // persisted across open/close
}
```

**Global functions (dipanggil dari HTML `onclick`):**

| Fungsi | Dipanggil dari | Keterangan |
|---|---|---|
| `startDiscussion(moduleId, type)` | MeetingPanel card | Buka chat drawer |
| `sendChatMessage()` | Chat panel | Kirim pesan ke AI #1 |
| `finishDiscussion()` | Chat panel | Tutup diskusi, advance phase ke soal |
| `submitSoalForm(soalSessionId)` | Soal form button | Submit jawaban ke backend |
| `uploadMateri(moduleId, file)` | Upload zone | Upload PDF + polling ingestion |
| `handleMateriDrop(event, moduleId)` | Upload zone | Drag & drop PDF |
| `switchChatTab(tab)` | Chat tabs | Toggle Chat/Catatan |
| `chatNoteSave()` | Catatan tab | Simpan catatan ke localStorage |
| `toggleFlowCard(cardEl)` | Flow cards | Expand/collapse card |

---

### `UIManager.js` — Navigation State

Mengelola state navigasi sidebar dan selection meeting aktif.

**Public API:**
```javascript
renderMeetingNav(modules)    // Build list item sidebar dari array modules
selectMeeting(id)            // Activate meeting: update panel, charts, header
switchTab(name)              // Activate content panel (overview/modules/dll)
switchMainTab(name)          // Activate panel + sync sidebar active state
changePeriod(btn, period)    // Switch chart period (week/month/semester)
```

**Logic di `selectMeeting(id)`:**
- Update header (judul, badge, progress bar)
- Render `MeetingPanel` sesuai phase meeting
- Jika `phase === 'soal'` dan ada `soalSessionId` → auto-load soal form
- Update chart aktif

---

### `MeetingPanel.js` — Learning Flow Cards

Render kartu-kartu flow pembelajaran berurutan. Setiap kartu mewakili satu tahap.

**Phase order:**
```
materi → diskusi1 → soal → graded → second-chance → final
```

**Cards yang dirender (sesuai phase aktif):**

| Fungsi | Step | Aktif pada Phase |
|---|---|---|
| `_cardMateri()` | 1 | Semua phase ≥ materi |
| `_cardDiskusi1()` | 2 | ≥ materi |
| `_cardSoal()` | 3 | ≥ soal (terkunci saat diskusi) |
| `_cardBlindSpot()` | 4 | ≥ graded |
| `_cardDiskusi2()` | 5 | ≥ graded |
| `_cardSecondChance()` | 6 | ≥ second-chance |
| `_cardHasil()` | 7 | ≥ second-chance |

**Upload materi:**
- `_cardMateri()` → drag & drop zone + klik untuk upload
- Setelah upload: progress bar, polling `Api.getChunksStatus()`

**Soal form:**
- `_cardSoal()` → render spinner → `loadSoalForm()` async
- `loadSoalForm()` → `Api.getSoal()` → `_buildSoalForm()`
- `_buildSoalForm()` → textarea per soal, grouped by field, submit button

---

### `ModulesRenderer.js` — Modules Accordion

Render accordion daftar semua modul dan section Second Chance.

**Public API:**
```javascript
render()              // Build accordion module list
renderSecondChance()  // Show/hide remedial section
toggle(id)            // Expand/collapse satu modul
```

---

### `ChartsManager.js` — Chart Management

Kelola semua visualisasi Chart.js.

**Charts yang dirender:**

| Chart | Tipe | Data |
|---|---|---|
| Meeting Progress | Bar | Progress per pertemuan |
| Monthly Performance | Line | Performa per bulan |
| Competency Radar | Radar | Skor per field kompetensi |
| Score Distribution | Doughnut | Distribusi nilai |

**Public API:**
```javascript
renderCharts()           // Inisialisasi semua chart
updateMeetingChart(id)   // Update chart sesuai meeting yang dipilih
changePeriod(period)     // Switch data period
```

---

### `WidgetsManager.js` — KPI Widgets

Render widget kartu statistik di panel kiri.

**Widgets:**
- Total pertemuan selesai
- Rata-rata nilai keseluruhan
- Field terkuat / field terlemah
- Status Second Chance

---

### `Icons.js` — SVG Constants

Koleksi SVG icon sebagai string constants. Dipakai inline di HTML generation.

```javascript
Icons.lock     // 🔒 Kunci
Icons.check    // ✓ Centang
Icons.chat     // 💬 Chat bubble
Icons.upload   // ↑ Upload
// dll
```

---

## Detail CSS

### `tokens.css` — Design Tokens

Semua nilai desain sebagai CSS custom properties:

```css
:root {
  --bg-primary:    #0d1117;    /* Background utama */
  --bg-secondary:  #161b22;    /* Card, sidebar */
  --accent:        #58a6ff;    /* Warna aksen utama */
  --success:       #3fb950;
  --danger:        #f85149;
  --text-primary:  #e6edf3;
  --chat-w:        320px;      /* Lebar chat drawer (diupdate via JS) */
}
```

---

### `layout.css` — Grid Layout

Struktur grid utama halaman:

```
┌─────────────┬────────────────────┬──────────────┐
│  Sidebar    │   Main Content     │  Right Panel │
│  (240px)    │   (flex-grow)      │  (300px)     │
│             │                    │              │
│  - Meeting  │  - Header          │  - Charts    │
│    nav list │  - Tab panels      │  - Widgets   │
│  - KPI      │  - Meeting panel   │              │
└─────────────┴────────────────────┴──────────────┘

Chat Drawer (fixed, right side, z-index tinggi):
┌──────────────────────────────────────────────────┐
│  [≡ Chat AI] [📝 Catatan]        [Chat: Diskusi] │
│  ─────────────────────────────────────────────── │
│  Chat messages / Catatan textarea                │
│  [Input field]                          [Kirim]  │
└──────────────────────────────────────────────────┘
```

---

### `components.css` — Komponen UI

Berisi style untuk seluruh komponen:

| Kelompok | Komponen |
|---|---|
| **Flow cards** | `.flow-card`, `.flow-card__hdr`, `.flow-card__body`, `.flow-card__badge` |
| **Chat drawer** | `.chat-overlay`, `.chat-tabs`, `.chat-pane`, `#chat-resize-handle` |
| **Soal form** | `.soal-form`, `.soal-answer-input`, `.soal-submit-btn`, `.soal-loading` |
| **Upload zone** | `.materi-upload-zone`, `.upload-progress`, `.upload-progress-bar` |
| **Badges** | `.badge-active`, `.badge-done`, `.badge-waiting`, `.badge-locked` |
| **Hasil nilai** | `.hasil-score-display`, `.hasil-big`, `.hasil-field-row`, `.hasil-sc-tag` |

---

## localStorage Keys

Data yang dipersist di browser:

| Key | Isi |
|---|---|
| `es_note_{moduleId}` | Catatan cepat per pertemuan |
| `eduscore_chat_w` | Lebar chat drawer (px) |
| `eduscore_soal_sid_{moduleId}` | soal_session_id per pertemuan |
| `EDUSCORE_API_BASE` | Override base URL API (dev only) |

---

## Alur Data Lengkap (User Journey)

```
1. Buka http://localhost:5500
   → App.init() → fetch /api/modules → render sidebar

2. Pilih pertemuan (phase: materi)
   → UIManager.selectMeeting() → MeetingPanel.render()
   → Tampil card Materi dengan upload zone

3. Upload PDF
   → Api.uploadPdf() XHR + progress → polling getChunksStatus()
   → Saat ready: badge "Siap" muncul

4. Mulai Diskusi
   → startDiscussion() → Api.startDiscussion() → dapat session_id
   → Chat drawer slide in → AI #2 generate soal di background

5. Chat dengan AI
   → sendChatMessage() → Api.sendChat() → tampil response streaming

6. Selesai Diskusi
   → finishDiscussion() → Api.closeDiscussion()
   → Phase advance ke 'soal' → card Soal aktif

7. Isi Soal
   → MeetingPanel.loadSoalForm() → Api.getSoal()
   → Render textarea per soal → submitSoalForm()
   → Api.submitAnswers() → backend grading berjalan

8. Lihat Hasil
   → Phase 'graded' → card Hasil Nilai tampil
   → Skor per field + eligibility Second Chance
```
