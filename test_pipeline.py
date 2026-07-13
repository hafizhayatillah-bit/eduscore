"""
test_pipeline.py -- Interactive pipeline test EduScore AI.

Jalankan:
    cd d:\\eduscore
    python test_pipeline.py
"""
import asyncio
import httpx
import os

BASE      = "http://localhost:8000/api"
MODULE_ID = 4


def banner(text):
    print(f"\n{'='*60}\n  {text}\n{'='*60}")

def ok(label, data=None):
    print(f"  + {label}")
    if data:
        if isinstance(data, dict):
            for k, v in list(data.items())[:8]:
                print(f"    {k}: {v}")
        elif isinstance(data, list):
            for item in data[:4]:
                print(f"    - {item}")

def fail(label, detail=""):
    print(f"  x {label}")
    if detail:
        print(f"    {detail}")

def ask(text):
    return input(f"\n  >> {text}: ").strip()

def confirm(text):
    return input(f"\n  >> {text} [y/n]: ").strip().lower() in ("y", "yes", "")

async def wait_for(label, check_fn, max_wait=300, interval=3):
    elapsed = 0
    while elapsed < max_wait:
        result = await check_fn()
        if result:
            return result
        print(f"    ... {label} ({elapsed}s)", end="\r")
        await asyncio.sleep(interval)
        elapsed += interval
    raise TimeoutError(f"{label} timeout {max_wait}s")


async def step_upload(c):
    banner("STEP 1 -- Upload PDF Materi")
    pdf_path = ask("Path ke file PDF (Enter = dummy)")
    if not pdf_path:
        pdf_path = os.path.join(os.path.dirname(__file__), "test_materi.pdf")
        _create_dummy_pdf(pdf_path)
        print(f"    PDF dummy dibuat: {pdf_path}")
    if not os.path.exists(pdf_path):
        fail("File tidak ditemukan", pdf_path); return False
    with open(pdf_path, "rb") as f:
        r = await c.post(f"{BASE}/modules/{MODULE_ID}/upload",
                         files={"file": (os.path.basename(pdf_path), f, "application/pdf")})
    if r.status_code == 200:
        ok("PDF diupload", r.json()); return True
    fail("Upload gagal", r.text); return False


async def step_ingestion(c):
    banner("STEP 2 -- Menunggu Ingestion (embedding ke vector DB)")
    async def check():
        r = await c.get(f"{BASE}/modules/{MODULE_ID}/chunks")
        d = r.json()
        print(f"    chunks: {d.get('total_chunks',0)} total, {d.get('embedded',0)} embedded", end="\r")
        return d if d.get("embedded", 0) > 0 else None
    data = await wait_for("ingestion", check, max_wait=300)
    print(); ok(f"Selesai: {data['embedded']} chunks", data); return True


async def step_diskusi(c):
    banner("STEP 3 -- Mulai Diskusi 1")
    r = await c.post(f"{BASE}/sessions/discussion/start",
                     json={"module_id": MODULE_ID, "type": "diskusi1"})
    if r.status_code != 200:
        fail("Gagal", r.text); return None
    sid = r.json()["session_id"]
    ok(f"Diskusi dibuka: {sid}"); return sid


async def step_chat(c, session_id):
    banner("STEP 4 -- Chat dengan Discussion Agent (AI #1)")
    print("    Ketik pesan. Ketik 'selesai' untuk lanjut.\n")
    while True:
        msg = ask("Kamu")
        if not msg: continue
        if msg.lower() == "selesai": break
        print("    Menunggu jawaban AI...")
        r = await c.post(f"{BASE}/sessions/{session_id}/chat", json={"message": msg})
        if r.status_code == 200:
            print(f"\n  AI:\n    {r.json().get('content','')}\n")
        else:
            fail("Chat gagal", r.text)


async def step_close(c, session_id):
    banner("STEP 5 -- Tutup Diskusi (trigger AI #2 Question Generator)")
    r = await c.post(f"{BASE}/sessions/discussion/close", json={"session_id": session_id})
    if r.status_code != 200:
        fail("Gagal", r.text); return None
    soal_id = r.json().get("soal_session_id")
    ok(f"Diskusi ditutup. Soal session: {soal_id}")
    print("    (AI #2 sedang generate soal di background...)")
    return soal_id


async def step_wait_soal(c, soal_id):
    banner("STEP 6 -- Menunggu Soal (AI #2)")
    async def check():
        r = await c.get(f"{BASE}/sessions/{soal_id}/soal")
        s = r.json().get("soal", [])
        return s if s else None
    soal_list = await wait_for("soal", check, max_wait=180)
    print()
    ok(f"{len(soal_list)} soal tersedia")
    print()
    for i, s in enumerate(soal_list, 1):
        src = "(LLM)" if s.get("source") == "llm" else "(mock)"
        print(f"  [{i:2}] [{s['field_key']}] {src}")
        print(f"       {s['content']}\n")
    return soal_list


async def step_jawab(c, soal_id, soal_list):
    banner("STEP 7 -- Jawab Soal Essay")
    print("    Jawab tiap soal. Baris kosong dua kali = selesai jawab soal ini.\n")
    answers = []
    for i, s in enumerate(soal_list, 1):
        print(f"  Soal {i}/{len(soal_list)} [{s['field_key']}]:")
        print(f"  {s['content']}\n")
        print("  Jawaban (Enter kosong dua kali untuk lanjut):")
        lines = []
        while True:
            line = input("    ")
            if line == "" and lines and lines[-1] == "":
                lines.pop(); break
            lines.append(line)
        answer_text = "\n".join(lines).strip() or "(tidak dijawab)"
        answers.append({"soal_id": s["soal_id"], "field_key": s["field_key"], "answer_text": answer_text})
        print(f"  + Soal {i} dicatat\n")

    if not confirm("Submit semua jawaban?"):
        print("  Dibatalkan."); return False
    r = await c.post(f"{BASE}/sessions/{soal_id}/submit", json={"answers": answers})
    if r.status_code == 200:
        ok("Jawaban disubmit -- AI #3 grading di background", r.json()); return True
    fail("Submit gagal", r.text); return False


