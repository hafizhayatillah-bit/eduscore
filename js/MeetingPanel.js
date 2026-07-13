/* MeetingPanel.js — renders the sequential learning flow for a single meeting
 *
 * Phase progression:
 *   'locked'        — meeting not yet available
 *   'materi'        — materi available, pre-assessment discussion upcoming
 *   'diskusi1'      — pre-assessment discussion open
 *   'soal'          — essay questions unlocked; materi & diskusi1 locked
 *   'graded'        — graded; blind spots visible; remedial discussion available
 *   'second-chance' — score < 70, second-chance option visible
 *   'final'         — final score confirmed; all cards collapsible for review
 */
class MeetingPanel {
  constructor(modules, fields) {
    this._modules   = modules;
    this._fields    = fields;
    this._container = null;
  }

  /* ── Public API ──────────────────────────────────────────── */

  render(meeting) {
    this._container = document.getElementById('meeting-panel');
    if (!this._container) return;
    this._container.innerHTML = this._buildHTML(meeting);
    if (RoleManager.isDosen()) this._bindDosenInputs(meeting);
  }

  /* ── HTML builders ───────────────────────────────────────── */

  _buildHTML(m) {
    if (m.phase === 'locked') return this._buildLocked(m);

    const phaseOrder = ['materi','diskusi1','soal','graded','second-chance','final'];
    const phaseIdx   = phaseOrder.indexOf(m.phase);
    const isFinal    = m.phase === 'final';

    const cards = [
      this._cardMateri(m, phaseIdx, isFinal),
      this._cardDiskusi1(m, phaseIdx, isFinal),
      this._cardSoal(m, phaseIdx, isFinal),
      this._cardBlindSpot(m, phaseIdx, isFinal),
      this._cardDiskusi2(m, phaseIdx, isFinal),
      this._cardSecondChance(m, phaseIdx, isFinal),
      this._cardHasil(m, phaseIdx, isFinal),
    ].filter(Boolean);

    const hint = isFinal
      ? `<p class="flow-final-hint">
           <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
           Pertemuan selesai. Klik judul kartu untuk membuka detail.
         </p>` : '';

    return `<div class="flow-panel">${hint}${cards.join('')}</div>`;
  }

  _buildLocked(m) {
    return `
      <div class="flow-panel">
        <div class="flow-locked-banner">
          <svg width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true">
            <rect x="3" y="11" width="18" height="11" rx="2"/>
            <path d="M7 11V7a5 5 0 0110 0v4"/>
          </svg>
          <p><strong>${m.meeting}</strong> belum tersedia.</p>
          <p>Materi akan dibuka oleh dosen sesuai jadwal.</p>
        </div>
      </div>`;
  }

