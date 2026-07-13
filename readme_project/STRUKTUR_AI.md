# 🤖 Arsitektur AI Pipeline — EduScore

Dokumen ini menjelaskan seluruh komponen AI dalam sistem EduScore:
model yang digunakan, alur data, dan bagaimana setiap AI Agent berinteraksi.

---

## Stack AI

| Komponen | Detail |
|---|---|
| **Runtime** | [Ollama](https://ollama.ai) — self-hosted, lokal |
| **Chat/Reasoning Model** | `qwen2.5:14b` — temperature 0.7 (diskusi), 0 (grading) |
| **Embedding Model** | `nomic-embed-text` — 768 dimensi |
| **Vector DB** | PostgreSQL 17 + pgvector 0.8.2 |
| **Embedding Storage** | Kolom `Vector(768)` di tabel `document_chunks` |
| **Similarity Search** | Cosine distance via operator `<=>` (pgvector native) |

---

## Peta AI Agents

```
PDF Upload
    │
    ▼
┌─────────────────────────────┐
│   Ingestion Pipeline        │  ← services/ingestion.py
│   PDF → Chunks → Embed → DB │
└─────────────────────────────┘
    │
    ▼
┌─────────────────────────────┐
│   AI #1 — Discussion Agent  │  ← services/discussion_agent.py
│   RAG Chat grounded materi  │
└─────────────────────────────┘
    │
    ▼
┌─────────────────────────────┐
│   AI #2 — Question Generator│  ← services/question_generator.py
│   Generate 10 soal esai     │
└─────────────────────────────┘
    │
    ▼
┌─────────────────────────────┐
│   AI #3 — LLM Grader        │  ← services/llm_grader.py
│   Binary rubric evaluation  │
└─────────────────────────────┘
    │
    ▼
┌─────────────────────────────┐
│   AI #4 — Flaw Tracker      │  ← services/flaw_tracker.py
│   Diagnosis + Soal SC       │
└─────────────────────────────┘
```

---

## Detail Per AI Agent

### 🔷 Ingestion Pipeline — `services/ingestion.py`

**Tujuan:** Konversi PDF materi → vector chunks → simpan ke PostgreSQL

**Alur:**
```
PDF bytes
  → extract_text_from_pdf()       # pdfplumber, semua halaman
  → split_into_chunks()           # sentence-aware, max 1200 char, overlap 250 char
  → _embed_with_semaphore()       # asyncio.Semaphore(5), soft-fail per chunk
  → bulk_save_objects()           # hapus lama → insert baru (atomic)
```

**Konfigurasi:**
```python
CHUNK_SIZE    = 1200   # karakter per chunk
CHUNK_OVERLAP = 250    # overlap antar chunk (sentence boundary)
EMBED_BATCH   = 5      # max concurrent embedding requests ke Ollama
```

**Fungsi utama:**
- `extract_text_from_pdf(pdf_bytes)` — ekstrak teks dari semua halaman PDF
- `split_into_chunks(text)` — split berbasis batas kalimat (regex), fail-safe untuk kalimat > CHUNK_SIZE
- `_embed_with_semaphore(sem, chunk, idx)` — embed satu chunk, return `None` jika gagal (soft-fail)
- `ingest_pdf(module_id, pdf_bytes)` — entry point utama, kelola DB session sendiri
- `retrieve_chunks(query, module_id, db, top_k)` — vector search, log similarity score ke `eduscore.rag` logger

---

### 🔷 AI #1 — Discussion Agent — `services/discussion_agent.py`

**Tujuan:** Chat assistant grounded ke materi pertemuan (RAG-based)

**Alur per request:**
```
user_message
  → retrieve_chunks(top_k=6)      # RAG: ambil 6 chunk paling relevan
  → _build_system_prompt()        # inject materi + aturan keras
  → load history (max 10 pesan)   # stateful conversation
  → ollama_client.chat()          # qwen2.5:14b, temperature=0.7
  → simpan ke tabel chat_messages
```

**System prompt — Aturan Keras:**
1. Jawaban ada di materi → jawab berdasarkan materi
2. Eksplorasi logis dari konsep materi → boleh reasoning, wajib awali dengan framing eksplisit
3. Di luar materi → refusal PERSIS (tidak boleh tambah apapun)
4. Dilarang gunakan pengetahuan luar sebagai fakta baru

**Fitur sesi remedial (diskusi2):**
- Menerima `flaw_data` dari AI #4
- Inject ke system prompt sebagai `=== BLIND SPOT MAHASISWA ===`
- Format: field + skor + insight + suggestion per area lemah

**Konfigurasi:**
```python
MAX_HISTORY = 10   # pesan terakhir yang disertakan sebagai context
top_k       = 6    # chunks per request
```

---

### 🔷 AI #2 — Question Generator — `services/question_generator.py`

**Tujuan:** Generate 10 soal esai per pertemuan (2 soal × 5 field)

**Alur:**
```
(module_id, session_id)
  → 5 coroutine paralel, tiap field:
      → SessionLocal() baru per coroutine     # hindari race condition
      → retrieve_chunks(top_k=6)              # query kontekstual per field
      → _build_generator_prompt()             # system + user prompt
      → ollama_client.chat(format="json")     # temperature=0.7
      → parse JSON robust (5 format berbeda)
  → generate selesai → delete soal lama → insert baru (atomic)
  → simpan ke tabel questions
```

**Query retrieval per field:**
```
"{field_label}: konsep, penerapan, dan analisis dalam konteks {module_title}"
```

**JSON parsing — format yang di-handle:**
```
[{"index":1,"text":"..."}]         ← array langsung
{"questions":[...]}                ← wrapper object
{"index":1,"text":"..."}           ← single soal
{"soal1":{...},"soal2":{...}}      ← map of soal
```

**Fallback:** mock soal dari `mock_data.py` jika LLM gagal setelah 3 retry

---

### 🔷 AI #3 — LLM Grader — `services/llm_grader.py`

**Tujuan:** Evaluasi jawaban esai mahasiswa menggunakan binary rubric

**Alur:**
```
submissions (soal + jawaban per field)
  → 5 field di-grade paralel via asyncio.gather
  → per field:
      → _build_grading_prompt()     # rubrik binary (10-12 kategori per field)
      → ollama_client.chat(temperature=0, format="json")
      → parse → FieldGradeResult (Pydantic)
      → hitung skor: sum(binary × bobot)
  → simpan ke tabel scores
  → update session.status = "done"
```

**Rubrik binary (52 kategori total):**
| Field | Jumlah Kategori | Bobot per Kategori |
|---|---|---|
| Pemahaman Konsep | 10 | 10 pts |
| Penalaran Logis | 10 | 10 pts |
| Problem Solving | 12 | ~8.3 pts |
| Inovasi | 8 | 12.5 pts |
| Implementasi | 12 | ~8.3 pts |

**Fallback:** `grader.py` — mock grader deterministik berbasis hash `(module_id, session_id, field_key)`

---

### 🔷 AI #4 — Flaw Tracker — `services/flaw_tracker.py`

**Tujuan:** Analisis blind spot + generate soal Second Chance untuk field dengan skor < 75

**Alur (sequential per field):**
```
flaw_fields (field_key, score, binary_raw)
  → Step 1: _diagnose_root_cause()     # Prompt 1: klasifikasi akar masalah (a-e)
  → Step 2: retrieve_chunks(top_k=3)   # query menggunakan root_cause aktual
  → Step 3: _generate_sc_content()     # Prompt 2: 2 soal SC + insight + suggestion
  → simpan ke tabel second_chance_questions
```

**Root cause options (5 kategori):**
```
a — Kurang memahami definisi dan konsep dasar
b — Kurang contoh dan aplikasi nyata
c — Kurang memahami perbedaan atau relasi antar konsep
d — Kurang kemampuan analisis dan penalaran mendalam
e — Kurang kemampuan implementasi atau penerapan praktis
```

**Data yang di-inject ke Prompt 2:**
- `field_label` + `root_cause` dari diagnosis
- `score` aktual + gap dari ideal (75)
- `failed_rubrics` — kategori rubrik yang gagal
- `chunks` materi yang relevan ke root cause

**Paralel:** semua field lemah diproses sekaligus via `asyncio.gather` di level `run_flaw_tracker()`

---

## File Reference

| File | Peran |
|---|---|
| `services/ollama_client.py` | HTTP client ke Ollama: `chat()`, `chat_stream()`, `embed()` |
| `services/ingestion.py` | Ingestion PDF + vector search (`retrieve_chunks`) |
| `services/discussion_agent.py` | AI #1 — RAG chat |
| `services/question_generator.py` | AI #2 — Generate soal esai |
| `services/llm_grader.py` | AI #3 — Grading dengan binary rubric |
| `services/grader.py` | Mock grader (fallback deterministik) |
| `services/flaw_tracker.py` | AI #4 — Diagnosis blind spot + soal SC |
| `db/models.py` | ORM: `DocumentChunk`, `ChatMessage`, `Question`, `Score`, `SecondChanceQuestion` |

---

## Logger

Debug RAG tersedia via logger `eduscore.rag`:
```
DEBUG:eduscore.rag: === RAG RETRIEVE DEBUG ===
DEBUG:eduscore.rag:   query    : Pemahaman Konsep: ...
DEBUG:eduscore.rag:   [0] similarity=0.8636 | CYBER SECURITY Pendahuluan...
```

Aktifkan dengan set level DEBUG di `main.py`:
```python
logging.getLogger("eduscore.rag").setLevel(logging.DEBUG)
```
