/* =========================================================
   Species Tracker – frontend logic
   Works with the redesigned index.html
   ========================================================= */

const $ = (id) => document.getElementById(id);

const LOW_CONFIDENCE = 0.6;
const MAX_FILE_MB = 15;

let token = localStorage.getItem("token");
let username = localStorage.getItem("username") || "";
let current = null;        // last prediction response
let picked = null;         // { lat, lng } from the map
let map = null;
let marker = null;
let allSightings = [];
let authMode = "login";

/* escape text before putting it into innerHTML */
function esc(v) {
  return String(v == null ? "" : v)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/* ---------------- tiny toast ---------------- */
function toast(text, type = "ok") {
  const box = $("toastBox");
  const el = document.createElement("div");
  el.className = "toast-item toast-" + (type === "error" ? "err" : type);
  el.textContent = text;
  box.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transform = "translateY(6px)";
    setTimeout(() => el.remove(), 200);
  }, 3200);
}

/* ---------------- api helper ---------------- */
async function api(path, options = {}) {
  options.headers = Object.assign({}, options.headers);
  if (token) options.headers["Authorization"] = "Bearer " + token;

  const res = await fetch("/api" + path, options);

  if (res.status === 401 && token) {
    logout();
    throw new Error("Session expired, please log in again.");
  }
  if (!res.ok) {
    let detail = "Request failed (" + res.status + ")";
    try {
      const j = await res.json();
      if (j && j.detail) detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch (_) {}
    throw new Error(detail);
  }
  return res.status === 204 ? null : res.json();
}

/* ---------------- view switching ---------------- */
function render() {
  const logged = !!token;
  $("authView").classList.toggle("d-none", logged);
  $("appView").classList.toggle("d-none", !logged);
  $("logoutBtn").classList.toggle("d-none", !logged);

  document.body.classList.toggle("auth-mode", !logged);
  document.body.classList.toggle("app-mode", logged);

  const chip = $("userChip");
  chip.classList.toggle("d-none", !logged);
  chip.textContent = logged ? (username || "user") : "";

  const hero = $("heroName");
  if (hero) hero.textContent = "Hello, " + (logged ? username || "explorer" : "explorer");

  if (logged) {
    loadList();
    loadStats();
  }
}

function logout() {
  token = null;
  username = "";
  localStorage.removeItem("token");
  localStorage.removeItem("username");
  render();
}

/* read "sub" from the JWT so we can show the username */
function usernameFromToken(t) {
  try {
    const payload = JSON.parse(atob(t.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
    return payload.sub || "";
  } catch (_) {
    return "";
  }
}

/* ---------------- auth ---------------- */
document.querySelectorAll("[data-mode]").forEach((btn) => {
  btn.onclick = () => {
    authMode = btn.dataset.mode;
    document.querySelectorAll("[data-mode]").forEach((b) => b.classList.toggle("active", b === btn));
    $("loginBtn").textContent = authMode === "login" ? "Login" : "Login instead";
    $("registerBtn").textContent = "Create account";
  };
});

$("togglePw").onclick = () => {
  const inp = $("password");
  const show = inp.type === "password";
  inp.type = show ? "text" : "password";
  $("togglePw").textContent = show ? "Hide" : "Show";
};

$("registerBtn").onclick = async () => {
  const u = $("username").value.trim();
  const p = $("password").value;
  if (u.length < 3) return toast("Username must be at least 3 characters.", "error");
  if (p.length < 6) return toast("Password must be at least 6 characters.", "error");

  try {
    await api("/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username: u, password: p }),
    });
    toast("Account created. You can log in now.", "ok");
  } catch (e) {
    toast(e.message, "error");
  }
};

$("loginBtn").onclick = async () => {
  const u = $("username").value.trim();
  const p = $("password").value;
  if (!u || !p) return toast("Enter username and password.", "error");

  try {
    const body = new URLSearchParams({ username: u, password: p });
    const r = await api("/auth/login", { method: "POST", body });
    token = r.access_token;
    username = u || usernameFromToken(token);
    localStorage.setItem("token", token);
    localStorage.setItem("username", username);
    render();
    toast("Logged in as " + username, "ok");
  } catch (e) {
    toast(e.message, "error");
  }
};

$("logoutBtn").onclick = logout;

$("password").addEventListener("keydown", (e) => {
  if (e.key === "Enter") $("loginBtn").click();
});

/* ---------------- file pick / drop ---------------- */
const dz = $("dropzone");
const fileInput = $("fileInput");

dz.onclick = () => fileInput.click();

["dragenter", "dragover"].forEach((ev) =>
  dz.addEventListener(ev, (e) => {
    e.preventDefault();
    dz.classList.add("drag");
  })
);
["dragleave", "drop"].forEach((ev) =>
  dz.addEventListener(ev, (e) => {
    e.preventDefault();
    dz.classList.remove("drag");
  })
);
dz.addEventListener("drop", (e) => {
  const f = e.dataTransfer.files && e.dataTransfer.files[0];
  if (f) setFile(f);
});
fileInput.addEventListener("change", () => {
  if (fileInput.files[0]) setFile(fileInput.files[0]);
});

function setFile(file) {
  if (!file.type.startsWith("image/")) return toast("That file is not an image.", "error");
  if (file.size > MAX_FILE_MB * 1024 * 1024) return toast("Image must be under " + MAX_FILE_MB + " MB.", "error");

  /* dropped files are not in the input yet, so put them there */
  if (!fileInput.files[0] || fileInput.files[0] !== file) {
    try {
      const dt = new DataTransfer();
      dt.items.add(file);
      fileInput.files = dt.files;
    } catch (_) {}
  }

  const preview = $("preview");
  preview.src = URL.createObjectURL(file);
  preview.classList.remove("d-none");
  $("results").innerHTML = "";
  $("saveCard").classList.add("d-none");
  $("resetBtn").classList.remove("d-none");
  $("dropzone").querySelector(".dz-title").textContent = file.name;
}

$("resetBtn").onclick = () => {
  fileInput.value = "";
  current = null;
  $("preview").classList.add("d-none");
  $("preview").removeAttribute("src");
  $("results").innerHTML = "";
  $("saveCard").classList.add("d-none");
  $("resetBtn").classList.add("d-none");
  $("dropzone").querySelector(".dz-title").textContent = "Drop a photo here or click to browse";
};

/* ---------------- shrink big photos before upload ---------------- */
function shrinkImage(file, maxSide = 1400, quality = 0.9) {
  return new Promise((resolve) => {
    if (file.size < 700 * 1024) return resolve(file); // already small
    const img = new Image();
    const url = URL.createObjectURL(file);
    img.onload = () => {
      const scale = Math.min(1, maxSide / Math.max(img.width, img.height));
      if (scale === 1) {
        URL.revokeObjectURL(url);
        return resolve(file);
      }
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(img.width * scale);
      canvas.height = Math.round(img.height * scale);
      canvas.getContext("2d").drawImage(img, 0, 0, canvas.width, canvas.height);
      canvas.toBlob(
        (blob) => {
          URL.revokeObjectURL(url);
          resolve(blob ? new File([blob], file.name.replace(/\.\w+$/, ".jpg"), { type: "image/jpeg" }) : file);
        },
        "image/jpeg",
        quality
      );
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      resolve(file);
    };
    img.src = url;
  });
}

/* ---------------- predict ---------------- */
$("predictBtn").onclick = async () => {
  const raw = fileInput.files[0];
  if (!raw) return toast("Choose an image first.", "error");

  $("spinner").classList.remove("d-none");
  $("predictBtn").disabled = true;

  try {
    const file = await shrinkImage(raw);
    const fd = new FormData();
    fd.append("file", file);
    current = await api("/predict", { method: "POST", body: fd });

    renderResults(current);
    $("saveCard").classList.remove("d-none");

    const top = (current.predictions || [])[0];
    if (top) {
      $("speciesCorrect").value = top.species;
      setConfidence(top.confidence);
    }
    initMap();
  } catch (e) {
    toast(e.message, "error");
  } finally {
    $("spinner").classList.add("d-none");
    $("predictBtn").disabled = false;
  }
};

/* confidence helpers: coloured pill + coloured left border */
function pillClass(c) {
  if (c >= 0.8) return "pill-high";
  if (c >= LOW_CONFIDENCE) return "pill-mid";
  return "pill-low";
}
function borderClass(c) {
  if (c >= 0.8) return "b-high";
  if (c >= LOW_CONFIDENCE) return "b-mid";
  return "b-low";
}

/* one colour per species, cycling through a friendly palette */
const PALETTE = ["#10b981", "#0ea5e9", "#f59e0b", "#8b5cf6", "#f43f5e", "#14b8a6", "#6366f1", "#ec4899", "#84cc16", "#f97316"];
function colorFor(i) {
  return PALETTE[i % PALETTE.length];
}

/* small mascot used as a thumbnail placeholder */
const MASCOT_SVG = `<svg viewBox="0 0 64 64" aria-hidden="true" width="100%" height="100%">
  <path d="M12 8l9 12h22l9-12 2 18c0 14-10 26-22 26S10 40 10 26L12 8z" fill="#10b981" opacity=".55"/>
  <circle cx="24" cy="29" r="2.8" fill="#ffffff"/>
  <circle cx="40" cy="29" r="2.8" fill="#ffffff"/>
  <path d="M32 44l-5-6h10l-5 6z" fill="#ffffff"/>
</svg>`;

function renderResults(res) {
  const preds = res.predictions || [];
  if (!preds.length) {
    $("results").innerHTML = '<p class="text-muted small mb-0">No prediction returned.</p>';
    return;
  }

  const top = preds[0];
  const pct = (top.confidence * 100).toFixed(1);
  const sure = top.confidence >= LOW_CONFIDENCE;

  let html = "";

  if (res.mode === "mock") {
    html += '<div class="alert alert-warning py-2 small mb-2">Mock model active – results are random. Load <code>model.pt</code> for real predictions.</div>';
  }

  html += `
    <div class="top-result">
      <div>
        <div class="k mb-1">Best match</div>
        <div class="sp">${esc(top.species)}</div>
      </div>
      <span class="conf-pill ${pillClass(top.confidence)}">${pct}%</span>
    </div>`;

  if (!sure) {
    html += '<div class="alert alert-warning py-2 small mb-2">Low confidence – this photo may not be one of the trained species.</div>';
  }

  html += preds
    .map((p, i) => {
      const v = (p.confidence * 100).toFixed(1);
      return `
      <div class="rank-row">
        <span class="rank-name">${esc(p.species)}</span>
        <span class="rank-bar"><i class="rank-fill" style="width:${v}%;background:linear-gradient(90deg,${colorFor(i)}aa,${colorFor(i)})"></i></span>
        <span class="rank-pct">${v}%</span>
      </div>`;
    })
    .join("");

  $("results").innerHTML = html;
}

/* ---------------- map ---------------- */
let tileErrors = 0;

/* coloured pin so the location is easy to spot on the map */
const PIN_ICON = L.divIcon({
  className: "",
  html:
    '<div style="width:26px;height:26px;border-radius:50% 50% 50% 4px;transform:rotate(45deg);' +
    'background:linear-gradient(135deg,#10b981,#0ea5e9);border:2px solid #fff;' +
    'box-shadow:0 4px 10px rgba(14,42,34,.35)"></div>',
  iconSize: [26, 26],
  iconAnchor: [13, 26],
});

function initMap() {
  if (!map) {
    map = L.map("map", { zoomControl: true, worldCopyJump: true }).setView([25.04, 102.71], 4);

    /* basemap: AutoNavi (fast in China, no key) with OpenStreetMap as backup */
    let primary = L.tileLayer(
      "https://webrd0{s}.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}",
      { attribution: "© AutoNavi / OpenStreetMap", subdomains: ["1", "2", "3", "4"], maxZoom: 18 }
    ).addTo(map);

    let fallbackAdded = false;
    primary.on("tileerror", () => {
      tileErrors++;
      if (tileErrors > 5 && !fallbackAdded) {
        fallbackAdded = true;
        map.removeLayer(primary);
        const osm = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
          attribution: "© OpenStreetMap",
          maxZoom: 19,
        }).addTo(map);
        let osmErrors = 0;
        osm.on("tileerror", () => {
          if (++osmErrors === 5) {
            $("mapNote").classList.remove("d-none");
            $("mapNote").textContent =
              "Map tiles are blocked on this network — you can still click the map or type the coordinates below.";
          }
        });
      }
    });

    L.control.scale({ imperial: false }).addTo(map);

    map.on("click", (e) => {
      setLocation(e.latlng.lat, e.latlng.lng);
    });
  }
  setTimeout(() => map.invalidateSize(), 250);
}

