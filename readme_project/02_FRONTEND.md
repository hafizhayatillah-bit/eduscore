# Frontend — Detail Implementasi

## Dependency Load Order

File JS dimuat secara berurutan di `index.html`. Urutan ini **tidak boleh diubah** karena kelas saling bergantung:

```
1. data.js          → global: MODULES, FIELDS, COURSE_INFO, KPI_DATA, bestScores(), totalScore()
2. api.js           → global: Api { getModules, startDiscussion, ... }
3. Icons.js         → global: Icons { svg icon registry }
4. MeetingPanel.js  → class MeetingPanel
5. ChartsManager.js → class ChartsManager
6. WidgetsManager.js→ class WidgetsManager
7. UIManager.js     → class UIManager
8. App.js           → class App → bootstrap (DOMContentLoaded)
```

---

## Class Diagram

```
App
├── MeetingPanel(modules, fields)
│     render(meeting) → innerHTML ke #meeting-panel
│     _buildHTML(m)   → dispatch 7 card builder
│     _cardMateri       _cardDiskusi1   _cardSoal
│     _cardBlindSpot    _cardDiskusi2   _cardSecondChance
│     _cardHasil
│
├── ChartsManager(meetingProgress, monthlyPerf, competencyChart)
│     renderAll()
│     renderMeetingProgress()   → Line chart (skor semester)
│     renderMonthlyPerf()       → Bar chart (performa bulanan)
│     renderCompetency()        → Radar chart (per kompetensi)
│
├── WidgetsManager(kpiData)
│     renderKPI()
│     nextInsight()   expandInsight()
│     saveNote()      autoSaveNote()
│
└── UIManager(charts, widgets, modules, panel)
      renderMeetingNav(modules) → sidebar list
      selectMeeting(id)         → update header + call panel.render()
      switchTab(name)
      switchMainTab(name)
      changePeriod(btn, period)
```

---

## JS File per File

### `data.js` — Single Source of Truth

Semua data aplikasi ada di sini. Tidak ada data hardcode di file lain.

**Yang ada di `data.js`:**
- `COURSE_INFO` — informasi matakuliah (kode, nama, semester, SKS, dosen)
- `MODULES` — array 11 modul (9 reguler + Pra-UTS + Pra-UAS)
- `FIELDS` — 5 kompetensi dengan label, warna CSS, warna chart
- `SC_ITEMS` — data referensi second chance (legacy, akan dimigrasi)
- `KPI_DATA` — data kartu statistik (nilai rata-rata, penyelesaian, peringkat)
- `MEETING_PROGRESS` — data line chart semester (dihitung dinamis dari MODULES)
- `MONTHLY_PERF` — data bar chart bulanan
- `COMPETENCY_CHART` — data radar chart per kompetensi

**Helper functions (global):**
```js
// Kembalikan skor terbaik per field:
// jika secondChanceTaken=true → gabungkan SC scores + firstTry
// jika false → return firstTryScores
function bestScores(m) { ... }

// Hitung rata-rata dari object skor (skip null)
function totalScore(scores) { ... }
```

---

### `api.js` — Fetch Wrapper

Object `Api` dengan method async yang wrap semua endpoint backend. Base URL default `http://127.0.0.1:8000/api`, bisa di-override via `localStorage.setItem('EDUSCORE_API_BASE', '...')`.

```js
Api.getModules()                           // GET /modules
Api.getModule(id)                          // GET /modules/:id
Api.startDiscussion(moduleId, type)        // POST /sessions/discussion/start
Api.closeDiscussion(sessionId)             // POST /sessions/discussion/close
Api.getSoal(sessionId)                     // GET  /sessions/:id/soal
Api.submitAnswers(sessionId, answers)      // POST /sessions/:id/submit
Api.getResult(sessionId)                   // GET  /scoring/result/:id
Api.startSecondChance(moduleId)            // POST /scoring/second-chance/start
Api.submitSecondChance(scSessionId, answers) // POST /scoring/second-chance/:id/submit
```

Semua method throw `Error` jika HTTP non-2xx. Caller wajib `.catch()`.

---

### `MeetingPanel.js` — Flow 7 Tahap

Komponen paling kompleks. Merender seluruh flow pembelajaran per pertemuan.

**Kondisi render per card:**

| Card | Muncul jika | Status |
|---|---|---|
| Materi | Phase ≥ `materi` | Terkunci saat phase = `soal` |
| Diskusi Pre-Assessment | Phase ≥ `diskusi1` | Done setelah phase lewat |
| Soal Essay | Phase ≥ `soal` | Active saat `soal`, locked setelahnya |
| Blind Spot Analysis | Phase ≥ `graded` | Menampilkan `flawData` |
| Diskusi Remedial | Phase ≥ `graded` | Hanya jika ada `flawData` |
| Second Chance | Phase ≥ `second-chance` | Hanya jika avg < 75 |
| Hasil Final | Phase = `final` | Menampilkan `bestScores` per field |

**Card Soal** — 10 soal, dikelompokkan per field (2 soal × 5 field):
```html
<div class="soal-field-group">
  <div class="soal-meta-row">
    <span class="soal-field-dot"></span>
    <span class="soal-field-label">Pemahaman Konsep</span>
  </div>
  <div class="soal-item">...</div>
  <div class="soal-item">...</div>
</div>
```

**Card Second Chance** — menampilkan:
- Bar progress nilai saat ini vs ideal (75)
- Breakdown per field yang di bawah 75
- Formula bonus: `nilai tambahan = +½ × skor_field × 20%`
- Proyeksi nilai setelah SC per field
- Tombol CTA "Mulai Second Chance"

