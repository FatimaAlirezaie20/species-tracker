const $ = (id) => document.getElementById(id);
const SPECIES = ["butterfly", "cat", "chicken", "cow", "dog", "elephant", "horse", "sheep", "spider", "squirrel"];
const LOW_CONFIDENCE = 0.6;          // below this the app says "not sure"
const MAX_MB = 5;
const IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"];

let token = localStorage.getItem("token");
let current = null;                  // last prediction result
let sightings = [];                  // cached list from the API
let pickMap, pickMarker, picked = null;
let viewMap, viewLayer, chart, editModal, editId = null;

// ---------- helpers ----------
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function toast(text, type = "danger") {
  $("msg").innerHTML = `<div class="alert alert-${type}">${esc(text)}</div>`;
  setTimeout(() => ($("msg").innerHTML = ""), 4000);
}

function setBusy(btn, busy, label) {
  btn.disabled = busy;
  btn.innerHTML = busy ? '<span class="spinner-border spinner-border-sm me-1"></span>Please wait...' : label;
}

async function api(path, options = {}) {
  options.headers = Object.assign({}, options.headers);
  if (token) options.headers["Authorization"] = "Bearer " + token;
  let res;
  try { res = await fetch("/api" + path, options); }
  catch { throw new Error("Cannot reach the server. Is it running?"); }
  if (res.status === 401 && token) logout();
  if (!res.ok) {
    let detail = "Request failed (" + res.status + ")";
    try { const j = await res.json(); detail = typeof j.detail === "string" ? j.detail : "Invalid input"; } catch {}
    throw new Error(detail);
  }
  return res.status === 204 ? null : res.json();
}

// ---------- auth ----------
function render() {
  $("authView").classList.toggle("d-none", !!token);
  $("appView").classList.toggle("d-none", !token);
  $("logoutBtn").classList.toggle("d-none", !token);
  if (token) showView("identify");
}
function logout() { token = null; localStorage.removeItem("token"); render(); }

function readCredentials() {
  const username = $("username").value.trim(), password = $("password").value;
  if (username.length < 3) { toast("Username must have at least 3 characters."); return null; }
  if (password.length < 6) { toast("Password must have at least 6 characters."); return null; }
  return { username, password };
}
$("registerBtn").onclick = async () => {
  const c = readCredentials(); if (!c) return;
  try {
    await api("/auth/register", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(c) });
    toast("Registered. Now log in.", "success");
  } catch (e) { toast(e.message); }
};
$("loginBtn").onclick = async () => {
  const c = readCredentials(); if (!c) return;
  try {
    const r = await api("/auth/login", { method: "POST", body: new URLSearchParams(c) });
    token = r.access_token; localStorage.setItem("token", token); render();
  } catch (e) { toast(e.message); }
};
$("logoutBtn").onclick = logout;

// ---------- navigation ----------
document.querySelectorAll("#tabs .nav-link").forEach((b) => (b.onclick = () => showView(b.dataset.view)));

async function showView(name) {
  document.querySelectorAll("section.view").forEach((s) => s.classList.toggle("d-none", s.id !== "view-" + name));
  document.querySelectorAll("#tabs .nav-link").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  try {
    if (name === "identify") setTimeout(() => pickMap && pickMap.invalidateSize(), 100);
    if (name === "list") { await loadSightings(); renderList(); }
    if (name === "map") { await loadSightings(); drawMap(); }
    if (name === "stats") await drawStats();
  } catch (e) { toast(e.message); }
}

// ---------- identify ----------
$("fileInput").onchange = () => { $("fileError").textContent = ""; };

function validateFile(file) {
  if (!file) return "Choose an image first.";
  if (!IMAGE_TYPES.includes(file.type)) return "Only JPG, PNG or WEBP images are allowed.";
  if (file.size > MAX_MB * 1024 * 1024) return `Image is too large (max ${MAX_MB} MB).`;
  return "";
}

$("predictBtn").onclick = async () => {
  const file = $("fileInput").files[0];
  const err = validateFile(file);
  $("fileError").textContent = err;
  if (err) return;
  setBusy($("predictBtn"), true);
  try {
    const fd = new FormData(); fd.append("file", file);
    current = await api("/predict", { method: "POST", body: fd });
    $("preview").src = URL.createObjectURL(file);
    $("preview").classList.remove("d-none");
    showResults(current);
    $("saveCard").classList.remove("d-none");
    initPickMap();
  } catch (e) { toast(e.message); }
  setBusy($("predictBtn"), false, "Identify");
};

function showResults(r) {
  const top = r.predictions[0];
  let html = "";
  if (r.mode === "mock") html += '<div class="alert alert-warning py-1 small">Mock model: results are random.</div>';
  if (top.confidence < LOW_CONFIDENCE) {
    html += '<div class="alert alert-warning py-2">Not sure about this one. It may not be one of the 10 known animals.</div>';
  } else {
    html += `<div class="alert alert-success py-2">Looks like a <b>${esc(top.species)}</b>.</div>`;
  }
  html += r.predictions.map((p) => {
    const pct = (p.confidence * 100).toFixed(1);
    return `<div class="mb-2">${esc(p.species)} <span class="text-muted">${pct}%</span>
      <div class="progress"><div class="progress-bar bg-success" style="width:${pct}%"></div></div></div>`;
  }).join("");
  $("results").innerHTML = html;
}

function initPickMap() {
  if (!pickMap) {
    pickMap = L.map("map").setView([25.04, 121.56], 4);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OpenStreetMap" }).addTo(pickMap);
    pickMap.on("click", (e) => {
      picked = e.latlng;
      if (pickMarker) pickMarker.setLatLng(e.latlng); else pickMarker = L.marker(e.latlng).addTo(pickMap);
    });
  }
  setTimeout(() => pickMap.invalidateSize(), 200);
}

