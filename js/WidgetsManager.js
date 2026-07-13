'use strict';
/* ============================================================
   WidgetsManager — Owns all right-panel widgets:
   component scores and notepad.
   All per-meeting: call setMeeting(meeting) when user navigates.

   Public API:
     setMeeting(meeting)      — Set active meeting & re-render all.
     renderKPI()              — Statistics tab: inject #kpi-grid.
     autoSaveNote()           — Debounced localStorage save (oninput).
     saveNote()               — Immediate save with visual feedback.
============================================================ */

class WidgetsManager {
  constructor(kpiData) {
    this._kpiData        = kpiData;
    this._currentMeeting = null;
    this._saveTimer      = null;
  }

  /* ── Active Meeting ── */

  setMeeting(meeting) {
    // Persist current notepad height before switching
    if (this._currentMeeting) {
      const h = document.getElementById('notepad').style.height;
      if (h) {
        localStorage.setItem(`es_height_${this._currentMeeting.id}`, h);
      } else {
        localStorage.removeItem(`es_height_${this._currentMeeting.id}`);
      }
    }
    this._currentMeeting = meeting;
    this._renderComponentScores();
    this._restoreNote();
  }

  /* ── Component Scores (right panel) ── */

 _renderComponentScores() {
    const el      = document.getElementById('component-scores');
    const meeting = this._currentMeeting;
    
    // Gate: Pastikan data firstTryScores tersedia
    if (!meeting || !meeting.firstTryScores) {
      el.innerHTML = '<div class="comp-empty">Belum ada penilaian untuk pertemuan ini.</div>';
      return;
    }

    const hasSC = meeting.secondChanceTaken;
    const first = meeting.firstTryScores;
    const sc    = meeting.secondChanceScores || first; // Fallback ke first jika belum ada data SC

    // Build baris komponen dengan mempassing kedua data nilai
    const items = FIELDS.map(f => this._buildCompItemHTML(f, first[f.key], sc[f.key])).join('');

    // Hitung masing-masing rata-rata
    const avgFT = this._calcAvg(first);
    const avgSC = this._calcAvg(sc);

    const colorFT = avgFT === null ? 'var(--text-tertiary)' : avgFT >= 85 ? 'var(--success)' : avgFT >= 70 ? 'var(--accent-light)' : 'var(--danger)';
    const colorSC = avgSC === null ? 'var(--text-tertiary)' : avgSC >= 85 ? 'var(--success)' : avgSC >= 70 ? 'var(--accent-light)' : 'var(--danger)';

    // Style lokal khusus panel kanan agar aman dari tabrakan layout luar
    const style = `
      <style>
        #component-scores.view-sc .val-ft, #component-scores.view-sc .fill-ft, #component-scores.view-sc .avg-ft { display: none !important; }
        #component-scores.view-ft .val-sc, #component-scores.view-ft .fill-sc, #component-scores.view-ft .avg-sc { display: none !important; }
        .side-tgl-btn { background: #222; border: 1px solid #333; color: var(--text-tertiary); padding: 4px 10px; font-size: 11px; border-radius: 4px; cursor: pointer; font-weight: 500; transition: all 0.2s; }
        .side-tgl-btn.active { background: var(--accent-light, #700); color: #fff; border-color: var(--accent-light); }
      </style>
    `;

    // Tombol muncul hanya jika status Second Chance aktif/pernah diambil
    const toggleButtons = hasSC ? `
      <div style="display: flex; gap: 6px; margin-bottom: 14px;">
        <button id="side-btn-ft" class="side-tgl-btn active" onclick="document.getElementById('component-scores').className='view-ft'; this.classList.add('active'); document.getElementById('side-btn-sc').classList.remove('active');">First Try</button>
        <button id="side-btn-sc" class="side-tgl-btn" onclick="document.getElementById('component-scores').className='view-sc'; this.classList.add('active'); document.getElementById('side-btn-ft').classList.remove('active');">Second Chance</button>
      </div>
    ` : '';

    const avgHTML = `
      <div class="comp-avg-row">
        <span class="comp-avg-label">Rata-rata</span>
        <span class="comp-avg-value avg-ft" style="color:${colorFT}">${avgFT !== null ? avgFT : '—'}</span>
        <span class="comp-avg-value avg-sc" style="color:${colorSC}">${avgSC !== null ? avgSC : '—'}</span>
      </div>`;

    // Set class default view ke First Try awal
    el.className = 'view-ft';
    el.innerHTML = style + toggleButtons + items + avgHTML;
  }