  /* ── Step 1 – Materi ── */
  _cardMateri(m, idx, collapsible) {
    const isSoalActive = idx === 2;
    const isDone       = idx >= 1;
    const stepCls      = isDone ? 'done' : '';
    const badge        = isSoalActive
      ? this._badge('locked','Terkunci')
      : (isDone ? this._badge('done','Selesai') : this._badge('active','Tersedia'));
    const lockNote = isSoalActive
      ? '<p class="flow-lock-note">Terkunci selama pengerjaan soal. Tersedia kembali setelah soal dikumpulkan.</p>'
      : (idx > 2 ? '<p class="flow-lock-note" style="color:var(--text-tertiary)">Materi dapat dibuka kembali untuk review.</p>' : '');

    // Upload zone — only show when not in soal-active / done-final phase
    const showUpload = !isSoalActive;
    const uploadUI = showUpload ? `
      ${m.materi_path ? `
      <div class="materi-uploaded dosen-only" id="materi-uploaded-${m.id}">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/><polyline points="14 2 14 8 20 8"/></svg>
        <span class="materi-uploaded-text">Materi sudah diupload</span>
        <button class="btn-reupload" onclick="document.getElementById('materi-uploaded-${m.id}').style.display='none';document.getElementById('materi-upload-zone-${m.id}').style.display=''">Ganti</button>
      </div>` : ''}
      <div class="materi-upload-zone dosen-only" id="materi-upload-zone-${m.id}"
           style="${m.materi_path ? 'display:none' : ''}"
           onclick="document.getElementById('materi-file-input-${m.id}').click()"
           ondragover="event.preventDefault();this.classList.add('drag-over')"
           ondragleave="this.classList.remove('drag-over')"
           ondrop="handleMateriDrop(event,${m.id})">
        <input type="file" accept=".pdf" id="materi-file-input-${m.id}"
               style="display:none" onchange="uploadMateri(${m.id},this.files[0])">
        <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M21 15v4a2 2 0 01-2 2H5a2 2 0 01-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>
        <span class="materi-upload-label">Upload PDF Materi</span>
        <span class="materi-upload-hint">Klik atau drag &amp; drop file .pdf</span>
      </div>
      <div class="materi-upload-status" id="materi-upload-status-${m.id}" style="display:none"></div>` : '';

    return this._card({
      step: 1, stepCls, title: 'Materi Perkuliahan', badge,
      locked: isSoalActive, collapsible,
      body: `
        <div class="materi-row">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true">
            <path d="M14 2H6a2 2 0 00-2 2v16a2 2 0 002 2h12a2 2 0 002-2V8z"/>
            <polyline points="14 2 14 8 20 8"/>
          </svg>
          <div class="materi-info">
            <div class="materi-name">${m.title || m.meeting} — Slide &amp; Video</div>
            <div class="materi-meta">Dibuka oleh dosen · ${m.meeting}</div>
          </div>
          <span class="materi-chip">${m.materi_path ? '<span class="materi-status-ok">✓ Tersedia</span>' : '<span class="materi-status-empty">Belum diupload</span>'}</span>
        </div>
        ${lockNote}
        <div class="mahasiswa-info-panel mahasiswa-only" id="mhs-info-${m.id}">
          <div class="mhs-info-row" id="mhs-judul-${m.id}">
            ${m.title ? `<span class="mhs-info-label">📋</span><span class="mhs-info-value">${m.title}</span>` : ''}
          </div>
          <div class="mhs-info-row" id="mhs-waktu-${m.id}">
            ${m.waktu ? `<span class="mhs-info-label">🕐</span><span class="mhs-info-value">${m.waktu}</span>` : ''}
          </div>
        </div>
        <div class="dosen-input-panel dosen-only" id="dosen-input-${m.id}">
          <div class="dosen-input-row">
            <label class="dosen-input-label">Judul Pertemuan</label>
            <input
              type="text"
              class="dosen-input-field"
              id="input-judul-${m.id}"
              placeholder="Masukkan judul pertemuan..."
              value="${m.title || ''}"
            />
          </div>
          <div class="dosen-input-row">
            <label class="dosen-input-label">Waktu</label>
            <input
              type="text"
              class="dosen-input-field"
              id="input-waktu-${m.id}"
              placeholder="Contoh: Senin, 10 Mar 2025 — 08.00 WIB"
              value="${m.waktu || ''}"
            />
          </div>
          <button
            class="btn-save-judul"
            id="btn-save-judul-${m.id}"
            onclick="return false;">
            Simpan
          </button>
          <div class="dosen-input-status" id="input-status-${m.id}"></div>
        </div>
        ${uploadUI}
      `
    });
  }

  /* ── Step 2 – Diskusi Pre-Assessment ── */
  _cardDiskusi1(m, idx, collapsible) {
    const isSoalActive = idx === 2;
    const done         = idx >= 2;
    const active       = idx === 1;
    const stepCls      = done ? 'done' : (active ? '' : 'locked-step');
    const badge        = isSoalActive
      ? this._badge('locked','Terkunci')
      : (done ? this._badge('done','Selesai') : (active ? this._badge('active','Aktif') : this._badge('locked','Menunggu')));

    let body;
    if (!done) {
      body = `<div class="disc-prompt">
          Sebelum mengerjakan soal, bagikan pemikiranmu: <em>apa yang sudah kamu pahami tentang topik ${m.title}?</em>
        </div>
        <button class="disc-cta" onclick="startDiscussion(${m.id}, 'diskusi1')">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/></svg>
          Mulai Diskusi
        </button>`;
    } else if (isSoalActive) {
      body = `<div class="disc-done-msg" style="color:var(--text-tertiary)">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0110 0v4"/></svg>
          Terkunci selama pengerjaan soal.
        </div>`;
    } else {
      body = `<div class="disc-done-msg">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>
          Diskusi awal selesai. Soal essay telah digenerate oleh AI.
        </div>
        <button class="disc-cta" style="margin-top:8px" onclick="startDiscussion(${m.id}, 'diskusi1-review')">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/></svg>
          Lihat Chat Diskusi
        </button>`;
    }

    return this._card({ step: 2, stepCls, title: 'Diskusi Pre-Assessment', badge, locked: isSoalActive, collapsible, body, extraCls: 'mahasiswa-only' });
  }

