# UML Diagram — EduScore

Semua diagram menggunakan **Mermaid**. Render otomatis di VS Code (ekstensi Markdown Preview Mermaid Support), GitHub, dan GitLab.

---

## 1. Use Case Diagram

```mermaid
graph TB
    subgraph Actors
        M["🧑‍🎓 Mahasiswa"]
        D["👨‍🏫 Dosen"]
        AI["🤖 AI System (Future)"]
    end

    subgraph EduScore System
        UC1["Melihat daftar pertemuan"]
        UC2["Membuka materi perkuliahan"]
        UC3["Mengikuti diskusi pre-assessment"]
        UC4["Mengerjakan soal essay (10 soal)"]
        UC5["Melihat hasil & blind spot"]
        UC6["Mengikuti diskusi remedial"]
        UC7["Mengambil Second Chance"]
        UC8["Melihat skor final per kompetensi"]
        UC9["Memantau progres via chart"]

        UC10["Kirim file materi pertemuan"]
        UC11["Set judul pertemuan"]
        UC12["Aktifkan H-1 Early Access"]

        UC13["Generate soal (AI #2) ◀ Future"]
        UC14["Grade jawaban (AI #3) ◀ Future"]
        UC15["Analisis blind spot (AI #4) ◀ Future"]
        UC16["Dashboard dosen ◀ Future"]
    end

    M --> UC1
    M --> UC2
    M --> UC3
    M --> UC4
    M --> UC5
    M --> UC6
    M --> UC7
    M --> UC8
    M --> UC9

    D --> UC10
    D --> UC11
    D --> UC12
    D -.->|"planned"| UC16

    UC4  --> UC13
    UC13 --> UC14
    UC14 --> UC15
    UC15 --> UC7

    AI --> UC13
    AI --> UC14
    AI --> UC15
```

---

## 2. Class Diagram — Frontend (JavaScript)

```mermaid
classDiagram
    direction TB

    class App {
        -MeetingPanel panel
        -ChartsManager charts
        -WidgetsManager widgets
        -UIManager ui
        +constructor()
        +init() Promise
        -_loadModules() Promise~Array~
    }

    class MeetingPanel {
        -Array _modules
        -Array _fields
        -HTMLElement _container
        +constructor(modules, fields)
        +render(meeting) void
        -_buildHTML(m) string
        -_buildLocked(m) string
        -_cardMateri(m, idx, collapsible) string
        -_cardDiskusi1(m, idx, collapsible) string
        -_cardSoal(m, idx, collapsible) string
        -_cardBlindSpot(m, idx, collapsible) string
        -_cardDiskusi2(m, idx, collapsible) string
        -_cardSecondChance(m, idx, collapsible) string
        -_cardHasil(m, idx, collapsible) string
        -_avgScore(m) number
        -_badge(type, label) string
        -_card(opts) string
    }

    class ChartsManager {
        -Object _meetingProgress
        -Object _monthlyPerf
        -Object _competency
        -boolean _inited
        -Chart _lineChart
        -Chart _barChart
        -Chart _radarChart
        +constructor(meetingProgress, monthlyPerf, competency)
        +initOnce() void
        +changePeriod() void
        -_build() void
        -_buildLineChart() void
        -_buildBarChart() void
        -_buildRadarChart() void
        -_tooltipDefaults() Object
    }

    class WidgetsManager {
        -Array _kpiData
        -Object _currentMeeting
        -number _insightIdx
        -number _saveTimer
        +constructor(kpiData)
        +setMeeting(meeting) void
        +renderKPI() void
        +nextInsight() void
        +expandInsight() void
        +saveNote() void
        +autoSaveNote() void
        -_renderComponentScores() void
        -_renderInsight() void
        -_restoreNote() void
    }

    class UIManager {
        -ChartsManager _charts
        -WidgetsManager _widgets
        -Array _modules
        -MeetingPanel _panel
        +constructor(charts, widgets, modules, panel)
        +renderMeetingNav(modules) void
        +selectMeeting(id) void
        +switchTab(name) void
        +switchMainTab(name) void
        +changePeriod(btn, period) void
        -_buildMeetingNavItem(m) string
    }

    class Api {
        <<singleton object>>
        -string API_BASE
        +getModules() Promise~Object~
        +getModule(id) Promise~Object~
        +startDiscussion(moduleId, type) Promise~Object~
        +closeDiscussion(sessionId) Promise~Object~
        +getSoal(sessionId) Promise~Object~
        +submitAnswers(sessionId, answers) Promise~Object~
        +getResult(sessionId) Promise~Object~
        +startSecondChance(moduleId) Promise~Object~
        +submitSecondChance(scSessionId, answers) Promise~Object~
    }

    class DataStore {
        <<global constants>>
        +COURSE_INFO Object
        +MODULES Array
        +FIELDS Array
        +SC_ITEMS Array
        +KPI_DATA Array
        +MEETING_PROGRESS Object
        +MONTHLY_PERF Object
        +COMPETENCY_CHART Object
        +bestScores(m) Object
        +totalScore(scores) number
    }

    App *-- MeetingPanel : creates
    App *-- ChartsManager : creates
    App *-- WidgetsManager : creates
    App *-- UIManager : creates
    App ..> Api : uses
    App ..> DataStore : reads (fallback)
    UIManager --> MeetingPanel : calls render()
    UIManager --> WidgetsManager : calls setMeeting()
    UIManager --> ChartsManager : calls initOnce()
    MeetingPanel ..> DataStore : bestScores(), totalScore()
    ChartsManager ..> DataStore : reads chart data
    WidgetsManager ..> DataStore : reads KPI_DATA
```

