/* Micro-libreria di grafici SVG leggeri (zero dipendenze CDN, funziona offline). */
window.CP_CHARTS = {
  sparkline(values, color = "var(--accent)", width = 92, height = 28) {
    if (!Array.isArray(values) || values.length < 2) {
      return `<svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" aria-hidden="true">
        <line x1="0" y1="${height / 2}" x2="${width}" y2="${height / 2}" stroke="var(--border-strong)" stroke-dasharray="3 3" stroke-width="1.5"/>
      </svg>`;
    }
    const max = Math.max(...values);
    const min = Math.min(...values);
    const span = max - min || 1;
    const pad = 3;
    const pts = values.map((v, i) => {
      const x = pad + (i / (values.length - 1)) * (width - pad * 2);
      const y = height - pad - ((v - min) / span) * (height - pad * 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });
    const last = pts[pts.length - 1].split(",");
    const areaPts = `${pad},${height - pad} ${pts.join(" ")} ${width - pad},${height - pad}`;
    const gradId = `sg-${Math.random().toString(36).slice(2, 8)}`;
    return `<svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" class="sparkline" aria-hidden="true">
      <defs>
        <linearGradient id="${gradId}" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="${color}" stop-opacity="0.28"/>
          <stop offset="100%" stop-color="${color}" stop-opacity="0.01"/>
        </linearGradient>
      </defs>
      <polygon points="${areaPts}" fill="url(#${gradId})"/>
      <polyline points="${pts.join(" ")}" fill="none" stroke="${color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
      <circle cx="${last[0]}" cy="${last[1]}" r="2.6" fill="${color}"/>
    </svg>`;
  },

  platformBars(breakdown) {
    const entries = [
      { key: "modrinth", label: "Modrinth", color: "#1bd96a", unit: "dl" },
      { key: "curseforge", label: "CurseForge", color: "#f16436", unit: "dl" },
      { key: "fiverr", label: "Fiverr", color: "#3b82f6", unit: "view" },
    ];
    const totals = entries.map((e) => (breakdown && breakdown[e.key] ? breakdown[e.key].downloads_or_views : 0));
    const maxVal = Math.max(...totals, 1);

    return `<div class="mini-bars">
      ${entries.map((e, idx) => {
        const val = totals[idx];
        const count = breakdown && breakdown[e.key] ? breakdown[e.key].count : 0;
        const pct = Math.max(val > 0 ? 6 : 0, Math.round((val / maxVal) * 100));
        return `<div class="mini-bar-row">
          <div class="mini-bar-label">
            <span class="dot" style="background:${e.color}"></span>
            <span>${e.label}</span>
            <span class="muted">(${count})</span>
          </div>
          <div class="mini-bar-track">
            <div class="mini-bar-fill" style="width:${pct}%;background:${e.color}"></div>
          </div>
          <div class="mini-bar-val">${window.cpFormatNum(val)} <span class="muted">${e.unit}</span></div>
        </div>`;
      }).join("")}
    </div>`;
  },

  healthGauge(score) {
    const safe = Math.max(0, Math.min(100, Number(score) || 0));
    const color = safe >= 80 ? "#1bd96a" : safe >= 60 ? "#f59e0b" : "#ef4444";
    const r = 24;
    const c = 2 * Math.PI * r;
    const offset = c - (safe / 100) * c;
    return `<svg width="60" height="60" viewBox="0 0 60 60" class="health-ring" aria-label="Health ${safe}">
      <circle cx="30" cy="30" r="${r}" fill="none" stroke="var(--border-strong)" stroke-width="5"/>
      <circle cx="30" cy="30" r="${r}" fill="none" stroke="${color}" stroke-width="5"
        stroke-linecap="round" stroke-dasharray="${c.toFixed(1)}" stroke-dashoffset="${offset.toFixed(1)}"
        transform="rotate(-90 30 30)"/>
      <text x="30" y="34" text-anchor="middle" font-size="13" font-weight="700" fill="var(--text)">${Math.round(safe)}</text>
    </svg>`;
  },
};