  /* ── Step 3 – Soal Essay ── */
  _cardSoal(m, idx, collapsible) {
    if (idx < 1) return null;
    const done    = idx >= 3;
    const active  = idx === 2;
    const stepCls = done ? 'done' : (active ? '' : 'locked-step');
    const badge   = done ? this._badge('done','Dikumpulkan') : (active ? this._badge('active','Dikerjakan') : this._badge('waiting','Menunggu'));

    let body;
    if (idx < 2) {
      body = `<div class="soal-status-row">
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
        <span class="soal-status-text">Soal akan digenerate AI setelah diskusi pre-assessment selesai.</span>
      </div>`;
    } else if (done) {
      body = `
        <div class="soal-meta-row">
          <span class="soal-meta-count">10 soal essay</span>
          <span class="soal-meta-sep">·</span>
          <span class="soal-meta-info">2 soal per komponen × 5 komponen</span>
          <span class="soal-meta-sep">·</span>
          <span class="soal-meta-source" id="soal-source-badge-review-${m.id}"></span>
        </div>
        <div id="soal-review-area-${m.id}" data-module="${m.id}">
          <div class="soal-loading">
            <div class="soal-spinner"></div>
            <span>Memuat soal &amp; jawaban kamu…</span>
          </div>
        </div>`;
    } else {
      // Active: loading container — JS async fills this in via loadSoalForm()
      body = `
        <div class="soal-meta-row">
          <span class="soal-meta-count">10 soal essay</span>
          <span class="soal-meta-sep">·</span>
          <span class="soal-meta-info">2 soal per komponen × 5 komponen</span>
          <span class="soal-meta-sep">·</span>
          <span class="soal-meta-source" id="soal-source-badge"></span>
        </div>
        <div id="soal-form-area" data-module="${m.id}">
          <div class="soal-loading">
            <div class="soal-spinner"></div>
            <span>Memuat soal dari AI…</span>
          </div>
        </div>`;
    }

    return this._card({ step: 3, stepCls, title: 'Soal Essay', badge, locked: false, collapsible, body });
  }

  /** Called async after render() when phase is 'soal' */
  async loadSoalForm(moduleId, soalSessionId) {
    const container = document.getElementById('soal-form-area');
    if (!container) return;

    if (!soalSessionId) {
      container.innerHTML = `<div class="soal-loading soal-loading--error">
        <span>Session ID tidak ditemukan. Tutup &amp; buka ulang diskusi.</span></div>`;
      return;
    }

    try {
      const data     = await Api.getSoal(soalSessionId);
      const soalList = data.soal || [];

      const srcEl = document.getElementById('soal-source-badge');
      if (srcEl) {
        const hasLlm = soalList.some(s => s.source === 'llm');
        srcEl.textContent    = hasLlm ? '✦ Generated AI' : 'Mock';
        srcEl.style.color    = hasLlm ? 'var(--success)' : 'var(--text-tertiary)';
        srcEl.style.fontWeight = '600';
      }

      if (!soalList.length) {
        container.innerHTML = `<div class="soal-loading">
          <div class="soal-spinner"></div>
          <span>AI masih generate soal… tunggu beberapa detik lalu refresh halaman.</span></div>`;
        return;
      }

      container.innerHTML = this._buildSoalForm(soalList, soalSessionId);
    } catch (e) {
      container.innerHTML = `<div class="soal-loading soal-loading--error">
        <span>Gagal memuat soal: ${this._esc(e.message)}</span></div>`;
    }
  }

