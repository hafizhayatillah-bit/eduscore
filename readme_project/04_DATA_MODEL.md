# Data Model — Struktur Data EduScore

## Modul (Module)

Satu modul merepresentasikan satu pertemuan kuliah. Total 11 modul: 9 reguler + 1 Pra-UTS + 1 Pra-UAS.

### Shape Lengkap

```js
{
  // Identitas
  id:      Number,           // 1–11
  type:    String,           // 'regular' | 'pre-uts' | 'pre-uas'
  meeting: String,           // "Pertemuan 1", "Pra-UTS", dll
  title:   String,           // Judul topik pertemuan

  // Status & progres
  status:   String,          // 'locked' | 'in-progress' | 'completed'
  phase:    String,          // lihat Phase System di bawah
  progress: Number,          // 0–100 (persentase progress pertemuan)
  classAvg: Number | null,   // Rata-rata nilai kelas (null jika belum ada data)

  // Fitur
  materiH1: Boolean,         // Akses materi H-1 (default false, fitur future)

  // Skor per kompetensi
  firstTryScores: {          // null jika belum dinilai
    konsep:        Number | null,
    logis:         Number | null,
    solving:       Number | null,
    inovasi:       Number | null,
    implementasi:  Number | null,
  } | null,

  secondChanceScores: {      // null jika SC belum diambil
    konsep:        Number | null,
    logis:         Number | null,
    solving:       Number | null,
    inovasi:       Number | null,
    implementasi:  Number | null,
  } | null,

  secondChanceTaken: Boolean,  // true jika mahasiswa sudah ambil SC

  // Analisis blind spot
  flawData: [
    {
      field:      String,    // Label field: "Problem Solving"
      score:      Number,    // Skor mahasiswa
      ideal:      Number,    // Selalu 75
      suggestion: String,    // Saran perbaikan dari dosen/AI
    }
  ],

  // Insight & tugas
  insights: String[],        // Kalimat insight (HTML diizinkan untuk bold)
  tasks: [
    {
      type:  String,         // 'materi' | 'quiz' | 'tugas'
      title: String,
      done:  Boolean,
      score: Number | null,
    }
  ],

  // Khusus pre-uts / pre-uas
  rangkumanPath:    String | null,   // Path file PDF rangkuman dosen
  ingestionStatus:  String,          // 'pending' | 'processing' | 'done'
}
```

### Daftar Modul

| ID | Type | Meeting | Topik | Status |
|---|---|---|---|---|
| 1 | regular | Pertemuan 1 | Pengenalan HTML & CSS Dasar | completed |
| 2 | regular | Pertemuan 2 | JavaScript Fundamentals | completed |
| 3 | regular | Pertemuan 3 | DOM Manipulation & Events | in-progress |
| 4 | regular | Pertemuan 4 | Fetch API & Asynchronous JS | locked |
| 5 | regular | Pertemuan 5 | Vue.js — Pengantar Framework Modern | locked |
| 6 | regular | Pertemuan 6 | State Management & Routing | locked |
| 7 | regular | Pertemuan 7 | REST API Integration | locked |
| 8 | pre-uts | Pra-UTS | Review UTS — Pemrograman Web | locked |
| 9 | regular | Pertemuan 8 | Testing & Debugging | locked |
| 10 | regular | Pertemuan 9 | Deployment & DevOps Dasar | locked |
| 11 | pre-uas | Pra-UAS | Review UAS — Pemrograman Web | locked |

---

## Phase System

Setiap modul memiliki `phase` yang menentukan card mana yang ditampilkan di Meeting Panel.

```
locked
  ↓ (dosen buka materi)
materi
  ↓ (dosen buka diskusi)
diskusi1
  ↓ (dosen buka soal)
soal
  ↓ (AI grader selesai)
graded
  ↓ (mahasiswa ambil SC, opsional)
second-chance
  ↓ (konfirmasi nilai final)
final
```

| Phase | Kartu yang Aktif |
|---|---|
| `locked` | Banner terkunci saja |
| `materi` | Materi |
| `diskusi1` | Materi + Diskusi Pre-Assessment |
| `soal` | Materi (terkunci) + Diskusi (done) + **Soal** |
| `graded` | Semua + Blind Spot + Diskusi Remedial + **Second Chance** (jika eligible) |
| `second-chance` | Semua + SC aktif |
| `final` | Semua collapsible + **Hasil Final** |

---

## Lima Kompetensi (FIELDS)

Penilaian dilakukan per 5 kompetensi. Setiap field memiliki bobot yang sama (20% total).

