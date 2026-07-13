# Next Improvements

Dokumen ini mencatat fitur-fitur yang sudah dirancang dan siap diimplementasikan
di iterasi berikutnya. Data model dan struktur UI sudah disiapkan untuk mendukung
pipeline ini — hanya perlu diaktifkan, bukan di-refactor ulang.

---

## 1. Fitur H-1 (Materi Early Access)

**Deskripsi**
Dosen mengaktifkan mode H-1 per pertemuan sehingga materi PDF terbuka sehari
sebelum kelas berlangsung. Tujuannya mendorong diskusi lebih interaktif saat tatap muka.

**Status data**
- `materiH1: Boolean` sudah ada di setiap modul di `data.js` (default `false`)

**Yang perlu dibangun**
- Toggle H-1 di dashboard dosen per pertemuan
- Logic backend: bandingkan `scheduledDate - 1 day` dengan tanggal sekarang
- Frontend: `_cardMateri()` membaca `m.materiH1` dan menampilkan badge "H-1 Tersedia"
  serta menyesuaikan teks status materi

---

## 2. Pra-UTS / Pra-UAS (Skenario A — Dosen Upload Rangkuman)

**Deskripsi**
Sebelum UTS/UAS, dosen upload rangkuman materi sebagai primary context. Soal di-generate
dari rangkuman tersebut dan disesuaikan dengan blind spot historis mahasiswa.
Soal lebih banyak dan rubrik lebih kompleks dibanding pertemuan reguler.

**Status data**
- Modul `type: 'pre-uts'` dan `type: 'pre-uas'` sudah ada di `MODULES` di `data.js`
- Phase flow sudah mengikuti pola yang sama: `locked → materi → diskusi1 → soal → graded → final`

**Yang perlu dibangun**
- `MeetingPanel.js`: branch rendering khusus untuk `type === 'pre-uts' || 'pre-uas'`
  - Card rangkuman dosen (status: tersedia / belum diupload)
  - Soal card: lebih banyak soal, dikelompokkan per field
  - Hasil card: breakdown per field + total + perbandingan historis
- Upload UI di dashboard dosen untuk rangkuman PDF
- Backend: ingestion pipeline sama seperti materi reguler (lihat poin AI #2 di bawah)

---

## 3. AI Integration

### AI #1 — Discussion Agent (Pre-Assessment & Remedial)
- Grounded ke materi pertemuan via vector recall (top-k chunks)
- Hanya menjawab dalam konteks materi yang diupload dosen
- Sesi remedial (Diskusi 2): context diinject dengan blind spot dari Flaw Tracker +
  jawaban mahasiswa + chunk materi relevan. Tidak menggunakan history chat lama

**Yang perlu dibangun**
- WebSocket/SSE handler untuk streaming response AI
- Context builder: ambil top-k dari vector DB berdasarkan query mahasiswa
- Session manager: lock chat setelah sesi ditutup (manual atau auto-timeout)

### AI #2 — Question Generator
- Menerima top-k chunks dari vector DB sebagai context
- Generate 2 soal essay per field × 5 field = 10 soal per pertemuan
- Soal terikat ke field sejak awal (disimpan dengan metadata `field_id`, `soal_index`)
- Pre-UTS/UAS: jumlah soal lebih banyak, rubrik lebih kompleks

**Yang perlu dibangun**
- Prompt template per field dengan instruksi generate 2 soal
- DB schema untuk menyimpan soal: `(session_id, field_id, soal_index, content)`
- Trigger: backend fires generator setelah sesi diskusi ditutup

### AI #3 — Essay Grader
- 5 LLM call paralel, 1 per field, setelah mahasiswa submit semua jawaban
- Setiap call menerima: rubrik field + soal 1 + jawaban + soal 2 + jawaban
- LLM **hanya output 0/1 per kategori** — tidak menghitung angka
- Backend yang menghitung field score dari hasil binary:

```
Jumlah kategori binary per field:
  Pemahaman Konsep  → 10 kategori
  Penalaran Logis   → 10 kategori
  Problem Solving   → 12 kategori
  Inovasi           →  8 kategori
  Implementasi      → 12 kategori
  ──────────────────────────────
  Total             → 52 keputusan binary per mahasiswa per pertemuan

Formula: field_score = (sum_binary / max_binary) × 100
```

- Output: 5 JSON per field → agregasi → 1 JSON final

**Yang perlu dibangun**
- Rubrik per field dalam format prompt (binary checklist)
- Parallel LLM call handler (Promise.all atau job queue)
- Binary aggregator: JSON parser + formula kalkulasi
- Simpan ke DB: `firstTryScores` per field per mahasiswa

### AI #4 — Flaw Tracker
- Hanya field di bawah ideal (75) yang dikirim ke AI — bukan semua field
- Vector recall pada chunk materi yang relevan dengan blind spot tersebut
- Output: list blind spot + pointer ke materi (chunk reference)

**Yang perlu dibangun**
- Filter: ambil field dengan `firstTryScores[field] < 75`
- Query vector DB: filter by `mk_id + pertemuan_ke`, rank by relevance to field topic
- Prompt template: "Berikan rekomendasi spesifik untuk [field] berdasarkan [chunk]"
- Simpan ke `flawData[]` di DB, expose ke frontend via API

---

## 4. Backend Ingestion Pipeline

**Flow**
```
Dosen upload PDF
  → pdfplumber extract teks (images diabaikan)
  → text chunker (ukuran chunk + overlap dikonfigurasi)
  → embedding model → vektor
  → simpan ke vector DB
     metadata: { mk_id, pertemuan_ke, chunk_index }
  → flag modul: ingestion_status: 'done'
```

**Yang perlu dibangun**
- Upload endpoint + storage (local/S3)
- Async worker: pdfplumber → chunker → embedder → vector DB upsert
- Vector DB pilihan: pgvector (jika pakai Postgres) atau Qdrant/Chroma
- DB record per modul: `file_path`, `ingestion_status`, `chunk_count`

---

## 5. DB Kumulatif & Rekomendasi Pra-UTS/UAS

**Deskripsi**
Semua nilai per pertemuan, per komponen, per MK disimpan ke DB terstruktur.
Query dijalankan H-3 sebelum UTS/UAS (bukan real-time saat mahasiswa klik)
untuk menghindari beban komputasi besar.

**Output rekomendasi**
- Identifikasi pertemuan dengan skor terendah per komponen
- Identifikasi komponen yang konsisten di bawah ideal
- Generate: "Pertemuan X pada MK Y, komponen Z perlu didalami lebih lanjut"

**Yang perlu dibangun**
- DB schema: `scores(student_id, mk_id, pertemuan_ke, field_key, first_try, second_chance)`
- Scheduler (cron): query kumulatif H-3 sebelum UTS/UAS
- Rekomendasi generator: query → template → simpan ke `recommendations` table
- Frontend: tampilkan di card Pra-UTS/UAS sebelum soal di-generate

---

## Urutan Implementasi yang Disarankan

```
1. Backend pipeline (ingestion + vector DB)   ← fondasi semua AI
2. AI #1 Discussion Agent                      ← unlock alur diskusi
3. AI #2 Question Generator                    ← unlock alur soal
4. AI #3 Essay Grader                          ← unlock nilai otomatis
5. AI #4 Flaw Tracker                          ← unlock remedial
6. DB Kumulatif + rekomendasi                  ← unlock pre-uts/uas
7. Fitur H-1                                   ← UI toggle saja
8. Pra-UTS/UAS full flow                       ← semua AI sudah siap
```
