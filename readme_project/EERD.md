# EERD — Enhanced Entity-Relationship Diagram

EduScore memiliki dua lapisan data:
- **Implementasi saat ini** — SQLite dengan 3 tabel (sessions, submissions, scores)
- **Model konseptual penuh** — termasuk entitas yang direncanakan untuk fase produksi

---

## 1. EERD — Implementasi Saat Ini (SQLite)

```mermaid
erDiagram
    SESSION {
        string  id          PK  "UUID — primary key"
        int     module_id       "ID pertemuan (referensi ke MODULES di data.js)"
        string  student_id      "Default: student_demo"
        string  type            "diskusi1 | diskusi2 | soal | second-chance"
        string  status          "open | closed | grading | done"
        datetime created_at     "Auto-fill saat INSERT"
        datetime closed_at      "NULL sampai sesi ditutup"
    }

    SUBMISSION {
        int     id          PK  "Auto-increment"
        string  session_id  FK  "→ SESSION.id"
        string  soal_id         "e.g. '3_konsep_1' (module_id_field_index)"
        string  field_key       "konsep | logis | solving | inovasi | implementasi"
        text    answer_text     "Jawaban essay mahasiswa"
        datetime submitted_at   "Auto-fill saat INSERT"
    }

    SCORE {
        int     id          PK  "Auto-increment"
        string  session_id  FK  "→ SESSION.id"
        string  field_key       "konsep | logis | solving | inovasi | implementasi"
        string  score_type      "first_try | second_chance"
        float   score_value     "0.0 – 100.0"
        text    binary_raw      "JSON: {'cat_0':1,'cat_1':0,...} — diisi AI #3"
        datetime created_at     "Auto-fill saat INSERT"
    }

    SESSION ||--o{ SUBMISSION : "memiliki jawaban"
    SESSION ||--o{ SCORE      : "memiliki skor"
```

---

## 2. EERD — Model Konseptual Penuh (Termasuk Rencana Produksi)

Entitas yang ditandai `[PLANNED]` belum diimplementasikan.

```mermaid
erDiagram
    STUDENT {
        string  id          PK  "NIM atau UUID"
        string  name            "Nama lengkap"
        string  nim             "Nomor Induk Mahasiswa"
        string  email           "Email institusi"
        datetime created_at
    }

    COURSE {
        string  code        PK  "e.g. IF3024"
        string  name            "Nama matakuliah"
        string  semester        "e.g. 2025/2026-2"
        int     sks
        string  lecturer
    }

    MODULE {
        int     id          PK
        string  course_code FK  "→ COURSE.code"
        string  type            "regular | pre-uts | pre-uas"
        string  meeting         "Pertemuan 1, Pra-UTS, dst"
        string  title           "Judul topik"
        string  phase           "locked | materi | diskusi1 | soal | graded | second-chance | final"
        boolean materi_h1       "Akses materi H-1 diaktifkan dosen"
        string  rangkuman_path  "Path PDF (pre-uts/pre-uas only)"
        string  ingestion_status "pending | processing | done"
        datetime scheduled_at   "Tanggal jadwal pertemuan"
    }

    SESSION {
        string  id          PK  "UUID"
        int     module_id   FK  "→ MODULE.id"
        string  student_id  FK  "→ STUDENT.id"
        string  type            "diskusi1 | diskusi2 | soal | second-chance"
        string  status          "open | closed | grading | done"
        datetime created_at
        datetime closed_at
    }

    SOAL {
        int     id          PK
        string  session_id  FK  "→ SESSION.id (soal-type session)"
        string  field_key       "konsep | logis | solving | inovasi | implementasi"
        int     soal_index      "1 atau 2 (per field)"
        text    content         "Teks soal essay"
        string  generated_by    "mock | ai"
        datetime generated_at
    }

    SUBMISSION {
        int     id          PK
        string  session_id  FK  "→ SESSION.id"
        string  soal_id     FK  "→ SOAL.id"
        string  field_key       "Redundan untuk query cepat"
        text    answer_text
        datetime submitted_at
    }

    SCORE {
        int     id          PK
        string  session_id  FK  "→ SESSION.id"
        string  field_key
        string  score_type      "first_try | second_chance"
        float   score_value     "0.0 – 100.0 (dihitung dari binary)"
        text    binary_raw      "JSON hasil AI #3 Grader"
        datetime created_at
    }

    DOCUMENT_CHUNK {
        int     id          PK
        int     module_id   FK  "→ MODULE.id"
        int     chunk_idx       "Urutan chunk dalam dokumen"
        text    content         "Teks chunk"
        text    embedding       "Vector float array (pgvector di produksi)"
        datetime ingested_at
    }

    FLAW_RECORD {
        int     id          PK
        string  session_id  FK  "→ SESSION.id (soal-type)"
        string  student_id  FK  "→ STUDENT.id"
        string  field_key       "Field yang di bawah ideal"
        float   score           "Skor field saat itu"
        text    insight         "Kalimat penjelasan dari AI #4"
        text    suggestion      "Saran belajar spesifik"
        datetime created_at
    }

    COURSE    ||--o{ MODULE          : "memiliki"
    MODULE    ||--o{ SESSION         : "punya sesi"
    MODULE    ||--o{ DOCUMENT_CHUNK  : "punya chunk materi"
    STUDENT   ||--o{ SESSION         : "mengikuti"
    SESSION   ||--o{ SOAL            : "memuat soal"
    SESSION   ||--o{ SUBMISSION      : "memuat jawaban"
    SESSION   ||--o{ SCORE           : "memuat skor"
    SESSION   ||--o{ FLAW_RECORD     : "menghasilkan flaw"
    SOAL      ||--o{ SUBMISSION      : "dijawab oleh"
```

