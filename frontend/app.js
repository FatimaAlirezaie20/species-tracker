const $ = (id) => document.getElementById(id);
let token = localStorage.getItem("token");
let current = null;          // last prediction result
let map, marker, picked = null;
const LOW_CONFIDENCE = 0.6;

function show(text, type = "danger") {
  $("msg").innerHTML = `<div class="alert alert-${type}">${text}</div>`;
  setTimeout(() => ($("msg").innerHTML = ""), 4000);
}

async function api(path, options = {}) {
  options.headers = Object.assign({}, options.headers);
  if (token) options.headers["Authorization"] = "Bearer " + token;
  const res = await fetch("/api" + path, options);
  if (res.status === 401 && token) { logout(); }
  if (!res.ok) {
    let detail = "Request failed";
    try { const j = await res.json(); detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail); } catch {}
    throw new Error(detail);
  }
  return res.status === 204 ? null : res.json();
}

function render() {
  $("authView").classList.toggle("d-none", !!token);
  $("appView").classList.toggle("d-none", !token);
  $("logoutBtn").classList.toggle("d-none", !token);
  if (token) { loadList(); loadStats(); }
}
function logout() { token = null; localStorage.removeItem("token"); render(); }

$("registerBtn").onclick = async () => {
  try {
    await api("/auth/register", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: $("username").value, password: $("password").value }) });
    show("Registered. Now log in.", "success");
  } catch (e) { show(e.message); }
};
$("loginBtn").onclick = async () => {
  try {
    const body = new URLSearchParams({ username: $("username").value, password: $("password").value });
    const r = await api("/auth/login", { method: "POST", body });
    token = r.access_token; localStorage.setItem("token", token); render();
  } catch (e) { show(e.message); }
};
$("logoutBtn").onclick = logout;

$("predictBtn").onclick = async () => {
  const file = $("fileInput").files[0];
  if (!file) return show("Choose an image first.");
  if (!file.type.startsWith("image/")) return show("File must be an image.");
  if (file.size > 5 * 1024 * 1024) return show("Image must be under 5 MB.");
  $("spinner").classList.remove("d-none");
  try {
    const fd = new FormData(); fd.append("file", file);
    current = await api("/predict", { method: "POST", body: fd });
    $("preview").src = URL.createObjectURL(file); $("preview").classList.remove("d-none");
    const top = current.predictions[0];
    let html = current.mode === "mock" ? '<div class="alert alert-warning py-1">Mock model: random results</div>' : "";
    if (top.confidence < LOW_CONFIDENCE) html += '<div class="alert alert-warning py-1">Not sure about this one.</div>';
    html += current.predictions.map(p => {
      const pct = (p.confidence * 100).toFixed(1);
      return `<div class="mb-1">${p.species} (${pct}%)<div class="progress"><div class="progress-bar bg-success" style="width:${pct}%"></div></div></div>`;
    }).join("");
    $("results").innerHTML = html;
    $("saveCard").classList.remove("d-none");
    initMap();
  } catch (e) { show(e.message); }
  $("spinner").classList.add("d-none");
};

function initMap() {
  if (!map) {
    map = L.map("map").setView([25.04, 121.56], 5);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OpenStreetMap" }).addTo(map);
    map.on("click", (e) => {
      picked = e.latlng;
      if (marker) marker.setLatLng(e.latlng); else marker = L.marker(e.latlng).addTo(map);
    });
  }
  setTimeout(() => map.invalidateSize(), 200);
}

$("saveBtn").onclick = async () => {
  if (!current) return;
  const top = current.predictions[0];
  try {
    await api("/sightings", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ species: top.species, confidence: top.confidence,
        image_path: current.image_path, latitude: picked ? picked.lat : null,
        longitude: picked ? picked.lng : null, notes: $("notes").value }) });
    show("Sighting saved.", "success");
    $("notes").value = ""; loadList(); loadStats();
  } catch (e) { show(e.message); }
};

async function loadList() {
  const items = await api("/sightings");
  $("list").innerHTML = items.length ? items.map(s => `
    <div class="d-flex align-items-center gap-2 border-bottom py-2">
      ${s.image_path ? `<img class="thumb" src="${s.image_path}">` : ""}
      <div class="flex-grow-1"><b>${s.species}</b> (${(s.confidence * 100).toFixed(0)}%)<br>
      <small class="text-muted">${s.latitude ? s.latitude.toFixed(3) + ", " + s.longitude.toFixed(3) : "no location"} · ${s.created_at.slice(0, 10)}</small><br>
      <small>${s.notes || ""}</small></div>
      <button class="btn btn-sm btn-outline-danger" onclick="del(${s.id})">Delete</button>
    </div>`).join("") : "<p class='text-muted'>No sightings yet.</p>";
}
async function del(id) {
  if (!confirm("Delete this sighting?")) return;
  try { await api("/sightings/" + id, { method: "DELETE" }); loadList(); loadStats(); }
  catch (e) { show(e.message); }
}
async function loadStats() {
  const s = await api("/stats");
  $("stats").innerHTML = `<p>Total: <b>${s.total}</b> · Avg confidence: <b>${(s.average_confidence * 100).toFixed(0)}%</b></p>` +
    s.by_species.map(x => `<div>${x.species}: ${x.count}</div>`).join("");
}
render();
