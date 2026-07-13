# AI Roadmap — Rencana Integrasi AI

EduScore dirancang dari awal untuk mendukung 4 komponen AI yang saling berantai. Semua komponen ini menggunakan **Ollama self-hosted** — tidak ada API cloud, tidak ada biaya per token, data tidak keluar dari server.

---

## Gambaran Pipeline AI

```
Dosen upload materi PDF
        │
        ▼
┌───────────────────┐
│  Ingestion        │  chunk PDF → embed → simpan ke vector DB
│  Pipeline         │  (berjalan di background saat upload)
└────────┬──────────┘
         │ Vector chunks tersimpan
         │
         ├──────────────────────────────────────────────────┐
         │                                                  │
         ▼                                                  ▼
┌────────────────────┐                          ┌──────────────────────┐
│   AI #1            │                          │   AI #2              │
│   Discussion Agent │                          │   Question Generator │
│                    │                          │                      │
│ Menjawab diskusi   │                          │ Generate 10 soal     │
│ mahasiswa grounded │                          │ essay per pertemuan  │
│ ke materi          │                          │ (2 per field)        │
└────────────────────┘                          └──────────┬───────────┘
                                                           │ Soal tersimpan di DB
                                                           │
                                                           ▼
                                                ┌──────────────────────┐
                                                │   Mahasiswa menjawab │
                                                │   10 soal essay      │
                                                └──────────┬───────────┘
                                                           │ Submit jawaban
                                                           │
                                                           ▼
                                                ┌──────────────────────┐
                                                │   AI #3              │
                                                │   Essay Grader       │
                                                │                      │
                                                │ 5 LLM call paralel   │
                                                │ 1 per field          │
                                                │ Output: binary 0/1   │
                                                │ per kategori rubrik  │
                                                └──────────┬───────────┘
                                                           │ Binary results
                                                           │
                                                           ▼
                                                ┌──────────────────────┐
                                                │   Backend kalkulasi  │
                                                │   field_score dari   │
                                                │   binary aggregation │
                                                └──────────┬───────────┘
                                                           │ firstTryScores
                                                           │
                                                           ▼
                                                ┌──────────────────────┐
                                                │   AI #4              │
                                                │   Flaw Tracker       │
                                                │                      │
                                                │ Hanya field < 75     │
                                                │ Vector recall chunk  │
                                                │ relevan → insights   │
                                                │ + soal SC targeted   │
                                                └──────────────────────┘
```

---

## AI #1 — Discussion Agent (Pre-Assessment & Remedial)

### Fungsi
Menjadi fasilitator diskusi yang grounded ke materi pertemuan. Mahasiswa bisa bertanya/berdiskusi sebelum mengerjakan soal (Diskusi 1) dan setelah mendapat blind spot (Diskusi 2/remedial).

### Prinsip Kunci
- **Grounded** — hanya menjawab dalam konteks chunk materi yang diupload dosen
- **Tidak hallucinate** — jika pertanyaan di luar materi, AI menjawab "Pertanyaan ini di luar cakupan materi"
- **Sesi diskusi remedial** — context diinject dengan blind spot mahasiswa + chunk materi relevan. Tidak menggunakan history chat lama (fresh context per sesi)

### Context Injection
```
System prompt =
  "Kamu asisten diskusi untuk mata kuliah {course_name}, pertemuan {meeting}.
   Kamu hanya boleh menjawab berdasarkan materi berikut: {top_k_chunks}"

Sesi remedial tambahkan:
  "Blind spot mahasiswa: {flawData}. Fokus bantu mahasiswa di area ini."
```

### Yang Perlu Dibangun
- [ ] WebSocket atau SSE handler untuk streaming response
- [ ] Vector retriever: query → embedding → top-k chunk lookup di vector DB
- [ ] Session lock: chat ditutup otomatis setelah mahasiswa klik "Selesai" atau auto-timeout
- [ ] Backend endpoint: `POST /api/sessions/chat` (kirim pesan) + `GET /api/sessions/{id}/history`

---

## AI #2 — Question Generator

### Fungsi
Generate 10 soal essay per pertemuan (2 soal per field × 5 field). Soal dibuat berdasarkan chunk materi yang sudah diingesti, disesuaikan dengan level kesulitan dan topik pertemuan.

### Spesifikasi Soal
- **10 soal per pertemuan** (2 per field)
- **Field ditentukan sejak generate** — setiap soal memiliki metadata `field_key`
- **Disimpan di DB** setelah generate — tidak di-generate ulang saat mahasiswa buka
- **Pre-UTS/UAS**: lebih banyak soal, rubrik lebih kompleks

### Trigger
Fired otomatis setelah dosen menutup sesi diskusi 1 (`POST /api/sessions/discussion/close`).

### Prompt Template
```
System: "Generate 2 soal essay untuk kompetensi {field_label} berdasarkan materi berikut:
         {top_k_chunks}
         
         Kriteria soal:
         - Menguji pemahaman mendalam, bukan hafalan
         - Open-ended, tidak ada jawaban benar/salah tunggal
         - Sesuai tingkat S1 {course_name}
         
         Format output (JSON):
         [
           {"index": 1, "text": "..."},
           {"index": 2, "text": "..."}
         ]"
```

### Yang Perlu Dibangun
- [ ] Prompt template per field
- [ ] DB schema soal: `(session_id, field_key, soal_index, content, generated_at)`
- [ ] Background task: fire generator per field setelah diskusi ditutup
- [ ] Fallback: jika generator gagal, gunakan soal template statis dari `mock_data.py`

---

## AI #3 — Essay Grader

### Fungsi
Menilai jawaban essay mahasiswa secara otomatis menggunakan rubrik binary. Ini adalah komponen paling kritis — outputnya menentukan nilai mahasiswa.

