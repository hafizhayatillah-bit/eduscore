'use strict';
/* ============================================================
   ModulesRenderer — Owns the learning modules accordion and
   the conditional Second Chance section.

   Public API:
     render()             — Build and inject all module cards.
     renderSecondChance() — Show/hide remedial section based on data.
     toggle(id)           — Open/close a single module accordion.
============================================================ */

class ModulesRenderer {
  constructor(modules, scItems) {
    this._modules = modules;
    this._scItems = scItems;
  }

  /* ── Public Methods ── */

  render() {
    document.getElementById('module-list').innerHTML =
      this._modules.map(mod => this._buildModuleHTML(mod)).join('');
  }

  renderSecondChance() {
    const eligible = this._scItems.some(i => i.canRetake);
    const section  = document.getElementById('second-chance');
    section.style.display = eligible ? 'block' : 'none';
    if (!eligible) return;
    document.getElementById('sc-items').innerHTML =
      this._scItems.map(item => this._buildSCItemHTML(item)).join('');
  }

  toggle(id) {
    const item   = document.getElementById(`mod-${id}`);
    const isOpen = item.classList.contains('open');
    item.classList.toggle('open', !isOpen);
    item.querySelector('[aria-expanded]').setAttribute('aria-expanded', !isOpen);
  }

  /* ── Private Helpers ── */

  _scoreChip(score) {
    if (score === null) return '';
    const cls = score >= 85 ? 'chip-done' : score >= 75 ? 'chip-warn' : 'chip-bad';
    return `<span class="chip ${cls}">Nilai: ${score}</span>`;
  }

  _scoreColor(score) {
    return score >= 85 ? 'var(--success)' : score >= 75 ? 'var(--warning)' : 'var(--danger)';
  }

  _progressColor(p) {
    return p === 100 ? 'var(--success)' : p > 0 ? 'var(--accent)' : 'var(--text-tertiary)';
  }

  _buildModuleHTML(mod) {
    const isLocked  = mod.status === 'locked';
    const statusCls = mod.status === 'completed' ? 's-done'
                    : mod.status === 'in-progress' ? 's-active' : 's-locked';
    const statusIco = mod.status === 'completed' ? ICONS.done
                    : mod.status === 'in-progress' ? ICONS.circle : ICONS.lock;

    const chips = [
      this._scoreChip(mod.score),
      mod.status === 'in-progress' ? '<span class="chip chip-active">Berlangsung</span>' : '',
      mod.status === 'locked'      ? '<span class="chip chip-locked">Terkunci</span>'    : ''
    ].filter(Boolean).join('');

    const tasksHtml = isLocked
      ? `<div class="mod-locked-msg" aria-label="Modul belum tersedia">
           ${ICONS.lock} Selesaikan modul sebelumnya untuk membuka ini.
         </div>`
      : mod.tasks.map(t => this._buildTaskHTML(t)).join('');

    const progSection = !isLocked ? `
      <div class="mod-prog" aria-label="Progress ${mod.progress}%">
        <div class="mod-prog-label">${mod.progress}%</div>
        <div class="mini-bar" role="progressbar" aria-valuenow="${mod.progress}" aria-valuemin="0" aria-valuemax="100">
          <div class="mini-fill" style="width:${mod.progress}%;background:${this._progressColor(mod.progress)}"></div>
        </div>
      </div>` : '';

    const chevron = !isLocked ? ICONS.chev : '';

    return `
      <div class="module-item${isLocked ? ' locked' : ''}" id="mod-${mod.id}" role="article">
        <div class="module-trigger"
          role="button"
          tabindex="${isLocked ? -1 : 0}"
          aria-expanded="false"
          aria-controls="mbd-${mod.id}"
          ${!isLocked ? `onclick="toggleMod(${mod.id})" onkeydown="modKey(event,${mod.id})"` : ''}
          aria-label="${mod.meeting}: ${mod.title}"
        >
          <div class="mod-status ${statusCls}" aria-hidden="true">${statusIco}</div>
          <div class="mod-info">
            <div class="mod-meet">${mod.meeting}</div>
            <div class="mod-title">${mod.title}</div>
            <div class="mod-chips">${chips}</div>
          </div>
          ${progSection}
          ${chevron}
        </div>
        <div class="module-body" id="mbd-${mod.id}" role="region" aria-label="Detail ${mod.title}">
          <div class="module-tasks" role="list">${tasksHtml}</div>
        </div>
      </div>`;
  }

  _buildTaskHTML(t) {
    const icoCls  = t.type === 'materi' ? 'ico-materi' : t.type === 'quiz' ? 'ico-quiz' : 'ico-tugas';
    const ico     = t.type === 'materi' ? ICONS.doc : t.type === 'quiz' ? ICONS.quiz : ICONS.task;
    const check   = t.done
      ? `<span class="task-check check-y" aria-label="Selesai">${ICONS.done}</span>`
      : `<span class="task-check check-n" aria-label="Belum selesai"></span>`;
    const scoreEl = t.score !== null
      ? `<span class="task-score" style="color:${this._scoreColor(t.score)}">${t.score}</span>` : '';
    return `<div class="task-row" role="listitem">
      <div class="task-ico ${icoCls}" aria-hidden="true">${ico}</div>
      <div class="task-name">${t.title}</div>
      ${scoreEl}${check}
    </div>`;
  }

  _buildSCItemHTML(item) {
    return `
      <div class="sc-row" role="listitem">
        <div class="sc-row-info">
          <div class="sc-row-name">${item.quiz}</div>
          <div class="sc-row-score">${item.meeting} · Nilai: <strong style="color:${this._scoreColor(item.score)}">${item.score}</strong> / Target: ${item.threshold}</div>
        </div>
        <button class="sc-btn" ${item.canRetake ? '' : 'disabled'} aria-label="${item.canRetake ? 'Ambil remedial ' : 'Sudah optimal: '}${item.quiz}">
          ${item.canRetake ? 'Ambil Remedial' : 'Sudah Optimal'}
        </button>
      </div>`;
  }
}
