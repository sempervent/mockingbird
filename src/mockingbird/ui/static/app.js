const instrument = document.getElementById("instrument");
const clock = document.getElementById("clock");
const date = document.getElementById("date");
const stateEl = document.getElementById("state");
const muteEl = document.getElementById("mute");
const listenEl = document.getElementById("listen");
const wakeEl = document.getElementById("wake");
const demoEl = document.getElementById("demo");
const transcriptEl = document.getElementById("transcript");
const responseEl = document.getElementById("response");
const providersEl = document.getElementById("providers");
const levelEl = document.getElementById("level");
const faultEl = document.getElementById("fault");

function tickClock() {
  const now = new Date();
  clock.textContent = now.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  date.textContent = now.toLocaleDateString([], { weekday: "long", month: "long", day: "numeric" });
}

function render(snapshot) {
  const state = snapshot.state || "IDLE";
  instrument.dataset.state = state;
  stateEl.textContent = state;
  muteEl.hidden = !snapshot.muted;
  listenEl.hidden = !snapshot.listening;
  demoEl.hidden = !snapshot.demo_mode;
  const wakeLabels = {
    disabled: "Wake detector disabled",
    loading: "Wake detector loading",
    listening: "Listening for activation",
    detected: "Wake phrase detected",
    recording: "Recording command",
    suppressed: "Wake detector suppressed",
    muted: "Microphone muted",
    error: "Wake detector error",
  };
  const wakeStatus = snapshot.wake_status || (snapshot.muted ? "muted" : "disabled");
  wakeEl.textContent = wakeLabels[wakeStatus] || wakeStatus;
  transcriptEl.textContent = snapshot.transcript || "Waiting.";
  responseEl.textContent = snapshot.response || "Idle.";
  const rms = Number(snapshot.audio_rms || 0);
  const pct = Math.max(0, Math.min(100, (rms / 4000) * 100));
  levelEl.style.width = pct + "%";
  providersEl.innerHTML = "";
  const providers = snapshot.providers || {};
  Object.keys(providers).forEach((kind) => {
    const item = providers[kind] || {};
    const li = document.createElement("li");
    const availability = item.available ? "reachable" : "unavailable";
    li.textContent = kind + ": " + (item.provider || "unknown") + " — " + availability;
    providersEl.appendChild(li);
  });
  if (snapshot.last_error) {
    faultEl.hidden = false;
    faultEl.textContent = snapshot.last_error;
  } else {
    faultEl.hidden = true;
  }
}

function fillList(target, items, emptyLabel) {
  target.innerHTML = "";
  if (!items.length) {
    const li = document.createElement("li");
    li.textContent = emptyLabel;
    target.appendChild(li);
    return;
  }
  items.forEach((text) => {
    const li = document.createElement("li");
    li.textContent = text;
    target.appendChild(li);
  });
}

async function loadView(name) {
  if (name === "history") {
    const data = await fetchJson("/api/v1/history");
    document.getElementById("history-detail").textContent = data.detail || "";
    fillList(
      document.getElementById("history"),
      (data.items || []).map((item) => (item.user || "") + " → " + (item.assistant || "")),
      "No retained conversations."
    );
  }
  if (name === "operations") {
    const data = await fetchJson("/api/v1/operations");
    const label = data.available
      ? data.stale
        ? "Telemetry is stale."
        : data.detail || "Telemetry available."
      : "Unavailable: " + (data.detail || "no telemetry");
    document.getElementById("operations-detail").textContent = label;
    fillList(
      document.getElementById("operations"),
      (data.hosts || []).map((host) => host.host + ": " + (host.up ? "online" : "offline")),
      "No host telemetry."
    );
  }
  if (name === "errands") {
    const data = await fetchJson("/api/v1/errands");
    document.getElementById("errands-detail").textContent = data.summary || "Unavailable.";
    fillList(document.getElementById("errands"), data.errands || [], "No authorized errands reported.");
  }
  if (name === "notifications") {
    const data = await fetchJson("/api/v1/notifications");
    document.getElementById("notifications-detail").textContent =
      "Queued: " + String(data.queued || 0);
    fillList(
      document.getElementById("notifications"),
      (data.recent || []).map((item) => item.priority + " · " + item.title),
      "No recent notifications."
    );
  }
  if (name === "audio") {
    const data = await fetchJson("/api/v1/audio");
    document.getElementById("audio-detail").textContent =
      "Backend " + data.backend + "; capture " + data.capture_device + "; playback " + data.playback_device;
    const rows = [];
    (data.capture || []).forEach((device) => rows.push("capture " + device.identifier + " " + device.name));
    (data.playback || []).forEach((device) => rows.push("playback " + device.identifier + " " + device.name));
    fillList(document.getElementById("audio"), rows, "No audio devices reported.");
  }
  if (name === "diagnostics") {
    const data = await fetchJson("/api/v1/diagnostics");
    document.getElementById("diagnostics").textContent = JSON.stringify(data, null, 2);
  }
}

async function fetchJson(path) {
  const response = await fetch(path);
  if (!response.ok) {
    throw new Error("request failed");
  }
  return response.json();
}

document.querySelectorAll(".views button").forEach((button) => {
  button.addEventListener("click", () => {
    const view = button.getAttribute("data-view");
    document.querySelectorAll(".views button").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    document.querySelectorAll(".view").forEach((section) => {
      section.hidden = section.id !== "view-" + view;
    });
    if (view !== "primary") {
      loadView(view).catch(() => {
        faultEl.hidden = false;
        faultEl.textContent = "Display could not load " + view + ".";
      });
    }
  });
});

tickClock();
setInterval(tickClock, 1000);

const source = new EventSource("/api/v1/events");
source.onmessage = (event) => {
  try {
    render(JSON.parse(event.data));
  } catch (error) {
    faultEl.hidden = false;
    faultEl.textContent = "Display lost a runtime update.";
  }
};
source.onerror = () => {
  faultEl.hidden = false;
  faultEl.textContent = "Display is disconnected from the runtime.";
};
