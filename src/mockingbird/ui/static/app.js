const instrument = document.getElementById("instrument");
const clock = document.getElementById("clock");
const date = document.getElementById("date");
const stateEl = document.getElementById("state");
const muteEl = document.getElementById("mute");
const listenEl = document.getElementById("listen");
const wakeEl = document.getElementById("wake");
const quietEl = document.getElementById("quiet");
const servicesEl = document.getElementById("services");
const transcriptEl = document.getElementById("transcript");
const responseEl = document.getElementById("response");
const faultEl = document.getElementById("fault");
const demoEl = document.getElementById("demo");
const dashboardEl = document.getElementById("view-HOME");
const detailEl = document.getElementById("view-detail");
const detailTitle = document.getElementById("detail-title");
const detailFreshness = document.getElementById("detail-freshness");
const detailBody = document.getElementById("detail-body");

let csrfToken = "";
let currentView = "HOME";

function tickClock() {
  const now = new Date();
  clock.textContent = now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  date.textContent = now.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" });
}

function wakeLabel(status, muted) {
  const labels = {
    disabled: "Wake detector disabled",
    loading: "Wake detector loading",
    listening: "Listening for activation",
    detected: "Wake phrase detected",
    recording: "Recording command",
    suppressed: "Wake detector suppressed",
    muted: "Microphone muted",
    error: "Wake detector error",
  };
  return labels[status] || (muted ? "Microphone muted" : "Wake detector disabled");
}

function renderRuntime(snapshot) {
  const state = snapshot.state || "IDLE";
  instrument.dataset.state = state;
  stateEl.textContent = state;
  muteEl.hidden = !snapshot.muted;
  listenEl.hidden = !snapshot.listening;
  demoEl.hidden = !snapshot.demo_mode;
  quietEl.hidden = !snapshot.quiet_mode;
  wakeEl.textContent = wakeLabel(snapshot.wake_status, snapshot.muted);
  transcriptEl.textContent = snapshot.transcript || "Waiting.";
  responseEl.textContent = snapshot.response || "Idle.";
  const providers = snapshot.providers || {};
  const available = Object.keys(providers).filter((kind) => providers[kind] && providers[kind].available);
  servicesEl.textContent = available.length ? available.join(", ") + " ready" : "Services unavailable";
  if (snapshot.presentation && snapshot.presentation.view && snapshot.presentation.view !== currentView) {
    showView(snapshot.presentation.view, false);
  }
  if (snapshot.presentation) {
    document.documentElement.style.setProperty("--brightness", String(snapshot.presentation.brightness || 1));
    document.documentElement.style.setProperty("--scale", String(snapshot.presentation.text_scale || 1));
    document.body.classList.toggle("reduced-motion", Boolean(snapshot.presentation.reduced_motion));
    if (snapshot.presentation.appearance === "day") {
      document.body.style.background = "#10151a";
    }
  }
  if (snapshot.last_error) {
    faultEl.hidden = false;
    faultEl.textContent = snapshot.last_error;
  } else {
    faultEl.hidden = true;
  }
}

function widgetSize(widget) {
  const id = widget.id || widget;
  const size = widget.size;
  if (id === "header" || id === "voice") return "full";
  if (size === "expanded" || size === "large" || id === "weather" || id === "agenda") return "large";
  if (size === "compact" || size === "small" || id === "notifications") return "small";
  return "medium";
}

function freshnessLabel(widget) {
  if (widget.simulated) return "simulated data";
  if (widget.stale) return "cached data, stale";
  if (widget.freshness === "cached") return "cached data";
  if (widget.freshness === "unavailable") return "unavailable";
  if (widget.freshness === "error") return "error";
  if (widget.freshness === "empty") return "empty";
  return "live data";
}