---

## 3. Spesialisasi — Enhanced ER (ISA Hierarchy)

EERD "enhanced" menambahkan konsep **spesialisasi** (ISA / is-a relationship).  
Berikut hierarki spesialisasi dalam EduScore:

```
┌─────────────────────────────────────────────────────────────┐
│                         MODULE                              │
│  id, course_code, meeting, title, phase, materi_h1          │
│  scheduled_at, status                                       │
└──────────────────────┬──────────────────────────────────────┘
                       │
          ┌────────────d────────────┐
          │     Spesialisasi        │
          │  (disjoint, partial)    │
          ▼                         ▼                    ▼
┌─────────────────┐    ┌─────────────────┐    ┌──────────────────┐
│  REGULAR_MODULE │    │ PRE_UTS_MODULE  │    │ PRE_UAS_MODULE   │
│  (id 1–7, 9–10) │    │  (id 8)         │    │  (id 11)         │
│                 │    │  rangkuman_path │    │  rangkuman_path  │
│  Standard 10    │    │  ingestion_     │    │  ingestion_      │
│  soal per       │    │  status         │    │  status          │
│  pertemuan      │    │  Lebih banyak   │    │  Lebih banyak    │
│                 │    │  soal + rubrik  │    │  soal + rubrik   │
└─────────────────┘    └─────────────────┘    └──────────────────┘

Keterangan spesialisasi:
  d = disjoint (satu modul hanya bisa satu tipe)
  partial = tidak semua entitas MODULE perlu dispecialize lebih jauh
```

```
┌─────────────────────────────────────────────────────────────┐
│                          SESSION                            │
│  id, module_id, student_id, status, created_at, closed_at   │
└──────────────────────┬──────────────────────────────────────┘
                       │
          ┌────────────d────────────────────────┐
          │     Spesialisasi                    │
          │  (disjoint, total)                  │
          ▼                   ▼                  ▼                  ▼
┌──────────────────┐ ┌───────────────┐ ┌──────────────┐ ┌──────────────────┐
│ DISKUSI_SESSION  │ │ SOAL_SESSION  │ │ SC_SESSION   │ │  DISKUSI2_       │
│ type=diskusi1    │ │ type=soal     │ │ type=        │ │  SESSION         │
│                  │ │               │ │ second-chance│ │ type=diskusi2    │
│ Memuat chat      │ │ Memuat 10     │ │              │ │                  │
│ diskusi dengan   │ │ soal essay    │ │ Memuat soal  │ │ Sesi remedial    │
│ AI #1            │ │ per pertemuan │ │ SC targeted  │ │ setelah grading  │
└──────────────────┘ └───────────────┘ └──────────────┘ └──────────────────┘
```

