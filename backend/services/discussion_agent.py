"""
services/discussion_agent.py
AI #1 — Discussion Agent: chat grounded ke materi pertemuan.

Prinsip:
- Hanya menjawab dalam konteks chunk materi yang tersedia
- Jika pertanyaan di luar materi, AI menjawab dengan mengarahkan ke topik
- Sesi remedial (diskusi2): context tambahan dari flawData mahasiswa
- History chat dikirim ke LLM agar jawaban kontekstual (max 10 pesan terakhir)
- Jika Ollama gagal (timeout/down): return error bubble informatif, simpan pair
  user+error atomik ke DB agar history tidak pincang
"""
import logging

from sqlalchemy.orm import Session as DBSession

from ..config import MAX_HISTORY, RETRIEVAL_TOP_K_QUESTIONS, TEMPERATURE_GENERATE
from ..db.models import ChatMessage
from ..services.ingestion import retrieve_chunks
from ..services import ollama_client

logger = logging.getLogger(__name__)

# Batas karakter konteks turn sebelumnya di RAG query.
# Mencegah token drowning: jika pesan user sebelumnya sangat panjang
# (misal 3 paragraf kode), embedding tidak didominasi noise masa lalu.
_MAX_LAST_USER_CHARS = 200

_LLM_ERROR_RESPONSE = (
    "Sistem sedang mengalami gangguan teknis. "
    "Asisten tidak dapat merespons saat ini — silakan coba beberapa saat lagi."
)


def _build_system_prompt(
    module_title: str,
    chunks: list[str],
    flaw_data: list[dict] | None = None,
) -> str:
    materi_block = (
    "\n\n".join(f"[Bagian {i+1}]\n{chunk}" for i, chunk in enumerate(chunks))
    if chunks else "(Materi belum tersedia)"
    )   

    base = (
        f"Kamu adalah asisten diskusi untuk topik '{module_title}'.\n"
        f"Tugas utama kamu adalah membantu pengguna memahami materi yang disediakan secara mendalam, kritis, dan konseptual.\n\n"
        f"ATURAN UTAMA:\n"
        f"1. Jika jawaban secara eksplisit ADA di materi:\n"
        f"   -> Jawab langsung berdasarkan teks materi dan sebutkan konteks/bagian yang relevan.\n\n"
        f"2. Jika pertanyaan berupa EKSPLORASI LOGIS dari konsep materi (termasuk: analogi, detail mekanis/cara kerja, perbandingan, implikasi, atau pertanyaan 'bagaimana jika'):\n"
        f"   -> Kamu DILEGALKAN menggunakan pengetahuan dasar (pre-trained knowledge) kamu untuk mengelaborasi detail teknis atau membuat analogi.\n"
        f"   -> Penjelasan luar tersebut HANYA boleh digunakan sebagai alat bantu untuk memperjelas konsep yang ada di materi.\n"
        f"   -> WAJIB jangkar penjelasan kamu pada konsep materi yang relevan.\n\n"
        f"3. Jika pertanyaan BENAR-BENAR DI LUAR CAKUPAN materi dan TIDAK berkaitan dengan konsep yang ada di materi:\n"
        f"   -> Jawab HANYA kalimat ini, tidak lebih:\n"
        f"      'Pertanyaan ini di luar cakupan materi pertemuan ini. Fokus pada topik {module_title}.'\n"
        f"   -> STOP. Jangan tambahkan kata atau penjelasan apa pun setelah kalimat di atas.\n"
        f"   -> DILARANG menggunakan kata transisi seperti 'Namun', 'Akan tetapi', atau memaksakan 'konteks umum'.\n\n"
        f"4. DILARANG membawa klaim, fakta sejarah, atau topik baru yang tidak ada hubungannya sama sekali dengan jangkar konsep materi utama.\n\n"
        f"5. Jika diminta menyebutkan sumber, rujuk ke [Bagian N] yang relevan dari dokumen materi.\n\n"
        f"=== MATERI PERTEMUAN ===\n{materi_block}"
    )

    if flaw_data:
        lines = []
        for f in flaw_data:
            # Cast ke float untuk mencegah crash jika tipenya string
            score_val = float(f.get('score', 0))
            
            line = f"- {f['field']} (skor: {score_val:.0f}/100)"
            if f.get("insight"):
                line += f"\n  Analisis: {f['insight']}"
            if f.get("suggestion"):
                line += f"\n  Saran: {f['suggestion']}"
            lines.append(line)
        
        # Gunakan double newline untuk pemisahan blok yang lebih jelas di mata AI
        flaw_block = "\n\n".join(lines)
        
        base += (
            f"\n\n=== BLIND SPOT MAHASISWA ===\n"
            f"Mahasiswa ini memiliki kelemahan di area berikut (skor di bawah ideal):\n"
            f"{flaw_block}\n\n"
            f"Instruksi Khusus:\n"
            f"Saat mahasiswa mengajukan pertanyaan yang menyentuh area lemah di atas, "
            f"prioritaskan penjelasan yang memperkuat pemahaman di area tersebut.\n"
            f"Gunakan poin 'Analisis' dan 'Saran' di atas sebagai panduan fokus lu dalam "
            f"melakukan elaborasi mendalam (tetap patuhi koridor ATURAN UTAMA nomor 2)."
        )

    return base