function widgetBody(widget) {
  const data = widget.data || {};
  if (!widget.visible) return data.summary || "Hidden on the shared display.";
  if (widget.id === "weather") {
    if (data.temperature == null) return data.detail || "Weather unavailable.";
    const alert = (data.alerts && data.alerts.length) ? " · alerts active" : "";
    return data.temperature + "° · " + (data.condition || "") + " · high " + data.high + " / low " + data.low +
      " · precip " + data.precipitation_probability + "%" + alert;
  }
  if (widget.id === "agenda") {
    const events = data.events || [];
    if (!events.length) return "No events today.";
    return events.slice(0, 4).map((event) => event.title).join(" · ");
  }
  if (widget.id === "household") {
    const chores = (data.chores || []).map((item) => item.title);
    return chores.length ? chores.join(" · ") : "No outstanding chores.";
  }
  if (widget.id === "shopping") {
    return (data.count || 0) + " items" + ((data.recent || []).length ? " · " + data.recent.map((item) => item.name).join(", ") : "");
  }
  if (widget.id === "notifications") {
    return (data.unread || 0) + " unread" + ((data.items || []).length ? " · " + data.items[0].title : "");
  }
  if (widget.id === "media") {
    return (data.playing ? "Playing " : "Paused ") + (data.title || "nothing");
  }
  if (widget.id === "gamehendge" || widget.id === "infra-hosts") {
    const hosts = data.hosts || [];
    if (!hosts.length) return data.detail || "Telemetry unavailable.";
    const online = hosts.filter((host) => host.up).length;
    return online + " / " + hosts.length + " hosts online";
  }
  if (widget.type === "storage_capacity") {
    if (data.free_bytes == null) return data.detail || "Storage metrics unavailable.";
    return "Free " + data.free_bytes + (data.disk_health ? " · disk health " + data.disk_health : "");
  }
  if (widget.type === "model_status" || widget.type === "service_health") {
    if (data.model) return (data.ready === false ? "unavailable" : "ready") + " · " + data.model;
    if (data.models) return data.models.length + " models · loaded " + ((data.loaded || []).length);
    return data.detail || data.maturity || "Status unavailable.";
  }
  if (widget.type === "application_launcher") {
    return data.launcher_url ? "Registered launcher" : "Launcher URL not commissioned";
  }
  if (widget.type === "room_overview") {
    const areas = data.areas || {};
    const names = Object.keys(areas).map((key) => areas[key]);
    return names.length ? names.join(" · ") : "No approved rooms.";
  }
  if (widget.type === "alert_summary") {
    const alerts = data.alerts || [];
    return alerts.length ? alerts.length + " active alerts" : "No active alerts.";
  }
  if (widget.type === "job_status") {
    return data.summary || data.detail || "Job status unavailable.";
  }
  if (widget.type === "numeric_metric" || widget.type === "sensor_value") {
    if (data.value != null) return String(data.value) + (data.unit ? " " + data.unit : "");
    return data.detail || data.state || "Metric unavailable.";
  }
  if (widget.type === "percentage_gauge") {
    if (data.percent != null) return data.percent + "%";
    return data.detail || "Gauge unavailable.";
  }
  if (widget.type === "timeseries" || widget.type === "sparkline") {
    return data.detail || "Historical series unavailable.";
  }
  if (widget.type === "resource_utilization") {
    const hosts = data.hosts || [];
    if (!hosts.length) return data.detail || "Resource metrics unavailable.";
    return hosts.filter((host) => host.up).length + " / " + hosts.length + " hosts reporting";
  }
  if (widget.type === "entity_state" || widget.type === "device_summary") {
    return data.detail || data.state || "Entity state unavailable.";
  }
  if (widget.type === "scene_selector") {
    return data.detail || "No approved scenes.";
  }
  if (widget.type === "backup_status") {
    return data.detail || "Backup status unavailable.";
  }
  if (widget.type === "action_receipt") {
    return data.detail || "No authorized receipts.";
  }
  if (widget.type === "status_list") {
    return data.detail || data.summary || "";
  }
  if (widget.id === "header") {
    return (data.profile || "household") + " profile · " + (data.view || "HOME");
  }
  if (widget.id === "reminders") {
    const items = data.items || [];
    return items.length ? items.map((item) => item.title).join(" · ") : "No reminders.";
  }
  if (widget.id === "inbox") {
    return data.summary || data.detail || "Private email is hidden.";
  }
  if (widget.id === "tasks") {
    const tasks = data.tasks || [];
    if (!tasks.length) return data.detail || "No tasks.";
    return tasks.slice(0, 6).map((item) => item.content || item.title).join(" · ");
  }
  return data.detail || "";
}

