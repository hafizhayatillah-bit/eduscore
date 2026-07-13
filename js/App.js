'use strict';

/* ============================================================
   POLLING UTILITY
   Reusable factory — pakai cancelled-flag pattern.
   Return handle { cancel() } supaya caller bisa hentikan loop
   kapan saja (navigasi, upload ulang, dsb).

   Usage:
     const h = createPoller({
       tick: async () => {
         const done = await checkSomething();
         return done;   // return true → hentikan polling
       },
       interval: 3000,  // ms antar tick (default 3000)
       timeout:  300,   // max total detik   (default 300)
     });
     h.cancel();        // hentikan dari luar
============================================================ */
function createPoller({ tick, interval = 3000, timeout = 300 }) {
  let cancelled = false;
  (async () => {
    const deadline = Date.now() + timeout * 1000;
    while (!cancelled && Date.now() < deadline) {
      await new Promise(r => setTimeout(r, interval));
      if (cancelled) break;
      try {
        const done = await tick();
        if (done) break;
      } catch (_e) { /* keep polling on transient error */ }
    }
  })();
  return { cancel() { cancelled = true; } };
}

/** Active ingestion pollers keyed by moduleId. */
const _ingestionPollers = new Map();

/** Active grading result pollers keyed by moduleId. */
const _gradingPollers = new Map();

/** Active soal generation pollers keyed by moduleId. */
const _soalPollers = new Map();

/** Active second-chance soal pollers keyed by moduleId. */
const _scPollers = new Map();

/* ============================================================
   App — Root class. Bootstraps and wires all managers.

   Dependency graph:
     App
     ├── MeetingPanel(MODULES, FIELDS)
     ├── ChartsManager(MEETING_PROGRESS, MONTHLY_PERF, COMPETENCY_CHART)
     ├── WidgetsManager(KPI_DATA)
     └── UIManager(charts, widgets, MODULES, panel)
============================================================ */

class App {
  constructor() {
    this._modules = null;   // single source of truth — set in init()
    this.panel   = new MeetingPanel(MODULES, FIELDS);
    this.charts  = new ChartsManager(MODULES, FIELDS);
    this.widgets = new WidgetsManager(KPI_DATA);
    this.ui      = new UIManager(this.charts, this.widgets, MODULES, this.panel);
  }

  /** Seed modul dari API; fallback ke MODULES dari data.js jika API tidak tersedia. */
  async _loadModules() {
    try {
      const data = await Api.getPertemuan();
      // data.modules berisi array modul dari backend (skeleton + DB overrides)
      if (Array.isArray(data.modules) && data.modules.length > 0) {
        return data.modules;
      }
    } catch (_e) {
      // Backend tidak jalan — gunakan data lokal, tidak perlu warning di console produksi
    }
    return MODULES;
  }

  /**
   * Re-fetch satu modul dari API, update in-place di this._modules,
   * lalu re-render nav + panel. Fallback: local mutation yang sudah dilakukan
   * caller tetap terjaga (tidak di-revert) jika API gagal.
   */
  async refreshModule(moduleId) {
    try {
      const fresh = await Api.getModule(moduleId);
      const idx   = this._modules.findIndex(m => m.id === moduleId);
      if (idx !== -1) this._modules[idx] = fresh;
    } catch (_e) {
      // API tidak tersedia — local mutation dari caller sudah cukup
    }
    this.ui.renderMeetingNav(this._modules);
    this.ui.selectMeeting(moduleId);
  }

  async init() {
    const modules = await this._loadModules();

    // Sync global MODULES array in-place so any direct MODULES read stays fresh.
    // Safe with const — we mutate the array, not the binding.
    // Guard: skip if _loadModules() fell back to returning MODULES itself.
    if (modules !== MODULES) {
      MODULES.splice(0, MODULES.length, ...modules);
    }

    // Single source of truth — panel & ui memegang referensi ke array yang sama
    this._modules        = modules;
    this.panel._modules  = modules;
    this.ui._modules     = modules;
    this.charts._modules = modules;

    // Build sidebar meeting list
    this.ui.renderMeetingNav(modules);

    // Statistics panel KPI cards
    this.widgets.renderKPI(modules);

    // Seed semester info from COURSE_INFO
    const semBtn = document.getElementById('btn-sem');
    if (semBtn) semBtn.textContent = COURSE_INFO.semester;
    const sidebarSem = document.getElementById('sidebar-semester');
    if (sidebarSem) sidebarSem.textContent = `${COURSE_INFO.semester} \u00b7 ${COURSE_INFO.sks} SKS`;

    // Select the in-progress meeting by default (renders flow, sets header, right panel)
    const active = modules.find(m => m.status === 'in-progress') || modules[0];
    if (active) this.ui.selectMeeting(active.id);
  }
}

/* ============================================================
   BOOTSTRAP
============================================================ */

/** Apply .dosen-only / .mahasiswa-only visibility for current role.
 * Called at boot and after every dynamic re-render (selectMeeting).
 */
function _applyRoleVisibility() {
  if (RoleManager.isDosen()) {
    document.querySelectorAll('.mahasiswa-only').forEach(el => el.style.display = 'none');
    document.querySelectorAll('.dosen-only').forEach(el => el.style.display = '');
  } else {
    document.querySelectorAll('.dosen-only').forEach(el => el.style.display = 'none');
    document.querySelectorAll('.mahasiswa-only').forEach(el => el.style.display = '');
  }
}