async def step_grading(c, soal_id):
    banner("STEP 8 -- Menunggu Hasil Grading (AI #3)")
    async def check():
        r = await c.get(f"{BASE}/scoring/result/{soal_id}")
        d = r.json()
        print(f"    status: {d.get('status')}", end="\r")
        return d if d.get("status") == "done" else None
    result = await wait_for("grading", check, max_wait=300, interval=5)
    print()
    ok("Grading selesai!")
    print()
    print("  Skor per field:")
    for fk, score in (result.get("firstTryScores") or {}).items():
        if score is not None:
            bar = chr(9608) * int(score / 5)
            note = " <- di bawah target" if score < 75 else ""
            print(f"    {fk:15} {score:5.1f}  {bar}{note}")
    avg = result.get("avg")
    print(f"\n  Rata-rata : {avg}")
    print(f"  Eligible SC: {'Ya' if result.get('sc_eligible') else 'Tidak'}")
    if result.get("flawData"):
        print("\n  Blind spot:")
        for flaw in result["flawData"]:
            print(f"    - {flaw['field']} ({flaw['score']} < 75)")
    return result


async def step_sc(c, soal_id, result):
    banner("STEP 9 -- Second Chance + Flaw Tracker (AI #4)")
    if not result.get("sc_eligible"):
        print("  Nilai >= 75, tidak eligible SC. Pipeline selesai!"); return
    if not confirm("Buka Second Chance?"):
        return
    r = await c.post(f"{BASE}/scoring/second-chance/start", json={"module_id": MODULE_ID})
    if r.status_code != 200:
        fail("Gagal buka SC", r.text); return
    sc_data = r.json()
    ok(f"SC dibuka: {sc_data['sc_session_id']}")
    ok("Fields targeted", [f["field_key"] for f in sc_data.get("fields_targeted", [])])
    print("    (AI #4 Flaw Tracker generate insight + soal SC...)\n")

    banner("STEP 10 -- Menunggu Insight Flaw Tracker")
    async def check_insights():
        r = await c.get(f"{BASE}/scoring/result/{soal_id}")
        flaws = r.json().get("flawData", [])
        return flaws if any(f.get("insight") for f in flaws) else None
    flaws = await wait_for("flaw tracker", check_insights, max_wait=180, interval=5)
    print()
    ok("Flaw Tracker selesai!")
    for flaw in flaws:
        if flaw.get("insight"):
            print(f"\n  [{flaw['field']}] skor: {flaw['score']}")
            print(f"    Insight:    {flaw['insight']}")
            print(f"    Suggestion: {flaw['suggestion']}")

    banner("PIPELINE SELESAI -- Semua AI Berjalan!")
    print("  AI #1 Discussion Agent  : OK")
    print("  AI #2 Question Generator: OK")
    print("  AI #3 Essay Grader      : OK")
    print("  AI #4 Flaw Tracker      : OK")


async def main():
    banner("EduScore AI Pipeline -- Interactive Test")
    print(f"  Backend : {BASE}")
    print(f"  Modul   : {MODULE_ID} (Fetch API & Asynchronous JS)")

    try:
        async with httpx.AsyncClient(timeout=5) as c:
            await c.get("http://localhost:8000/docs")
    except Exception:
        print("\n  Backend tidak jalan! Jalankan dulu:")
        print("    python -m uvicorn backend.main:app --reload --port 8000")
        return

    async with httpx.AsyncClient(timeout=120) as c:
        if not await step_upload(c):   return
        if not await step_ingestion(c): return
        sid = await step_diskusi(c)
        if not sid: return
        await step_chat(c, sid)
        soal_id = await step_close(c, sid)
        if not soal_id: return
        soal_list = await step_wait_soal(c, soal_id)
        if not soal_list: return
        if not await step_jawab(c, soal_id, soal_list): return
        result = await step_grading(c, soal_id)
        if not result: return
        await step_sc(c, soal_id, result)


def _create_dummy_pdf(path):
    with open(path, "wb") as f:
        f.write(b"""%PDF-1.4
1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj
2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj
3 0 obj<</Type/Page/MediaBox[0 0 612 792]/Parent 2 0 R/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>endobj
4 0 obj<</Length 400>>stream
BT /F1 11 Tf 50 750 Td (Fetch API dan Asynchronous JavaScript) Tj
0 -20 Td (Fetch API adalah interface browser untuk HTTP request asynchronous.) Tj
0 -20 Td (Gunakan async/await dengan Promise untuk penanganan asynchronous.) Tj
0 -20 Td (fetch() mengembalikan Promise yang resolve dengan Response object.) Tj
0 -20 Td (Response.json() untuk parsing JSON dari response body.) Tj
0 -20 Td (Error handling: try/catch pada async function atau .catch() pada Promise.) Tj
0 -20 Td (Promise.all() untuk menjalankan multiple fetch secara paralel.) Tj
0 -20 Td (AbortController untuk membatalkan request yang berjalan.) Tj
ET
endstream
endobj
5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj
xref
0 6
0000000000 65535 f
0000000009 00000 n
0000000058 00000 n
0000000115 00000 n
0000000274 00000 n
0000000730 00000 n
trailer<</Size 6/Root 1 0 R>>
startxref
812
%%EOF""")


if __name__ == "__main__":
    asyncio.run(main())
