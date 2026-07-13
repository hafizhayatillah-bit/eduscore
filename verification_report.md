---

# Verification Report — Penghapusan Pra-UTS (id:8) & Pra-UAS (id:11)

---

## TASK 1 — Arsitektur Data: Mock vs Persistent DB

**Bukti kode:**

| File | Baris | Snippet |
|---|---|---|
| main.py | 35–38 | `Base.metadata.create_all(bind=engine)` — hanya create table schema, tidak ada insert |
| database.py | 13–15 | Default URL `postgresql+psycopg2://...` + branch untuk SQLite jika override |
| modules.py | 16 | `return {"modules": MODULES}` — langsung return in-memory list |

**File DB ditemukan:**

```
D:\eduscore\eduscore.db   (SQLite, 45 KB, last modified: 2026-06-15)
```

**Isi DB:**

| Tabel | Row count |
|---|---|
| sessions | 0 |
| submissions | 0 |
| scores | 0 |
| chat_messages | 0 |
| document_chunks | 0 |
| questions | 0 |
| second_chance_questions | 0 |

**Verdik: PURE IN-MEMORY.** mock_data.py adalah satu-satunya sumber definisi modul. Tidak ada `seed_db()`, tidak ada `on_event("startup")` yang insert `MODULES` ke tabel. `Base.metadata.create_all()` hanya membuat schema (DDL), bukan data. DB file ada tapi kosong total — kemungkinan dari pengembangan sebelumnya.

---

## TASK 2 — Orphaned Data Check

**Tabel dengan `module_id` column:**

| Tabel | FK ke modules? | Rows dengan module_id IN (8,11) | Risk |
|---|---|---|---|
| `sessions` | Tidak (no FK constraint — hanya `Integer`) | **0** | NONE |
| `document_chunks` | Tidak (hanya `Integer, index=True`) | **0** | NONE |
| `questions` | Tidak (hanya `Integer, index=True`) | **0** | NONE |

**Tabel tanpa `module_id` (linked via `session_id`):**

| Tabel | Kolom link | Indirect orphan risk |
|---|---|---|
| `submissions` | `session_id` (FK → sessions) | NONE — sessions kosong |
| `scores` | `session_id` (FK → sessions) | NONE — sessions kosong |
| `chat_messages` | `session_id` (FK → sessions) | NONE — sessions kosong |
| `second_chance_questions` | `sc_session_id` (FK → sessions, CASCADE) | NONE — sessions kosong |

**Catatan struktural:** Tidak ada tabel `modules` di DB sama sekali — `module_id` di kolom `sessions`/`document_chunks`/`questions` adalah integer bebas tanpa FK constraint. Artinya DB tidak bisa mendeteksi orphaned module_id secara otomatis. Kalau di masa depan ada data, penghapusan dari mock_data.py **tidak** akan trigger cascade delete — harus manual.

**Verdik: NONE — DB kosong, tidak ada orphaned rows.**

---

## TASK 3 — Hardcoded Numeric ID Reference (8, 11)

| Pattern yang dicek | File | Match | Klasifikasi |
|---|---|---|---|
| `module_id.*8`, `module_id.*11` | `*.py`, `*.js` | Tidak ada | — |
| `MODULES[7]`, `MODULES[10]` | `*.js` | Tidak ada | — |
| `modules[7]`, `modules[10]` | `*.js` | Tidak ada | — |
| `len(MODULES)`, `range.*len.*MODULES` | semua | Tidak ada | — |

**Satu temuan real — array index access di data.js:**

> data.js — `MONTHLY_PERF` entries:
> ```js
> { meeting: 'Ptm 1', ..., actual: totalScore(MODULES[0].firstTryScores) },
> { meeting: 'Ptm 2', ..., actual: totalScore(MODULES[1].firstTryScores) },
> { meeting: 'Ptm 3', ..., actual: totalScore(MODULES[2].firstTryScores) },
> ```