/**
 * bootApp — gating entry point.
 * Shows login screen if no role chosen; otherwise launches the app.
 * Safe to call multiple times (re-initialises role visibility on role switch).
 */
function bootApp() {
  const role = RoleManager.get();

  if (!role) {
    document.getElementById('login-screen').style.display = 'flex';
    document.getElementById('app-shell').style.display = 'none';
    document.getElementById('role-switcher').style.display = 'none';
    return;
  }

  document.getElementById('login-screen').style.display = 'none';
  document.getElementById('app-shell').style.display = '';

  // Update role badge
  document.getElementById('role-label').textContent =
    RoleManager.isDosen() ? '\ud83c\udf93 Mode Dosen' : '\ud83d\udcda Mode Mahasiswa';
  document.getElementById('role-switcher').style.display = 'flex';

  // Apply role visibility for static elements immediately
  _applyRoleVisibility();

  // Only initialise the app once
  if (!app) {
    app = new App();
    app.init()
      .then(_applyRoleVisibility)   // re-apply after dynamic content is rendered
      .catch(console.error);

    // Close chat panel on Escape
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape') closeChatModal();
    });

    // Resize handle — drag left edge to resize chat panel width
    _initChatResize();
  }
}

function switchRole() {
  RoleManager.clear();
  document.getElementById('login-screen').style.display = 'flex';
  document.getElementById('app-shell').style.display = 'none';
  document.getElementById('role-switcher').style.display = 'none';
}

let app;
document.addEventListener('DOMContentLoaded', bootApp);

/* ============================================================
   GLOBAL EVENT DELEGATES
   Thin wrappers so HTML onclick attributes delegate into app.
============================================================ */
function selectMeeting(id) {
  // Cancel pollers untuk modul lain yang sedang ditinggalkan
  _ingestionPollers.forEach((poller, mid) => {
    if (mid !== id) { poller.cancel(); _ingestionPollers.delete(mid); }
  });
  _gradingPollers.forEach((poller, mid) => {
    if (mid !== id) { poller.cancel(); _gradingPollers.delete(mid); }
  });
  _soalPollers.forEach((poller, mid) => {
    if (mid !== id) { poller.cancel(); _soalPollers.delete(mid); }
  });
  _scPollers.forEach((poller, mid) => {
    if (mid !== id) { poller.cancel(); _scPollers.delete(mid); }
  });
  app.ui.selectMeeting(id);
  _applyRoleVisibility(); // re-apply after meeting panel re-renders
}
function meetingKey(e, id)           { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); selectMeeting(id); } }
function switchTab(name)             { app.ui.switchTab(name); }
function switchMainTab(name)         { app.ui.switchMainTab(name); }
function keyNav(e, el)               { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); el.click(); } }
function saveNote()                  { app.widgets.saveNote(); }
function autoSaveNote()              { app.widgets.autoSaveNote(); }
function changePeriod(btn, p)        { app.ui.changePeriod(btn, p); }

function _renderScForm(scSessionId, moduleId, fields, soalMap = {}) {
  const ctaRow = document.querySelector('.sc-cta-row');
  if (!ctaRow) return

    const fieldInputs = fields.map(f => {
    const soalText = soalMap[f.field_key] || null;
    const soalBlock = soalText
      ? `<div style="margin-bottom:8px;padding:10px 12px;
                    background:var(--bg-overlay);border-left:3px solid var(--accent-primary,#6366f1);
                    border-radius:0 6px 6px 0;font-size:13px;line-height:1.55;
                    color:var(--text-primary)">
           <span style="display:block;font-size:11px;font-weight:600;letter-spacing:.04em;
                        color:var(--text-tertiary);text-transform:uppercase;margin-bottom:4px">Soal</span>
           ${_escHtml(soalText)}
         </div>`
      : '';
    return `
      <div style="margin-bottom:12px">
        <div style="font-size:13px;font-weight:500;color:var(--text-primary);margin-bottom:5px">
          ${_escHtml(f.field)}
          <span style="font-weight:400;color:var(--text-tertiary);margin-left:4px">— skor kamu: ${f.score} / ${f.ideal}</span>
        </div>
        ${soalBlock}
        <textarea class="soal-answer-input" data-field-key="${f.field_key}"
          placeholder="Jelaskan pemahamanmu tentang ${_escHtml(f.field)}…"
          style="width:100%;min-height:80px;resize:vertical;padding:8px 10px;
                 border-radius:8px;border:1px solid var(--border-subtle);
                 background:var(--bg-overlay);color:var(--text-primary);
                 font:inherit;font-size:13px;line-height:1.5;box-sizing:border-box"
        ></textarea>
      </div>`;
  }).join('');

  // outerHTML replaces the sc-cta-row element entirely with the form
  ctaRow.outerHTML = `
    <div class="sc-form" id="sc-form-${scSessionId}">
      ${fieldInputs}
      <div class="soal-submit-row" id="sc-submit-row-${scSessionId}">
        <span class="soal-submit-hint">Jawab semua field lalu kumpulkan</span>
        <button class="soal-submit-btn" onclick="submitScForm('${scSessionId}',${moduleId})">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>
          Kumpulkan Second Chance
        </button>
      </div>
    </div>`;
}