  _calcAvg(fieldScores) {
    if (!fieldScores) return null;
    const vals = Object.values(fieldScores).filter(v => v !== null);
    if (!vals.length) return null;
    return Math.round(vals.reduce((a, b) => a + b, 0) / vals.length);
  }

  _buildCompItemHTML(field, scoreFT, scoreSC) {
    if (scoreFT === null || scoreFT === undefined) {
      return `
        <div class="comp-item">
          <div class="comp-header">
            <span class="comp-dot" style="background:${field.color}"></span>
            <span class="comp-label">${field.label}</span>
            <span class="comp-score comp-null">Belum dinilai</span>
          </div>
          <div class="comp-track"><div class="comp-fill" style="width:0;background:${field.color}"></div></div>
        </div>`;
    }

    const realSC = (scoreSC !== null && scoreSC !== undefined) ? scoreSC : scoreFT;
    const colorFT = scoreFT >= 80 ? 'var(--success)' : scoreFT >= 65 ? 'var(--warning)' : 'var(--danger)';
    const colorSC = realSC >= 80 ? 'var(--success)' : realSC >= 65 ? 'var(--warning)' : 'var(--danger)';
    
    const isChanged = scoreFT !== realSC;

    return `
      <div class="comp-item">
        <div class="comp-header">
          <span class="comp-dot" style="background:${field.color}"></span>
          <span class="comp-label">${field.label}</span>
          
          <!-- Elemen Skor Bergantian -->
          <span class="comp-score val-ft" style="color:${colorFT}">${scoreFT}</span>
          <span class="comp-score val-sc" style="color:${colorSC}">
            ${realSC} ${isChanged ? '<span style="font-size: 9px; padding: 1px 3px; background: rgba(255,123,114,0.15); border-radius: 3px; margin-left: 4px; color: var(--accent-light);">SC</span>' : ''}
          </span>
        </div>
        <div class="comp-track">
          <!-- Elemen Fill Bar Bergantian -->
          <div class="comp-fill fill-ft" style="width:${scoreFT}%;background:${field.color}"></div>
          <div class="comp-fill fill-sc" style="width:${realSC}%;background:${field.color}"></div>
        </div>
      </div>`;
  }
  /* ── Notepad (per-meeting, readonly when completed) ── */

  _restoreNote() {
    const meeting = this._currentMeeting;
    const notepad = document.getElementById('notepad');
    const saveBtn = document.getElementById('save-btn');
    const isLocked = meeting.status === 'completed';

    notepad.value    = localStorage.getItem(`es_note_${meeting.id}`) || '';
    notepad.readOnly = isLocked;
    saveBtn.style.display = isLocked ? 'none' : '';

    // Restore per-meeting height to fix resize bleed-over bug
    const savedH = localStorage.getItem(`es_height_${meeting.id}`);
    notepad.style.height = savedH || '';
  }

  autoSaveNote() {
    const meeting = this._currentMeeting;
    if (!meeting || meeting.status !== 'in-progress') return;
    clearTimeout(this._saveTimer);
    this._saveTimer = setTimeout(
      () => localStorage.setItem(`es_note_${meeting.id}`, document.getElementById('notepad').value),
      600
    );
  }

