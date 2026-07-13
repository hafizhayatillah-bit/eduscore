/* ============================================================
   api.js — Fetch wrapper untuk EduScore Mock API (FastAPI).

   Semua fungsi return Promise. Jika fetch gagal (jaringan / server mati),
   caller wajib .catch() dan fallback ke data lokal (MODULES dari data.js).

   Base URL bisa di-override via localStorage key "EDUSCORE_API_BASE"
   untuk development (e.g. port beda).

   Backend: python -m uvicorn backend.main:app --reload --port 8000
   Docs:    http://localhost:8000/docs
============================================================ */

'use strict';

// const API_BASE = (() => {
//   try {
//     return localStorage.getItem('EDUSCORE_API_BASE') || 'http://127.0.0.1:8000/api';
//   } catch {
//     return 'http://127.0.0.1:8000/api';
//   }
// })();

const API_BASE = (() => {
  try {
    return localStorage.getItem('EDUSCORE_API_BASE') || '';
    // '' = semua fetch gagal → fallback ke data.js otomatis
  } catch {
    return '';
  }
})();

/* ── Low-level helper ─────────────────────────────────────── */

async function _request(method, path, body = null, extraHeaders = {}) {
  const opts = {
    method,
    headers: { 'Content-Type': 'application/json', ...extraHeaders },
  };
  if (body !== null) opts.body = JSON.stringify(body);
  const res = await fetch(`${API_BASE}${path}`, opts);
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || `HTTP ${res.status}`);
  }
  return res.json();
}

/* ── Modules ──────────────────────────────────────────────── */

const Api = {
  /**
   * Semua pertemuan: skeleton MODULES + override DB (title, waktu, status).
   * Endpoint utama untuk load awal — menggantikan getModules() di App.js.
   */
  getPertemuan() {
    return _request('GET', '/pertemuan');
  },

  /**
   * Upsert metadata pertemuan oleh dosen.
   * @param {number} moduleId
   * @param {{ title?: string, waktu?: string, materi_path?: string, status?: string }} data
   * @param {string} [lecturerToken] — X-Lecturer-Token (opsional jika dev mode)
   */
  updatePertemuan(moduleId, data, lecturerToken) {
    const headers = lecturerToken ? { 'X-Lecturer-Token': lecturerToken } : {};
    return _request('POST', `/pertemuan/${moduleId}`, data, headers);
  },

  /** Semua modul — dipakai sebagai pengganti konstanta MODULES dari data.js */
  getModules() {
    return _request('GET', '/modules');
  },

  /** Detail satu modul: phase, firstTryScores, flawData */
  getModule(moduleId) {
    return _request('GET', `/modules/${moduleId}`);
  },

  /* ── Sessions ───────────────────────────────────────────── */

  /**
   * Buka sesi diskusi.
   * @param {number} moduleId
   * @param {'diskusi1'|'diskusi2'} type
   */
  startDiscussion(moduleId, type = 'diskusi1') {
    return _request('POST', '/sessions/discussion/start', {
      module_id: moduleId,
      type,
    });
  },

  /**
   * Tutup sesi diskusi. Jika diskusi1 → otomatis buat soal session.
   * @param {string} sessionId
   */
  closeDiscussion(sessionId) {
    return _request('POST', '/sessions/discussion/close', { session_id: sessionId });
  },

  /**
   * Ambil 10 soal untuk sesi soal aktif.
   * @param {string} sessionId — soal_session_id dari closeDiscussion()
   */
  getSoal(sessionId) {
    return _request('GET', `/sessions/${sessionId}/soal`);
  },

  /**
   * Poll status generate soal AI.
   * soal_status: IDLE | PROCESSING | SUCCESS | FAILED
   * @param {string} sessionId — soal_session_id
   */
  getSoalStatus(sessionId) {
    return _request('GET', `/sessions/${sessionId}/soal/status`);
  },

  /**
   * Submit semua jawaban sekaligus.
   * @param {string} sessionId
   * @param {Array<{soal_id:string, field_key:string, answer_text:string}>} answers
   */
  submitAnswers(sessionId, answers) {
    return _request('POST', `/sessions/${sessionId}/submit`, { answers });
  },

  /* ── Scoring ─────────────────────────────────────────────── */

  /**
   * Ambil hasil grading: firstTryScores, flawData, sc_eligible.
   * @param {string} sessionId
   */
  getResult(sessionId) {
    return _request('GET', `/scoring/result/${sessionId}`);
  },

  /**
   * Buka sesi Second Chance. Error jika avg >= 75.
   * @param {number} moduleId
   */
  startSecondChance(moduleId) {
    return _request('POST', '/scoring/second-chance/start', { module_id: moduleId });
  },

  /**
   * Poll status generate soal SC (AI #4 Flaw Tracker).
   * soal_status: IDLE | PROCESSING | SUCCESS | FAILED
   * @param {string} scSessionId — sc_session_id
   */
  getScSoalStatus(scSessionId) {
    return _request('GET', `/scoring/second-chance/${scSessionId}/soal/status`);
  },

  /**
   * Ambil soal SC yang sudah digenerate AI #4 (setelah soal_status SUCCESS).
   * @param {string} scSessionId — sc_session_id
   */
  getScSecondChanceSoal(scSessionId) {
    return _request('GET', `/scoring/second-chance/${scSessionId}/soal`);
  },

  /**
   * Submit jawaban Second Chance. Return secondChanceScores + bonus_per_field.
   * @param {string} scSessionId
   * @param {Array<{soal_id:string, field_key:string, answer_text:string}>} answers
   */
  submitSecondChance(scSessionId, answers) {
    return _request('POST', `/scoring/second-chance/${scSessionId}/submit`, { answers });
  },

  /* ── Chat ───────────────────────────────────────────────── */

  /**
   * Kirim pesan ke Discussion Agent (AI #1).
   * @param {string} sessionId — diskusi session id
   * @param {string} message
   */
  sendChat(sessionId, message) {
    return _request('POST', `/sessions/${sessionId}/chat`, { message });
  },

  /**
   * Ambil riwayat chat sebuah sesi.
   * @param {string} sessionId
   */
  getChatHistory(sessionId, { limit = 50, offset = 0 } = {}) {
    return _request('GET', `/sessions/${sessionId}/history?limit=${limit}&offset=${offset}`);
  },

  /* ── Materi ─────────────────────────────────────────────── */

  /**
   * Upload PDF materi untuk satu modul (multipart/form-data).
   * @param {number} moduleId
   * @param {File} file
   * @param {function} onProgress — called with 0..100
   */
  uploadPdf(moduleId, file, onProgress) {
    return new Promise((resolve, reject) => {
      const formData = new FormData();
      formData.append('file', file);
      const xhr = new XMLHttpRequest();
      xhr.open('POST', `${API_BASE}/ingest/${moduleId}`);
      if (onProgress) {
        xhr.upload.addEventListener('progress', e => {
          if (e.lengthComputable) onProgress(Math.round(e.loaded / e.total * 100));
        });
      }
      xhr.onload = () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(JSON.parse(xhr.responseText));
        } else {
          try { reject(new Error(JSON.parse(xhr.responseText).detail || `HTTP ${xhr.status}`)); }
          catch { reject(new Error(`HTTP ${xhr.status}`)); }
        }
      };
      xhr.onerror = () => reject(new Error('Network error'));
      xhr.send(formData);
    });
  },

  /**
   * Cek status ingestion: total_chunks, embedded, ready.
   * @param {number} moduleId
   */
  getChunksStatus(moduleId) {
    return _request('GET', `/ingest/${moduleId}/status`);
  },
};