function _renderScLoading(ctaRow, message) {
  if (!ctaRow) return;
  ctaRow.innerHTML = `<div class="materi-status-row">
    <div class="soal-spinner"></div>
    <span>${_escHtml(message)}</span>
  </div>`;
}

function _renderScError(ctaRow, message) {
  if (!ctaRow) return;
  ctaRow.innerHTML = `<div class="materi-status-row materi-status-err">
    <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
    <span>${_escHtml(message)}</span>
  </div>`;
}

function _pollScSoal(moduleId, scSessionId) {
  // Timeout: after 300s poller stops; after 301s show graceful message if still loading
  let _timeoutId = setTimeout(() => {
    _scPollers.delete(moduleId);
    const ctaRow = document.querySelector('.sc-cta-row');
    if (ctaRow && ctaRow.querySelector('.soal-spinner')) {
      _renderScError(ctaRow, 'Soal SC sedang disiapkan, refresh halaman untuk cek ulang.');
    }
  }, 301 * 1000);

  const _poller = createPoller({
    interval: 3000,
    timeout:  300,
    tick: async () => {
      const statusData = await Api.getScSoalStatus(scSessionId);
      const status = statusData?.soal_status;

      if (status === 'SUCCESS') {
        clearTimeout(_timeoutId);
        _scPollers.delete(moduleId);
        const fields = JSON.parse(localStorage.getItem(`eduscore_sc_fields_${moduleId}`) || '[]');
        let soalMap = {};
        try {
          const soalData = await Api.getScSecondChanceSoal(scSessionId);
          (soalData?.soal ?? []).forEach(q => {
            // Gunakan soal pertama per field_key sebagai pertanyaan utama
            if (q.field_key && q.content && !soalMap[q.field_key]) {
              soalMap[q.field_key] = q.content;
            }
          });
        } catch (_e) { /* fallback: soalMap tetap {} → placeholder generik */ }
        _renderScForm(scSessionId, moduleId, fields, soalMap);
        return true;
      }

      if (status === 'FAILED') {
        clearTimeout(_timeoutId);
        _scPollers.delete(moduleId);
        const ctaRow = document.querySelector('.sc-cta-row');
        _renderScError(ctaRow, 'Gagal menyiapkan soal Second Chance. Silakan coba lagi.');
        return true;
      }

      return false;
    },
  });

  return {
    cancel() {
      _poller.cancel();
      clearTimeout(_timeoutId);
    },
  };
}

async function takeSecondChance(moduleId) {
  const ctaRow = document.querySelector('.sc-cta-row');
  if (ctaRow) _renderScLoading(ctaRow, 'Membuka sesi Second Chance…');

  try {
    // 1. Tembak backend untuk membuat/mengambil sesi SC
    const data        = await Api.startSecondChance(moduleId);
    const scSessionId = data.sc_session_id;
    const fields      = data.fields_targeted || [];

    // 2. Simpan status ke state lokal
    localStorage.setItem(`eduscore_sc_sid_${moduleId}`, scSessionId);
    localStorage.setItem(`eduscore_sc_fields_${moduleId}`, JSON.stringify(fields));

    // 3. Update loading message dan mulai polling soal SC
    const loadingRow = document.querySelector('.sc-cta-row');
    if (loadingRow) _renderScLoading(loadingRow, 'Menyiapkan soal Second Chance…');
    _scPollers.get(moduleId)?.cancel();
    _scPollers.set(moduleId, _pollScSoal(moduleId, scSessionId));

  } catch (e) {
    _renderScError(ctaRow, `Gagal membuka Second Chance: ${e.message}`);
  }
}

async function submitScForm(scSessionId, moduleId) {
  const form = document.getElementById(`sc-form-${scSessionId}`);
  if (!form) return;

  const inputs  = form.querySelectorAll('.soal-answer-input');
  const answers = Array.from(inputs).map(ta => ({
    soal_id:     ta.dataset.fieldKey,
    field_key:   ta.dataset.fieldKey,
    answer_text: ta.value.trim() || '(tidak dijawab)',
  }));

  const submitRow = document.getElementById(`sc-submit-row-${scSessionId}`);
  if (submitRow) submitRow.innerHTML = `<div class="materi-status-row">
    <div class="soal-spinner"></div>
    <span>Menghitung bonus nilai…</span>
  </div>`;

  try {
    // SC submit adalah sinkronus — backend langsung hitung bonus & return, tanpa polling
    const result = await Api.submitSecondChance(scSessionId, answers);

    // Direct injection ke app._modules (sama seperti pola grading)
    const mod = app?._modules?.find(m => m.id === moduleId);
    if (mod) {
      mod.phase              = 'final';
      mod.secondChanceTaken  = true;
      mod.secondChanceScores = result.secondChanceScores ?? mod.secondChanceScores;
    }
    if (app?.ui) {
      app.ui.renderMeetingNav(app._modules);
      app.ui.selectMeeting(moduleId);
    }
  } catch (e) {
    if (submitRow) submitRow.innerHTML = `<div class="materi-status-row materi-status-err">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
      Gagal mengumpulkan: ${_escHtml(e.message)}
    </div>`;
  }
}
/* ============================================================
   MATERI UPLOAD — PDF ingestion
============================================================ */