### Prinsip Kunci
- **LLM hanya output 0/1** — tidak menghitung angka, tidak memberi nilai
- **Backend yang menghitung** — agregasi binary → skor numerik dilakukan di Python
- **5 LLM call paralel** — satu per field, setelah semua jawaban disubmit
- **Deterministik** (dengan temperature=0) — jawaban yang sama selalu dapat nilai yang sama

### Input per LLM Call
```
Satu call = satu field = dua soal + dua jawaban + rubrik field

Prompt:
  "Kamu penilai essay untuk kompetensi {field_label}.
   
   Soal 1: {soal_1_text}
   Jawaban mahasiswa: {jawaban_1}
   
   Soal 2: {soal_2_text}
   Jawaban mahasiswa: {jawaban_2}
   
   Rubrik ({n} kategori):
   {rubrik_list_dengan_nomor}
   
   Untuk setiap kategori, tentukan apakah jawaban memenuhi (1) atau tidak (0).
   Output HANYA JSON tanpa teks lain:
   {"0": 1, "1": 0, "2": 1, ...}"
```

### Kalkulasi Skor
```python
# Setelah dapat binary_raw dari LLM:
n_kategori   = len(rubrik[field_key])
n_terpenuhi  = sum(binary_raw.values())
field_score  = (n_terpenuhi / n_kategori) * 100
```

### Yang Perlu Dibangun
- [ ] Parallel async LLM call (5 calls sekaligus via `asyncio.gather`)
- [ ] JSON parser dengan fallback jika LLM output tidak valid
- [ ] Simpan `binary_raw` ke kolom `scores.binary_raw` untuk audit trail
- [ ] Retry mechanism: jika satu call gagal, retry maksimal 2x

---

## AI #4 — Flaw Tracker

### Fungsi
Menganalisis blind spot mahasiswa dan menghasilkan:
1. **Insight** — kalimat penjelasan mengapa field tersebut lemah + saran belajar
2. **Soal Second Chance** — soal baru yang ditargetkan ke field yang lemah

### Prinsip Kunci
- **Hanya field di bawah 75** yang dikirim ke AI — efisiensi token
- **Grounded ke materi** — vector recall pada chunk yang relevan dengan blind spot
- **Tidak general** — insight harus spesifik ke topik pertemuan dan blind spot mahasiswa

### Input
```python
# Untuk setiap field dengan score < 75:
{
  "field_key":   "konsep",
  "field_label": "Pemahaman Konsep",
  "score":       62,
  "ideal":       75,
  "soal_1":      "...",  # soal yang gagal
  "jawaban_1":   "...",  # jawaban yang dinilai lemah
  "binary_raw":  {"0": 0, "1": 1, ...},  # hasil binary dari AI #3
  "chunks":      [...]   # top-k chunk materi yang relevan
}
```

### Output
```json
{
  "insight": "Kamu kesulitan membedakan konsep event bubbling dan capturing. ...",
  "suggestion": "Coba buat diagram alur eksekusi event, mulai dari target ke root (bubbling) ...",
  "soal_sc": [
    {"index": 1, "text": "Jelaskan perbedaan antara event.stopPropagation() dan event.preventDefault()..."},
    {"index": 2, "text": "..."}
  ]
}
```

### Yang Perlu Dibangun
- [ ] Vector recall per blind spot field
- [ ] Prompt template yang inject binary_raw sebagai context "mahasiswa gagal di kategori X, Y, Z"
- [ ] Simpan insight ke `modules.flawData[].suggestion`
- [ ] Soal SC disimpan ke DB sebelum ditampilkan ke mahasiswa

---

## Infrastruktur AI

### Ollama Setup

```bash
# Install Ollama (Windows/Mac/Linux)
# https://ollama.com

# Pull model (sekali)
ollama pull llama3

# Verifikasi
ollama run llama3 "Halo, apa kabar?"

# Ollama berjalan di: http://localhost:11434
```

### Aktivasi `ollama_client.py`

```bash
pip install httpx
```

Lalu uncomment blok di `backend/services/ollama_client.py`:
```python
# Uncomment bagian ini:
import httpx, json

async def chat(messages: list[dict], system: str | None = None) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "messages": ([{"role": "system", "content": system}] if system else []) + messages,
        "stream": False,
    }
    async with httpx.AsyncClient(timeout=120) as client:
        r = await client.post(f"{OLLAMA_BASE_URL}/api/chat", json=payload)
        r.raise_for_status()
        return r.json()["message"]["content"]
```

### Vector Database (Produksi)

Untuk fase produksi, ganti SQLite dengan PostgreSQL + pgvector:

```env
DATABASE_URL=postgresql+asyncpg://user:pass@localhost/eduscore
```

Schema vector table:
```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE document_chunks (
  id         SERIAL PRIMARY KEY,
  module_id  INTEGER,
  chunk_idx  INTEGER,
  content    TEXT,
  embedding  VECTOR(768)   -- nomic-embed-text (768 dim, via Ollama)
);

CREATE INDEX ON document_chunks
  USING hnsw (embedding vector_cosine_ops);
```

---

## Urutan Implementasi yang Disarankan

```
1. Ingestion Pipeline     → upload PDF → chunk → embed → simpan vector DB
2. AI #2 (Soal Generator) → mock_data.py sudah ada, ganti dengan LLM call
3. AI #3 (Grader)         → komponen paling impactful, aktifkan paralel call
4. AI #4 (Flaw Tracker)   → butuh output AI #3 sebagai input
5. AI #1 (Discussion)     → butuh vector DB sudah jalan + WebSocket handler
```

Lihat [NEXT_IMPROVEMENTS.md](../NEXT_IMPROVEMENTS.md) untuk detail implementasi per fitur.
