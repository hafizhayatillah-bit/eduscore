'use strict';
/* ============================================================
   DATA — All application data in one auditable place.
   To update content (modules, scores, insights), edit here only.
============================================================ */

const COURSE_INFO = {
  code:     'IF3024',
  name:     'Pemrograman Web',
  semester: 'Semester 2 / 2025\u20132026',
  sks:      3,
  lecturer: 'Dr. Ahmad Fauzi, M.Kom'
};

/*
  Module shape:
    type          : 'regular'
    phase         : 'locked' | 'materi' | 'diskusi1' | 'soal' | 'graded' | 'second-chance' | 'final'
    materiH1      : Boolean  — dosen aktifkan akses materi H-1 sebelum kelas (fitur future)
    firstTryScores: { konsep, logis, solving, inovasi, implementasi } | null
    secondChanceScores: same shape | null  — null jika belum diambil
    secondChanceTaken : Boolean

  Chart logic:
    - Line chart (semester)  : bestScore = secondChanceTaken ? secondChanceTotal : firstTryTotal
    - Bar chart (monthly)    : always firstTryTotal (performa nyata vs target)
    - Radar chart (harian)   : bestScores per field
*/

const MODULES = [
  {
    id: 1, type: 'regular', meeting: 'Pertemuan 1', title: null,
    status: 'in-progress', phase: 'materi', progress: 0, classAvg: null,
    materiH1: false,
    firstTryScores: null, secondChanceScores: null, secondChanceTaken: false,
    flawData: [], insights: [], tasks: []
  },
  {
    id: 2, type: 'regular', meeting: 'Pertemuan 2', title: null,
    status: 'in-progress', phase: 'materi', progress: 0, classAvg: null,
    materiH1: false,
    firstTryScores: null, secondChanceScores: null, secondChanceTaken: false,
    flawData: [], insights: [], tasks: []
  },
  {
    id: 3, type: 'regular', meeting: 'Pertemuan 3', title: null,
    status: 'in-progress', phase: 'materi', progress: 0, classAvg: null,
    materiH1: false,
    firstTryScores: null, secondChanceScores: null, secondChanceTaken: false,
    flawData: [], insights: [], tasks: []
  },
  {
    id: 4, type: 'regular', meeting: 'Pertemuan 4', title: null,
    status: 'in-progress', phase: 'materi', progress: 0, classAvg: null,
    materiH1: false,
    firstTryScores: null, secondChanceScores: null, secondChanceTaken: false,
    flawData: [], insights: [], tasks: []
  },
  {
    id: 5, type: 'regular', meeting: 'Pertemuan 5', title: null,
    status: 'in-progress', phase: 'materi', progress: 0, classAvg: null,
    materiH1: false,
    firstTryScores: null, secondChanceScores: null, secondChanceTaken: false,
    flawData: [], insights: [], tasks: []
  },
  {
    id: 6, type: 'regular', meeting: 'Pertemuan 6', title: null,
    status: 'in-progress', phase: 'materi', progress: 0, classAvg: null,
    materiH1: false,
    firstTryScores: null, secondChanceScores: null, secondChanceTaken: false,
    flawData: [], insights: [], tasks: []
  },
  {
    id: 7, type: 'regular', meeting: 'Pertemuan 7', title: null,
    status: 'in-progress', phase: 'materi', progress: 0, classAvg: null,
    materiH1: false,
    firstTryScores: null, secondChanceScores: null, secondChanceTaken: false,
    flawData: [], insights: [], tasks: []
  },
  {
    id: 9, type: 'regular', meeting: 'Pertemuan 8', title: null,
    status: 'in-progress', phase: 'materi', progress: 0, classAvg: null,
    materiH1: false,
    firstTryScores: null, secondChanceScores: null, secondChanceTaken: false,
    flawData: [], insights: [], tasks: []
  },
  {
    id: 10, type: 'regular', meeting: 'Pertemuan 9', title: null,
    status: 'in-progress', phase: 'materi', progress: 0, classAvg: null,
    materiH1: false,
    firstTryScores: null, secondChanceScores: null, secondChanceTaken: false,
    flawData: [], insights: [], tasks: []
  }
];

/*
  Helper — compute best scores per field (untuk radar & line chart).
  Digunakan oleh ChartsManager dan MeetingPanel.
  secondChanceTaken=true → pakai secondChanceScores per field jika ada,
  fallback ke firstTryScores untuk field yang tidak di-SC.
*/
function bestScores(m) {
  if (!m.firstTryScores) return null;
  if (!m.secondChanceTaken || !m.secondChanceScores) return m.firstTryScores;
  const result = {};
  Object.keys(m.firstTryScores).forEach(key => {
    const sc = m.secondChanceScores[key];
    result[key] = (sc !== null && sc !== undefined) ? sc : m.firstTryScores[key];
  });
  return result;
}