/* one place that keeps map marker + inputs in sync */
function setLocation(lat, lng) {
  picked = { lat, lng };
  if (marker) marker.setLatLng(picked);
  else marker = L.marker(picked, { icon: PIN_ICON }).addTo(map);
  $("pinInfo").textContent = lat.toFixed(4) + ", " + lng.toFixed(4);
  $("latInput").value = lat.toFixed(4);
  $("lngInput").value = lng.toFixed(4);
}

function dropPin(latlng) { setLocation(latlng.lat, latlng.lng); }

/* typing coordinates updates the marker */
function locationFromInputs() {
  const lat = parseFloat($("latInput").value);
  const lng = parseFloat($("lngInput").value);
  if (isNaN(lat) || isNaN(lng)) return;
  if (lat < -90 || lat > 90 || lng < -180 || lng > 180) {
    return toast("Latitude must be -90..90 and longitude -180..180.", "error");
  }
  setLocation(lat, lng);
  if (map) map.setView([lat, lng], 11);
}
$("latInput").addEventListener("change", locationFromInputs);
$("lngInput").addEventListener("change", locationFromInputs);

/* ---------------- editable confidence ---------------- */
function setConfidence(ratio) {
  const pct = Math.max(0, Math.min(100, ratio * 100));
  $("confInput").value = pct.toFixed(1);
  $("confRange").value = Math.round(pct);
}
function confidenceRatio() {
  let v = parseFloat($("confInput").value);
  if (isNaN(v)) v = 0;
  v = Math.max(0, Math.min(100, v));
  return v / 100;
}
$("confInput").addEventListener("input", () => {
  $("confRange").value = Math.round(confidenceRatio() * 100);
});
$("confRange").addEventListener("input", () => {
  $("confInput").value = parseFloat($("confRange").value).toFixed(1);
});

