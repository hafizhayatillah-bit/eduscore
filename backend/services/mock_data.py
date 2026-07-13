"""
mock_data.py — Mirror dari data.js.
Single source of truth untuk fase mock.
Saat AI & DB aktif, data ini akan digantikan oleh query ke DB + AI output.
"""

FIELDS = [
    {"key": "konsep",       "label": "Pemahaman Konsep", "color": "#9a6dd7", "ideal": 75},
    {"key": "logis",        "label": "Penalaran Logis",  "color": "#58a6ff", "ideal": 75},
    {"key": "solving",      "label": "Problem Solving",  "color": "#3fb950", "ideal": 75},
    {"key": "inovasi",      "label": "Inovasi",          "color": "#d29922", "ideal": 75},
    {"key": "implementasi", "label": "Implementasi",     "color": "#f85149", "ideal": 75},
]

# Rubrik binary per field — digunakan AI #3 Grader
# jumlah kategori: konsep=10, logis=10, solving=12, inovasi=8, implementasi=12
RUBRIC = {
    "konsep": [
        "Mampu mendefinisikan konsep utama dengan tepat",
        "Menggunakan terminologi yang benar",
        "Memahami hubungan antar konsep",
        "Dapat membedakan konsep yang mirip",
        "Memberikan contoh yang relevan",
        "Menjelaskan tujuan dan manfaat konsep",
        "Memahami batasan dan konteks penggunaan",
        "Menghubungkan konsep dengan materi sebelumnya",
        "Menunjukkan pemahaman mendalam, bukan hafalan",
        "Mampu menjelaskan dengan bahasa sendiri",
    ],
    "logis": [
        "Alur penjelasan sistematis dan runtut",
        "Argumen didukung bukti atau contoh",
        "Tidak ada kontradiksi dalam jawaban",
        "Mampu membuat inferensi yang valid",
        "Menggunakan logika deduktif atau induktif dengan benar",
        "Memisahkan fakta dari opini",
        "Menghindari logical fallacy",
        "Kesimpulan sesuai dengan premis yang disampaikan",
        "Mampu menganalisis sebab-akibat",
        "Menunjukkan kemampuan berpikir kritis",
    ],
    "solving": [
        "Mengidentifikasi masalah dengan tepat",
        "Memilih pendekatan pemecahan yang sesuai",
        "Langkah pemecahan jelas dan terstruktur",
        "Mempertimbangkan edge case",
        "Solusi dapat diimplementasikan",
        "Memahami kompleksitas solusi (time/space)",
        "Dapat menjelaskan trade-off solusi",
        "Menguji solusi dengan contoh konkret",
        "Mampu mengoptimalkan solusi",
        "Menjelaskan alternatif solusi jika ada",
        "Menangani kasus gagal atau error",
        "Solusi sesuai konteks masalah yang diberikan",
    ],
    "inovasi": [
        "Menawarkan perspektif atau pendekatan baru",
        "Tidak sekadar mengulang contoh dari materi",
        "Menghubungkan konsep dari domain berbeda",
        "Menunjukkan kreativitas dalam implementasi",
        "Mempertimbangkan use case yang tidak umum",
        "Memberikan usulan peningkatan dari solusi standar",
        "Menunjukkan rasa ingin tahu yang dalam",
        "Mengeksplorasi kemungkinan di luar batasan soal",
    ],
    "implementasi": [
        "Langkah teknis atau solusi yang diusulkan dapat dieksekusi secara logis",
        "Mengikuti standar, konvensi, atau konfigurasi teknis yang berlaku di bidangnya",
        "Komponen atau tahapan solusi terstruktur dengan baik (memiliki pembagian fokus yang jelas)",
        "Penjelasan parameter, elemen teknis, atau instruksi ditulis secara deskriptif",
        "Solusi efisien dan tidak bertele-tele dalam mencapai tujuan",
        "Mampu mengantisipasi atau menangani skenario kegagalan / input tidak valid",
        "Hasil akhir atau dampak dari implementasi sesuai dengan spesifikasi soal",
        "Struktur atau alur implementasi mudah dipahami dan diikuti",
        "Solusi memiliki dokumentasi atau penjelasan pendukung yang memadai",
        "Solusi bersifat adaptif dan dapat dikembangkan lebih lanjut tanpa perombakan total"
    ]
}