function handleMateriDrop(event, moduleId) {
  event.preventDefault();
  const zone = document.getElementById(`materi-upload-zone-${moduleId}`);
  if (zone) zone.classList.remove('drag-over');
  const file = event.dataTransfer?.files?.[0];
  if (file) uploadMateri(moduleId, file);
}

async function uploadMateri(moduleId, file) {
  if (!file || !file.name.toLowerCase().endsWith('.pdf')) {
    alert('Hanya file PDF yang diterima.');
    return;
  }

  const zone   = document.getElementById(`materi-upload-zone-${moduleId}`);
  const status = document.getElementById(`materi-upload-status-${moduleId}`);
  if (!zone || !status) return;

  zone.style.display   = 'none';
  status.style.display = 'block';

  function setStatus(html) { status.innerHTML = html; }

  setStatus(`<div class="materi-status-row">
    <div class="soal-spinner"></div>
    <span>Mengupload <strong>${_escHtml(file.name)}</strong>…</span>
    <span class="materi-progress-pct" id="materi-pct-${moduleId}">0%</span>
  </div>`);

  try {
    await Api.uploadPdf(moduleId, file, pct => {
      const el = document.getElementById(`materi-pct-${moduleId}`);
      if (el) el.textContent = `${pct}%`;
    });

    // Mutate in-memory object so re-render shows "already uploaded" without re-fetch
    const _meeting = app._modules?.find(m => m.id === moduleId);
    if (_meeting) _meeting.materi_path = `uploads/materi/${moduleId}/materi.pdf`;

    setStatus(`<div class="materi-status-row materi-status-ok">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>
      Upload selesai — AI sedang memproses materi (embedding)…
      <span class="materi-progress-pct" id="materi-embed-pct-${moduleId}"></span>
    </div>`);

    // Poll ingestion status — cancel poller lama untuk modul ini jika ada
    _ingestionPollers.get(moduleId)?.cancel();
    _ingestionPollers.set(moduleId, _pollIngestion(moduleId));

  } catch (e) {
    setStatus(`<div class="materi-status-row materi-status-err">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
      Gagal upload: ${_escHtml(e.message)}
      <button style="margin-left:8px;font:inherit;font-size:11px;padding:3px 10px;border-radius:6px;background:var(--bg-overlay);border:1px solid var(--border-subtle);color:var(--text-secondary);cursor:pointer"
              onclick="document.getElementById('materi-upload-zone-${moduleId}').style.display='';this.parentElement.parentElement.style.display='none'">
        Coba Lagi
      </button>
    </div>`);
  }
}

function _pollIngestion(moduleId) {
  return createPoller({
    interval: 3000,
    timeout:  300,
    tick: async () => {
      const d   = await Api.getChunksStatus(moduleId);
      const pct = document.getElementById(`materi-embed-pct-${moduleId}`);
      if (pct) pct.textContent = `${d.embedded}/${d.total_chunks} chunk`;
      if (d.ready) {
        const status = document.getElementById(`materi-upload-status-${moduleId}`);
        if (status) status.innerHTML = `<div class="materi-status-row materi-status-ok">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>
          Materi siap — <strong>${d.embedded} chunk</strong> berhasil di-embed ke vector DB.
          Kamu bisa memulai diskusi sekarang.
        </div>`;
        _ingestionPollers.delete(moduleId);
        return true;   // done — hentikan loop
      }
      return false;    // belum selesai — lanjut polling
    },
  });
}

function _pollSoalGeneration(moduleId, soalSid) {
  // Timeout: after 300s poller stops; after 301s show graceful message if still spinning
  let _timeoutId = setTimeout(() => {
    _soalPollers.delete(moduleId);
    const container = document.getElementById('soal-form-area');
    if (container && container.querySelector('.soal-spinner')) {
      container.innerHTML = `<div class="soal-loading soal-loading--error">
        <span>Generate soal memakan waktu lebih lama dari biasanya. Refresh halaman untuk cek ulang.</span>
      </div>`;
    }
  }, 301 * 1000);

  const _poller = createPoller({
    interval: 3000,
    timeout:  300,
    tick: async () => {
      const d = await Api.getSoalStatus(soalSid);
      if (d.soal_status === 'SUCCESS' || d.soal_status === 'FAILED') {
        clearTimeout(_timeoutId);
        _soalPollers.delete(moduleId);
        if (app?.panel) await app.panel.loadSoalForm(moduleId, soalSid);
        return true;   // done — hentikan loop
      }
      const container = document.getElementById('soal-form-area');
      if (container) {
        container.innerHTML = `<div class="soal-loading">
          <div class="soal-spinner"></div>
          <span>AI sedang menyiapkan 10 soal…</span>
        </div>`;
      }
      return false;   // belum selesai — lanjut polling
    },
  });

  return {
    cancel() {
      _poller.cancel();
      clearTimeout(_timeoutId);
    },
  };
}

function _escHtml(str) {
  return String(str).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}