**Card Hasil** — menampilkan `bestScores(m)` per field, dengan badge `SC ↑` jika field tersebut diambil SC.

---

### `ChartsManager.js` — Tiga Chart

| Chart | Tipe | Data Source | Keterangan |
|---|---|---|---|
| Progres Semester | Line | `MEETING_PROGRESS` | Skor terbaik (bestScore) vs first-try vs target |
| Performa Bulanan | Bar | `MONTHLY_PERF` | Always first-try — menunjukkan performa nyata |
| Kompetensi Harian | Radar | `COMPETENCY_CHART` | bestScores per field |

Label chart: `'Skor Final (Best)'` — menandakan nilai ini sudah mempertimbangkan SC.

---

### `WidgetsManager.js` — Panel Kanan

- **KPI Cards** — 3 kartu statistik: Nilai Rata-rata, Tingkat Penyelesaian, Peringkat Kelas.
- **Insight Carousel** — array `m.insights[]` ditampilkan bergantian dengan navigasi.
- **AI Insight** — di-gate oleh `m.firstTryScores !== null`. Jika scores ada, tampilkan insight berbasis data.
- **Notes** — textarea dengan auto-save ke `localStorage`.

---

### `UIManager.js` — Koordinator Tampilan

```js
constructor(charts, widgets, modules, panel)

renderMeetingNav(modules)    // render list item di sidebar
selectMeeting(id)            // update header + panggil panel.render(meeting)
switchTab(name)              // tab: Overview / Modul / Statistik
switchMainTab(name)          // tab dalam konten utama
changePeriod(btn, period)    // filter chart per periode
```

---

### `App.js` — Bootstrap & Global Delegates

```js
class App {
  constructor()               // instantiate semua manager
  async init()               // load modules (API atau fallback), render UI
  async _loadModules()       // try Api.getModules() → catch → return MODULES
}

// Global event delegates (dipanggil dari HTML onclick):
selectMeeting(id)
switchTab(name)
switchMainTab(name)
toggleFlowCard(cardEl)
startDiscussion(id, type)    // async — Api.startDiscussion() dengan fallback
takeSecondChance(id)         // async — Api.startSecondChance() dengan fallback
nextInsight()
expandInsight()
saveNote()
autoSaveNote()
changePeriod(btn, p)
```

---

## CSS Design System

### Struktur File CSS

| File | Tanggung Jawab |
|---|---|
| `tokens.css` | CSS custom properties: semua warna, spacing, border radius, shadow, transisi, font |
| `base.css` | CSS reset, `box-sizing`, tipografi dasar, scrollbar styling |
| `layout.css` | Grid tiga kolom: sidebar (248px) + main + right panel (300px) |
| `components.css` | Semua komponen: flow cards, badges, buttons, chart containers, KPI cards, sidebar items |
| `animations.css` | Keyframe animations, hover transitions, `is-open` collapsible state |
| `responsive.css` | Breakpoint: tablet (≤1200px) dan mobile (≤768px) |

### Palet Warna (tokens.css)

```css
--bg-primary:    #0d1117   /* Background utama */
--bg-surface:    #161b22   /* Card, sidebar */
--bg-elevated:   #1c2128   /* Elevated card */
--bg-overlay:    #21262d   /* Dropdown, overlay */

--accent:        #6f42c1   /* Violet — warna brand */
--accent-light:  #9a6dd7   /* Violet terang */

--success:       #3fb950   /* Hijau */
--warning:       #d29922   /* Kuning */
--danger:        #f85149   /* Merah */
--info:          #58a6ff   /* Biru */
```

### CSS Classes Penting

```css
/* Flow cards */
.flow-card           /* Card container dalam meeting panel */
.flow-card.done      /* State selesai: opacity & border berbeda */
.flow-card.is-open   /* State expanded (collapsible) */
.flow-step-badge     /* Nomor langkah */

/* Badges */
.badge-active    /* Hijau — tersedia */
.badge-done      /* Abu — selesai */
.badge-locked    /* Orange — terkunci */

/* Second Chance */
.sc-bar-wrap     /* Container bar progres SC */
.sc-bar-fill     /* Fill bar SC */
.sc-breakdown    /* Tabel breakdown per field */

/* Soal */
.soal-field-group   /* Grup soal per field */
.soal-meta-row      /* Header field (dot + label) */
.soal-num           /* Nomor soal */

/* Hasil */
.hasil-sc-tag       /* Badge "SC ↑" pada field yang naik */
.comp-avg-row       /* Baris rata-rata di tabel kompetensi */
```

---

## Layout Tiga Kolom

```
┌─────────────────────────────────────────────────────────┐
│  SIDEBAR (248px)  │  MAIN CONTENT  │  RIGHT PANEL (300px) │
│                   │                │                      │
│  Logo EduScore    │  Tab bar       │  Charts              │
│  Info semester    │  ┌──────────┐  │  ├─ Progres Semester │
│  ─────────────    │  │ Meeting  │  │  ├─ Performa Bulanan │
│  Ptm 1 ✅        │  │ Panel    │  │  └─ Kompetensi Radar │
│  Ptm 2 ✅        │  │ (7-step  │  │                      │
│  Ptm 3 ⏳        │  │  flow)   │  │  KPI Cards           │
│  Ptm 4 🔒        │  └──────────┘  │  ├─ Nilai Rata-rata  │
│  ...              │                │  ├─ Penyelesaian     │
│  Pra-UTS 🔒      │                │  └─ Peringkat Kelas  │
│  Pra-UAS 🔒      │                │                      │
│                   │                │  Insight Carousel    │
│                   │                │  Notes               │
└─────────────────────────────────────────────────────────┘
```
