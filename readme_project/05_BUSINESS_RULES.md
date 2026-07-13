# Business Rules — Aturan Bisnis EduScore

Dokumen ini menjelaskan semua aturan bisnis yang sudah diimplementasikan di sistem.

---

## 1. Threshold Ideal

> **Ideal = 75** (berlaku untuk setiap field kompetensi DAN rata-rata total)

Nilai ini adalah standar minimal ketercapaian kompetensi per pertemuan. Mahasiswa yang sudah mencapai ≥ 75 di semua field dianggap telah menguasai materi pertemuan tersebut.

---

## 2. Sistem Skor

### First Try Scores

Hasil penilaian pertama setelah mahasiswa mengerjakan 10 soal essay. Disimpan di `firstTryScores` per field (0–100).

### Second Chance Scores

Hasil penilaian setelah mahasiswa mengambil Second Chance. Disimpan di `secondChanceScores`. Field yang tidak di-SC tetap `null` di `secondChanceScores` (bukan copy dari firstTry).

### Best Scores

Nilai akhir yang digunakan untuk chart dan kartu Hasil:

```
bestScores(field) =
  if secondChanceTaken AND secondChanceScores[field] IS NOT NULL
    → ambil secondChanceScores[field]
  else
    → ambil firstTryScores[field]
```

Ini berarti mahasiswa hanya mendapat manfaat SC di field yang benar-benar mereka kerjakan ulang.

### Total Score

Rata-rata dari semua field yang sudah dinilai (skip `null`):

```
totalScore = avg(non-null field values)
```

---

## 3. Eligibility Second Chance

Mahasiswa berhak mengambil Second Chance jika:

```
totalScore(firstTryScores) < 75
```

Ini dihitung dari rata-rata semua field yang sudah ada nilainya. Jika semua field ≥ 75 secara rata-rata, SC tidak ditawarkan.

---

## 4. Soal Second Chance

Soal SC **tidak** mereplikasi soal pertama. Soal SC hanya diberikan untuk **field yang scorenya < 75**:

```
targeted_fields = [field for field in FIELDS if firstTryScores[field] < 75]
```

Contoh: Jika `konsep=60`, `logis=65`, `solving=80`, `inovasi=85`, `implementasi=90`:
- `avg = (60+65+80+85+90)/5 = 76` → **TIDAK eligible SC** (avg ≥ 75)

Contoh lain: Jika `konsep=60`, `logis=65`, `solving=60`, `inovasi=null`, `implementasi=null`:
- `avg = (60+65+60)/3 = 61.7` → **eligible SC**
- `targeted_fields = [konsep, logis, solving]` (semua < 75)

---

## 5. Formula Bonus Second Chance

Nilai tambahan yang diperoleh mahasiswa dari Second Chance dihitung per field:

```
nilai_tambahan_field = +½ × skor_firstTry_field × bobot_field

di mana bobot_field = 20% (setiap field memiliki bobot sama, 5 field × 20% = 100%)

Sehingga:
nilai_tambahan_field = skor_firstTry_field × 0.5 × 0.2
                     = skor_firstTry_field × 0.1

secondChanceScore_field = min(100, firstTryScore_field + nilai_tambahan_field)
```

### Contoh Perhitungan

| Field | First Try | Formula Bonus | Bonus | SC Score |
|---|---|---|---|---|
| konsep | 60 | 60 × 0.1 | +6.0 | 66.0 |
| logis | 65 | 65 × 0.1 | +6.5 | 71.5 |
| solving | 60 | 60 × 0.1 | +6.0 | 66.0 |

> **Catatan:** SC tidak menjamin nilai ≥ 75. Ini adalah incentive effort, bukan jaminan lulus. Mahasiswa yang sangat lemah di suatu field (misal skor 30) hanya naik ke 33 — tetap di bawah ideal.

---

## 6. Aturan Tampilan Chart

| Chart | Sumber Data | Alasan |
|---|---|---|
| **Line chart** (Progres Semester) | `bestScores` (final terbaik) | Menampilkan capaian akhir mahasiswa |
| **Bar chart** (Performa Bulanan) | `firstTryScores` (SELALU) | Mengukur kemampuan asli, bukan setelah remedial |
| **Radar chart** (Kompetensi) | `bestScores` per field | Profil kompetensi akhir yang dimiliki mahasiswa |

---

## 7. Aturan Lock/Unlock Materi

Materi di-lock saat mahasiswa sedang mengerjakan soal (`phase === 'soal'`). Ini mencegah mahasiswa membuka materi saat ujian berlangsung.

```
phase === 'soal'  → Materi: badge "Terkunci", tidak bisa dibuka
phase > 'soal'    → Materi: bisa dibuka kembali untuk review (badge abu "Selesai")
```

---

## 8. Collapsible Cards

Semua 7 card di Meeting Panel berubah menjadi **collapsible** (bisa dibuka-tutup) ketika `phase === 'final'`. Ini untuk efisiensi tampilan — pertemuan yang sudah selesai tidak perlu tampil expanded penuh.

Hint ditampilkan di atas panel saat phase = final:
> *"Pertemuan selesai. Klik judul kartu untuk membuka detail."*

---

## 9. Aturan Diskusi Remedial (Diskusi 2)

Diskusi remedial (Diskusi 2) hanya ditampilkan jika ada `flawData` (field di bawah ideal). Jika semua field ≥ 75, tidak ada blind spot → tidak ada diskusi remedial.

---

## 10. Skor Soal Mock

Mock grader (`grader.py`) menggunakan seed deterministik:

```
seed = MD5(f"{module_id}:{session_id}:{field_key}")
distribusi ≈ 70% kategori terpenuhi → skor field ≈ 60–75
```

Ini menghasilkan skor yang:
- **Deterministik** — input sama → output sama (reproducible untuk testing)
- **Realistis** — tidak semua mahasiswa dapat nilai sempurna
- **Konsisten** — tidak berubah antar refresh

---

## 11. Aturan Phase Progression

Phase hanya bisa maju, tidak mundur. Progression dikendalikan oleh dosen (backend):

| Trigger | Dari | Ke |
|---|---|---|
| Dosen buka materi | `locked` | `materi` |
| Dosen buka diskusi | `materi` | `diskusi1` |
| Dosen buka soal | `diskusi1` | `soal` |
| AI grader selesai | `soal` | `graded` |
| Mahasiswa ambil SC | `graded` | `second-chance` |
| Nilai dikonfirmasi | `graded`/`second-chance` | `final` |

> Saat ini phase diset manual di `data.js`. Backend akan mengontrol ini via endpoint di iterasi berikutnya.

---

## 12. Aturan Pre-UTS / Pre-UAS

Modul `type: 'pre-uts'` dan `type: 'pre-uas'` mengikuti flow yang sama dengan modul reguler, dengan perbedaan:
- Dibuka **setelah** pertemuan 7 (pre-UTS) atau pertemuan 9 (pre-UAS) selesai
- Materi berupa **rangkuman dosen** yang diupload, bukan materi pertemuan biasa
- `rangkumanPath` — path PDF rangkuman yang diupload dosen
- `ingestionStatus` — status ingestion ke vector DB: `pending` → `processing` → `done`
- Soal lebih banyak dan rubrik lebih kompleks (implementasi future)
