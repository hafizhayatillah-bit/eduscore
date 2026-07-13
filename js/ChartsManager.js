'use strict';
/* ============================================================
   ChartsManager — Owns all Chart.js instances.
   Charts are lazy-initialized on first Statistics tab view.

   Public API:
     initOnce()           — Initialize all charts (idempotent).
     changePeriod(period) — No-op (single period: semester).
============================================================ */

class ChartsManager {
  constructor(modules, fields) {
    this._modules    = modules;   // live reference — updated by App.init()
    this._fields     = fields;
    this._inited     = false;
    this._lineChart  = null;
    this._barChart   = null;
    this._radarChart = null;
  }

  /* ── Data builders (computed live from this._modules at draw-time) ── */

  _getMeetingProgress() {
    const regular = this._modules.filter(m => m.type === 'regular');
    return {
      labels: regular.map(m => m.meeting.replace('Pertemuan ', 'Ptm ')),
      actual: regular.map(m => totalScore(bestScores(m))),
      target: regular.map(() => 75)
    };
  }

  _getMonthlyPerf() {
    // Show every regular meeting that has been graded (firstTryScores present).
    // Avoids the hardcoded-month bug where all graded meetings were filtered out.
    const graded = this._modules.filter(m => m.type === 'regular' && m.firstTryScores);
    return {
      labels: graded.map(m => m.meeting.replace('Pertemuan ', 'Ptm ')),
      actual: graded.map(m => totalScore(m.firstTryScores)),
      target: graded.map(() => 75)
    };
  }