---

## 3. Class Diagram — Backend (Python / FastAPI)

```mermaid
classDiagram
    direction TB

    class FastAPIApp {
        <<FastAPI>>
        +title: str = "EduScore API"
        +version: str = "0.1.0"
        +lifespan() AsyncContextManager
    }

    class ModulesRouter {
        <<APIRouter /api/modules>>
        +list_modules() dict
        +get_module(module_id) dict
    }

    class SessionsRouter {
        <<APIRouter /api/sessions>>
        +start_discussion(req) dict
        +close_discussion(req) dict
        +get_soal(session_id) dict
        +submit_answers(session_id, req) dict
    }

    class ScoringRouter {
        <<APIRouter /api/scoring>>
        +get_result(session_id) dict
        +start_second_chance(req) dict
        +submit_second_chance(sc_session_id, req) dict
    }

    class SessionModel {
        <<SQLAlchemy ORM>>
        +String id PK
        +Integer module_id
        +String student_id
        +String type
        +String status
        +DateTime created_at
        +DateTime closed_at
        +List~Submission~ submissions
        +List~Score~ scores
    }

    class SubmissionModel {
        <<SQLAlchemy ORM>>
        +Integer id PK
        +String session_id FK
        +String soal_id
        +String field_key
        +Text answer_text
        +DateTime submitted_at
    }

    class ScoreModel {
        <<SQLAlchemy ORM>>
        +Integer id PK
        +String session_id FK
        +String field_key
        +String score_type
        +Float score_value
        +Text binary_raw
        +DateTime created_at
    }

    class MockData {
        <<Service Module>>
        +FIELDS: list
        +RUBRIC: dict
        +MODULES: list
        +MODULES_BY_ID: dict
        +get_mock_soal(module_id) list
    }

    class Grader {
        <<Service Module>>
        -_seed_int(module_id, session_id, field_key) int
        +mock_grade_field(module_id, session_id, field_key) dict
        +mock_grade_all_fields(module_id, session_id) dict
    }

    class OllamaClient {
        <<Service Stub>>
        +OLLAMA_BASE_URL: str
        +OLLAMA_MODEL: str
        +chat(messages, system) str
        +embed(text) list~float~
    }

    class Database {
        <<db/database.py>>
        +engine Engine
        +SessionLocal sessionmaker
        +Base DeclarativeBase
        +get_db() Generator
    }

    FastAPIApp --> ModulesRouter : includes /api
    FastAPIApp --> SessionsRouter : includes /api
    FastAPIApp --> ScoringRouter : includes /api
    FastAPIApp --> Database : uses on startup

    SessionModel "1" *-- "0..*" SubmissionModel : has
    SessionModel "1" *-- "0..*" ScoreModel : has

    ModulesRouter ..> MockData : reads MODULES
    SessionsRouter ..> SessionModel : CRUD
    SessionsRouter ..> SubmissionModel : CRUD
    SessionsRouter ..> MockData : get_mock_soal()
    ScoringRouter ..> SessionModel : reads
    ScoringRouter ..> ScoreModel : CRUD
    ScoringRouter ..> MockData : reads firstTryScores
    Grader ..> MockData : reads RUBRIC
    ScoringRouter ..> Grader : future use
    OllamaClient ..> Grader : future integration
```

