'use strict';
/* ============================================================
   UIManager — Owns navigation state: meeting selection,
   sidebar active states, header updates, tab switching,
   and chart period control.

   Public API:
     renderMeetingNav(modules) — Build sidebar meeting list.
     selectMeeting(id)         — Activate meeting, update all panels.
     switchTab(name)           — Activate a content panel.
     switchMainTab(name)       — Activate panel + sync sidebar.
     changePeriod(btn, p)      — Switch chart period.
============================================================ */

class UIManager {
  constructor(charts, widgets, modules, panel) {
    this._charts  = charts;
    this._widgets = widgets;
    this._modules = modules;
    this._panel   = panel || null;
  }

  /* ── Meeting Navigation ── */

  renderMeetingNav(modules) {
    document.getElementById('meeting-nav').innerHTML =
      modules.map(m => this._buildMeetingNavItem(m)).join('');
  }

  _buildMeetingNavItem(m) {
    if (m.status === 'locked') {
      return `
        <li>
          <div class="nav-item locked" data-id="${m.id}" aria-disabled="true">
            <svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0110 0v4"/>
            </svg>
            ${m.meeting}
            <span class="nav-badge">Terkunci</span>
          </div>
        </li>`;
    }
    const isActive = m.status === 'in-progress';
    const badgeLabel = m.status === 'completed' ? 'Selesai' : 'Aktif';
    const icon = m.status === 'completed'
      ? `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M22 11.08V12a10 10 0 11-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>`
      : `<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>`;
    return `
      <li>
        <div class="nav-item${isActive ? ' active' : ''}" data-id="${m.id}"
             tabindex="0" role="button" aria-label="${m.meeting}"
             onclick="selectMeeting(${m.id})"
             onkeydown="meetingKey(event,${m.id})">
          ${icon}
          ${m.meeting}
          <span class="nav-badge">${badgeLabel}</span>
        </div>
      </li>`;
  }

  selectMeeting(id) {
    const meeting = this._modules.find(m => m.id === id);
    if (!meeting || meeting.status === 'locked') return;

    // Update sidebar active state
    document.querySelectorAll('#meeting-nav .nav-item').forEach(el => {
      el.classList.toggle('active', el.dataset.id == id);
    });

    // Update page header
    this._updateHeader(meeting);

    // Update right-panel widgets with meeting context
    this._widgets.setMeeting(meeting);

    // Render single-meeting flow in dashboard panel
    if (this._panel) {
      this._panel.render(meeting);
      // If phase is 'soal', async-load questions from API into the form area
      if (meeting.phase === 'soal') {
        const soalSid = meeting.soalSessionId
          || (typeof localStorage !== 'undefined' && localStorage.getItem(`eduscore_soal_${meeting.id}`));
        if (soalSid) {
          if (typeof _soal !== 'undefined') {
            _soal.moduleId  = meeting.id;
            _soal.sessionId = soalSid;   // persist: restore dari localStorage setelah reload
          }
          this._panel.loadSoalForm(meeting.id, soalSid).catch(console.warn);
        }
      } else if (['graded', 'second-chance', 'final'].includes(meeting.phase)) {
        // Post-submit: load questions + student answers in read-only review mode
        const soalSid = meeting.soalSessionId
          || (typeof localStorage !== 'undefined' && (
            localStorage.getItem(`eduscore_soal_sid_${meeting.id}`) ||
            localStorage.getItem(`eduscore_soal_${meeting.id}`)
          ));
        if (soalSid) {
          this._panel.loadSoalReview(meeting.id, soalSid).catch(console.warn);
        }
      }
    }

    // Always return to dashboard tab when switching meeting
    this.switchTab('dashboard');
  }

  _updateHeader(meeting) {
    document.getElementById('hdr-meet').textContent = `${meeting.meeting} / 14`;
    const displayTitle = meeting.title
      ? meeting.title
      : `<span class="session-not-open">⚠️ Sesi belum dibuka dosen</span>`;
    document.getElementById('hdr-title').innerHTML = displayTitle;

    const statusEl = document.getElementById('hdr-status');
    if (meeting.status === 'in-progress') {
      statusEl.className = 'header-badge badge-live';
      statusEl.innerHTML = '<span class="live-dot" aria-hidden="true"></span> Sedang Berlangsung';
    } else {
      statusEl.className = 'header-badge badge-done';
      statusEl.innerHTML = `<svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg> Selesai`;
    }
  }

  /* ── Tab Switching ── */

  switchTab(name) {
    document.querySelectorAll('.tab-panel').forEach(p => {
      p.classList.toggle('active', p.id === `panel-${name}`);
    });
    // Hide right panel when not on dashboard
    document.querySelector('.app-shell').classList.toggle('no-right-panel', name !== 'dashboard');
    if (name === 'statistics') this._charts.initOnce();
  }

  switchMainTab(name) {
    this.switchTab(name);
  }

  /* ── Chart Period ── */

  changePeriod(btn, period) {
    btn.closest('.period-switch').querySelectorAll('.period-btn')
       .forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    this._charts.changePeriod(period);
  }
}