$("locateBtn").onclick = () => {
  if (!navigator.geolocation) return toast("Geolocation is not supported by this browser.", "error");
  initMap();
  $("locateBtn").disabled = true;
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      const latlng = { lat: pos.coords.latitude, lng: pos.coords.longitude };
      dropPin(latlng);
      map.setView(latlng, 12);
      $("locateBtn").disabled = false;
      toast("Location set from your device.", "ok");
    },
    () => {
      $("locateBtn").disabled = false;
      toast("Could not get your location. Click the map instead.", "error");
    },
    { enableHighAccuracy: true, timeout: 8000 }
  );
};

$("clearPinBtn").onclick = () => {
  picked = null;
  if (marker && map) {
    map.removeLayer(marker);
  }
  marker = null;
  $("pinInfo").textContent = "No location selected";
  $("latInput").value = "";
  $("lngInput").value = "";
};

/* ---------------- save sighting ---------------- */
$("saveBtn").onclick = async () => {
  if (!current || !(current.predictions || []).length) return toast("Identify an image first.", "error");

  const top = current.predictions[0];
  const species = ($("speciesCorrect").value || top.species).trim().toLowerCase();

  $("saveBtn").disabled = true;
  try {
    await api("/sightings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        species: species,
        confidence: confidenceRatio(),
        image_path: current.image_path,
        latitude: picked ? picked.lat : null,
        longitude: picked ? picked.lng : null,
        notes: $("notes").value,
      }),
    });
    toast("Sighting saved.", "ok");
    $("notes").value = "";
    loadList();
    loadStats();
  } catch (e) {
    toast(e.message, "error");
  } finally {
    $("saveBtn").disabled = false;
  }
};

