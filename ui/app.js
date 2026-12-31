/* ModGest — Frontend SPA reattivo (solo dati reali, zero doppioni). */
(() => {
  "use strict";

  const state = {
    view: "home",
    dashboard: null,
    settings: null,
    ideasFilter: "all",
    tgFilter: "all",
    projectFilters: { search: "", platform: "all", segment: "all", sort: "growth_score" },
    mediaQuery: window.matchMedia("(prefers-color-scheme: dark)"),
  };

  /* Helpers */
  const esc = (str) =>
    String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");

  const safeUrl = (url) => {
    const val = String(url || "").trim();
    if (val.startsWith("https://") || val.startsWith("http://")) return val;
    return "";
  };

  const getPlatforms = (p) => (Array.isArray(p?.platforms) && p.platforms.length ? p.platforms : [p?.platform].filter(Boolean));

  const renderPlatformBadges = (p) =>
    getPlatforms(p)
      .filter((plat) => plat && plat !== "both")
      .map((plat) => `<span class="platform-badge ${esc(plat)}">${esc(plat)}</span>`)
      .join(" ");

  window.cpFormatNum = (n) => {
    const num = Number(n) || 0;
    if (num >= 1_000_000) return `${(num / 1_000_000).toFixed(1)}M`;
    if (num >= 1_000) return `${(num / 1_000).toFixed(1)}K`;
    return num.toLocaleString("it-IT");
  };

  const fmtDate = (iso) => {
    if (!iso) return "Mai eseguito";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return iso;
    return d.toLocaleString("it-IT", {
      day: "2-digit",
      month: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
    });
  };

  const icon = (name) => window.CP_ICONS[name] || "";

  const toast = (message, kind = "ok") => {
    const container = document.getElementById("toast-container");
    const el = document.createElement("div");
    el.className = `toast ${kind}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => {
      el.style.opacity = "0";
      el.style.transform = "translateY(6px)";
      el.style.transition = "all 220ms ease";
      setTimeout(() => el.remove(), 240);
    }, 3600);
  };

  async function api(path, options = {}) {
    const res = await fetch(path, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const text = await res.text();
    let data = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      data = { detail: text };
    }
    if (!res.ok) {
      throw new Error(data.detail || data.message || `Errore HTTP ${res.status}`);
    }
    return data;
  }

  /* Tema & Accento */
  function applyTheme(themePref, accentPref) {
    const root = document.documentElement;
    const resolvedTheme =
      themePref === "system" ? (state.mediaQuery.matches ? "dark" : "light") : themePref || "dark";
    root.setAttribute("data-theme", resolvedTheme);
    root.setAttribute("data-accent", accentPref || "modrinth");

    document.querySelectorAll("[data-theme-choice]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.themeChoice === (themePref || "system"));
    });
    document.querySelectorAll("[data-accent-choice]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.accentChoice === (accentPref || "modrinth"));
    });
  }

  state.mediaQuery.addEventListener("change", () => {
    if (state.settings && state.settings.theme === "system") {
      applyTheme("system", state.settings.accent);
    }
  });

  function hydrateIcons() {
    document.querySelectorAll("[data-icon]").forEach((el) => {
      const svg = icon(el.dataset.icon);
      if (svg) el.innerHTML = svg;
    });
    document.querySelectorAll("[data-toggle-secret]").forEach((btn) => {
      btn.innerHTML = icon("eye");
    });
  }

  function switchView(viewName) {
    state.view = viewName;
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${viewName}`));
    document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.view === viewName));
    document.getElementById("sidebar").classList.remove("open");
    document.getElementById("sidebar-backdrop").classList.add("hidden");
    window.scrollTo({ top: 0, behavior: "instant" });
  }

  async function loadAll(forceRefresh = false) {
    const syncBtn = document.getElementById("btn-sync-all");
    const mobileSyncBtn = document.getElementById("mobile-sync-btn");
    const setSpin = (busy) => {
      if (syncBtn) {
        syncBtn.disabled = busy;
        const ic = syncBtn.querySelector(".btn-icon");
        if (ic) ic.classList.toggle("spin", busy);
        const label = syncBtn.querySelector("span:last-child");
        if (label) label.textContent = busy ? "Scansione..." : "Aggiorna Tutto";
      }
      if (mobileSyncBtn) mobileSyncBtn.classList.toggle("spin", busy);
    };

    if (forceRefresh) setSpin(true);
    try {
      const endpoint = forceRefresh ? "/api/sync" : "/api/dashboard";
      const opts = forceRefresh ? { method: "POST" } : {};
      const data = await api(endpoint, opts);
      state.dashboard = data;
      renderAll();
      if (forceRefresh) toast("Sincronizzazione completata!", "ok");
    } catch (err) {
      toast(`Errore caricamento: ${err.message}`, "error");
    } finally {
      if (forceRefresh) setSpin(false);
    }
  }

  async function loadSettings() {
    try {
      const data = await api("/api/settings");
      state.settings = data.settings;
      applyTheme(state.settings.theme, state.settings.accent);
      populateSettingsForm(state.settings);
    } catch (err) {
      toast(`Impossibile leggere impostazioni: ${err.message}`, "error");
    }
  }

  function populateSettingsForm(cfg) {
    const form = document.getElementById("settings-form");
    if (!form || !cfg) return;
    Object.entries(cfg).forEach(([key, value]) => {
      const field = form.elements.namedItem(key);
      if (!field) return;
      if (field.type === "checkbox") {
        field.checked = Boolean(value);
      } else {
        field.value = value ?? "";
      }
    });
  }

  function modeLabel(mode) {
    return (
      {
        live: "Collegato",
        manual: "Locale/CSV",
        imap: "IMAP attivo",
        webhook: "Webhook pronto",
        partial: "Parziale",
        unconfigured: "Non collegato",
        error: "Errore",
      }[mode] || mode
    );
  }

  /* Rendering globale */
  function renderAll() {
    const d = state.dashboard;
    if (!d) return;

    const projects = d.analysis?.projects || [];
    const logs = d.telegram?.logs || [];
    const fiverrMsgs = d.fiverr_messages || [];

    document.getElementById("badge-projects").textContent = projects.length;
    document.getElementById("badge-telegram").textContent = logs.length + fiverrMsgs.length;

    const statuses = Object.values(d.connectors || {});
    const connectedCount = statuses.filter((s) => ["live", "imap", "webhook", "manual"].includes(s.mode)).length;
    const modePill = document.getElementById("sidebar-mode-pill");
    const modeText = document.getElementById("sidebar-mode-text");
    if (modePill && modeText) {
      const dot = modePill.querySelector(".status-dot");
      dot.className = `status-dot ${connectedCount > 0 ? "live" : "unconfigured"}`;
      modeText.textContent = connectedCount > 0 ? `${connectedCount}/3 profili collegati` : "Nessun profilo collegato";
    }

    const banner = document.getElementById("onboarding-banner");
    if (banner) {
      banner.classList.toggle("hidden", connectedCount > 0 || projects.length > 0 || fiverrMsgs.length > 0);
    }

    renderHome();
    renderProjectsTable();
    renderIdeasView();
    renderTelegramView();
  }

  /* --- Render HOME --- */
  function renderHome() {
    const d = state.dashboard;
    const summary = d.analysis?.summary || {};
    const connectors = d.connectors || {};
    const tgStatus = d.telegram?.status || {};

    const hour = new Date().getHours();
    const greet = hour < 12 ? "Buongiorno" : hour < 19 ? "Buon pomeriggio" : "Buonasera";
    const userHint = state.settings?.modrinth_username ? `, @${state.settings.modrinth_username}` : "";
    document.getElementById("welcome-title").textContent = `${greet}${userHint}`;

    const pillItems = [
      { key: "modrinth", label: "Modrinth", info: connectors.modrinth },
      { key: "curseforge", label: "CurseForge", info: connectors.curseforge },
      { key: "fiverr", label: "Fiverr", info: connectors.fiverr },
      { key: "telegram", label: "Telegram", info: tgStatus },
    ];
    document.getElementById("connection-pills").innerHTML = pillItems
      .map((p) => {
        const mode = p.info?.mode || "unconfigured";
        const tip = esc(p.info?.message || "");
        return `<div class="conn-pill" title="${tip}">
          <span class="status-dot ${esc(mode)}"></span>
          <strong>${esc(p.label)}</strong>
          <span>${esc(modeLabel(mode))}</span>
        </div>`;
      })
      .join("");

    const kpis = [
      {
        label: "Download Mod / Pack",
        value: window.cpFormatNum(summary.total_downloads || 0),
        sub: "Modrinth + CurseForge (unificati)",
        ic: "download",
        cls: "green",
      },
      {
        label: "Follower & Like",
        value: window.cpFormatNum(summary.total_followers || 0),
        sub: `${summary.total_projects || 0} progetti unici`,
        ic: "users",
        cls: "orange",
      },
      {
        label: "Messaggi / Ordini Fiverr",
        value: `${(d.fiverr_messages || []).length} msg`,
        sub: `${summary.fiverr_orders || 0} ordini · ${summary.active_orders || 0} attivi`,
        ic: "bag",
        cls: "blue",
      },
      {
        label: "Health Score Medio",
        value: summary.total_projects ? `${summary.avg_health_score || 0}/100` : "—",
        sub: `${summary.high_priority_issues || 0} priorità alte nell'Audit`,
        ic: "heart",
        cls: "",
      },
    ];
    document.getElementById("kpi-grid").innerHTML = kpis
      .map(
        (k) => `<div class="kpi-card">
          <div>
            <div class="kpi-label">${esc(k.label)}</div>
            <div class="kpi-value">${esc(k.value)}</div>
            <div class="kpi-sub">${esc(k.sub)}</div>
          </div>
          <span class="kpi-icon ${k.cls}">${icon(k.ic)}</span>
        </div>`
      )
      .join("");

    const top = d.analysis?.top_performers || [];
    document.getElementById("top-performers-list").innerHTML = top.length
      ? top
          .map(
            (p) => `<div class="item-row" data-open-project="${esc(p.id)}">
              <div class="item-main">
                <div class="item-title">${esc(p.title)}</div>
                <div class="item-meta">
                  ${renderPlatformBadges(p)}
                  <span>${p.platform === "fiverr" ? `${p.orders} ordini` : `${window.cpFormatNum(p.followers)} follower`}</span>
                </div>
              </div>
              <div class="item-metric">
                <strong>${window.cpFormatNum(p.downloads)}</strong>
                <span>${p.platform === "fiverr" ? "view" : "download"} · score ${p.growth_score}</span>
                <div class="mini-progress"><div style="width:${Math.min(100, p.growth_score)}%"></div></div>
              </div>
            </div>`
          )
          .join("")
      : `<div class="empty-state">Nessun progetto caricato. Collega Modrinth o CurseForge in Impostazioni.</div>`;

    const pot = d.analysis?.potential_projects || [];
    document.getElementById("potential-projects-list").innerHTML = pot.length
      ? pot
          .slice(0, 3)
          .map(
            (p) => `<div class="item-row" data-open-project="${esc(p.id)}">
              <div class="item-main">
                <div class="item-title">${esc(p.title)}</div>
                <div class="item-meta">
                  ${renderPlatformBadges(p)}
                  <span>ratio ${p.engagement_ratio}%</span>
                </div>
              </div>
              <div class="item-metric">
                <strong>${p.potential_score}</strong>
                <span>potenziale</span>
              </div>
            </div>`
          )
          .join("")
      : `<div class="empty-state">I progetti ad alto potenziale compariranno dopo la prima sincronizzazione reale.</div>`;

    const audit = (d.analysis?.audit_items || []).slice(0, 4);
    document.getElementById("audit-preview-list").innerHTML = audit.length
      ? audit
          .map(
            (a) => `<div class="item-row" data-open-project="${esc(a.project_id)}">
              <div class="item-main">
                <div class="item-title">${esc(a.title)}</div>
                <div class="item-meta">
                  <span class="pill ${esc(a.severity)}">${esc(a.severity)}</span>
                  <span>${esc(a.project_title)}</span>
                </div>
              </div>
            </div>`
          )
          .join("")
      : `<div class="empty-state">${summary.total_projects ? "Nessuna criticità rilevata sui tuoi progetti!" : "Nessun dato da analizzare."}</div>`;

    const ideas = (d.ideas || []).slice(0, 3);
    document.getElementById("ideas-preview-list").innerHTML = ideas.length
      ? ideas
          .map(
            (idea) => `<div class="item-row static">
              <div class="item-main">
                <div class="item-title">${esc(idea.title)}</div>
                <div class="item-meta">
                  <span class="platform-badge ${esc(idea.platform)}">${esc(idea.platform)}</span>
                  <span>${esc(idea.trend_label)}</span>
                </div>
              </div>
              <div class="item-metric">
                <strong>${idea.score}</strong>
                <span>fit score</span>
              </div>
            </div>`
          )
          .join("")
      : `<div class="empty-state">Le idee vengono generate esclusivamente dai tuoi progetti reali una volta collegati.</div>`;

    const logs = d.telegram?.logs || [];
    const sentCount = logs.filter((l) => l.status === "sent").length;
    document.getElementById("tg-card-status").innerHTML = `
      <div>
        <strong>Telegram: Preimpostato</strong>
        <div class="muted small">${esc(tgStatus.message || "")}</div>
      </div>
      <div class="item-metric">
        <strong>${sentCount}</strong>
        <span>inviati</span>
      </div>`;

    const fiverrMsgs = (d.fiverr_messages || []).slice(0, 3);
    document.getElementById("inbox-preview-list").innerHTML = fiverrMsgs.length
      ? fiverrMsgs
          .map(
            (ev) => `<div class="item-row static">
              <div class="item-main">
                <div class="item-title">${esc(ev.title)}</div>
                <div class="item-meta">
                  <span class="platform-badge fiverr">fiverr</span>
                  <span>${esc(ev.sender || ev.source)}</span>
                </div>
              </div>
              <span class="muted small">${esc(fmtDate(ev.created_at))}</span>
            </div>`
          )
          .join("")
      : `<div class="empty-state">Nessun messaggio Fiverr ricevuto. Collega API/IMAP o Webhook Fiverr in Impostazioni.</div>`;

    document.getElementById("last-scan-pill").textContent = fmtDate(d.last_scan_at);
    document.getElementById("platform-breakdown-bars").innerHTML = window.CP_CHARTS.platformBars(
      d.analysis?.platform_breakdown
    );
    const mcTarget = summary.target_mc_version || "1.21.4";
    document.getElementById("sync-meta-text").textContent = `Target Audit Minecraft: ${mcTarget} · Ultimo scan: ${fmtDate(
      d.last_scan_at
    )}`;
  }

  /* --- Render ANALISI PROGETTI (senza doppioni!) --- */
  function renderProjectsTable() {
    const tbody = document.getElementById("projects-table-body");
    if (!tbody || !state.dashboard) return;

    const all = state.dashboard.analysis?.projects || [];
    const { search, platform, segment, sort } = state.projectFilters;
    const q = search.trim().toLowerCase();

    const filtered = all
      .filter((p) => (platform === "all" ? true : getPlatforms(p).includes(platform)))
      .filter((p) => (segment === "all" ? true : p.segment === segment))
      .filter((p) => {
        if (!q) return true;
        const hay = `${p.title} ${p.summary} ${(p.categories || []).join(" ")} ${(p.loaders || []).join(" ")}`.toLowerCase();
        return hay.includes(q);
      })
      .sort((a, b) => (Number(b[sort]) || 0) - (Number(a[sort]) || 0));

    if (!filtered.length) {
      const msg = all.length
        ? "Nessun progetto corrisponde ai filtri selezionati."
        : "Nessun progetto presente. Vai in Impostazioni e collega i tuoi account Modrinth e CurseForge.";
      tbody.innerHTML = `<tr><td colspan="9"><div class="empty-state">${msg}</div></td></tr>`;
      return;
    }

    const platformColors = { modrinth: "#1bd96a", curseforge: "#f16436", both: "#1bd96a", fiverr: "#3b82f6" };
    tbody.innerHTML = filtered
      .map(
        (p) => `<tr data-open-project="${esc(p.id)}">
          <td>
            <div style="font-weight:600">${esc(p.title)}</div>
            <div class="muted small">${esc(p.item_type)}${p.game_versions?.length ? ` · ${esc(p.game_versions.slice(-2).join(", "))}` : ""}</div>
          </td>
          <td><div style="display:flex;gap:4px;flex-wrap:wrap">${renderPlatformBadges(p)}</div></td>
          <td><span class="pill ${esc(p.segment)}">${esc(p.segment)}</span></td>
          <td>
            <strong>${window.cpFormatNum(p.downloads)}</strong>
            <div class="muted small">${p.platform === "fiverr" ? `${p.orders} ordini · $${p.price_usd}` : `${window.cpFormatNum(p.followers)} follower`}</div>
          </td>
          <td><strong>${p.engagement_ratio}%</strong><div class="muted small">${p.downloads_per_day}/g</div></td>
          <td>${window.CP_CHARTS.sparkline(p.trend_points, platformColors[p.platform] || "var(--accent)")}</td>
          <td><strong>${p.growth_score}</strong></td>
          <td><span class="pill ${p.health_score >= 80 ? "top" : p.health_score >= 60 ? "media" : "alta"}">${p.health_score}/100</span></td>
          <td style="text-align:right"><span class="muted small">Dettagli →</span></td>
        </tr>`
      )
      .join("");
  }

  /* --- Render IDEE & TREND --- */
  function renderIdeasView() {
    const packGrid = document.getElementById("pack-ideas-grid");
    const grid = document.getElementById("ideas-full-grid");
    const savedGrid = document.getElementById("saved-ideas-grid");
    if (!grid || !state.dashboard) return;

    const packs = state.dashboard.pack_ideas || [];
    const ideas = state.dashboard.ideas || [];
    const saved = state.dashboard.saved_ideas || [];
    const savedIds = new Set(saved.map((i) => i.id));

    if (packGrid) {
      const filteredPacks = packs.filter((i) => (state.ideasFilter === "all" ? true : i.platform === state.ideasFilter));
      packGrid.innerHTML = filteredPacks.length
        ? filteredPacks
            .map(
              (pack) => `<article class="idea-card">
                <div class="settings-card-head">
                  <span class="platform-badge ${esc(pack.platform)}">${esc(pack.platform)}</span>
                  <span class="pill top">Appeal ${pack.score}</span>
                </div>
                <h3>${esc(pack.title)}</h3>
                <div class="muted small">${esc(pack.kind)} · ${esc(pack.loader)} · ${esc(pack.mc_version)} · ${esc(pack.trend_label)}</div>
                <p>${esc(pack.rationale)}</p>
                <div class="tag-list">${(pack.tags || []).map((t) => `<span class="tag">#${esc(t)}</span>`).join("")}</div>
                <div class="card-actions split">
                  <button class="btn ${savedIds.has(pack.id) ? "btn-secondary" : "btn-primary"}" data-save-idea="${esc(pack.id)}">
                    <span class="btn-icon">${icon("bookmark")}</span>
                    <span>${savedIds.has(pack.id) ? "Salvata" : "Salva Pack"}</span>
                  </button>
                  <button class="btn btn-secondary" data-send-idea="${esc(pack.id)}">
                    <span class="btn-icon">${icon("telegram")}</span>
                    <span>Promemoria</span>
                  </button>
                </div>
              </article>`
            )
            .join("")
        : `<div class="empty-state" style="grid-column:1/-1">Premi <strong>Genera nuove idee pack</strong> per creare nuovi concept.</div>`;
    }

    const filtered = ideas.filter((i) => (state.ideasFilter === "all" ? true : i.platform === state.ideasFilter));

    grid.innerHTML = filtered.length
      ? filtered
          .map(
            (idea) => `<article class="idea-card">
              <div class="settings-card-head">
                <span class="platform-badge ${esc(idea.platform)}">${esc(idea.platform)}</span>
                <span class="pill top">Score ${idea.score}</span>
              </div>
              <h3>${esc(idea.title)}</h3>
              <div class="muted small">${esc(idea.kind)} · Sforzo: ${esc(idea.effort)} · ${esc(idea.trend_label)}</div>
              <p>${esc(idea.rationale)}</p>
              <div class="tag-list">${(idea.tags || []).map((t) => `<span class="tag">#${esc(t)}</span>`).join("")}</div>
              <div class="card-actions split">
                <button class="btn ${savedIds.has(idea.id) ? "btn-secondary" : "btn-primary"}" data-save-idea="${esc(idea.id)}">
                  <span class="btn-icon">${icon("bookmark")}</span>
                  <span>${savedIds.has(idea.id) ? "Salvata" : "Salva Idea"}</span>
                </button>
                <button class="btn btn-secondary" data-send-idea="${esc(idea.id)}">
                  <span class="btn-icon">${icon("telegram")}</span>
                  <span>Promemoria</span>
                </button>
              </div>
            </article>`
          )
          .join("")
      : `<div class="empty-state" style="grid-column:1/-1">Nessuna idea generata finché non colleghi almeno un profilo con progetti reali.</div>`;

    document.getElementById("saved-ideas-count").textContent = `${saved.length} elementi`;
    savedGrid.innerHTML = saved.length
      ? saved
          .map(
            (idea) => `<article class="idea-card">
              <div class="settings-card-head">
                <span class="platform-badge ${esc(idea.platform)}">${esc(idea.platform)}</span>
                <button class="icon-btn" data-delete-idea="${esc(idea.id)}" title="Rimuovi">${icon("trash")}</button>
              </div>
              <h3>${esc(idea.title)}</h3>
              <p>${esc(idea.rationale)}</p>
            </article>`
          )
          .join("")
      : `<div class="empty-state" style="grid-column:1/-1">Nessuna idea salvata.</div>`;
  }

  /* --- Render MESSAGGI FIVERR & TELEGRAM --- */
  function renderTelegramView() {
    const panel = document.getElementById("tg-summary-panel");
    const list = document.getElementById("tg-logs-list");
    const fvList = document.getElementById("fiverr-messages-list");
    if (!panel || !list || !fvList || !state.dashboard) return;

    const fiverrMsgs = state.dashboard.fiverr_messages || [];
    document.getElementById("fiverr-msg-count").textContent = `${fiverrMsgs.length} messaggi`;
    fvList.innerHTML = fiverrMsgs.length
      ? fiverrMsgs
          .map(
            (ev) => `<div class="log-row">
              <div class="log-row-main">
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
                  <strong>${esc(ev.title)}</strong>
                  <span class="platform-badge fiverr">fiverr</span>
                  <span class="pill subtle">${esc(ev.source)}</span>
                </div>
                <div class="muted small" style="margin-top:3px">Da: ${esc(ev.sender || "Fiverr")}</div>
                <div class="log-preview">${esc(ev.body)}</div>
              </div>
              <div class="muted small" style="white-space:nowrap">${esc(fmtDate(ev.created_at))}</div>
            </div>`
          )
          .join("")
      : `<div class="empty-state">Nessun messaggio Fiverr ancora ricevuto. Configura Endpoint API Fiverr, Email IMAP o Webhook nelle Impostazioni.</div>`;

    const tg = state.dashboard.telegram || {};
    const status = tg.status || {};
    const logs = tg.logs || [];
    const sent = logs.filter((l) => l.status === "sent").length;
    const err = logs.filter((l) => l.status === "error").length;

    panel.innerHTML = `
      <h3>Stato Bot Telegram (Preimpostato)</h3>
      <div style="display:flex;align-items:center;gap:8px;margin:8px 0">
        <span class="status-dot ${esc(status.mode || "live")}"></span>
        <strong>Bot Gestito da ModGest</strong>
      </div>
      <p class="muted small" style="margin:0 0 12px">${esc(status.message || "")}</p>
      <div class="detail-metrics-grid" style="grid-template-columns:repeat(2,1fr);margin:0">
        <div class="detail-metric"><span class="muted small">Inviati</span><strong>${sent}</strong></div>
        <div class="detail-metric"><span class="muted small">Errori</span><strong>${err}</strong></div>
      </div>`;

    const filtered = logs.filter((l) => (state.tgFilter === "all" ? true : l.category === state.tgFilter));
    list.innerHTML = filtered.length
      ? filtered
          .map(
            (l) => `<div class="log-row">
              <div class="log-row-main">
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
                  <strong>${esc(l.title)}</strong>
                  <span class="pill ${esc(l.status)}">${esc(l.status)}</span>
                  <span class="pill subtle">${esc(l.category)}</span>
                </div>
                <div class="log-preview">${esc(l.preview)}</div>
                ${l.detail ? `<div class="muted small" style="margin-top:6px">${esc(l.detail)}</div>` : ""}
              </div>
              <div class="muted small" style="white-space:nowrap">${esc(fmtDate(l.created_at))}</div>
            </div>`
          )
          .join("")
      : `<div class="empty-state">Nessun invio Telegram registrato.</div>`;
  }

  /* --- Modal Dettaglio Progetto (con DOPPIO pulsante Modrinth + CurseForge!) --- */
  function openProjectModal(projectId) {
    const p = (state.dashboard?.analysis?.projects || []).find((x) => x.id === projectId);
    if (!p) return;

    const pUrls = p.platform_urls || {};
    const mrUrl = safeUrl(pUrls.modrinth || (p.platform === "modrinth" ? p.url : ""));
    const cfUrl = safeUrl(pUrls.curseforge || (p.platform === "curseforge" ? p.url : ""));
    const fvUrl = safeUrl(pUrls.fiverr || (p.platform === "fiverr" ? p.url : ""));
    const pStats = p.platform_stats || {};

    document.getElementById("project-modal-title").innerHTML = `
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
        ${renderPlatformBadges(p)}
        <span class="pill ${esc(p.segment)}">${esc(p.segment)}</span>
      </div>
      <h3 style="margin-top:6px">${esc(p.title)}</h3>`;

    const issues = p.audit_issues || [];
    const canDelete = p.platform === "fiverr" && (p.source === "manual" || p.source === "csv");

    const statsSplitHtml =
      pStats.modrinth && pStats.curseforge
        ? `<div class="muted small" style="margin-bottom:10px">
            <strong>Modrinth:</strong> ${window.cpFormatNum(pStats.modrinth.downloads)} dl · ${window.cpFormatNum(pStats.modrinth.followers)} follower &nbsp;|&nbsp;
            <strong>CurseForge:</strong> ${window.cpFormatNum(pStats.curseforge.downloads)} dl · ${window.cpFormatNum(pStats.curseforge.followers)} like
          </div>`
        : "";

    document.getElementById("project-modal-body").innerHTML = `
      <p style="margin-top:0;color:var(--text-secondary)">${esc(p.summary || "Nessuna descrizione disponibile.")}</p>
      <div style="display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap;padding:12px 14px;background:var(--bg-elevated);border:1px solid var(--border);border-radius:12px">
        <div style="display:flex;align-items:center;gap:14px">
          ${window.CP_CHARTS.healthGauge(p.health_score)}
          <div>
            <strong>Health Score: ${p.health_score}/100</strong>
            <div class="muted small">Aggiornato: ${esc(fmtDate(p.updated_at))}</div>
          </div>
        </div>
        <div>${window.CP_CHARTS.sparkline(p.trend_points, "var(--accent)", 160, 44)}</div>
      </div>

      <div class="detail-metrics-grid">
        <div class="detail-metric"><span class="muted small">${p.platform === "fiverr" ? "Views" : "Download Totali"}</span><strong>${window.cpFormatNum(p.downloads)}</strong></div>
        <div class="detail-metric"><span class="muted small">${p.platform === "fiverr" ? "Salvataggi" : "Follower / Like"}</span><strong>${window.cpFormatNum(p.followers)}</strong></div>
        <div class="detail-metric"><span class="muted small">Growth Score</span><strong>${p.growth_score}</strong></div>
        <div class="detail-metric"><span class="muted small">Potenziale</span><strong>${p.potential_score}</strong></div>
      </div>

      ${statsSplitHtml}
      ${p.platform === "fiverr" ? `<div class="muted small" style="margin-bottom:10px">Ordini: <strong>${p.orders}</strong> (${p.active_orders} attivi) · Prezzo base: <strong>$${p.price_usd}</strong> · Consegna: <strong>${p.delivery_days}g</strong> · Rating: <strong>${p.rating}★</strong></div>` : `<div class="tag-list" style="margin-bottom:12px">${(p.loaders || []).map((l) => `<span class="tag">${esc(l)}</span>`).join("")}${(p.game_versions || []).map((v) => `<span class="tag">${esc(v)}</span>`).join("")}${(p.categories || []).map((c) => `<span class="tag">#${esc(c)}</span>`).join("")}</div>`}

      <h4 style="margin:14px 0 8px">Audit &amp; Consigli Pratici</h4>
      <div class="mini-list">
        ${issues.length ? issues.map((iss) => `<div class="item-row static">
          <div class="item-main">
            <div class="item-title"><span class="pill ${esc(iss.severity)}" style="margin-right:6px">${esc(iss.severity)}</span>${esc(iss.title)}</div>
            <div class="muted small" style="margin-top:4px">${esc(iss.recommendation)}</div>
          </div>
        </div>`).join("") : `<div class="empty-state">Nessun problema rilevato!</div>`}
      </div>

      <div class="modal-actions" style="margin-top:16px;flex-wrap:wrap">
        ${canDelete ? `<button class="btn btn-ghost" style="margin-right:auto;color:var(--danger)" id="btn-delete-gig-modal" data-gig-id="${esc(p.id)}">Elimina Gig</button>` : ""}
        ${mrUrl ? `<a href="${esc(mrUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary">Apri su Modrinth</a>` : ""}
        ${cfUrl ? `<a href="${esc(cfUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary">Apri su CurseForge</a>` : ""}
        ${fvUrl && !mrUrl && !cfUrl ? `<a href="${esc(fvUrl)}" target="_blank" rel="noopener noreferrer" class="btn btn-secondary">Apri su Fiverr</a>` : ""}
        <button class="btn btn-primary" data-close-modal="project-modal">Chiudi</button>
      </div>`;

    document.getElementById("project-modal").classList.remove("hidden");
  }

  /* Event Bindings */
  function bindEvents() {
    document.querySelectorAll(".nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });
    document.getElementById("mobile-menu-btn").addEventListener("click", () => {
      document.getElementById("sidebar").classList.toggle("open");
      document.getElementById("sidebar-backdrop").classList.toggle("hidden");
    });
    document.getElementById("sidebar-backdrop").addEventListener("click", () => {
      document.getElementById("sidebar").classList.remove("open");
      document.getElementById("sidebar-backdrop").classList.add("hidden");
    });

    document.querySelectorAll("[data-goto]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const seg = btn.dataset.filterSeg;
        if (seg) {
          state.projectFilters.segment = seg;
          document.getElementById("filter-segment").value = seg;
          renderProjectsTable();
        }
        switchView(btn.dataset.goto);
      });
    });

    document.getElementById("btn-sync-all").addEventListener("click", () => loadAll(true));
    document.getElementById("mobile-sync-btn").addEventListener("click", () => loadAll(true));

    // Genera nuove idee pack
    document.getElementById("btn-refresh-packs").addEventListener("click", async () => {
      const btn = document.getElementById("btn-refresh-packs");
      const ic = btn.querySelector(".btn-icon");
      btn.disabled = true;
      if (ic) ic.classList.add("spin");
      try {
        const res = await api("/api/ideas/packs/refresh", { method: "POST" });
        if (state.dashboard) state.dashboard.pack_ideas = res.pack_ideas || [];
        renderIdeasView();
        toast("Nuove idee di pack generate!", "ok");
      } catch (err) {
        toast(`Errore generazione pack: ${err.message}`, "error");
      } finally {
        btn.disabled = false;
        if (ic) ic.classList.remove("spin");
      }
    });

    // Poll messaggi reali Fiverr
    const pollFiverr = async () => {
      try {
        const res = await api("/api/fiverr/poll-messages", { method: "POST" });
        toast(res.message, res.ok ? "ok" : "warn");
        await loadAll(false);
      } catch (e) {
        toast(`Errore Fiverr: ${e.message}`, "error");
      }
    };
    document.getElementById("btn-poll-imap").addEventListener("click", pollFiverr);
    document.getElementById("btn-poll-fiverr-home").addEventListener("click", pollFiverr);

    // Telegram actions
    document.getElementById("btn-test-tg-home").addEventListener("click", async () => {
      try {
        const res = await api("/api/telegram/test", { method: "POST" });
        toast(res.ok ? "Messaggio di test inviato su Telegram!" : res.message || "Errore invio Telegram.", res.ok ? "ok" : "warn");
        await loadAll(false);
      } catch (e) {
        toast(`Errore test Telegram: ${e.message}`, "error");
      }
    });

    const sendReport = async () => {
      try {
        const res = await api("/api/telegram/report", { method: "POST" });
        toast(res.ok ? "Report Stato Progetti inviato!" : res.message || "Errore invio report.", res.ok ? "ok" : "warn");
        await loadAll(false);
      } catch (e) {
        toast(`Errore invio report: ${e.message}`, "error");
      }
    };
    document.getElementById("btn-send-report-home").addEventListener("click", sendReport);
    document.getElementById("btn-send-report-tg").addEventListener("click", sendReport);

    document.getElementById("btn-clear-tg-logs").addEventListener("click", async () => {
      try {
        await api("/api/telegram/logs", { method: "DELETE" });
        toast("Log Telegram svuotato.", "ok");
        await loadAll(false);
      } catch (e) {
        toast(`Errore: ${e.message}`, "error");
      }
    });

    // Filters on Projects
    document.getElementById("project-search").addEventListener("input", (e) => {
      state.projectFilters.search = e.target.value;
      renderProjectsTable();
    });
    document.getElementById("filter-platform").addEventListener("change", (e) => {
      state.projectFilters.platform = e.target.value;
      renderProjectsTable();
    });
    document.getElementById("filter-segment").addEventListener("change", (e) => {
      state.projectFilters.segment = e.target.value;
      renderProjectsTable();
    });
    document.getElementById("sort-projects").addEventListener("change", (e) => {
      state.projectFilters.sort = e.target.value;
      renderProjectsTable();
    });

    document.getElementById("ideas-filter-chips").addEventListener("click", (e) => {
      const chip = e.target.closest("[data-platform]");
      if (!chip) return;
      state.ideasFilter = chip.dataset.platform;
      document.querySelectorAll("#ideas-filter-chips .chip").forEach((c) => c.classList.toggle("active", c === chip));
      renderIdeasView();
    });
    document.getElementById("tg-filter-chips").addEventListener("click", (e) => {
      const chip = e.target.closest("[data-cat]");
      if (!chip) return;
      state.tgFilter = chip.dataset.cat;
      document.querySelectorAll("#tg-filter-chips .chip").forEach((c) => c.classList.toggle("active", c === chip));
      renderTelegramView();
    });

    document.body.addEventListener("click", async (e) => {
      const closeBtn = e.target.closest("[data-close-modal]");
      if (closeBtn) {
        document.getElementById(closeBtn.dataset.closeModal).classList.add("hidden");
        return;
      }
      if (e.target.classList.contains("modal-overlay")) {
        e.target.classList.add("hidden");
        return;
      }

      const openProj = e.target.closest("[data-open-project]");
      if (openProj) {
        openProjectModal(openProj.dataset.openProject);
        return;
      }

      const saveIdeaBtn = e.target.closest("[data-save-idea]");
      if (saveIdeaBtn) {
        const allIdeas = [...(state.dashboard?.pack_ideas || []), ...(state.dashboard?.ideas || [])];
        const idea = allIdeas.find((i) => i.id === saveIdeaBtn.dataset.saveIdea);
        if (!idea) return;
        try {
          await api("/api/ideas/save", { method: "POST", body: JSON.stringify(idea) });
          toast("Idea salvata!", "ok");
          await loadAll(false);
        } catch (err) {
          toast(`Errore: ${err.message}`, "error");
        }
        return;
      }

      const delIdeaBtn = e.target.closest("[data-delete-idea]");
      if (delIdeaBtn) {
        try {
          await api(`/api/ideas/${encodeURIComponent(delIdeaBtn.dataset.deleteIdea)}`, { method: "DELETE" });
          toast("Idea rimossa.", "ok");
          await loadAll(false);
        } catch (err) {
          toast(`Errore: ${err.message}`, "error");
        }
        return;
      }

      const sendIdeaBtn = e.target.closest("[data-send-idea]");
      if (sendIdeaBtn) {
        const allIdeas = [...(state.dashboard?.pack_ideas || []), ...(state.dashboard?.ideas || [])];
        const idea = allIdeas.find((i) => i.id === sendIdeaBtn.dataset.sendIdea);
        if (!idea) return;
        try {
          const res = await api("/api/telegram/forward", {
            method: "POST",
            body: JSON.stringify({
              source: idea.platform,
              title: `Promemoria Idea: ${idea.title}`,
              body: `${idea.rationale}\nSforzo: ${idea.effort} | Fit score: ${idea.score}`,
            }),
          });
          toast(res.ok ? "Idea inviata su Telegram!" : res.message || "Errore Telegram.", res.ok ? "ok" : "warn");
          await loadAll(false);
        } catch (err) {
          toast(`Errore: ${err.message}`, "error");
        }
        return;
      }

      const delGigBtn = e.target.closest("#btn-delete-gig-modal");
      if (delGigBtn) {
        try {
          await api(`/api/fiverr/gigs/${encodeURIComponent(delGigBtn.dataset.gigId)}`, { method: "DELETE" });
          document.getElementById("project-modal").classList.add("hidden");
          toast("Gig eliminato.", "ok");
          await loadAll(false);
        } catch (err) {
          toast(`Errore: ${err.message}`, "error");
        }
      }
    });

    // Fiverr Modals
    document.getElementById("btn-open-gig").addEventListener("click", () => {
      document.getElementById("gig-modal").classList.remove("hidden");
    });
    document.getElementById("btn-open-csv").addEventListener("click", () => {
      document.getElementById("csv-modal").classList.remove("hidden");
    });
    document.getElementById("gig-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fd = new FormData(e.target);
      const payload = Object.fromEntries(fd.entries());
      try {
        await api("/api/fiverr/gigs", { method: "POST", body: JSON.stringify(payload) });
        document.getElementById("gig-modal").classList.add("hidden");
        e.target.reset();
        toast("Gig Fiverr salvato!", "ok");
        await loadAll(false);
      } catch (err) {
        toast(`Errore salvataggio gig: ${err.message}`, "error");
      }
    });
    document.getElementById("csv-file-input").addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      document.getElementById("csv-text-input").value = await file.text();
    });
    document.getElementById("btn-submit-csv").addEventListener("click", async () => {
      const csv_content = document.getElementById("csv-text-input").value.trim();
      if (!csv_content) {
        toast("Incolla o carica prima un file CSV.", "warn");
        return;
      }
      try {
        const res = await api("/api/fiverr/import-csv", {
          method: "POST",
          body: JSON.stringify({ csv_content }),
        });
        toast(res.message, res.ok ? "ok" : "warn");
        if (res.ok) {
          document.getElementById("csv-modal").classList.add("hidden");
          await loadAll(false);
        }
      } catch (err) {
        toast(`Errore import CSV: ${err.message}`, "error");
      }
    });

    document.querySelectorAll("[data-theme-choice]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (!state.settings) state.settings = {};
        state.settings.theme = btn.dataset.themeChoice;
        applyTheme(state.settings.theme, state.settings.accent);
      });
    });
    document.querySelectorAll("[data-accent-choice]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (!state.settings) state.settings = {};
        state.settings.accent = btn.dataset.accentChoice;
        applyTheme(state.settings.theme, state.settings.accent);
      });
    });

    document.querySelectorAll("[data-toggle-secret]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const input = btn.previousElementSibling;
        if (!input) return;
        const showing = input.type === "text";
        input.type = showing ? "password" : "text";
        btn.innerHTML = icon(showing ? "eye" : "eyeOff");
      });
    });

    document.getElementById("btn-save-test-settings").addEventListener("click", async () => {
      const btn = document.getElementById("btn-save-test-settings");
      btn.disabled = true;
      const form = document.getElementById("settings-form");
      const payload = {
        theme: state.settings?.theme || "system",
        accent: state.settings?.accent || "modrinth",
      };
      for (const el of form.elements) {
        if (!el.name) continue;
        payload[el.name] = el.type === "checkbox" ? el.checked : el.value;
      }

      try {
        const res = await api("/api/settings/save-and-test", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        state.settings = res.settings;
        applyTheme(state.settings.theme, state.settings.accent);
        populateSettingsForm(state.settings);
        renderTestResults(res.tests);
        toast("Impostazioni salvate e connessioni verificate!", "ok");
        await loadAll(false);
      } catch (err) {
        toast(`Errore salvataggio: ${err.message}`, "error");
      } finally {
        btn.disabled = false;
      }
    });
  }

  function renderTestResults(tests) {
    const panel = document.getElementById("test-results-panel");
    if (!tests) return;
    panel.classList.remove("hidden");
    const labels = {
      modrinth: "Modrinth",
      curseforge: "CurseForge",
      fiverr: "Fiverr",
      telegram: "Telegram",
    };
    panel.innerHTML = Object.entries(tests)
      .map(
        ([k, v]) => `<div class="test-res-card ${v.ok ? "ok" : "fail"}">
          <div style="display:flex;align-items:center;gap:7px;margin-bottom:4px">
            <span class="status-dot ${esc(v.mode || (v.ok ? "live" : "error"))}"></span>
            <strong>${esc(labels[k] || k)}</strong>
            <span class="pill subtle" style="margin-left:auto">${esc(modeLabel(v.mode))}</span>
          </div>
          <div class="muted small">${esc(v.message)}</div>
        </div>`
      )
      .join("");
  }

  async function init() {
    hydrateIcons();
    bindEvents();
    await loadSettings();
    await loadAll(false);
  }

  init();
})();