  _buildSoalForm(soalList, soalSessionId) {
    const fieldMap = Object.fromEntries(this._fields.map(f => [f.key, f]));
    const byField  = Object.fromEntries(this._fields.map(f => [f.key, []]));
    soalList.forEach(s => {
      if (byField[s.field_key]) byField[s.field_key].push(s);
      else byField[s.field_key] = [s];
    });

    let num = 1;
    const groups = this._fields.map(f => {
      const soals = byField[f.key] || [];
      if (!soals.length) return '';
      const items = soals.map(s => `
        <div class="soal-item-answer">
          <div class="soal-item">
            <span class="soal-num">Soal ${num++}</span>
            <div class="soal-text md-body">${marked.parse(s.content || '')}</div>
          </div>
          <textarea class="soal-answer-input"
            placeholder="Tulis jawabanmu di sini…"
            data-soal-id="${s.soal_id}"
            data-field-key="${s.field_key}"
            rows="3"></textarea>
        </div>`).join('');
      return `
        <div class="soal-field-group">
          <div class="soal-field-label" style="color:${f.color}">
            <span class="soal-field-dot" style="background:${f.color}"></span>
            ${f.label}
          </div>
          ${items}
        </div>`;
    }).join('');

    return `
      <div class="soal-form" id="soal-form-${soalSessionId}">
        ${groups}
      </div>
      <div class="soal-submit-row">
        <span class="soal-submit-hint">Isi semua jawaban, lalu kumpulkan</span>
        <button class="soal-submit-btn" onclick="submitSoalForm('${soalSessionId}')">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>
          Kumpulkan Jawaban
        </button>
      </div>`;
  }

  /** Called async after render() when phase is post-submit (graded/second-chance/final) */
  async loadSoalReview(moduleId, soalSessionId) {
    const container = document.getElementById(`soal-review-area-${moduleId}`);
    if (!container) return;

    if (!soalSessionId) {
      container.innerHTML = `<div class="soal-loading soal-loading--error">
        <span>Session ID tidak ditemukan — tidak bisa memuat soal review.</span></div>`;
      return;
    }

    try {
      const data     = await Api.getSoal(soalSessionId);
      const soalList = data.soal || [];
      const answers  = data.answers || {};

      const srcEl = document.getElementById(`soal-source-badge-review-${moduleId}`);
      if (srcEl) {
        const hasLlm = soalList.some(s => s.source === 'llm');
        srcEl.textContent    = hasLlm ? '✦ Generated AI' : 'Mock';
        srcEl.style.color    = hasLlm ? 'var(--success)' : 'var(--text-tertiary)';
        srcEl.style.fontWeight = '600';
      }

      if (!soalList.length) {
        container.innerHTML = `<div class="soal-loading soal-loading--error">
          <span>Soal tidak ditemukan untuk sesi ini.</span></div>`;
        return;
      }

      container.innerHTML = this._buildSoalReadOnly(soalList, answers);
    } catch (e) {
      container.innerHTML = `<div class="soal-loading soal-loading--error">
        <span>Gagal memuat soal review: ${this._esc(e.message)}</span></div>`;
    }
  }

  _buildSoalReadOnly(soalList, answersMap) {
    const fieldMap = Object.fromEntries(this._fields.map(f => [f.key, f]));
    const byField  = Object.fromEntries(this._fields.map(f => [f.key, []]));
    soalList.forEach(s => {
      if (byField[s.field_key]) byField[s.field_key].push(s);
      else byField[s.field_key] = [s];
    });

    let num = 1;
    const groups = this._fields.map(f => {
      const soals = byField[f.key] || [];
      if (!soals.length) return '';

      const items = soals.map(s => {
        const answerText = answersMap[s.soal_id] || '';
        const hasAnswer  = answerText && answerText !== '(tidak dijawab)';
        return `
        <div class="soal-item-answer">
          <div class="soal-item">
            <span class="soal-num">Soal ${num++}</span>
            <div class="soal-text md-body">${marked.parse(s.content || '')}</div>
          </div>
          <div class="soal-answer-readonly">
            <div class="soal-answer-label">Jawaban kamu</div>
            <div class="soal-answer-text${hasAnswer ? '' : ' soal-answer-empty'}">${
              hasAnswer ? this._esc(answerText) : '<em>(tidak dijawab)</em>'
            }</div>
          </div>
        </div>`;
      }).join('');

      return `
        <div class="soal-field-group">
          <div class="soal-field-label" style="color:${f.color}">
            <span class="soal-field-dot" style="background:${f.color}"></span>
            ${f.label}
          </div>
          ${items}
        </div>`;
    }).join('');

    return `
      <div class="soal-form soal-form--readonly">
        <div class="soal-readonly-notice">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="20 6 9 17 4 12"/></svg>
          Jawaban telah dikumpulkan. Berikut adalah soal dan jawabanmu.
        </div>
        ${groups}
      </div>`;
  }