function renderLauncher(presentation) {
  const launcher = document.getElementById("view-LAUNCHER");
  const detail = document.getElementById("view-detail");
  if (!launcher) return;
  const active = presentation && (presentation.view === "LAUNCHER" || presentation.fullscreen);
  launcher.hidden = !active;
  if (active) {
    dashboardEl.hidden = true;
    if (detail) detail.hidden = true;
    document.getElementById("launcher-title").textContent =
      presentation.selected_application || "Registered application";
    const link = document.getElementById("launcher-link");
    if (presentation.launcher_url) {
      link.hidden = false;
      link.href = presentation.launcher_url;
      link.textContent = "Open " + (presentation.selected_application || "application");
    } else {
      link.hidden = true;
    }
  }
}

function renderDashboard(payload) {
  dashboardEl.innerHTML = "";
  if (payload.presentation) renderLauncher(payload.presentation);
  const homeIds = new Set((payload.presentation && payload.presentation.widget_order) || []);
  (payload.widgets || []).forEach((widget) => {
    if (widget.id === "voice") return;
    if (homeIds.size && !homeIds.has(widget.id)) return;
    const article = document.createElement("article");
    article.className = "widget";
    article.dataset.size = widgetSize(widget);
    const title = document.createElement("h2");
    title.textContent = widget.title;
    const freshness = document.createElement("p");
    freshness.className = "freshness " + (widget.freshness || "");
    freshness.textContent = freshnessLabel(widget);
    const body = document.createElement("p");
    body.className = widget.id === "weather" ? "metric" : "";
    body.textContent = widgetBody(widget);
    article.appendChild(title);
    article.appendChild(freshness);
    article.appendChild(body);
    dashboardEl.appendChild(article);
  });
}

function renderDetail(view, payload) {
  detailTitle.textContent = view;
  if (view === "APPLICATIONS") {
    renderApplications();
    return;
  }
  if (view === "SETTINGS") {
    renderCommissioning();
    return;
  }
  const widget = (payload.widgets || []).find((item) => item.id === view.toLowerCase()) ||
    (payload.widgets || []).find((item) => view === "CALENDAR" && item.id === "agenda") ||
    (payload.widgets || []).find((item) => view === "CHORES" && item.id === "household") ||
    (payload.widgets || []).find((item) => view === "GAMEHENDGE" && item.id === "gamehendge");
  if (!widget) {
    detailFreshness.textContent = "unavailable";
    detailBody.textContent = view === "KNOWLEDGE"
      ? "No knowledge source is configured."
      : "No structured data for this view.";
    return;
  }
  detailFreshness.textContent = freshnessLabel(widget);
  detailBody.textContent = widgetBody(widget);
}

async function renderApplications() {
  detailFreshness.textContent = "registered applications";
  detailBody.innerHTML = "";
  try {
    const payload = await fetchJson("/api/v1/applications");
    const list = document.createElement("ul");
    list.className = "plain-list";
    (payload.applications || []).forEach((application) => {
      const item = document.createElement("li");
      item.textContent = application.display_name + " · " + application.maturity +
        (application.enabled ? "" : " · disabled");
      list.appendChild(item);
    });
    detailBody.appendChild(list);
  } catch (error) {
    detailBody.textContent = "Application registry is unavailable.";
  }
}