function _initChatResize() {
  const handle  = document.getElementById('chat-resize-handle');
  const overlay = document.getElementById('chat-modal');
  if (!handle || !overlay) return;

  const MIN_W = 260;
  const MAX_W = () => Math.floor(window.innerWidth * 0.5);
  const STOR  = 'eduscore_chat_w';

  // Restore saved width
  const saved = parseInt(localStorage.getItem(STOR), 10);
  if (saved && saved >= MIN_W && saved <= MAX_W()) {
    overlay.style.setProperty('--chat-w', `${saved}px`);
  }

  let startX, startW;

  handle.addEventListener('mousedown', e => {
    e.preventDefault();
    startX = e.clientX;
    startW = overlay.offsetWidth;
    handle.classList.add('dragging');
    document.body.style.cursor     = 'ew-resize';
    document.body.style.userSelect = 'none';

    function onMove(ev) {
      const delta = startX - ev.clientX;          // dragging left = wider
      const newW  = Math.min(MAX_W(), Math.max(MIN_W, startW + delta));
      overlay.style.setProperty('--chat-w', `${newW}px`);
    }
    function onUp() {
      handle.classList.remove('dragging');
      document.body.style.cursor     = '';
      document.body.style.userSelect = '';
      localStorage.setItem(STOR, overlay.offsetWidth);
      document.removeEventListener('mousemove', onMove);
      document.removeEventListener('mouseup',   onUp);
    }
    document.addEventListener('mousemove', onMove);
    document.addEventListener('mouseup',   onUp);
  });

  // Touch support
  handle.addEventListener('touchstart', e => {
    startX = e.touches[0].clientX;
    startW = overlay.offsetWidth;
    handle.classList.add('dragging');

    function onMove(ev) {
      const delta = startX - ev.touches[0].clientX;
      const newW  = Math.min(MAX_W(), Math.max(MIN_W, startW + delta));
      overlay.style.setProperty('--chat-w', `${newW}px`);
    }
    function onEnd() {
      handle.classList.remove('dragging');
      localStorage.setItem(STOR, overlay.offsetWidth);
      document.removeEventListener('touchmove', onMove);
      document.removeEventListener('touchend',  onEnd);
    }
    document.addEventListener('touchmove', onMove, { passive: true });
    document.addEventListener('touchend',  onEnd);
  }, { passive: true });
}