MODULES = [
    {
        "id": 1,  "type": "regular", "meeting": "Pertemuan 1",
        "title": "Pengenalan HTML & CSS Dasar",
        "status": "in-progress", "phase": "materi", "progress": 0, "classAvg": None,
        "materiH1": False,
        "firstTryScores": None, "secondChanceScores": None, "secondChanceTaken": False,
        "flawData": [], "insights": [], "tasks": [],
    },
    {
        "id": 2,  "type": "regular", "meeting": "Pertemuan 2",
        "title": "JavaScript Fundamentals",
        "status": "in-progress", "phase": "materi", "progress": 0, "classAvg": None,
        "materiH1": False,
        "firstTryScores": None, "secondChanceScores": None, "secondChanceTaken": False,
        "flawData": [], "insights": [], "tasks": [],
    },
    {
        "id": 3,  "type": "regular", "meeting": "Pertemuan 3",
        "title": "DOM Manipulation & Events",
        "status": "in-progress", "phase": "materi", "progress": 0, "classAvg": None,
        "materiH1": False,
        "firstTryScores": None, "secondChanceScores": None, "secondChanceTaken": False,
        "flawData": [], "insights": [], "tasks": [],
    },
    {
        "id": 4,  "type": "regular", "meeting": "Pertemuan 4",
        "title": "Fetch API & Asynchronous JS",
        "status": "in-progress", "phase": "materi", "progress": 0, "classAvg": None,
        "materiH1": False,
        "firstTryScores": None, "secondChanceScores": None, "secondChanceTaken": False,
        "flawData": [], "insights": [], "tasks": [],
    },
    {
        "id": 5,  "type": "regular", "meeting": "Pertemuan 5",
        "title": "Cyber Security",
        "status": "in-progress", "phase": "materi", "progress": 0, "classAvg": None,
        "materiH1": False,
        "firstTryScores": None, "secondChanceScores": None, "secondChanceTaken": False,
        "flawData": [], "insights": [], "tasks": [],
    },
    {
        "id": 6,  "type": "regular", "meeting": "Pertemuan 6",
        "title": "State Management & Routing",
        "status": "in-progress", "phase": "materi", "progress": 0, "classAvg": None,
        "materiH1": False,
        "firstTryScores": None, "secondChanceScores": None, "secondChanceTaken": False,
        "flawData": [], "insights": [], "tasks": [],
    },
    {
        "id": 7,  "type": "regular", "meeting": "Pertemuan 7",
        "title": "REST API Integration",
        "status": "in-progress", "phase": "materi", "progress": 0, "classAvg": None,
        "materiH1": False,
        "firstTryScores": None, "secondChanceScores": None, "secondChanceTaken": False,
        "flawData": [], "insights": [], "tasks": [],
    },
    {
        "id": 9,  "type": "regular", "meeting": "Pertemuan 8",
        "title": "Testing & Debugging",
        "status": "in-progress", "phase": "materi", "progress": 0, "classAvg": None,
        "materiH1": False,
        "firstTryScores": None, "secondChanceScores": None, "secondChanceTaken": False,
        "flawData": [], "insights": [], "tasks": [],
    },
    {
        "id": 10, "type": "regular", "meeting": "Pertemuan 9",
        "title": "Deployment & DevOps Dasar",
        "status": "in-progress", "phase": "materi", "progress": 0, "classAvg": None,
        "materiH1": False,
        "firstTryScores": None, "secondChanceScores": None, "secondChanceTaken": False,
        "flawData": [], "insights": [], "tasks": [],
    },
]

# Lookup by id
MODULES_BY_ID: dict = {m["id"]: m for m in MODULES}

# Template soal placeholder per field (2 soal per field × 5 field = 10 total)
# Saat AI #2 aktif, ini digantikan dengan output LLM
def get_mock_soal(module_id: int) -> list[dict]:
    mod = MODULES_BY_ID.get(module_id)
    if not mod:
        return []
    soal = []
    soal_num = 1
    for field in FIELDS:
        soal.append({
            "soal_id":    f"{module_id}_{field['key']}_1",
            "soal_index": soal_num,
            "field_key":  field["key"],
            "field_label": field["label"],
            "content": (
                f"[{field['label']}] Jelaskan konsep utama pada topik "
                f"'{mod['title']}' yang berkaitan dengan {field['label'].lower()}. "
                "Berikan contoh konkret."
            ),
        })
        soal_num += 1
        soal.append({
            "soal_id":    f"{module_id}_{field['key']}_2",
            "soal_index": soal_num,
            "field_key":  field["key"],
            "field_label": field["label"],
            "content": (
                f"[{field['label']}] Bagaimana penerapan {field['label'].lower()} "
                f"pada '{mod['title']}' dapat dioptimalkan? "
                "Analisis kelebihan dan keterbatasannya."
            ),
        })
        soal_num += 1
    return soal