async function renderCommissioning() {
  detailFreshness.textContent = "authenticated commissioning";
  detailBody.innerHTML = "";
  try {
    const payload = await fetchJson("/api/v1/integrations/commission");
    const intro = document.createElement("p");
    intro.className = "muted";
    intro.textContent = "Stored secret values are never displayed. Connection tests use registered applications only.";
    detailBody.appendChild(intro);
    (payload.data && payload.data.integrations ? payload.data.integrations : []).forEach((item) => {
      const row = document.createElement("article");
      row.className = "commission-row";
      const title = document.createElement("h2");
      title.textContent = item.display_name || item.identifier;
      const meta = document.createElement("p");
      meta.textContent = [
        item.enabled ? "enabled" : "disabled",
        item.maturity,
        item.missing_credentials ? "missing credentials" : "credentials ready or unused",
        item.connection_health || "unverified",
      ].join(" · ");
      const widgets = document.createElement("p");
      widgets.className = "muted";
      widgets.textContent = "Widgets: " + ((item.widgets || []).join(", ") || "none");
      const test = document.createElement("button");
      test.type = "button";
      test.textContent = "Test " + (item.display_name || item.identifier);
      test.addEventListener("click", () => {
        fetchJson("/api/v1/integrations/test", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: item.identifier }),
        }).then((result) => {
          meta.textContent = result.spoken || "Test complete.";
        }).catch(() => {
          meta.textContent = "Connection test failed.";
        });
      });
      row.appendChild(title);
      row.appendChild(meta);
      row.appendChild(widgets);
      if (item.credential_instructions) {
        const help = document.createElement("p");
        help.className = "muted";
        help.textContent = item.credential_instructions;
        row.appendChild(help);
      }
      row.appendChild(test);
      detailBody.appendChild(row);
    });
  } catch (error) {
    detailBody.textContent = "Integration commissioning requires an authenticated operator session.";
  }
}

async function fetchJson(path, options) {
  const headers = Object.assign({}, (options && options.headers) || {});
  if (csrfToken && options && options.method && options.method !== "GET") {
    headers["X-CSRF-Token"] = csrfToken;
  }
  const response = await fetch(path, Object.assign({ credentials: "same-origin" }, options || {}, { headers }));
  if (!response.ok) {
    throw new Error("request failed");
  }
  return response.json();
}

async function refreshDashboard() {
  const payload = await fetchJson("/api/v1/dashboard");
  renderDashboard(payload);
  if (currentView !== "HOME") {
    renderDetail(currentView, payload);
  }
  if (payload.presentation) {
    document.documentElement.style.setProperty("--brightness", String(payload.presentation.brightness || 1));
  }
}

function showView(view, persist) {
  currentView = view;
  instrument.dataset.view = view;
  document.querySelectorAll(".views button").forEach((item) => {
    item.classList.toggle("active", item.getAttribute("data-view") === view);
  });
  const home = view === "HOME";
  const launcher = document.getElementById("view-LAUNCHER");
  if (launcher) launcher.hidden = view !== "LAUNCHER";
  dashboardEl.hidden = !home;
  detailEl.hidden = home || view === "LAUNCHER";
  if (!home) {
    refreshDashboard().catch(() => {
      faultEl.hidden = false;
      faultEl.textContent = "Display could not load " + view + ".";
    });
  }
  if (persist) {
    fetchJson("/api/v1/presentation", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ view: view, persist: true }),
    }).catch(() => {});
  }
}

document.querySelectorAll(".views button").forEach((button) => {
  button.addEventListener("click", () => {
    showView(button.getAttribute("data-view"), true);
  });
});

const launcherReturn = document.getElementById("launcher-return");
if (launcherReturn) {
  launcherReturn.addEventListener("click", () => {
    fetchJson("/api/v1/intent", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: "Return to Mockingbird." }),
    }).then(() => showView("HOME", true)).catch(() => showView("HOME", true));
  });
}

async function startSession() {
  try {
    const session = await fetchJson("/api/v1/session", { method: "POST" });
    csrfToken = session.csrf_token || "";
  } catch (error) {
    csrfToken = "";
  }
}

tickClock();
setInterval(tickClock, 1000);

startSession().then(() => {
  refreshDashboard().catch(() => {
    faultEl.hidden = false;
    faultEl.textContent = "Dashboard data is unavailable.";
  });
  setInterval(() => {
    refreshDashboard().catch(() => {});
  }, 5000);
  const source = new EventSource("/api/v1/events");
  source.onmessage = (event) => {
    try {
      renderRuntime(JSON.parse(event.data));
    } catch (error) {
      faultEl.hidden = false;
      faultEl.textContent = "Display lost a runtime update.";
    }
  };
  source.onerror = () => {
    faultEl.hidden = false;
    faultEl.textContent = "Display is disconnected from the runtime.";
  };
});