```
┌─────────────────────────────────────────────────────────────┐
│                           SCORE                             │
│  id, session_id, field_key, score_value, binary_raw         │
└──────────────────────┬──────────────────────────────────────┘
                       │
             ┌─────────d──────────┐
             │  Spesialisasi      │
             │  (disjoint, total) │
             ▼                    ▼
  ┌─────────────────────┐  ┌──────────────────────┐
  │   FIRST_TRY_SCORE   │  │  SECOND_CHANCE_SCORE  │
  │  score_type =       │  │  score_type =         │
  │  'first_try'        │  │  'second_chance'      │
  │                     │  │                       │
  │  Nilai pengerjaan   │  │  Nilai setelah SC.    │
  │  pertama            │  │  sc_score = min(100,  │
  │  (selalu ada        │  │  firstTry + bonus)    │
  │   jika sudah dinilai│  │  Hanya field < 75     │
  └─────────────────────┘  └──────────────────────┘
```

---

## 4. Atribut Komposit & Multi-Valued

Dalam notasi EERD, beberapa atribut memiliki karakteristik khusus:

| Entitas | Atribut | Jenis | Keterangan |
|---|---|---|---|
| `SCORE` | `binary_raw` | **Komposit** | JSON `{"cat_0":1,"cat_1":0,...}` — 52 keputusan per session |
| `SCORE` | `score_value` | **Derived** | Dihitung dari `binary_raw`: `(sum / n_kategori) × 100` |
| `MODULE` | `firstTryScores` | **Komposit** | `{konsep, logis, solving, inovasi, implementasi}` — di JS; dalam DB: 5 baris SCORE |
| `MODULE` | `flawData` | **Multi-valued** | Array objek `{field, score, ideal, suggestion}` — bisa 0–5 entri |
| `MODULE` | `insights` | **Multi-valued** | Array string — bisa 0–n insight per pertemuan |
| `SESSION` | `type` | **Diskriminator** | Menentukan sub-entitas spesialisasi |
| `STUDENT` | `email` | **Unique** | Setiap mahasiswa punya email unik |

---

## 5. Kardinalitas & Partisipasi Lengkap

| Relasi | Kardinalitas | Partisipasi | Keterangan |
|---|---|---|---|
| COURSE — MODULE | 1 : N | Total (M), Partial (C) | Kursus wajib punya modul; modul wajib punya kursus |
| MODULE — SESSION | 1 : N | Partial (M), Total (S) | Sesi wajib terhubung ke modul |
| STUDENT — SESSION | 1 : N | Partial (St), Total (S) | Sesi wajib terhubung ke mahasiswa |
| SESSION — SOAL | 1 : N | Partial (S), Total (So) | Soal wajib dalam sesi |
| SESSION — SUBMISSION | 1 : N | Partial (S), Total (Sub) | Submission wajib ada session |
| SESSION — SCORE | 1 : N | Partial (S), Partial (Sc) | Score ada setelah grading |
| SOAL — SUBMISSION | 1 : 1 | Partial (So), Partial (Sub) | Satu soal dijawab satu kali per sesi |
| MODULE — DOCUMENT_CHUNK | 1 : N | Partial (M), Total (D) | Chunk wajib terhubung ke modul |

---

## 6. Relasi Weak Entity

**SUBMISSION** adalah **weak entity** terhadap SESSION:
- Tidak memiliki identitas mandiri tanpa SESSION
- `id` auto-increment hanya unik dalam konteks SESSION
- Jika SESSION dihapus → semua SUBMISSION ikut terhapus (CASCADE DELETE)
- Sama berlaku untuk **SCORE** terhadap SESSION

```
SESSION ════╗
(Strong)    ║  (double line = identifying relationship)
            ╚══> SUBMISSION (Weak Entity)
                 id bersifat partial key
                 (hanya unik dalam konteks session_id)
```

---

## 7. Ringkasan Entitas

| Entitas | Status | Tabel DB | Keterangan |
|---|---|---|---|
| `SESSION` | ✅ Implemented | `sessions` | Core — semua flow berbasis sesi |
| `SUBMISSION` | ✅ Implemented | `submissions` | Jawaban essay mahasiswa |
| `SCORE` | ✅ Implemented | `scores` | Skor per field per sesi |
| `MODULE` | 🔲 Planned | — | Saat ini di `data.js` / `mock_data.py` |
| `STUDENT` | 🔲 Planned | — | Saat ini `student_id = "student_demo"` |
| `COURSE` | 🔲 Planned | — | Saat ini di `COURSE_INFO` konstanta |
| `SOAL` | 🔲 Planned | — | Saat ini dari `get_mock_soal()` |
| `DOCUMENT_CHUNK` | 🔲 Planned | — | Diperlukan untuk AI ingestion pipeline |
| `FLAW_RECORD` | 🔲 Planned | — | Diperlukan untuk AI #4 Flaw Tracker |