def _build_rag_query(
    module_title: str,
    history_rows: list,
    user_message: str,
) -> str:
    """
    Heuristic Contextual Assembly — tanpa LLM tambahan.

    Menggabungkan: module_title + 1 pesan user terakhir dari history
    (dipotong maks _MAX_LAST_USER_CHARS karakter) + user_message saat ini.
    Pesan role 'assistant' dikecualikan untuk menghindari semantic drift.

    KEAMANAN ALUR: history_rows selalu difetch di Step 1, SEBELUM user_message
    saat ini disimpan ke DB (Step 6). Dijamin history_rows tidak mengandung
    user_message saat ini — guard duplikat "!= user_message" tidak diperlukan
    dan justru berbahaya (silent drop jika student bertanya hal yang sama dua kali).

    Truncation ke _MAX_LAST_USER_CHARS mencegah token drowning jika turn
    sebelumnya mengandung teks sangat panjang (kode, paragraf, dsb).

    Contoh:
      module_title = "Enkapsulasi OOP"
      last_user    = "Apa itu enkapsulasi?"
      user_message = "kenapa?"
      → query     = "Enkapsulasi OOP Apa itu enkapsulasi? kenapa?"
    """
    parts: list[str] = [module_title]

    # Ambil 1 pesan user terakhir dari history (iterasi dari akhir ke awal).
    # Tidak perlu guard "!= user_message" — lihat docstring di atas.
    last_user = next(
        (row.content for row in reversed(history_rows) if row.role == "user"),
        None,
    )
    if last_user:
        # Potong untuk mencegah token drowning dari pesan panjang.
        parts.append(last_user[:_MAX_LAST_USER_CHARS])

    parts.append(user_message)
    return " ".join(parts)


async def chat(
    session_id: str,
    module_id: int,
    module_title: str,
    user_message: str,
    db: DBSession,
    flaw_data: list[dict] | None = None,
) -> str:
    """
    Proses satu pesan chat:
    1. Ambil history (diperlukan lebih awal untuk membangun RAG query)
    2. Bangun RAG query dengan Heuristic Contextual Assembly
    3. Retrieve top-k chunks menggunakan query yang diperkaya konteks
    4. Build system prompt + messages untuk LLM
    5. Call LLM
    6. Simpan user + assistant message ke DB
    Return: teks jawaban AI
    """
    # 1. Ambil history lebih awal — diperlukan untuk membangun RAG query
    #    sebelum melakukan retrieval ke vector DB
    history_rows = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.desc())
        .limit(MAX_HISTORY)
        .all()
    )

    # 2. Bangun RAG query: module_title + pesan user terakhir (jika ada) + user_message
    #    Pesan assistant dikecualikan untuk menghindari semantic drift pada embedding.
    rag_query = _build_rag_query(module_title, history_rows, user_message)
    logger.debug("RAG query (expanded): %r", rag_query)

    # 3. Retrieve chunks menggunakan query yang diperkaya konteks
    try:
        chunks = await retrieve_chunks(
            query=rag_query,
            module_id=module_id,
            db=db,
            top_k=RETRIEVAL_TOP_K_QUESTIONS,
        )
    except Exception:
        chunks = []

    # 4. Build system prompt + messages untuk LLM
    system = _build_system_prompt(module_title, chunks, flaw_data)

    # Balik urutan history (oldest first) lalu tambahkan pesan saat ini
    messages = [
        {"role": row.role, "content": row.content}
        for row in reversed(history_rows)
    ]
    messages.append({"role": "user", "content": user_message})

    # 5. Call LLM — ollama_client sudah punya retry+backoff (max_retries=3 default, via #11)
    try:
        answer = await ollama_client.chat(
            messages=messages,
            system=system,
            temperature=TEMPERATURE_GENERATE,
        )
    except Exception as exc:
        logger.error(
            "Discussion agent LLM call gagal (session_id=%s): %s",
            session_id, exc,
        )
        # Early return tanpa simpan apapun ke DB:
        # - Tidak ada orphan user message (tidak asimetris)
        # - History bersih untuk turn berikutnya (tidak ada context pollution)
        # - Error bubble tetap muncul di UI dari return value ini (ephemeral, tidak persisten)
        return _LLM_ERROR_RESPONSE

    # 6. Simpan ke DB hanya jika LLM berhasil — pair user+assistant selalu lengkap
    db.add(ChatMessage(session_id=session_id, role="user",      content=user_message))
    db.add(ChatMessage(session_id=session_id, role="assistant", content=answer))
    db.commit()

    return answer