| Key | Label | Warna Chart | Ideal |
|---|---|---|---|
| `konsep` | Pemahaman Konsep | Violet (#9a6dd7) | 75 |
| `logis` | Penalaran Logis | Biru (#58a6ff) | 75 |
| `solving` | Problem Solving | Hijau (#3fb950) | 75 |
| `inovasi` | Inovasi | Kuning (#d29922) | 75 |
| `implementasi` | Implementasi | Merah (#f85149) | 75 |

---

## Rubrik Binary (RUBRIC)

Setiap field memiliki sejumlah kategori binary. AI #3 (Grader) menentukan 0 atau 1 per kategori. Backend menghitung skor dari hasil binary ini.

```
Konsep:        10 kategori  → poin per kategori = 100 / 10 = 10 pts
Logis:         10 kategori  → poin per kategori = 100 / 10 = 10 pts
Solving:       12 kategori  → poin per kategori = 100 / 12 ≈ 8.33 pts
Inovasi:        8 kategori  → poin per kategori = 100 / 8  = 12.5 pts
Implementasi:  12 kategori  → poin per kategori = 100 / 12 ≈ 8.33 pts
──────────────────────────────────────────────────────────────────
Total binary:  52 keputusan per mahasiswa per pertemuan

Formula per field:
  field_score = (jumlah_kategori_terpenuhi / total_kategori_field) × 100
```

### Contoh Rubrik Kategori

**Pemahaman Konsep (10 kategori):**
1. Mampu mendefinisikan konsep utama dengan tepat
2. Menggunakan terminologi yang benar
3. Memahami hubungan antar konsep
4. Dapat membedakan konsep yang mirip
5. Memberikan contoh yang relevan
6. Menjelaskan tujuan dan manfaat konsep
7. Memahami batasan dan konteks penggunaan
8. Menghubungkan konsep dengan materi sebelumnya
9. Menunjukkan pemahaman mendalam, bukan hafalan
10. Mampu menjelaskan dengan bahasa sendiri

*(Lihat `backend/services/mock_data.py` → `RUBRIC` untuk semua 52 kategori)*

---

## Helper Functions

Dua fungsi global tersedia di `data.js` (dan dapat digunakan di mana saja):

```js
/**
 * Kembalikan skor terbaik per field:
 * - Jika secondChanceTaken=true: gabungkan SC + firstTry
 *   (SC per field diambil jika tersedia, fallback ke firstTry)
 * - Jika false: return firstTryScores
 * - Return null jika tidak ada data
 */
function bestScores(m) { ... }

/**
 * Hitung rata-rata dari object skor (skip nilai null).
 * Digunakan untuk menghitung total skor per pertemuan.
 */
function totalScore(scores) { ... }
```

### Contoh Penggunaan `bestScores`

```js
const m = MODULES[2]; // Ptm 3, misalnya sudah SC

// firstTryScores:     { konsep: 60, logis: 65, solving: 60, inovasi: null, implementasi: null }
// secondChanceScores: { konsep: 66, logis: null, solving: 66, inovasi: null, implementasi: null }
// secondChanceTaken:  true

bestScores(m)
// → { konsep: 66, logis: 65, solving: 66, inovasi: null, implementasi: null }
//   (konsep & solving dari SC, logis dari firstTry karena SC null)

totalScore(bestScores(m))
// → Math.round((66 + 65 + 66) / 3) = 66
```

---

## Data Chart (Computed Dynamically)

Chart data di `data.js` tidak hardcode — dihitung dari `MODULES` saat load:

### `MEETING_PROGRESS` (Line Chart — Progres Semester)
```js
// Filter type === 'regular', sort by id
// actual:   totalScore(bestScores(m))  — skor terbaik
// firstTry: totalScore(m.firstTryScores) — performa pertama kali
// target:   selalu 80
```

### `MONTHLY_PERF` (Bar Chart — Performa Bulanan)
```js
// Kelompokkan modul per bulan
// nilai: totalScore(m.firstTryScores)  — SELALU first try (bukan best)
// tujuan: menunjukkan performa nyata, bukan nilai yang sudah di-SC
```

### `COMPETENCY_CHART` (Radar Chart — Per Kompetensi)
```js
// Per field, rata-rata dari semua modul yang sudah punya data
// nilai: bestScores(m)[field]  — pakai nilai terbaik per field
```

---

## KPI Data

```js
const KPI_DATA = [
  { label: 'Nilai Rata-rata',      value: '82.4', unit: '/100', delta: '+3.2', up: true },
  { label: 'Tingkat Penyelesaian', value: '68',   unit: '%',    delta: '+8%',  up: true },
  { label: 'Peringkat Kelas',      value: '#7',   unit: '/32',  delta: 'Naik 2', up: true }
];
```

> **Catatan:** KPI saat ini masih statis. Di iterasi berikutnya akan dihitung dinamis dari `MODULES` + data kelas.