async function submitSoalForm(soalSessionId) {
  if (_soal.submitting) return;   // cegah double-submit
  _soal.submitting = true;

  const form = document.getElementById(`soal-form-${soalSessionId}`);
  if (!form) { _soal.submitting = false; return; }

  const inputs  = form.querySelectorAll('.soal-answer-input');
  const answers = Array.from(inputs).map(ta => ({
    soal_id:     ta.dataset.soalId,
    field_key:   ta.dataset.fieldKey,
    answer_text: ta.value.trim() || '(tidak dijawab)',
  }));

  const btn       = document.querySelector('.soal-submit-btn');
  const submitRow = btn?.closest('.soal-submit-row');
  if (btn) { btn.disabled = true; btn.textContent = 'Mengumpulkan…'; }

  try {
    await Api.submitAnswers(soalSessionId, answers);

    const moduleId = _soal.moduleId;
    if (moduleId) localStorage.setItem(`eduscore_soal_sid_${moduleId}`, soalSessionId);

    // Tampilkan status grading — backend AI grader berjalan di background
    if (submitRow) {
      submitRow.innerHTML = `<div class="materi-status-row">
        <div class="soal-spinner"></div>
        <span>AI sedang menilai jawaban — mohon tunggu…</span>
      </div>`;
    }

    // Cancel poller lama jika ada, lalu mulai polling hasil grading
    _gradingPollers.get(moduleId)?.cancel();
    const poller = createPoller({
      interval: 4000,
      timeout:  300,
      tick: async () => {
        const result = await Api.getResult(soalSessionId);

        if (result.status === 'grading') return false;  // belum selesai

        // Grading selesai — apply hasil ke source of truth
        _gradingPollers.delete(moduleId);

        if (result.status === 'error') {
          const row = document.querySelector('.soal-submit-row');
          if (row) row.innerHTML = `<div class="materi-status-row materi-status-err">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
            Penilaian gagal. Muat ulang halaman dan coba lagi.
          </div>`;
          return true;
        }

        // status === 'done' — tulis langsung ke app._modules (bukan via
        // refreshModule karena GET /modules/{id} adalah static mock tanpa scores)
        const mod = app?._modules?.find(m => m.id === moduleId);
        if (mod) {
          mod.phase          = 'graded';
          mod.firstTryScores = result.firstTryScores ?? mod.firstTryScores;
          mod.flawData       = result.flawData       ?? mod.flawData;
          mod.sc_eligible    = result.sc_eligible    ?? mod.sc_eligible;
        }
        if (app?.ui) {
          app.ui.renderMeetingNav(app._modules);
          app.ui.selectMeeting(moduleId);
        }
        return true;  // hentikan polling
      },
    });
    _gradingPollers.set(moduleId, poller);

  } catch (e) {
    if (btn) { btn.disabled = false; btn.textContent = 'Kumpulkan Jawaban'; }
    // Inline error — tidak pakai alert() blocking; reuse kelas .materi-status-err
    const errId  = `soal-err-${soalSessionId}`;
    const target = submitRow || form;
    document.getElementById(errId)?.remove();
    if (target) {
      const errEl = document.createElement('div');
      errEl.id        = errId;
      errEl.className = 'materi-status-row materi-status-err';
      errEl.style.cssText = 'margin-top:6px';
      errEl.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
        Gagal mengumpulkan: ${_escHtml(e.message)}`;
      target.insertAdjacentElement('afterend', errEl);
      setTimeout(() => errEl.remove(), 6000);
    }
  } finally {
    _soal.submitting = false;  // selalu di-clear — retry bisa jalan setelah error
  }
}

function toggleFlowCard(cardEl)      { cardEl.classList.toggle('is-open'); }

/* ============================================================
   CHAT MODAL — Discussion Agent (AI #1)
============================================================ */

/** State for current soal session */
const _soal = {
  moduleId:   null,
  sessionId:  null,   // soal_session_id
  submitting: false,  // guard: cegah double-submit
};

/** State for current chat session */
const _chat = {
  sessionId:  null,   // diskusi session id
  moduleId:   null,
  moduleTitle: null,
  type:       null,   // 'diskusi1' | 'diskusi2'
  sending:    false,
  starting:   false,  // guard: cegah double-click saat API startDiscussion berjalan
  finishing:  false,  // guard: cegah double-click saat API closeDiscussion berjalan
  messages:   [],     // persisted across open/close
};

/** Open chat panel for a meeting */
async function startDiscussion(moduleId, type) {
  if (_chat.starting) return;  // cegah double-click saat API call sedang berjalan
  const module = app?.ui?._modules?.find(m => m.id === moduleId);
  const title  = module?.title || `Modul ${moduleId}`;

  // If reopening the SAME session — just slide panel open, restore messages
  const isSameSession = _chat.sessionId && _chat.moduleId === moduleId && _chat.type === type;

  _chat.moduleId    = moduleId;
  _chat.moduleTitle = title;
  _chat.type        = type;
  _chat.sending     = false;
  if (!isSameSession) {
    _chat.sessionId = null;
    _chat.messages  = [];
  }

  // Update header
  document.getElementById('chat-modal-title').textContent =
    type === 'diskusi2'         ? 'Diskusi Remedial'
    : type.includes('-review')  ? 'Review Diskusi'
    : 'Diskusi Pre-Assessment';
  document.getElementById('chat-modal-sub').textContent = title;

  // Restore or reset messages
  const msgsEl = document.getElementById('chat-messages');
  if (isSameSession && _chat.messages.length) {
    msgsEl.innerHTML = '';
    _chat.messages.forEach(m => _renderChatBubble(m.role, m.content));
  } else {
    msgsEl.innerHTML = `
      <div class="chat-welcome">
        <svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" style="color:var(--accent-light)"><path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/></svg>
        <p>Selamat datang di sesi diskusi!</p>
        <p class="chat-welcome-sub">Bagikan pemikiranmu tentang <strong>${_escapeHtml(title)}</strong>. Buka tab Catatan untuk mencatat sambil diskusi.</p>
      </div>`;
  }

  document.getElementById('chat-input').value    = '';
  document.getElementById('chat-input').disabled  = false;  // reset dari state review sebelumnya
  document.getElementById('chat-send-btn').disabled = false;
  document.getElementById('chat-finish-btn').disabled = false;
  document.getElementById('chat-finish-btn').innerHTML = `
    <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>
    ${type === 'diskusi2' ? 'Selesai Diskusi Remedial' : 'Selesai Diskusi &amp; Generate Soal'}`;
  _setChatTyping(false);
  switchChatTab('chat');

  // Sync notepad with current meeting's localStorage note
  _syncChatNote(moduleId);

  _openChatModal();

  if (!isSameSession) {
    if (type.includes('-review')) {
      // Review mode: buka riwayat diskusi sebelumnya — JANGAN start session baru
      // karena backend hanya menerima 'diskusi1'/'diskusi2', bukan tipe '-review'.
      const baseType  = type.replace('-review', '');
      const storedSid = localStorage.getItem(`eduscore_${baseType}_sid_${moduleId}`);
      if (storedSid) {
        await _loadChatHistory(storedSid);
      } else {
        const msgsElR = document.getElementById('chat-messages');
        if (msgsElR) msgsElR.innerHTML = `<div class="chat-welcome">
          <p style="color:var(--text-tertiary);font-size:13px">Riwayat diskusi tidak tersedia (sesi sebelumnya tidak ditemukan).</p>
        </div>`;
      }
      // Read-only UI — tidak bisa kirim pesan baru atau tutup sesi
      document.getElementById('chat-input').disabled    = true;
      document.getElementById('chat-send-btn').disabled = true;
      document.getElementById('chat-finish-btn').innerHTML = `
        <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
        Tutup`;
      // _chat.sessionId tetap null — klik Tutup hanya menutup modal (finishDiscussion early-return)
    } else {
      _chat.starting = true;
      document.querySelectorAll('.disc-cta').forEach(b => { b.disabled = true; });
      try {
        const { session_id } = await Api.startDiscussion(moduleId, type);
        _chat.sessionId = session_id;
        // Simpan session ID agar review ke depan bisa memuat riwayat
        if (session_id) localStorage.setItem(`eduscore_${type}_sid_${moduleId}`, session_id);
      } catch (e) {
        console.warn('[Chat] startDiscussion failed (offline mode):', e.message);
      } finally {
        _chat.starting = false;
        document.querySelectorAll('.disc-cta').forEach(b => { b.disabled = false; });
      }
    }
  }
}

function _openChatModal() {
  const el = document.getElementById('chat-modal');
  el.classList.add('is-open');
  el.setAttribute('aria-hidden', 'false');
  setTimeout(() => document.getElementById('chat-input').focus(), 200);
}

function closeChatModal() {
  const el = document.getElementById('chat-modal');
  el.classList.remove('is-open');
  el.setAttribute('aria-hidden', 'true');
}

function switchChatTab(tab) {
  document.querySelectorAll('.chat-tab').forEach(btn => {
    const isActive = btn.id === `chat-tab-${tab}`;
    btn.classList.toggle('active', isActive);
    btn.setAttribute('aria-selected', String(isActive));
  });
  document.querySelectorAll('.chat-pane').forEach(pane => {
    pane.classList.toggle('active', pane.id === `chat-pane-${tab}`);
  });
  if (tab === 'note') _syncChatNote(_chat.moduleId);
  if (tab === 'chat') {
    setTimeout(() => {
      const msgs = document.getElementById('chat-messages');
      if (msgs) msgs.scrollTop = msgs.scrollHeight;
    }, 50);
  }
}

/** Sync chat-panel notepad with the same localStorage key as the main notepad */
function _syncChatNote(moduleId) {
  const ta  = document.getElementById('chat-note-input');
  if (!ta || !moduleId) return;
  const key = `es_note_${moduleId}`;
  ta.value  = localStorage.getItem(key) || '';
}

let _chatNoteSaveTimer = null;
function chatNoteInput() {
  const ta  = document.getElementById('chat-note-input');
  const btn = document.getElementById('chat-note-save-btn');
  if (!ta || !_chat.moduleId) return;
  // Auto-save to same localStorage key as main notepad
  clearTimeout(_chatNoteSaveTimer);
  _chatNoteSaveTimer = setTimeout(() => {
    localStorage.setItem(`es_note_${_chat.moduleId}`, ta.value);
    // Sync to main notepad if visible
    const mainNote = document.getElementById('notepad');
    if (mainNote) mainNote.value = ta.value;
  }, 600);
}

function chatNoteSave() {
  const ta  = document.getElementById('chat-note-input');
  const btn = document.getElementById('chat-note-save-btn');
  if (!ta || !_chat.moduleId) return;
  localStorage.setItem(`es_note_${_chat.moduleId}`, ta.value);
  const mainNote = document.getElementById('notepad');
  if (mainNote) mainNote.value = ta.value;
  if (btn) { btn.textContent = 'Tersimpan ✓'; setTimeout(() => { btn.innerHTML = `<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" style="display:inline;vertical-align:middle"><path d="M19 21H5a2 2 0 01-2-2V5a2 2 0 012-2h11l5 5v11a2 2 0 01-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/></svg> Simpan`; }, 1500); }
}

async function _loadChatHistory(sessionId) {
  // TODO [TECH DEBT]: Saat ini hanya memuat 50 pesan pertama (default limit API).
  // Jika sesi diskusi panjang (>50 pesan), pesan ke-51 dst tidak akan pernah tampil.
  // Fix yang diperlukan:
  //   1. Deteksi scroll ke atas di #chat-messages (IntersectionObserver / scroll event)
  //   2. Saat user scroll ke paling atas dan data.total > data.offset + data.limit,
  //      panggil Api.getChatHistory(sessionId, { limit: 50, offset: currentOffset + 50 })
  //   3. Prepend pesan lama ke DOM (jangan append)
  // Ref: data.total + data.offset + data.limit tersedia di response API.
  try {
    const data = await Api.getChatHistory(sessionId);
    const messages = data.messages || [];
    if (messages.length === 0) return;
    const msgsEl = document.getElementById('chat-messages');
    msgsEl.innerHTML = '';
    messages.forEach(m => _appendChatMessage(m.role, m.content));
  } catch (_e) { /* ignore */ }
}

function _appendChatMessage(role, content) {
  _chat.messages.push({ role, content });
  _renderChatBubble(role, content);
}

function _renderChatBubble(role, content) {
  const msgsEl = document.getElementById('chat-messages');
  const welcome = msgsEl.querySelector('.chat-welcome');
  if (welcome) welcome.remove();

  const isUser   = role === 'user';
  const initials = isUser ? 'BS' : 'AI';
  const div = document.createElement('div');
  div.className = `chat-msg ${isUser ? 'user' : 'ai'}`;
  div.innerHTML = `
    <div class="chat-avatar">${initials}</div>
    <div class="chat-bubble${isUser ? '' : ' md-body'}">${isUser ? _escapeHtml(content) : marked.parse(content)}</div>`;
  msgsEl.appendChild(div);
  msgsEl.scrollTop = msgsEl.scrollHeight;
}

function _escapeHtml(str) {
  return str.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

function _setChatTyping(visible) {
  const el = document.getElementById('chat-typing');
  el.classList.toggle('is-visible', visible);
  el.setAttribute('aria-hidden', String(!visible));
}

/** Called on Enter (without Shift) in chat textarea */
function chatInputKey(e) {
  if (e.key === 'Enter' && !e.shiftKey) {
    e.preventDefault();
    sendChatMessage();
  }
}

/** Auto-grow textarea */
function autoResizeChat(el) {
  el.style.height = 'auto';
  el.style.height = `${Math.min(el.scrollHeight, 120)}px`;
}

async function sendChatMessage() {
  if (_chat.sending) return;
  const input = document.getElementById('chat-input');
  const msg   = input.value.trim();
  if (!msg) return;

  // Optimistic: show user message immediately
  input.value = '';
  autoResizeChat(input);
  _appendChatMessage('user', msg);

  if (!_chat.sessionId) {
    // Offline / session not ready: just show placeholder
    _appendChatMessage('ai', 'Backend belum terhubung. Lanjutkan diskusimu secara offline.');
    return;
  }

  _chat.sending = true;
  const sendBtn = document.getElementById('chat-send-btn');
  sendBtn.disabled = true;
  _setChatTyping(true);

  try {
    const data = await Api.sendChat(_chat.sessionId, msg);
    _setChatTyping(false);
    _appendChatMessage('ai', data.content || '(tidak ada respons)');
  } catch (e) {
    _setChatTyping(false);
    _appendChatMessage('ai', `⚠ Gagal: ${e.message}`);
  } finally {
    _chat.sending = false;
    sendBtn.disabled = false;
    document.getElementById('chat-input').focus();
  }
}

async function finishDiscussion() {
  if (_chat.finishing) return;   // cegah double-click / double-call
  if (!_chat.sessionId) {
    // Offline demo — just close modal
    closeChatModal();
    return;
  }

  _chat.finishing = true;
  const btn = document.getElementById('chat-finish-btn');
  btn.disabled = true;
  btn.textContent = 'Menutup diskusi…';

  const isDiskusi2 = _chat.type === 'diskusi2';

  try {
    const data    = await Api.closeDiscussion(_chat.sessionId);
    const soalSid = data?.soal_session_id;

    // Optimistic local update — reconciled by refreshModule() di bawah
    const mod = app?._modules?.find(m => m.id === _chat.moduleId);
    if (mod) {
      if (isDiskusi2) {
        // diskusi2 selesai → maju ke fase second-chance agar SC CTA muncul
        mod.phase = 'second-chance';
      } else {
        mod.phase = 'soal';
        if (soalSid) mod.soalSessionId = soalSid;
      }
    }
    if (!isDiskusi2 && soalSid) {
      localStorage.setItem(`eduscore_soal_${_chat.moduleId}`, soalSid);
      _soal.sessionId = soalSid;
    }
    _soal.moduleId = _chat.moduleId;

    closeChatModal();
    if (app?.ui) {
      app.ui.renderMeetingNav(app._modules);
      app.ui.selectMeeting(_chat.moduleId);
    }
    console.log('[Chat] Diskusi ditutup. soal_session_id:', soalSid, 'type:', _chat.type);

    // Polling soal generation hanya untuk diskusi1 — diskusi2 tidak membuat soal baru
    if (!isDiskusi2 && soalSid) {
      _soalPollers.get(_chat.moduleId)?.cancel();
      _soalPollers.set(_chat.moduleId, _pollSoalGeneration(_chat.moduleId, soalSid));
      // Override loading state segera agar jelas untuk user
      const soalContainer = document.getElementById('soal-form-area');
      if (soalContainer) {
        soalContainer.innerHTML = `<div class="soal-loading">
          <div class="soal-spinner"></div>
          <span>AI sedang menyiapkan 10 soal…</span>
        </div>`;
      }
    }
  } catch (e) {
    if (e.message?.includes('already closed')) {
      // Session sudah closed dari request sebelumnya (mis. response lambat
      // lalu user klik ulang) — treat sebagai sukses, jangan tampilkan error.

      // Pastikan phase sudah di-advance jika belum (mis. retry setelah timeout)
      const mod = app?._modules?.find(m => m.id === _chat.moduleId);
      if (mod && mod.phase !== 'soal' && mod.phase !== 'second-chance') {
        mod.phase = isDiskusi2 ? 'second-chance' : 'soal';
      }

      closeChatModal();
      if (app?.ui) {
        app.ui.renderMeetingNav(app._modules);
        app.ui.selectMeeting(_chat.moduleId);
      }
      console.log('[Chat] Diskusi sudah closed sebelumnya — dilanjutkan sebagai sukses.');

      // Polling soal hanya untuk diskusi1 — bukan diskusi2
      if (!isDiskusi2) {
        const existingSoalSid = _soal.sessionId;
        if (existingSoalSid) {
          _soalPollers.get(_chat.moduleId)?.cancel();
          _soalPollers.set(_chat.moduleId, _pollSoalGeneration(_chat.moduleId, existingSoalSid));
          const soalContainer = document.getElementById('soal-form-area');
          if (soalContainer) {
            soalContainer.innerHTML = `<div class="soal-loading">
              <div class="soal-spinner"></div>
              <span>AI sedang menyiapkan 10 soal…</span>
            </div>`;
          }
        }
      }
    } else {
      btn.disabled = false;
      const btnLabel = isDiskusi2 ? 'Selesai Diskusi Remedial' : 'Selesai Diskusi &amp; Generate Soal';
      btn.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg> ${btnLabel}`;
      _appendChatMessage('ai', `⚠ Gagal menutup diskusi: ${e.message}`);
    }
  } finally {
    _chat.finishing = false;
  }
}