/* ---------------- sightings list ---------------- */
async function loadList() {
  try {
    allSightings = (await api("/sightings")) || [];
    buildSpeciesFilter();
    renderList();
  } catch (e) {
    $("list").innerHTML = '<div class="empty-state">' + esc(e.message) + "</div>";
  }
}

function buildSpeciesFilter() {
  const sel = $("speciesFilter");
  const keep = sel.value || (loadFilterPrefs.savedSp || "");
  const names = [...new Set(allSightings.map((s) => s.species))].sort();
  sel.innerHTML = '<option value="">All species</option>' +
    names.map((n) => `<option value="${esc(n)}" class="text-capitalize">${esc(n)}</option>`).join("");
  if (names.includes(keep)) sel.value = keep;
}

function renderList() {
  const q = $("searchInput").value.trim().toLowerCase();
  const sp = $("speciesFilter").value;
  const sort = $("sortSelect").value;

  let rows = allSightings.filter((s) => {
    const matchQ = !q || s.species.toLowerCase().includes(q) || (s.notes || "").toLowerCase().includes(q);
    const matchSp = !sp || s.species === sp;
    return matchQ && matchSp;
  });

  rows.sort((a, b) => {
    if (sort === "old") return new Date(a.created_at) - new Date(b.created_at);
    if (sort === "conf") return (b.confidence || 0) - (a.confidence || 0);
    return new Date(b.created_at) - new Date(a.created_at);
  });

  $("listCount").textContent = rows.length;

  if (!rows.length) {
    $("list").innerHTML = '<div class="empty-state">No sightings match your filters.</div>';
    return;
  }

  $("list").innerHTML = rows
    .map((s) => {
      const conf = s.confidence != null ? (s.confidence * 100).toFixed(0) + "%" : "–";
      const loc = s.latitude != null ? s.latitude.toFixed(3) + ", " + s.longitude.toFixed(3) : "no location";
      const date = (s.created_at || "").slice(0, 10);
      const img = s.image_path
        ? `<img class="thumb" src="${esc(s.image_path)}" alt="">`
        : `<div class="thumb">${MASCOT_SVG}</div>`;
      return `
      <div class="sighting-item ${borderClass(s.confidence || 0)}">
        ${img}
        <div class="flex-grow-1">
          <div class="d-flex justify-content-between align-items-start gap-2">
            <div>
              <div class="sp-name">${esc(s.species)}</div>
              <div class="meta">${loc} · ${esc(date)}</div>
            </div>
            <span class="conf-pill ${pillClass(s.confidence || 0)}">${conf}</span>
          </div>
          ${s.notes ? `<div class="meta mt-1">${esc(s.notes)}</div>` : ""}
          <div class="d-flex gap-2 mt-2">
            ${s.latitude != null ? `<button class="btn btn-sm btn-outline-success py-0" onclick="focusOnMap(${Number(s.id)})">Show on map</button>` : ""}
            <button class="btn btn-sm btn-outline-danger py-0" onclick="del(${Number(s.id)})">Delete</button>
          </div>
        </div>
      </div>`;
    })
    .join("");
}