  _getCompetency() {
    const graded = this._modules.filter(m => m.type === 'regular' && m.firstTryScores);
    const fieldAvg = this._fields.map(f => {
      const vals = graded
        .map(m => (bestScores(m) || {})[f.key])
        .filter(v => v !== null && v !== undefined);
      return vals.length
        ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length)
        : null;
    });
    const lastGraded = graded[graded.length - 1];
    return {
      labels:      this._fields.map(f => f.label),
      scores:      fieldAvg,
      lastMeeting: lastGraded ? lastGraded.meeting : '—'
    };
  }

  /* ── Public Methods ── */

  initOnce() {
    if (this._inited) return;
    this._inited = true;
    requestAnimationFrame(() => this._build());
  }

  // Single period (semester) — kept for API compatibility
  changePeriod() {}

  /* ── Private Methods ── */

  _tooltipDefaults() {
    return {
      backgroundColor: '#1c2128', borderColor: '#30363d',
      borderWidth: 1, padding: 11,
      titleColor: '#f0f6fc', bodyColor: '#8b949e',
      cornerRadius: 8
    };
  }

  _build() {
    Chart.defaults.color       = '#8b949e';
    Chart.defaults.font.family = "'Inter', sans-serif";
    Chart.defaults.font.size   = 12;
    this._buildLineChart();
    this._buildBarChart();
    this._buildRadarChart();
  }

  /* Line chart: best score per pertemuan (secondChance jika diambil, else firstTry) */
  _buildLineChart() {
    const ctx  = document.getElementById('lineChart').getContext('2d');
    const grid = 'rgba(255,255,255,0.055)';
    const tick = '#6e7681';
    const d    = this._getMeetingProgress();

    const gActual = ctx.createLinearGradient(0, 0, 0, 220);
    gActual.addColorStop(0, 'rgba(111,66,193,0.38)');
    gActual.addColorStop(1, 'rgba(111,66,193,0)');

    const gTarget = ctx.createLinearGradient(0, 0, 0, 220);
    gTarget.addColorStop(0, 'rgba(88,166,255,0.10)');
    gTarget.addColorStop(1, 'rgba(88,166,255,0)');

    this._lineChart = new Chart(ctx, {
      type: 'line',
      data: {
        labels: d.labels,
        datasets: [
          {
            label: 'Skor Final (Best)',
            data: d.actual,
            borderColor: '#9a6dd7', backgroundColor: gActual,
            borderWidth: 2.5, fill: true, tension: 0.4, spanGaps: false,
            pointRadius: 5, pointHoverRadius: 7,
            pointBackgroundColor: '#9a6dd7', pointBorderColor: '#1c2128', pointBorderWidth: 2
          },
          {
            label: 'Target',
            data: d.target,
            borderColor: '#58a6ff', backgroundColor: gTarget,
            borderWidth: 1.5, borderDash: [5, 4], fill: true, tension: 0,
            pointRadius: 0, pointHoverRadius: 4,
            pointBackgroundColor: '#58a6ff', pointBorderColor: '#1c2128', pointBorderWidth: 2
          }
        ]
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: {
            position: 'top', align: 'end',
            labels: { boxWidth: 12, padding: 16, usePointStyle: true, pointStyleWidth: 10 }
          },
          tooltip: {
            ...this._tooltipDefaults(),
            callbacks: {
              label: c => c.raw !== null
                ? ` ${c.dataset.label}: ${c.raw}`
                : ` ${c.dataset.label}: Belum dinilai`
            }
          }
        },
        scales: {
          x: { grid: { color: grid }, ticks: { color: tick, maxRotation: 45, minRotation: 0 } },
          y: {
            min: 0, max: 100, grid: { color: grid },
            ticks: { color: tick, stepSize: 20, callback: v => v }
          }
        }
      }
    });
  }

  /* Bar chart: first try only — performa nyata vs target (bukan secondChance) */
  _buildBarChart() {
    const ctx  = document.getElementById('barChart').getContext('2d');
    const grid = 'rgba(255,255,255,0.055)';
    const tick = '#6e7681';
    const d    = this._getMonthlyPerf();

    const labels = d.labels;
    const actual = d.actual;
    const target = d.target;

    // Update subtitle
    const sub = document.getElementById('bar-subtitle');
    if (sub) sub.textContent = `First-try per pertemuan yang sudah dinilai (${labels.length} pertemuan)`;

    this._barChart = new Chart(ctx, {
      type: 'bar',
      data: {
        labels,
        datasets: [
          {
            label: 'Aktual (First Try)',
            data: actual,
            backgroundColor: 'rgba(111,66,193,0.75)',
            hoverBackgroundColor: 'rgba(111,66,193,0.92)',
            borderRadius: 5, borderSkipped: false,
            barPercentage: 0.55, categoryPercentage: 0.7
          },
          {
            label: 'Target',
            data: target,
            backgroundColor: 'rgba(88,166,255,0.14)',
            hoverBackgroundColor: 'rgba(88,166,255,0.26)',
            borderColor: 'rgba(88,166,255,0.40)', borderWidth: 1,
            borderRadius: 5, borderSkipped: false,
            barPercentage: 0.55, categoryPercentage: 0.7
          }
        ]
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: {
            position: 'top', align: 'end',
            labels: { boxWidth: 12, padding: 12, usePointStyle: true }
          },
          tooltip: {
            ...this._tooltipDefaults(),
            callbacks: {
              label: c => c.raw !== null
                ? ` ${c.dataset.label}: ${c.raw}`
                : ` ${c.dataset.label}: Belum dinilai`
            }
          }
        },
        scales: {
          x: { grid: { display: false }, ticks: { color: tick } },
          y: {
            min: 0, max: 100, grid: { color: grid },
            ticks: { color: tick, stepSize: 20, callback: v => v }
          }
        }
      }
    });
  }

  /* Radar chart: best scores per field (secondChance per field jika diambil, else firstTry) */
  _buildRadarChart() {
    const ctx      = document.getElementById('radarChart').getContext('2d');
    const d        = this._getCompetency();
    const ptColors = ['#9a6dd7', '#58a6ff', '#3fb950', '#d29922', '#f85149'];

    // Update subtitle to show last assessed meeting
    const sub = document.getElementById('radar-subtitle');
    if (sub) sub.textContent = `Rata-rata 5 komponen penilaian · s/d ${d.lastMeeting}`;

    this._radarChart = new Chart(ctx, {
      type: 'radar',
      data: {
        labels: d.labels,
        datasets: [{
          label: 'Kompetensi Saya',
          data: d.scores,
          borderColor: '#9a6dd7',
          backgroundColor: 'rgba(111,66,193,0.12)',
          borderWidth: 2,
          pointBackgroundColor: ptColors,
          pointBorderColor: '#1c2128', pointBorderWidth: 2,
          pointRadius: 5, pointHoverRadius: 7
        }]
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: {
          legend: { display: false },
          tooltip: {
            ...this._tooltipDefaults(),
            callbacks: { label: c => ` ${c.dataset.label}: ${c.raw}` }
          }
        },
        scales: {
          r: {
            min: 0, max: 100,
            angleLines:  { color: 'rgba(255,255,255,0.07)' },
            grid:        { color: 'rgba(255,255,255,0.07)' },
            pointLabels: { color: '#8b949e', font: { size: 11, weight: '500' } },
            ticks:       { display: false, stepSize: 25 }
          }
        }
      }
    });
  }
}