**Analisis:** Sebelum PR, urutan array adalah `[id:1, id:2, id:3, id:4, id:5, id:6, id:7, id:8(Pra-UTS), id:9, id:10, id:11(Pra-UAS)]`. Setelah PR, menjadi `[id:1, id:2, id:3, id:4, id:5, id:6, id:7, id:9, id:10]`. Index 0/1/2 tetap menunjuk ke Pertemuan 1/2/3 — **saat ini aman**. Namun ini adalah pola fragile: jika urutan array berubah lagi, `MONTHLY_PERF` akan diam-diam memakai data module yang salah tanpa error.

**Sequence ID final:** `[1, 2, 3, 4, 5, 6, 7, 9, 10]` — ada gap di **8** (Pra-UTS dihapus). ID **11** (Pra-UAS) juga tidak ada. Tidak ada kode yang iterasi range `1..max(id)` — aman.

---

## TASK 4 — UI Layout Hardcode Check

**Bukti dari `UIManager.js`:**

> [js/UIManager.js](js/UIManager.js#L26-L27):
> ```js
> renderMeetingNav(modules) {
>   document.getElementById('meeting-nav').innerHTML =
>     modules.map(m => this._buildMeetingNavItem(m)).join('');
> ```

**Bukti dari `ChartsManager.js`:**

> [js/ChartsManager.js](js/ChartsManager.js#L24) — `const regular = this._modules.filter(m => m.type === 'regular')`
> [js/ChartsManager.js](js/ChartsManager.js#L35) — `const graded = this._modules.filter(m => m.type === 'regular' && m.firstTryScores)`

**CSS Audit:**
- Tidak ada `nth-child(8)`, `nth-child(11)`, `.meeting-slot-8`, `grid-cols-11` di seluruh direktori `css/`
- Semua `grid-template-columns` menggunakan `repeat(N, 1fr)` atau `1fr 1fr` — tidak bergantung jumlah modul

**Verdik: 100% DATA-DRIVEN. Aman.**

---

## TASK 5 — Coverage Search Lengkap

**Grep `pra.uts|pra.uas|pre.uts|pre.uas` di semua `*.js`, `*.py`, `*.json`, `*.html`:**

→ **Zero matches.** Semua referensi aktif telah dihapus oleh PR sebelumnya.

**Test files:**

| File | Module ID dipakai | Ada "Pra-UTS"/"Pra-UAS"? |
|---|---|---|
| [test_pipeline.py](test_pipeline.py#L13) | `MODULE_ID = 4` | Tidak |
| [test_flaw_tracker.py](test_flaw_tracker.py#L52) | `MOCK_MODULE_ID = 5` | Tidak |

**Export/i18n/locale files:** Tidak ditemukan.

**Referensi tersisa — hanya di file Markdown dokumentasi:**

| File | Baris | Kategori |
|---|---|---|
| [NEXT_IMPROVEMENTS.md](NEXT_IMPROVEMENTS.md#L26) | `## 2. Pra-UTS / Pra-UAS` | SAFE TO IGNORE (roadmap lama) |
| [readme_project/02_FRONTEND.md](readme_project/02_FRONTEND.md#L60) | `9 reguler + Pra-UTS + Pra-UAS` | SAFE TO IGNORE (dokumentasi stale) |
| [readme_project/04_DATA_MODEL.md](readme_project/04_DATA_MODEL.md#L5) | `11 modul: 9 reguler + 1 Pra-UTS + 1 Pra-UAS` | SAFE TO IGNORE (dokumentasi stale) |
| [readme_project/EERD.md](readme_project/EERD.md#L73) | `regular \| pre-uts \| pre-uas` | SAFE TO IGNORE (EERD stale) |

---

## RINGKASAN TABEL

| # | Area | Status | Evidence (file:line) | Risk Level | Rekomendasi Action |
|---|---|---|---|---|---|
| 1 | Arsitektur Data | **PURE IN-MEMORY** | `main.py:35-38` — tidak ada seed; DB file ada tapi kosong total | LOW | Tidak ada aksi diperlukan. Catat: jika fase produksi aktifkan DB seeding, hapus id 8/11 juga dari migration script |
| 2 | Orphaned Data | **BERSIH** | DB empty: 0 rows di 7 tabel; `module_id IN (8,11)` = 0 di semua tabel | NONE | Tidak ada aksi. Catatan arsitektural: sessions.module_id tidak punya FK constraint ke tabel modules manapun |
| 3 | Hardcoded ID | **ADA 1 TEMUAN** | `js/data.js:200-202` — `MODULES[0..2]` akses by array index di `MONTHLY_PERF` | LOW | Tidak blocking saat ini (index 0/1/2 belum bergeser). Advisory: ganti dengan lookup by id (`MODULES.find(m => m.id === 1)`) untuk keamanan jangka panjang |
| 4 | UI Layout | **DATA-DRIVEN ✓** | `UIManager.js:26-27` — `.map()` dari array; CSS tidak ada nth-child(8/11) | NONE | Tidak ada aksi |
| 5 | Coverage Search | **BERSIH (aktif) / STALE (docs)** | 4 file `.md` masih menyebut "Pra-UTS"/"Pra-UAS"; zero matches di `.js`/`.py`/`.json`/`.html` | LOW | Update dokumentasi opsional; tidak blocking merge |

---

## ⛔ BLOCKING ISSUES

**Tidak ada blocking issues.** PR aman untuk di-merge dengan kondisi saat ini.

---

## Advisory (Non-Blocking)

1. **`js/data.js:200-202`** — `MONTHLY_PERF` memakai `MODULES[0]`, `MODULES[1]`, `MODULES[2]` (array-index access). Aman sekarang, tapi fragile. Pertimbangkan refactor ke `MODULES.find(m => m.id === N)` di iterasi berikutnya.

2. **4 file dokumentasi** (`NEXT_IMPROVEMENTS.md`, `readme_project/02_FRONTEND.md`, `readme_project/04_DATA_MODEL.md`, `readme_project/EERD.md`) masih menyebut "Pra-UTS"/"Pra-UAS" dan angka "11 modul". Perlu di-update agar tidak membingungkan developer baru — tapi tidak blocking fungsionalitas.

3. **Tidak ada FK constraint** di `sessions.module_id` → `modules`. Jika di fase produksi ada tabel `modules` di DB, pertimbangkan menambahkan constraint agar orphaned session tidak bisa terbentuk.> { meeting: 'Ptm 1', ..., actual: totalScore(MODULES[0].firstTryScores) },
> { meeting: 'Ptm 2', ..., actual: totalScore(MODULES[1].firstTryScores) },
> { meeting: 'Ptm 3', ..., actual: totalScore(MODULES[2].firstTryScores) },
> ```

**Analisis:** Sebelum PR, urutan array adalah `[id:1, id:2, id:3, id:4, id:5, id:6, id:7, id:8(Pra-UTS), id:9, id:10, id:11(Pra-UAS)]`. Setelah PR, menjadi `[id:1, id:2, id:3, id:4, id:5, id:6, id:7, id:9, id:10]`. Index 0/1/2 tetap menunjuk ke Pertemuan 1/2/3 — **saat ini aman**. Namun ini adalah pola fragile: jika urutan array berubah lagi, `MONTHLY_PERF` akan diam-diam memakai data module yang salah tanpa error.

**Sequence ID final:** `[1, 2, 3, 4, 5, 6, 7, 9, 10]` — ada gap di **8** (Pra-UTS dihapus). ID **11** (Pra-UAS) juga tidak ada. Tidak ada kode yang iterasi range `1..max(id)` — aman.

---

## TASK 4 — UI Layout Hardcode Check

**Bukti dari `UIManager.js`:**

> [js/UIManager.js](js/UIManager.js#L26-L27):
> ```js
> renderMeetingNav(modules) {
>   document.getElementById('meeting-nav').innerHTML =
>     modules.map(m => this._buildMeetingNavItem(m)).join('');
> ```

**Bukti dari `ChartsManager.js`:**

> [js/ChartsManager.js](js/ChartsManager.js#L24) — `const regular = this._modules.filter(m => m.type === 'regular')`
> [js/ChartsManager.js](js/ChartsManager.js#L35) — `const graded = this._modules.filter(m => m.type === 'regular' && m.firstTryScores)`

**CSS Audit:**
- Tidak ada `nth-child(8)`, `nth-child(11)`, `.meeting-slot-8`, `grid-cols-11` di seluruh direktori `css/`
- Semua `grid-template-columns` menggunakan `repeat(N, 1fr)` atau `1fr 1fr` — tidak bergantung jumlah modul

**Verdik: 100% DATA-DRIVEN. Aman.**

---

## TASK 5 — Coverage Search Lengkap

**Grep `pra.uts|pra.uas|pre.uts|pre.uas` di semua `*.js`, `*.py`, `*.json`, `*.html`:**

→ **Zero matches.** Semua referensi aktif telah dihapus oleh PR sebelumnya.

**Test files:**

| File | Module ID dipakai | Ada "Pra-UTS"/"Pra-UAS"? |
|---|---|---|
| [test_pipeline.py](test_pipeline.py#L13) | `MODULE_ID = 4` | Tidak |
| [test_flaw_tracker.py](test_flaw_tracker.py#L52) | `MOCK_MODULE_ID = 5` | Tidak |

**Export/i18n/locale files:** Tidak ditemukan.

**Referensi tersisa — hanya di file Markdown dokumentasi:**

| File | Baris | Kategori |
|---|---|---|
| [NEXT_IMPROVEMENTS.md](NEXT_IMPROVEMENTS.md#L26) | `## 2. Pra-UTS / Pra-UAS` | SAFE TO IGNORE (roadmap lama) |
| [readme_project/02_FRONTEND.md](readme_project/02_FRONTEND.md#L60) | `9 reguler + Pra-UTS + Pra-UAS` | SAFE TO IGNORE (dokumentasi stale) |
| [readme_project/04_DATA_MODEL.md](readme_project/04_DATA_MODEL.md#L5) | `11 modul: 9 reguler + 1 Pra-UTS + 1 Pra-UAS` | SAFE TO IGNORE (dokumentasi stale) |
| [readme_project/EERD.md](readme_project/EERD.md#L73) | `regular \| pre-uts \| pre-uas` | SAFE TO IGNORE (EERD stale) |

---

## RINGKASAN TABEL

| # | Area | Status | Evidence (file:line) | Risk Level | Rekomendasi Action |
|---|---|---|---|---|---|
| 1 | Arsitektur Data | **PURE IN-MEMORY** | `main.py:35-38` — tidak ada seed; DB file ada tapi kosong total | LOW | Tidak ada aksi diperlukan. Catat: jika fase produksi aktifkan DB seeding, hapus id 8/11 juga dari migration script |
| 2 | Orphaned Data | **BERSIH** | DB empty: 0 rows di 7 tabel; `module_id IN (8,11)` = 0 di semua tabel | NONE | Tidak ada aksi. Catatan arsitektural: sessions.module_id tidak punya FK constraint ke tabel modules manapun |
| 3 | Hardcoded ID | **ADA 1 TEMUAN** | `js/data.js:200-202` — `MODULES[0..2]` akses by array index di `MONTHLY_PERF` | LOW | Tidak blocking saat ini (index 0/1/2 belum bergeser). Advisory: ganti dengan lookup by id (`MODULES.find(m => m.id === 1)`) untuk keamanan jangka panjang |
| 4 | UI Layout | **DATA-DRIVEN ✓** | `UIManager.js:26-27` — `.map()` dari array; CSS tidak ada nth-child(8/11) | NONE | Tidak ada aksi |
| 5 | Coverage Search | **BERSIH (aktif) / STALE (docs)** | 4 file `.md` masih menyebut "Pra-UTS"/"Pra-UAS"; zero matches di `.js`/`.py`/`.json`/`.html` | LOW | Update dokumentasi opsional; tidak blocking merge |

---

## ⛔ BLOCKING ISSUES

**Tidak ada blocking issues.** PR aman untuk di-merge dengan kondisi saat ini.

---

## Advisory (Non-Blocking)

1. **`js/data.js:200-202`** — `MONTHLY_PERF` memakai `MODULES[0]`, `MODULES[1]`, `MODULES[2]` (array-index access). Aman sekarang, tapi fragile. Pertimbangkan refactor ke `MODULES.find(m => m.id === N)` di iterasi berikutnya.

2. **4 file dokumentasi** (`NEXT_IMPROVEMENTS.md`, `readme_project/02_FRONTEND.md`, `readme_project/04_DATA_MODEL.md`, `readme_project/EERD.md`) masih menyebut "Pra-UTS"/"Pra-UAS" dan angka "11 modul". Perlu di-update agar tidak membingungkan developer baru — tapi tidak blocking fungsionalitas.

3. **Tidak ada FK constraint** di `sessions.module_id` → `modules`. Jika di fase produksi ada tabel `modules` di DB, pertimbangkan menambahkan constraint agar orphaned session tidak bisa terbentuk.

Made changes.

Ran terminal command: echo $env:DATABASE_URL

Searched for files matching `**/.env*`, 4 matches

Searched for files matching `**/docker-compose*`, no matches

Read [](file:///d%3A/eduscore/.env)

Read [](file:///d%3A/eduscore/backend/.env)

Read [](file:///d%3A/eduscore/start.bat#1-1), lines 1 to 50

Read [](file:///d%3A/eduscore/.env.example)

Critical finding — two .env files with different DB backends. start.bat runs from eduscore, so `load_dotenv()` picks up the **root** .env. Let me verify which DB is actually active and query it: 

Ran terminal command: cd d:\eduscore; python -c "
import os, sys
sys.path.insert(0, '.')
from dotenv import load_dotenv, dotenv_values

# Simulate what database.py does: load_dotenv() from CWD d:\eduscore
vals = dotenv_values('.env')
print('Root .env DATABASE_URL:', vals.get('DATABASE_URL', 'NOT SET'))

vals2 = dotenv_values('backend/.env')
print('backend/.env DATABASE_URL:', vals2.get('DATABASE_URL', 'NOT SET'))

# What load_dotenv() actually resolves
load_dotenv()
print('os.getenv after load_dotenv():', os.getenv('DATABASE_URL', 'NOT SET (will use hardcoded default)'))
"

Ran terminal command: cd d:\eduscore; python -c "
import os
from dotenv import load_dotenv
load_dotenv()
db_url = os.getenv('DATABASE_URL')
print('Active DATABASE_URL:', db_url[:60], '...' if len(db_url) > 60 else '')

import psycopg2
try:
    conn = psycopg2.connect(db_url.replace('postgresql+psycopg2://', 'postgresql://'))
    cur = conn.cursor()
    cur.execute("SELECT version()")
    print('PostgreSQL connected:', cur.fetchone()[0][:60])
    
    cur.execute("SELECT table_name FROM information_schema.tables WHERE table_schema='public' ORDER BY table_name")
    tables = [r[0] for r in cur.fetchall()]
    print('Tables:', tables)
    print()
    for t in tables:
        cur.execute(f'SELECT COUNT(*) FROM {t}')
        print(f'  {t}: {cur.fetchone()[0]} rows')
    
    print()
    print('=== module_id IN (8,11) orphan check ===')
    for t in tables:
        cur.execute(f"SELECT column_name FROM information_schema.columns WHERE table_name='{t}' AND column_name='module_id'")
        has_col = cur.fetchone()
        if has_col:
            cur.execute(f'SELECT COUNT(*) FROM {t} WHERE module_id IN (8, 11)')
            n = cur.fetchone()[0]
            print(f'  {t}.module_id IN (8,11): {n} rows')
        else:
            print(f'  {t}: no module_id column')
    conn.close()
except Exception as e:
    print('Connection failed:', e)
"

Created [](file:///d%3A/eduscore/_pg_check.py)

Ran terminal command: python _pg_check.py

Ran terminal command: Remove-Item _pg_check.py

Now Task 2 — full `MONTHLY_PERF` array read:   

Read [](file:///d%3A/eduscore/js/data.js#190-190), lines 190 to 229

Ran terminal command: cd d:\eduscore; python -c "
from backend.services.mock_data import MODULES
for i, m in enumerate(MODULES):
    print(f'MODULES[{i}] = id:{m[chr(105)+chr(100)]} | {m[chr(109)+chr(101)+chr(101)+chr(116)+chr(105)+chr(110)+chr(103)]} | type:{m[chr(116)+chr(121)+chr(112)+chr(101)]}')
"

Now Task 3 — run pytest:   

Ran terminal command: python -m pytest test_pipeline.py test_flaw_tracker.py -v 2>&1

Ran terminal command: python -m pytest test_pipeline.py test_flaw_tracker.py -v --tb=short

Ran terminal command: pip install pytest -q; python -m pytest test_pipeline.py test_flaw_tracker.py -v --tb=short --no-header

Ran terminal command: pip install pytest -q

Ran terminal command: Get-Command python | Select-Object -ExpandProperty Source

Ran terminal command: & "C:\Users\Hafizh Ayatillah\AppData\Local\Programs\Python\Python314\python.exe" -m pip install pytest -q

Ran terminal command: python -m pip install pytest -q; python -m pytest --version

Ran terminal command: python -m pytest test_pipeline.py test_flaw_tracker.py -v --tb=short --no-header --collect-only

Read [](file:///d%3A/eduscore/test_pipeline.py#50-50), lines 50 to 120

Read [](file:///d%3A/eduscore/test_flaw_tracker.py#50-50), lines 50 to 120

Ran terminal command: Select-String -Path test_pipeline.py, test_flaw_tracker.py -Pattern "def test_|if __name__|asyncio.run" | Format-Table Path, LineNumber, Line -Wrap

Ran terminal command: python -m pytest test_pipeline.py test_flaw_tracker.py -v --tb=short --no-header 2>&1; Write-Host "Exit code: $LASTEXITCODE"

All three checks complete. Here are the findings:

---

## Hasil Verifikasi 3 Item

---

### 1. Environment Variable & Database Aktual

**TEMUAN KRITIS dari laporan sebelumnya — revisi:**

Ada **dua** .env file dengan DATABASE_URL yang **berbeda**:

| File | DATABASE_URL |
|---|---|
| .env (root) | `postgresql+psycopg2://eduscore:eduscore@localhost:5432/eduscore` |
| .env | `sqlite:///./eduscore.db` |

`$env:DATABASE_URL` di shell = **kosong** (tidak di-set di OS level).

**Yang sebenarnya aktif saat runtime via start.bat:**
```
start.bat → cd /d d:\eduscore && python -m uvicorn backend.main:app ...
             ↓
          CWD = d:\eduscore
             ↓
          load_dotenv() menemukan d:\eduscore\.env
             ↓
          DATABASE_URL = postgresql+psycopg2://eduscore:eduscore@localhost:5432/eduscore
```

Dikonfirmasi dengan `os.getenv()` setelah `load_dotenv()` dari eduscore:
```
os.getenv after load_dotenv(): postgresql+psycopg2://eduscore:eduscore@localhost:5432/eduscore
```

**Laporan sebelumnya (Task 1 & 2) salah** — saya query eduscore.db (SQLite kosong), padahal DB aktif adalah **PostgreSQL Docker**.

**Row count di PostgreSQL yang sebenarnya:**

| Tabel | Row count |
|---|---|
| sessions | **73** |
| submissions | **180** |
| scores | **145** |
| chat_messages | **96** |
| document_chunks | **144** |
| questions | **457** |
| second_chance_questions | **138** |

**Orphaned data check di PostgreSQL (module_id IN (8, 11)):**

| Tabel | Has module_id | Rows dengan module_id IN (8,11) |
|---|---|---|
| `sessions` | Ya | **0** |
| `document_chunks` | Ya | **0** |
| `questions` | Ya | **0** |
| `scores` | Tidak (via session_id) | N/A |
| `submissions` | Tidak (via session_id) | N/A |
| `chat_messages` | Tidak (via session_id) | N/A |
| `second_chance_questions` | Tidak (via sc_session_id) | N/A |

**Verdik revisi: PostgreSQL aktif, 1.033 rows total — NOL orphaned rows untuk module_id 8 atau 11.**

---

### 2. Full MONTHLY_PERF — Index Mapping

Seluruh isi array (dari data.js):

```js
entries: [
  { meeting: 'Ptm 1', month: 'Feb', actual: totalScore(MODULES[0].firstTryScores), target: 75 },
  { meeting: 'Ptm 2', month: 'Feb', actual: totalScore(MODULES[1].firstTryScores), target: 75 },
  { meeting: 'Ptm 3', month: 'Mar', actual: totalScore(MODULES[2].firstTryScores), target: 75 },
  { meeting: 'Ptm 4', month: 'Mar', actual: null, target: 75 },
  { meeting: 'Ptm 5', month: 'Apr', actual: null, target: 75 },
  { meeting: 'Ptm 6', month: 'Apr', actual: null, target: 75 },
  { meeting: 'Ptm 7', month: 'Mei', actual: null, target: 75 }
]
```

**Indeks yang dipakai:** hanya `MODULES[0]`, `MODULES[1]`, `MODULES[2]`. Tidak ada `MODULES[7]` atau lebih tinggi.

Mapping setelah PR:

| Index dipakai | id | meeting | Cocok dengan label? |
|---|---|---|---|
| `MODULES[0]` | 1 | Pertemuan 1 | ✓ "Ptm 1" |
| `MODULES[1]` | 2 | Pertemuan 2 | ✓ "Ptm 2" |
| `MODULES[2]` | 3 | Pertemuan 3 | ✓ "Ptm 3" |

Untuk referensi, index yang **tidak dipakai** di `MONTHLY_PERF` tapi bergeser akibat PR:

| Index | id sebelum PR | id setelah PR | Shift? |
|---|---|---|---|
| [7] | id:8 Pra-UTS | id:9 Pertemuan 8 | Ya |
| [8] | id:9 Pertemuan 8 | id:10 Pertemuan 9 | Ya |
| [9] | id:10 Pertemuan 9 | — (tidak ada) | Ya |
| [10] | id:11 Pra-UAS | — (tidak ada) | Ya |

**Verdik: AMAN.** `MONTHLY_PERF` hanya mengakses index 0–2 yang tidak bergeser. Entry Ptm 4–7 menggunakan `null` hardcoded — tidak ada akses array sama sekali.

---

### 3. Pytest — PASS/FAIL

```
collected 0 items
no tests ran
Exit code: 5
```

Kedua file **bukan pytest test suite**. Tidak ada satu pun fungsi `def test_*`. Keduanya adalah **interactive manual scripts** dengan `if __name__ == "__main__": asyncio.run(main())`:

| File | Entry point | Pytest-compatible? |
|---|---|---|
| test_pipeline.py | `if __name__ == "__main__": asyncio.run(main())` | **Tidak** |
| test_flaw_tracker.py | `if __name__ == "__main__": asyncio.run(main())` | **Tidak** |

Pytest exit code `5` = "no tests collected" — bukan failure, bukan error. **CI berbasis pytest tidak akan merah** karena tidak ada test yang terdaftar sama sekali.

---

### Koreksi Laporan Sebelumnya

| Item | Laporan Lama | Koreksi |
|---|---|---|
| DB aktif | "SQLite eduscore.db" | **PostgreSQL Docker** `localhost:5432/eduscore` |
| DB row count | "semua tabel 0 rows" | **1.033 rows total** di PostgreSQL |
| Orphaned data | Dicek di SQLite kosong | **Dicek ulang di PostgreSQL — hasil tetap 0 orphaned rows** |
| Risk Level Task 2 | NONE (based on empty db) | **NONE — dikonfirmasi di DB yang sebenarnya** |

Made changes.