["searchInput", "speciesFilter", "sortSelect"].forEach((id) => {
  $(id).addEventListener("input", renderList);
  $(id).addEventListener("change", () => {
    renderList();
    saveFilterPrefs();
  });
});

/* remember the user's filter choice on this device */
function saveFilterPrefs() {
  localStorage.setItem(
    "listPrefs",
    JSON.stringify({
      q: $("searchInput").value,
      sp: $("speciesFilter").value,
      sort: $("sortSelect").value,
    })
  );
}
function loadFilterPrefs() {
  try {
    const p = JSON.parse(localStorage.getItem("listPrefs") || "{}");
    if (p.sort) $("sortSelect").value = p.sort;
    if (p.q) $("searchInput").value = p.q;
    loadFilterPrefs.savedSp = p.sp || "";
  } catch (_) {}
}

$("refreshBtn").onclick = () => {
  loadList();
  loadStats();
  toast("Refreshed.", "info");
};

async function del(id) {
  if (!confirm("Delete this sighting?")) return;
  try {
    await api("/sightings/" + id, { method: "DELETE" });
    toast("Sighting deleted.", "ok");
    loadList();
    loadStats();
  } catch (e) {
    toast(e.message, "error");
  }
}

/* jump the map to a saved sighting */
function focusOnMap(id) {
  const s = allSightings.find((x) => x.id === id);
  if (!s || s.latitude == null) return;
  const latlng = { lat: s.latitude, lng: s.longitude };
  $("saveCard").classList.remove("d-none");
  initMap();
  setTimeout(() => {
    dropPin(latlng);
    map.setView(latlng, 13);
    $("saveCard").scrollIntoView({ behavior: "smooth", block: "center" });
  }, 300);
}

