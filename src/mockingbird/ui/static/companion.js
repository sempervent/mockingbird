let csrfToken = "";

async function fetchJson(path, options) {
  const headers = Object.assign({ "Content-Type": "application/json" }, (options && options.headers) || {});
  if (csrfToken && options && options.method && options.method !== "GET") {
    headers["X-CSRF-Token"] = csrfToken;
  }
  const response = await fetch(path, Object.assign({ credentials: "same-origin" }, options || {}, { headers }));
  if (!response.ok) {
    throw new Error("request failed");
  }
  return response.json();
}

async function refresh() {
  const shopping = await fetchJson("/api/v1/shopping");
  const agenda = await fetchJson("/api/v1/agenda");
  const shoppingList = document.getElementById("shopping");
  const agendaList = document.getElementById("agenda");
  shoppingList.innerHTML = "";
  agendaList.innerHTML = "";
  (shopping.items || []).forEach((item) => {
    const li = document.createElement("li");
    li.textContent = item.name;
    shoppingList.appendChild(li);
  });
  (agenda.events || []).forEach((event) => {
    const li = document.createElement("li");
    li.textContent = event.title;
    agendaList.appendChild(li);
  });
}

document.getElementById("intent-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = document.getElementById("intent").value;
  const result = await fetchJson("/api/v1/intent", {
    method: "POST",
    body: JSON.stringify({ text: text }),
  });
  document.getElementById("reply").textContent = result.spoken || "No response.";
  await refresh();
});

document.querySelectorAll(".views button").forEach((button) => {
  button.addEventListener("click", async () => {
    await fetchJson("/api/v1/presentation", {
      method: "POST",
      body: JSON.stringify({ view: button.getAttribute("data-view"), persist: true }),
    });
  });
});

fetchJson("/api/v1/session", { method: "POST" })
  .then((session) => {
    csrfToken = session.csrf_token || "";
    return refresh();
  })
  .catch(() => {
    document.getElementById("reply").textContent = "Companion authentication is required.";
  });