---

## 4. Sequence Diagram — Inisialisasi Aplikasi

```mermaid
sequenceDiagram
    autonumber
    participant Browser
    participant App as App.js
    participant Api as api.js
    participant Backend as FastAPI
    participant DataStore as data.js

    Browser->>App: DOMContentLoaded
    App->>App: new App() — instantiate semua manager
    App->>App: app.init()

    App->>Api: Api.getModules()
    Api->>Backend: GET /api/modules

    alt Backend tersedia
        Backend-->>Api: { modules: [...] }
        Api-->>App: modules array dari API
        Note over App: Gunakan data dari backend
    else Backend mati / timeout
        Api-->>App: throw Error
        App->>DataStore: fallback ke MODULES lokal
        DataStore-->>App: MODULES array
        Note over App: Graceful degradation
    end

    App->>App: panel._modules = modules
    App->>App: ui._modules = modules
    App->>App: ui.renderMeetingNav(modules)
    App->>App: widgets.renderKPI()
    App->>App: Seed semester info (COURSE_INFO)
    App->>App: Find active/in-progress module
    App->>App: ui.selectMeeting(active.id)
    App-->>Browser: Dashboard rendered
```

---

## 5. Sequence Diagram — Alur Lengkap Pertemuan

```mermaid
sequenceDiagram
    autonumber
    participant Mhs as Mahasiswa
    participant FE as Frontend
    participant API as FastAPI
    participant DB as SQLite
    participant GR as Grader (Mock)

    Note over Mhs,GR: ── FASE 1: Materi ──
    Mhs->>FE: Klik pertemuan di sidebar
    FE->>FE: ui.selectMeeting(id)
    FE->>FE: MeetingPanel.render(meeting)
    FE-->>Mhs: Tampil card Materi (phase=materi)

    Note over Mhs,GR: ── FASE 2: Diskusi Pre-Assessment ──
    Mhs->>FE: Klik "Mulai Diskusi"
    FE->>API: POST /api/sessions/discussion/start
    API->>DB: INSERT sessions (type=diskusi1, status=open)
    DB-->>API: session_id
    API-->>FE: { session_id, status: open }
    FE-->>Mhs: Chat diskusi terbuka (AI #1 future)

    Mhs->>FE: Klik "Selesai Diskusi"
    FE->>API: POST /api/sessions/discussion/close
    API->>DB: UPDATE sessions SET status=closed
    API->>DB: INSERT sessions (type=soal, status=open)
    DB-->>API: soal_session_id
    API-->>FE: { soal_session_id, soal_ready: true }

    Note over Mhs,GR: ── FASE 3: Soal Essay ──
    FE->>API: GET /api/sessions/{soal_session_id}/soal
    API->>API: get_mock_soal(module_id)
    API-->>FE: { soal: [10 soal, 2 per field] }
    FE-->>Mhs: Tampil 10 soal essay

    Mhs->>FE: Isi semua jawaban
    Mhs->>FE: Klik "Submit"
    FE->>API: POST /api/sessions/{id}/submit { answers: [...] }
    API->>DB: INSERT submissions (10 rows)
    API->>DB: UPDATE sessions SET status=grading
    API-->>FE: { status: grading }

    Note over Mhs,GR: ── FASE 4: Grading (Mock) ──
    FE->>API: GET /api/scoring/result/{session_id}
    API->>GR: mock_grade_all_fields(module_id, session_id)
    GR-->>API: { konsep: 62, logis: 65, solving: 60, ... }
    API->>API: _build_flaw_data(firstTryScores)
    API-->>FE: { firstTryScores, flawData, sc_eligible: true }
    FE-->>Mhs: Tampil skor + blind spot analysis

    Note over Mhs,GR: ── FASE 5: Second Chance (opsional) ──
    Mhs->>FE: Klik "Mulai Second Chance"
    FE->>API: POST /api/scoring/second-chance/start { module_id }
    API->>API: Cek avg < 75 (eligible)
    API->>DB: INSERT sessions (type=second-chance, status=open)
    API-->>FE: { sc_session_id, fields_targeted: [...] }
    FE-->>Mhs: Tampil soal SC (field di bawah 75)

    Mhs->>FE: Submit jawaban SC
    FE->>API: POST /api/scoring/second-chance/{id}/submit
    API->>API: Hitung bonus: firstTry × 0.1 per field
    API->>DB: INSERT scores (score_type=second_chance)
    API->>DB: UPDATE sessions SET status=done
    API-->>FE: { secondChanceScores, bonus_per_field }
    FE-->>Mhs: Tampil Hasil Final (bestScores)
```