$("saveBtn").onclick = async () => {
  if (!current) return;
  const top = current.predictions[0];
  if (!picked && !confirm("No location chosen. Save without a location?")) return;
  setBusy($("saveBtn"), true);
  try {
    await api("/sightings", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        species: top.species, confidence: top.confidence, image_path: current.image_path,
        latitude: picked ? picked.lat : null, longitude: picked ? picked.lng : null,
        notes: $("notes").value.trim(),
      }),
    });
    toast("Sighting saved.", "success");
    $("notes").value = "";
  } catch (e) { toast(e.message); }
  setBusy($("saveBtn"), false, "Save sighting");
};

// ---------- sightings list (filter, edit, delete) ----------
async function loadSightings() {
  sightings = await api("/sightings");
  const chosen = $("fSpecies").value;
  const names = [...new Set(sightings.map((s) => s.species))].sort();
  $("fSpecies").innerHTML = '<option value="">All species</option>' +
    names.map((n) => `<option value="${esc(n)}">${esc(n)}</option>`).join("");
  $("fSpecies").value = names.includes(chosen) ? chosen : "";
}

function filtered() {
  const sp = $("fSpecies").value, from = $("fFrom").value, to = $("fTo").value;
  return sightings.filter((s) => {
    const d = s.created_at.slice(0, 10);
    return (!sp || s.species === sp) && (!from || d >= from) && (!to || d <= to);
  });
}

function renderList() {
  const items = filtered();
  $("list").innerHTML = items.length ? items.map((s) => `
    <div class="d-flex align-items-center gap-3 border-bottom py-2">
      ${s.image_path ? `<img class="thumb" src="${esc(s.image_path)}" alt="">` : ""}
      <div class="flex-grow-1">
        <b>${esc(s.species)}</b> <span class="text-muted">(${(s.confidence * 100).toFixed(0)}%)</span><br>
        <small class="text-muted">${s.latitude != null ? s.latitude.toFixed(3) + ", " + s.longitude.toFixed(3) : "no location"} · ${esc(s.created_at.slice(0, 10))}</small><br>
        <small>${esc(s.notes)}</small>
      </div>
      <div class="btn-group-vertical btn-group-sm">
        <button class="btn btn-outline-primary" onclick="openEdit(${s.id})">Edit</button>
        <button class="btn btn-outline-danger" onclick="del(${s.id})">Delete</button>
      </div>
    </div>`).join("") : "<p class='text-muted mb-0'>No sightings found.</p>";
}
["fSpecies", "fFrom", "fTo"].forEach((id) => ($(id).onchange = renderList));
$("fClear").onclick = () => { $("fSpecies").value = ""; $("fFrom").value = ""; $("fTo").value = ""; renderList(); };

async function del(id) {
  if (!confirm("Delete this sighting?")) return;
  try { await api("/sightings/" + id, { method: "DELETE" }); await loadSightings(); renderList(); toast("Deleted.", "success"); }
  catch (e) { toast(e.message); }
}

function openEdit(id) {
  const s = sightings.find((x) => x.id === id); if (!s) return;
  editId = id;
  const options = [...new Set([...SPECIES, s.species])];
  $("editSpecies").innerHTML = options.map((n) => `<option value="${esc(n)}">${esc(n)}</option>`).join("");
  $("editSpecies").value = s.species;
  $("editNotes").value = s.notes || "";
  $("editError").textContent = "";
  editModal = editModal || new bootstrap.Modal($("editModal"));
  editModal.show();
}

$("editSave").onclick = async () => {
  const s = sightings.find((x) => x.id === editId); if (!s) return;
  const notes = $("editNotes").value.trim();
  if (notes.length > 500) { $("editError").textContent = "Notes are too long (max 500)."; return; }
  try {
    await api("/sightings/" + editId, {
      method: "PUT", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ species: $("editSpecies").value, confidence: s.confidence, image_path: s.image_path,
        latitude: s.latitude, longitude: s.longitude, notes }),
    });
    editModal.hide(); await loadSightings(); renderList(); toast("Sighting updated.", "success");
  } catch (e) { $("editError").textContent = e.message; }
};

// ---------- map view ----------
function drawMap() {
  if (!viewMap) {
    viewMap = L.map("viewMap").setView([25.04, 121.56], 3);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { attribution: "© OpenStreetMap" }).addTo(viewMap);
    viewLayer = L.layerGroup().addTo(viewMap);
  }
  viewLayer.clearLayers();
  const points = [];
  sightings.filter((s) => s.latitude != null).forEach((s) => {
    L.marker([s.latitude, s.longitude]).addTo(viewLayer)
      .bindPopup(`<b>${esc(s.species)}</b> (${(s.confidence * 100).toFixed(0)}%)<br>${esc(s.created_at.slice(0, 10))}<br>${esc(s.notes)}`);
    points.push([s.latitude, s.longitude]);
  });
  setTimeout(() => { viewMap.invalidateSize(); if (points.length) viewMap.fitBounds(points, { padding: [30, 30], maxZoom: 12 }); }, 100);
}

// ---------- stats ----------
async function drawStats() {
  const s = await api("/stats");
  $("statTotal").textContent = s.total;
  $("statAvg").textContent = (s.average_confidence * 100).toFixed(0) + "%";
  if (chart) chart.destroy();
  chart = new Chart($("chart"), {
    type: "bar",
    data: { labels: s.by_species.map((x) => x.species), datasets: [{ label: "Sightings", data: s.by_species.map((x) => x.count), backgroundColor: "#198754" }] },
    options: { plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, ticks: { precision: 0 } } } },
  });
}

render();