  saveNote() {
    const meeting = this._currentMeeting;
    if (!meeting || meeting.status !== 'in-progress') return;
    localStorage.setItem(`es_note_${meeting.id}`, document.getElementById('notepad').value);
    const btn  = document.getElementById('save-btn');
    const orig = btn.innerHTML;
    btn.innerHTML  = `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg> Tersimpan`;
    btn.style.color = 'var(--success)';
    setTimeout(() => { btn.innerHTML = orig; btn.style.color = ''; }, 2000);
  }

  /* ── Statistics Panel KPI Cards ── */

  renderKPI(modules) {
    const cards = modules ? this._computeKPICards(modules) : this._kpiData;
    document.getElementById('kpi-grid').innerHTML =
      cards.map(k => this._buildKPICardHTML(k)).join('');
  }

  _computeKPICards(modules) {
    const GRADED_PHASES = new Set(['graded', 'second-chance', 'final']);

    // ── Card 1: Nilai Rata-rata ──
    const graded = modules.filter(m => GRADED_PHASES.has(m.phase));
    let avgValue = '\u2014';  // em dash
    let avgDelta = '\u2014';
    let avgUp    = true;

    if (graded.length > 0) {
      const _modAvg = scores => {
        if (!scores) return null;
        const vals = Object.values(scores).filter(v => v !== null && v !== undefined);
        return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
      };

      // Best score per module: SC if available, else FT
      const bestAvgs = graded
        .map(m => {
          const hasSC = m.secondChanceScores &&
            Object.values(m.secondChanceScores).some(v => v !== null);
          return _modAvg(hasSC ? m.secondChanceScores : m.firstTryScores);
        })
        .filter(v => v !== null);

      if (bestAvgs.length) {
        const avg = bestAvgs.reduce((a, b) => a + b, 0) / bestAvgs.length;
        avgValue = avg.toFixed(1);
      }

      // Delta: avg SC vs avg FT for modules that have SC data
      const scModules = graded.filter(m =>
        m.secondChanceScores &&
        Object.values(m.secondChanceScores).some(v => v !== null)
      );

      if (scModules.length > 0) {
        const scAvgs = scModules.map(m => _modAvg(m.secondChanceScores)).filter(v => v !== null);
        const ftAvgs = scModules.map(m => _modAvg(m.firstTryScores)).filter(v => v !== null);
        if (scAvgs.length && ftAvgs.length) {
          const diff = scAvgs.reduce((a, b) => a + b, 0) / scAvgs.length
                     - ftAvgs.reduce((a, b) => a + b, 0) / ftAvgs.length;
          avgDelta = (diff >= 0 ? '+' : '') + diff.toFixed(1);
          avgUp    = diff >= 0;
        }
      }
    }

    // ── Card 2: Tingkat Penyelesaian ──
    const completedCount = modules.filter(m => GRADED_PHASES.has(m.phase)).length;
    const completionPct  = modules.length > 0
      ? String(Math.round(completedCount / modules.length * 100))
      : '0';

    return [
      { ...KPI_DATA[0], value: avgValue,      delta: avgDelta, up: avgUp },
      { ...KPI_DATA[1], value: completionPct, delta: '\u2014',  up: true  },
      { ...KPI_DATA[2] },
    ];
  }

  _buildKPICardHTML(k) {
    return `
      <div class="kpi-card" role="figure" aria-label="${k.label}: ${k.value}${k.unit}">
        <div class="kpi-header">
          <div class="kpi-icon" style="background:${k.bg};color:${k.color}">${ICONS[k.icon]}</div>
          <span class="kpi-delta ${k.up ? 'delta-up' : 'delta-down'}">
            ${k.up ? ICONS.up : ICONS.down}${k.delta}
          </span>
        </div>
        <div class="kpi-value">${k.value}<span class="kpi-unit">${k.unit}</span></div>
        <div class="kpi-label">${k.label}</div>
      </div>`;
  }
}