---

## 6. Sequence Diagram — Second Chance Detail

```mermaid
sequenceDiagram
    autonumber
    participant FE as Frontend
    participant API as FastAPI
    participant DB as SQLite

    FE->>API: POST /api/scoring/second-chance/start
    Note right of API: Validasi: avg firstTry < 75?

    alt avg >= 75 (tidak eligible)
        API-->>FE: 400 { detail: "Tidak eligible SC" }
        FE-->>FE: Tampil pesan tidak eligible
    else avg < 75 (eligible)
        API->>DB: INSERT sessions (type=second-chance)
        API->>API: Filter fields: firstTryScores[field] < 75
        API-->>FE: { sc_session_id, fields_targeted: [konsep, logis, solving] }

        FE-->>FE: Tampil soal hanya untuk fields_targeted

        FE->>API: POST /api/scoring/second-chance/{id}/submit
        Note right of API: Formula per field yang di-SC:<br/>bonus = firstTry × 0.5 × 0.2<br/>sc_score = min(100, firstTry + bonus)

        loop Setiap field yang di-SC
            API->>API: sc_score[field] = min(100, firstTry + bonus)
            API->>DB: INSERT scores (score_type=second_chance)
        end

        API->>DB: UPDATE sessions SET status=done
        API-->>FE: { firstTryScores, secondChanceScores, bonus_per_field }

        Note over FE: bestScores logic:<br/>SC field → ambil secondChanceScores<br/>Non-SC field → tetap firstTryScores
        FE-->>FE: Render Hasil Final dengan bestScores
    end
```

---

## 7. State Machine Diagram — Phase Progression

```mermaid
stateDiagram-v2
    [*] --> locked : Modul dibuat

    locked --> materi : Sistem buka materi\n(file dosen tersedia)

    materi --> diskusi1 : Sistem buka diskusi\n(jadwal pertemuan tiba)

    diskusi1 --> soal : Mahasiswa tutup diskusi\n(soal di-generate AI #2)

    soal --> graded : Mahasiswa submit +\nAI Grader selesai\n(mock: langsung)

    graded --> second_chance : Mahasiswa pilih SC\n(avg < 75)
    graded --> final : Nilai dikonfirmasi\n(avg >= 75 atau skip SC)

    second_chance --> final : SC selesai dinilai

    final --> [*] : Pertemuan selesai

    note right of locked
        phase = 'locked'
        Semua card hidden
    end note

    note right of soal
        Materi terkunci
        saat fase ini
    end note

    note right of graded
        flawData tersedia
        SC card muncul jika eligible
    end note

    note right of final
        Semua card collapsible
        bestScores ditampilkan
    end note
```
