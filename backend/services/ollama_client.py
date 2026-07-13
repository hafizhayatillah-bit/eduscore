"""
services/ollama_client.py
Ollama self-hosted client — qwen2.5:14b (chat) + nomic-embed-text (embed).

Usage:
    result = await chat(messages=[{"role":"user","content":"Jelaskan..."}])
    vector = await embed("teks yang ingin di-embed")
"""
import os
import json
import asyncio
import logging
import httpx
from dotenv import load_dotenv

load_dotenv()

from ..config import NETWORK_RETRIES, TEMPERATURE_GENERATE  # noqa: E402

logger = logging.getLogger(__name__)

# ── Debug logging helpers ─────────────────────────────────────────────────────

# Karakter per sisi untuk head-and-tail truncation.
# Head-only truncation menyembunyikan tail (tempat JSON crash / data variabel
# paling dinamis). Tail-and-head memastikan kedua ujung selalu terlihat.
_LOG_TRUNCATE = 300


def _ht(text: str, limit: int = _LOG_TRUNCATE) -> str:
    """
    Head-and-Tail truncation untuk log string panjang.
    Ambil `limit` karakter dari DEPAN dan `limit` karakter dari BELAKANG.
    Bagian tengah diganti marker — tidak ada informasi kritis yang hilang diam-diam.
    """
    if len(text) <= limit * 2:
        return text
    return f"{text[:limit]} ... [{len(text)} chars total] ... {text[-limit:]}"


OLLAMA_BASE_URL  = os.getenv("OLLAMA_BASE_URL",  "http://localhost:11434")
OLLAMA_MODEL     = os.getenv("OLLAMA_MODEL",     "qwen2.5:14b")
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")


# ── Async chat ────────────────────────────────────────────────────────────────

async def chat(
    messages: list[dict],
    system: str | None = None,
    temperature: float = TEMPERATURE_GENERATE,
    format: str | None = None,
    max_retries: int = NETWORK_RETRIES,
) -> str:
    """
    AI #1 / AI #2 / AI #4 — Chat dengan LLM (qwen2.5:14b).
    Gunakan temperature=0 untuk grading (deterministik).
    Gunakan format='json' untuk memaksa output JSON.
    max_retries: jumlah total attempt untuk network/HTTP-5xx errors (exponential backoff).
    Caller yang punya output-validation retry sendiri sebaiknya pakai max_retries=1.
    """
    payload: dict = {
        "model": OLLAMA_MODEL,
        "messages": ([{"role": "system", "content": system}] if system else []) + messages,
        "stream": False,
        "options": {"temperature": temperature},
    }
    if format == "json":
        payload["format"] = "json"

    # Log input sebelum retry loop — payload tidak berubah antar attempt.
    # Guard isEnabledFor mencegah overhead pembangunan string besar (puluhan ribu
    # karakter dari context window RAG) saat DEBUG tidak aktif di produksi.
    if logger.isEnabledFor(logging.DEBUG):
        raw_input = json.dumps(payload["messages"], ensure_ascii=False)
        logger.debug(
            "ollama chat → model=%s format=%s temp=%.2f messages=%s",
            OLLAMA_MODEL, format, temperature, _ht(raw_input),
        )

    last_exc: Exception = RuntimeError("No attempts made")
    for attempt in range(max_retries):
        try:
            async with httpx.AsyncClient(timeout=120) as client:
                r = await client.post(f"{OLLAMA_BASE_URL}/api/chat", json=payload)
                r.raise_for_status()
                # Log raw response text SEBELUM parsing JSON — agar teks mentah
                # yang rusak (JSON terpotong, crash tengah jalan, dsb) tetap
                # tercatat meski r.json() atau key-access meledak sesudahnya.
                if logger.isEnabledFor(logging.DEBUG):
                    logger.debug(
                        "ollama chat ← model=%s raw=%s",
                        OLLAMA_MODEL, _ht(r.text),
                    )
                content = r.json()["message"]["content"]
                return content
        except (httpx.ConnectError, httpx.TimeoutException, httpx.RemoteProtocolError) as exc:
            last_exc = exc
            if attempt < max_retries - 1:
                wait = 2 ** attempt   # 1s → 2s → 4s
                logger.warning(
                    "ollama chat attempt %d/%d gagal (%s) — retry dalam %ds",
                    attempt + 1, max_retries, exc, wait,
                )
                await asyncio.sleep(wait)
        except httpx.HTTPStatusError as exc:
            last_exc = exc
            if exc.response.status_code >= 500 and attempt < max_retries - 1:
                wait = 2 ** attempt
                logger.warning(
                    "ollama chat attempt %d/%d HTTP %d — retry dalam %ds",
                    attempt + 1, max_retries, exc.response.status_code, wait,
                )
                await asyncio.sleep(wait)
            else:
                raise   # 4xx atau sudah attempt terakhir
    raise last_exc


async def chat_stream(
    messages: list[dict],
    system: str | None = None,
    temperature: float = TEMPERATURE_GENERATE,
):
    """
    Streaming chat — async generator yang yield token per token.
    Dipakai untuk SSE endpoint Discussion Agent.

    Usage:
        async for token in chat_stream(messages, system):
            yield token
    """
    import json as _json

    payload: dict = {
        "model": OLLAMA_MODEL,
        "messages": ([{"role": "system", "content": system}] if system else []) + messages,
        "stream": True,
        "options": {"temperature": temperature},
    }

    async with httpx.AsyncClient(timeout=120) as client:
        async with client.stream("POST", f"{OLLAMA_BASE_URL}/api/chat", json=payload) as r:
            r.raise_for_status()
            async for line in r.aiter_lines():
                if not line.strip():
                    continue
                try:
                    chunk = _json.loads(line)
                    token = chunk.get("message", {}).get("content", "")
                    if token:
                        yield token
                    if chunk.get("done"):
                        break
                except Exception:
                    continue


# ── Async embed ───────────────────────────────────────────────────────────────

async def embed(text: str) -> list[float]:
    """
    AI pipeline — Embedding teks via nomic-embed-text (768 dim).
    Dipakai untuk ingestion PDF dan query vector DB.
    """
    payload = {"model": OLLAMA_EMBED_MODEL, "prompt": text}
    async with httpx.AsyncClient(timeout=60) as client:
        r = await client.post(f"{OLLAMA_BASE_URL}/api/embeddings", json=payload)
        r.raise_for_status()
        return r.json()["embedding"]