/* export sightings to CSV */
$("exportBtn").onclick = () => {
  if (!allSightings.length) return toast("Nothing to export yet.", "error");
  const head = ["id", "species", "confidence", "latitude", "longitude", "notes", "created_at"];
  const lines = [head.join(",")].concat(
    allSightings.map((s) =>
      head
        .map((k) => {
          const v = s[k] == null ? "" : String(s[k]).replace(/"/g, '""');
          return '"' + v + '"';
        })
        .join(",")
    )
  );
  const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "sightings.csv";
  a.click();
  URL.revokeObjectURL(a.href);
};

/* ---------------- statistics ---------------- */
async function loadStats() {
  try {
    const s = await api("/stats");
    const bySpecies = s.by_species || [];
    const total = s.total || 0;
    const avg = s.average_confidence != null ? (s.average_confidence * 100).toFixed(0) + "%" : "–";
    const top = bySpecies.slice().sort((a, b) => b.count - a.count)[0];
    const maxCount = Math.max(1, ...bySpecies.map((x) => x.count));

    $("statTiles").innerHTML = `
      <div class="col-4"><div class="stat-tile st-1"><div class="n">${total}</div><div class="l">Sightings</div></div></div>
      <div class="col-4"><div class="stat-tile st-2"><div class="n">${avg}</div><div class="l">Avg conf.</div></div></div>
      <div class="col-4"><div class="stat-tile st-3"><div class="n">${bySpecies.length}</div><div class="l">Species</div></div></div>`;

    let html = "";
    if (top) {
      html += `<p class="small mb-2">Most seen: <b class="text-capitalize">${esc(top.species)}</b> (${top.count})</p>`;
    }
    html += bySpecies
      .map((x, i) => {
        const c = colorFor(i);
        return `
      <div class="sp-bar-row">
        <span class="text-capitalize" style="min-width:80px">${esc(x.species)}</span>
        <span class="sp-bar"><i style="width:${(x.count / maxCount) * 100}%;background:linear-gradient(90deg,${c}99,${c})"></i></span>
        <span class="sp-count">${x.count}</span>
      </div>`;
      })
      .join("");

    $("stats").innerHTML = html || '<p class="empty-state mb-0">No data yet.</p>';
  } catch (e) {
    $("stats").innerHTML = '<div class="empty-state">' + esc(e.message) + "</div>";
  }
}

/* ---------------- boot ---------------- */
if (token && !username) username = usernameFromToken(token);
loadFilterPrefs();
render();

/* connection awareness */
window.addEventListener("offline", () => toast("You are offline – requests will fail.", "error"));
window.addEventListener("online", () => toast("Back online.", "ok"));