/*
  Helper — compute total score from a fieldScores object (avg of non-null values).
*/
function totalScore(scores) {
  if (!scores) return null;
  const vals = Object.values(scores).filter(v => v !== null);
  if (!vals.length) return null;
  return Math.round(vals.reduce((a, b) => a + b, 0) / vals.length);
}

const FIELDS = [
  { key: 'konsep',       label: 'Pemahaman Konsep', color: 'var(--accent-light)',  bg: 'var(--accent-subtle)'  },
  { key: 'logis',        label: 'Penalaran Logis',  color: 'var(--info)',          bg: 'var(--info-subtle)'    },
  { key: 'solving',      label: 'Problem Solving',  color: 'var(--success)',       bg: 'var(--success-subtle)' },
  { key: 'inovasi',      label: 'Inovasi',          color: 'var(--warning)',       bg: 'var(--warning-subtle)' },
  { key: 'implementasi', label: 'Implementasi',     color: 'var(--danger)',        bg: 'var(--danger-subtle)'  }
];

const SC_ITEMS = [];

const KPI_DATA = [
  { label: 'Nilai Rata-rata',      value: '82.4', unit: '/100', delta: '+3.2',   up: true, icon: 'star',  color: 'var(--accent)',  bg: 'var(--accent-subtle)'  },
  { label: 'Tingkat Penyelesaian', value: '68',   unit: '%',    delta: '+8%',    up: true, icon: 'check', color: 'var(--success)', bg: 'var(--success-subtle)' },
  { label: 'Peringkat Kelas',      value: '#7',   unit: '/32',  delta: 'Naik 2', up: true, icon: 'rank',  color: 'var(--info)',    bg: 'var(--info-subtle)'    }
];

// ── Chart data ──

// Line chart: best score per pertemuan (secondChance if taken, else firstTry; null = belum dinilai)
// Chart hanya menggunakan pertemuan reguler
const MEETING_PROGRESS = (() => {
  const regular = MODULES.filter(m => m.type === 'regular');
  return {
    labels: regular.map(m => m.meeting.replace('Pertemuan ', 'Ptm ')),
    // bestScore: secondChance total jika diambil, else firstTry total
    actual: regular.map(m => totalScore(bestScores(m))),
    // firstTryOnly: untuk referensi analitik (tidak diplot di chart ini)
    firstTry: regular.map(m => totalScore(m.firstTryScores)),
    target: regular.map(() => 75)  // ideal threshold
  };
})();

// Bar chart: first try only per pertemuan, grouped by month
// Series Aktual = firstTry (bukan secondChance) — menampilkan performa nyata vs target
const MONTHLY_PERF = {
  currentMonth: 'Mei',
  entries: [
    { meeting: 'Ptm 1', month: 'Feb', actual: totalScore(MODULES[0].firstTryScores), target: 75 },
    { meeting: 'Ptm 2', month: 'Feb', actual: totalScore(MODULES[1].firstTryScores), target: 75 },
    { meeting: 'Ptm 3', month: 'Mar', actual: totalScore(MODULES[2].firstTryScores), target: 75 },
    { meeting: 'Ptm 4', month: 'Mar', actual: null, target: 75 },
    { meeting: 'Ptm 5', month: 'Apr', actual: null, target: 75 },
    { meeting: 'Ptm 6', month: 'Apr', actual: null, target: 75 },
    { meeting: 'Ptm 7', month: 'Mei', actual: null, target: 75 }
  ]
};

// Radar chart: best scores per field across all graded regular meetings
// Uses bestScores() per meeting — secondChance per field if taken, else firstTry
const COMPETENCY_CHART = (() => {
  const graded = MODULES.filter(m => m.type === 'regular' && m.firstTryScores);
  const fieldAvg = FIELDS.map(f => {
    const vals = graded
      .map(m => (bestScores(m) || {})[f.key])
      .filter(v => v !== null && v !== undefined);
    return vals.length ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length) : null;
  });
  const lastGraded = graded[graded.length - 1];
  return {
    labels:      FIELDS.map(f => f.label),
    scores:      fieldAvg,
    lastMeeting: lastGraded ? lastGraded.meeting : '—'
  };
})();