  _esc(str) {
    return String(str)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  /* ── Step 4 – Blind Spot ── */
  _cardBlindSpot(m, idx, collapsible) {
    if (idx < 3) return null;
    const done    = idx >= 5;
    const active  = idx === 3 || idx === 4;
    const stepCls = (done || active) ? 'done' : '';
    const hasFlaws = m.flawData && m.flawData.length > 0;
    const badge   = !hasFlaws
      ? this._badge('done','Tidak Ada')
      : (done ? this._badge('done','Ditinjau') : this._badge('active','Perlu Perhatian'));

    const body = hasFlaws
      ? `<div class="blind-spot-list">${m.flawData.map(f => `
          <div class="bs-item">
            <div class="bs-head">
              <span class="bs-field">${f.field}</span>
              <span class="bs-scores">Kamu: ${f.score} · Target: ${f.ideal}</span>
            </div>
            <div class="bs-suggestion">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="flex-shrink:0;margin-top:3px"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
              <div class="bs-suggestion-text md-body">${marked.parse(f.suggestion || '')}</div>
            </div>
          </div>`).join('')}</div>`
      : `<div class="disc-done-msg" style="color:var(--success)">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>
          Semua komponen di atas target. Tidak ada blind spot — pertahankan!
        </div>`;

    return this._card({ step: 4, stepCls, title: 'Analisis Blind Spot', badge, locked: false, collapsible, body });
  }

  /* ── Step 5 – Diskusi Remedial ── */
  _cardDiskusi2(m, idx, collapsible) {
    if (idx < 3) return null;
    const hasFlaws = m.flawData && m.flawData.length > 0;
    const done     = idx >= 5;
    const active   = idx === 4;
    const stepCls  = done ? 'done' : (active ? '' : '');
    const badge    = !hasFlaws
      ? this._badge('done','Dilewati')
      : (done ? this._badge('done','Selesai') : (active ? this._badge('active','Aktif') : this._badge('waiting','Menunggu')));

    let body;
    if (!hasFlaws) {
      body = `<div class="disc-done-msg" style="color:var(--success)">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>
          Tidak ada blind spot — selamat! Diskusi remedial tidak diperlukan.
        </div>`;
    } else if (done || active) {
      // done = phase 'final'; active = phase 'second-chance' (diskusi2 baru selesai)
      body = `<div class="disc-done-msg">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="20 6 9 17 4 12"/></svg>
          Diskusi remedial selesai.
        </div>
        <button class="disc-cta remedial" style="margin-top:8px" onclick="startDiscussion(${m.id}, 'diskusi2-review')">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/></svg>
          Lihat Chat Diskusi
        </button>`;
    } else {
      body = `<div class="disc-prompt remedial">
          Berdasarkan blind spot di atas, diskusikan: <em>bagaimana kamu akan memperbaiki pemahaman tentang ${m.flawData[0].field}?</em>
        </div>
        <button class="disc-cta remedial" onclick="startDiscussion(${m.id}, 'diskusi2')">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15a2 2 0 01-2 2H7l-4 4V5a2 2 0 012-2h14a2 2 0 012 2z"/></svg>
          Mulai Diskusi Remedial
        </button>`;
    }

    return this._card({ step: 5, stepCls, title: 'Diskusi Remedial', badge, locked: false, collapsible, body, extraCls: 'mahasiswa-only' });
  }

/* ── Step 6 – Second Chance ── */
  _cardSecondChance(m, idx, collapsible) {
    if (idx < 3) return null;

    // ── Eligibility: total avg must be below the ideal threshold ──
    const IDEAL   = 75;
    const avg     = this._avgScore(m);
    if (avg !== null && avg >= IDEAL) return null;

    const isUsed = m.phase === 'final'; // already used or expired

    // ── Fields below per-component ideal (75) ──
    const scoredFlaws = this._fields
      .map(f => ({ field: f.label, key: f.key, score: m.firstTryScores ? m.firstTryScores[f.key] : null }))
      .filter(f => f.score !== null && f.score < IDEAL);

    const avgNum = avg !== null ? avg : null;

    // ── KELOLA PROYEKSI DINAMIS & AKURAT PER FIELD ──
    let totalProjectedScore = 0;
    let validFieldsCount = 0;

    this._fields.forEach(f => {
      const scoreAwal = (m.firstTryScores && m.firstTryScores[f.key] !== undefined) ? m.firstTryScores[f.key] : null;
      if (scoreAwal !== null) {
        validFieldsCount++;
        if (scoreAwal >= IDEAL) {
          totalProjectedScore += scoreAwal;
        } else {
          totalProjectedScore += ((2 * scoreAwal) + 100) / 3;
        }
      }
    });

    const projectedMax = validFieldsCount > 0 ? Math.round((totalProjectedScore / validFieldsCount) * 100) / 100 : null;
    const deltaMaks    = projectedMax !== null && avgNum !== null ? Math.round((projectedMax - avgNum) * 100) / 100 : null;

    // Simulasi kasus kontekstual untuk isi box formula
    const simAwal  = avgNum !== null ? avgNum : 0;
    const simAkhir = Math.round((((2 * simAwal) + 100) / 3) * 100) / 100;

    // ── Bar: student score (red fill) + ideal marker at 75 ──
    const fillPct = avgNum !== null ? avgNum : 0;

    const flawRows = scoredFlaws.map(f => {
      const maxFieldScore = ((2 * f.score) + 100) / 3;
      const fieldDelta    = Math.round((maxFieldScore - f.score) * 100) / 100;
      const barW          = Math.round(f.score);

      return `
        <div class="sc-field-row">
          <div class="sc-field-info">
            <span class="sc-field-name">${f.field}</span>
            <span class="sc-field-score">${f.score} / ${IDEAL}</span>
          </div>
          <div class="sc-field-bar">
            <div class="sc-field-fill" style="width:${barW}%"></div>
            <div class="sc-field-ideal" style="left:${IDEAL}%"></div>
          </div>
          <span class="sc-field-bonus" style="color:var(--success); font-weight:600">Maks: ${Math.round(maxFieldScore * 100) / 100} (+${fieldDelta})</span>
        </div>`;
    }).join('');

    const body = `
      <!-- Eligibility banner -->
      <div class="sc-eligibility">
        <div class="sc-elig-row">
          <div class="sc-elig-item">
            <span class="sc-elig-val" style="color:var(--danger)">${avgNum !== null ? avgNum : '?'}</span>
            <span class="sc-elig-lbl">Nilai kamu</span>
          </div>
          <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="color:var(--border-subtle);flex-shrink:0"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>
          <div class="sc-elig-item">
            <span class="sc-elig-val" style="color:var(--warning)">${IDEAL}</span>
            <span class="sc-elig-lbl">Nilai ideal</span>
          </div>
          <span class="sc-elig-badge">Memenuhi Syarat</span>
        </div>
        <div class="sc-visual__bar-wrap" style="margin-top:10px">
          <div class="sc-visual__bar">
            <div class="sc-visual__fill" style="width:${fillPct}%"></div>
            <div class="sc-visual__threshold" style="left:${IDEAL}%" title="Nilai ideal (75)"></div>
          </div>
          <div class="sc-visual__bar-labels">
            <span>0</span>
            <span class="sc-threshold-lbl" style="left:${IDEAL}%">${IDEAL} <em style="font-weight:400;font-size:9.5px">ideal</em></span>
            <span>100</span>
          </div>
        </div>
      </div>

      <!-- Fields targeted by SC -->
      <div class="sc-fields-section">
        <div class="sc-section-title">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="9 11 12 14 22 4"/><path d="M21 12v7a2 2 0 01-2 2H5a2 2 0 01-2-2V5a2 2 0 012-2h11"/></svg>
          Soal baru digenerate AI untuk field di bawah ideal
        </div>
        ${scoredFlaws.length
          ? `<div class="sc-fields-list">${flawRows}</div>`
          : `<p style="font-size:12.5px;color:var(--text-tertiary);margin:6px 0 0">Semua field di atas ideal — tidak ada soal baru.</p>`}
      </div>

      <!-- Formula -->
      <div class="sc-formula">
        <div class="sc-section-title">
          <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
          Cara penghitungan Second Chance
        </div>
        <div class="sc-formula-box">
          <div class="sc-formula-line">Skor Akhir per Field = <strong>((2 × Skor Awal) + Skor Remedial) / 3</strong></div>
          <div class="sc-formula-line">Di mana Skor Remedial = <strong>(Kriteria Lulus / Total Kriteria Rubrik) × 100</strong></div>
          <div class="sc-formula-line sc-formula-example">Simulasi Kasus Kamu: Skor Awal = <strong>${simAwal}</strong>. Jika Skor Remedial = <strong>100</strong> (Sempurna), maka proyeksi Skor Akhir Field tersebut = <strong>((2 × ${simAwal}) + 100) / 3 = ${simAkhir} poin</strong>.</div>
        </div>
        <ul class="sc-rules">
          <li>Soal baru hanya untuk field di bawah ideal — bukan semua field</li>
          <li>First try tetap direkam sebagai data mentah</li>
          <li>Nilai Second Chance dicatat terpisah dari First Try</li>
          <li>Hanya tersedia jika total nilaimu di bawah 75</li>
        </ul>
      </div>

      <!-- Projection -->
      ${projectedMax !== null ? `
      <div class="sc-projection">
        <div class="sc-proj-row">
          <div class="sc-proj-item">
            <span class="sc-proj-val">${avgNum}</span>
            <span class="sc-proj-lbl">First Try</span>
          </div>
          <div class="sc-proj-arrow">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>
            <span class="sc-proj-bonus">+${deltaMaks} maks</span>
          </div>
          <div class="sc-proj-item">
            <span class="sc-proj-val" style="color:var(--accent-light)">${projectedMax}</span>
            <span class="sc-proj-lbl">Proyeksi Maks</span>
          </div>
        </div>
      </div>` : ''}

      <!-- CTA -->
      ${isUsed
        ? `<div class="disc-done-msg" style="margin-top:4px;color:var(--text-tertiary)">
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>
            Second chance sudah digunakan atau tidak lagi tersedia.
          </div>`
        : `<div class="sc-cta-row">
            <button class="sc-cta-btn" onclick="takeSecondChance(${m.id})">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><path d="M23 4v6h-6M1 20v-6h6"/><path d="M3.51 9a9 9 0 0114.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0020.49 15"/></svg>
              Ambil Second Chance
            </button>
            <span class="sc-cta-note">1x kesempatan · First try tetap direkam</span>
          </div>`}`;

    // ✅ SESUDAH (Ganti jadi dinamis menggunakan isUsed)
    return this._card({
      step: 6, 
      stepCls: isUsed ? 'done' : '', 
      title: 'Second Chance',
      badge: isUsed ? this._badge('done', 'Selesai') : this._badge('waiting', 'Tersedia'), 
      locked: false, 
      collapsible, 
      body
    });
  }

  /* ── Step 7 – Hasil Nilai ── */
  _cardHasil(m, idx, collapsible) {
    if (idx < 3) return null;
    const done     = idx === 5;  // 'final' adalah index terakhir di phaseOrder
    const badge    = done ? this._badge('done','Dikunci') : this._badge('waiting','Sementara');
    const stepCls  = done ? 'done' : '';

    // Show best score per field (secondChance if taken, else firstTry)
    const best  = (m.secondChanceTaken && m.secondChanceScores) ? m.secondChanceScores : m.firstTryScores;
    const first = m.firstTryScores;

    // 🚀 FIX: Hitung rata-rata efektif secara langsung dari objek skor yang ditampilkan (best)
    let totalBestScore = 0;
    let validFieldsCount = 0;

    this._fields.forEach(f => {
      const s = best ? best[f.key] : null;
      if (s !== null) {
        totalBestScore += Number(s);
        validFieldsCount++;
      }
    });

    const avg      = validFieldsCount > 0 ? Math.round((totalBestScore / validFieldsCount) * 100) / 100 : null;
    const avgColor = avg >= 85 ? 'var(--success)' : avg >= 70 ? 'var(--accent-light)' : 'var(--danger)';

    const fieldRows = this._fields.map(f => {
      const s      = best  ? best[f.key]  : null;
      const sFT    = first ? first[f.key] : null;
      const color  = s === null ? 'var(--text-tertiary)' : s >= 85 ? 'var(--success)' : s >= 75 ? 'var(--accent-light)' : 'var(--danger)';
      const scTag  = (m.secondChanceTaken && s !== null && s !== sFT)
        ? `<span class="hasil-sc-tag">SC</span>` : '';
      return `<div class="hasil-field-row">
        <span class="hasil-field-name">${f.label}</span>
        <span class="hasil-field-score" style="color:${color}">${s !== null ? s : '—'}${scTag}</span>
      </div>`;
    }).join('');

    const body = `
      <div class="hasil-score-display">
        <div class="hasil-big" style="color:${avgColor}">${avg !== null ? avg : '—'}</div>
        <div class="hasil-label">Nilai Rata-rata Pertemuan</div>
        ${m.secondChanceTaken ? '<div class="hasil-sc-note">Nilai Second Chance diterapkan pada field bertanda <span class="hasil-sc-tag">SC</span></div>' : ''}
      </div>
      <div class="hasil-breakdown">${fieldRows}</div>`;

    return this._card({ step: 7, stepCls, title: 'Hasil Nilai', badge, locked: false, collapsible, body });
  }

  /* ── Helpers ─────────────────────────────────────────────── */

  _card({ step, stepCls, title, badge, locked, body, collapsible, extraCls = '' }) {
    const lockedCls      = locked ? ' is-locked' : '';
    const collapsibleCls = collapsible ? ' is-collapsible' : '';
    const extraClsStr    = extraCls ? ` ${extraCls}` : '';
    const toggleBtn      = collapsible
      ? `<button class="fc-toggle-btn" aria-label="Toggle detail">
           <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><polyline points="6 9 12 15 18 9"/></svg>
         </button>` : '';
    const hdrClick = collapsible ? `onclick="toggleFlowCard(this.parentElement)"` : '';
    const stepLabel = stepCls === 'done' ? '&#10003;' : step;
    return `
      <div class="flow-card${lockedCls}${collapsibleCls}${extraClsStr}">
        <div class="flow-card__hdr" ${hdrClick}>
          <span class="flow-card__step ${stepCls}">${stepLabel}</span>
          <span class="flow-card__title">${title}</span>
          ${badge}
          ${toggleBtn}
        </div>
        <div class="flow-card__body">${body}</div>
      </div>`;
  }

  _badge(type, label) {
    return `<span class="flow-card__badge badge-${type}">${label}</span>`;
  }

  _avgScore(m) {
    if (!m.firstTryScores) return null;
    const vals = Object.values(m.firstTryScores).filter(v => v !== null);
    if (!vals.length) return null;
    return Math.round(vals.reduce((a, b) => a + b, 0) / vals.length);
  }

  _bindDosenInputs(meeting) {
    const moduleId = meeting.id;
    const judulEl  = document.getElementById(`input-judul-${moduleId}`);
    const waktuEl  = document.getElementById(`input-waktu-${moduleId}`);
    const statusEl = document.getElementById(`input-status-${moduleId}`);
    const btnSave  = document.getElementById(`btn-save-judul-${moduleId}`);

    if (!judulEl || !waktuEl) return;

    const save = () => {
      const data = {
        title: judulEl.value.trim(),
        waktu: waktuEl.value.trim()
      };

      if (btnSave) { btnSave.disabled = true; btnSave.textContent = 'Menyimpan...'; }
      statusEl.textContent = '';
      statusEl.className = 'dosen-input-status';

      Api.updatePertemuan(moduleId, data)
        .then(() => {
          // 1. Mutate in-memory object
          meeting.title = data.title;
          meeting.waktu = data.waktu;

          // 2. Update header title langsung
          const hdrTitle = document.getElementById('hdr-title');
          if (hdrTitle) {
            hdrTitle.innerHTML = data.title
              ? data.title
              : '<span class="session-not-open">⚠️ Sesi belum dibuka dosen</span>';
          }

          // 3. Status feedback
          if (btnSave) { btnSave.disabled = false; btnSave.textContent = 'Simpan'; }
          statusEl.textContent = '✓ Tersimpan';
          statusEl.className = 'dosen-input-status saved';
          setTimeout(() => { statusEl.textContent = ''; }, 2000);
        })
        .catch(() => {
          if (btnSave) { btnSave.disabled = false; btnSave.textContent = 'Simpan'; }
          statusEl.textContent = '✗ Gagal simpan';
          statusEl.className = 'dosen-input-status error';
        });
    };

    // Trigger save dari button click DAN blur (blur sebagai fallback)
    if (btnSave) btnSave.addEventListener('click', save);
    judulEl.addEventListener('blur', save);
    waktuEl.addEventListener('blur', save);
  }
}
