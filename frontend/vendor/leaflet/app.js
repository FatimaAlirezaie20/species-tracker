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
let sightingLayer = null;
let placeSearch = 0;
let addressLookup = 0;
let addressPending = false;
let selectedFile = null;
let previewUrl = null;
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
  allSightings = [];
  refreshSightingPins();
  $("resetBtn").click();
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
dz.addEventListener("keydown", (event) => {
  if (event.key === "Enter" || event.key === " ") {
    event.preventDefault();
    fileInput.click();
  }
});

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

  selectedFile = file;
  current = null;
  clearLocation();
  /* Sync the native picker when dropping a file or choosing a sample. */
  if (!fileInput.files[0] || fileInput.files[0] !== file) {
    try {
      const dt = new DataTransfer();
      dt.items.add(file);
      fileInput.files = dt.files;
    } catch (_) {}
  }

  const preview = $("preview");
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = URL.createObjectURL(file);
  preview.src = previewUrl;
  preview.classList.remove("d-none");
  dz.classList.add("has-photo");
  $("results").innerHTML = "";
  $("saveCard").classList.add("d-none");
  $("resetBtn").classList.remove("d-none");
  $("dropzone").querySelector(".dz-title").textContent = file.name;
}

$("resetBtn").onclick = () => {
  fileInput.value = "";
  dz.classList.remove("has-photo");
  selectedFile = null;
  if (previewUrl) URL.revokeObjectURL(previewUrl);
  previewUrl = null;
  clearLocation();
  $("notes").value = "";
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
  const raw = selectedFile;
  const userToken = token;
  if (!raw) return toast("Choose an image first.", "error");

  $("spinner").classList.remove("d-none");
  $("predictBtn").disabled = true;

  try {
    const file = await shrinkImage(raw);
    const fd = new FormData();
    fd.append("file", file);
    const result = await api("/predict", { method: "POST", body: fd });
    if (selectedFile !== raw || token !== userToken) return;
    current = result;

    renderResults(current);
    showMap(true);

    const top = (current.predictions || [])[0];
    if (top) {
      $("speciesCorrect").value = top.species;
      setConfidence(top.confidence);
      updateDraftPin();
      $("results").scrollIntoView({ block: "start" });
    }
  } catch (e) {
    toast(e.message, "error");
  } finally {
    $("spinner").classList.add("d-none");
    $("predictBtn").disabled = false;
  }
};

const SPECIES_COLORS = new Map(Object.entries({
  butterfly: "#8241ad", cat: "#b8286e", chicken: "#b73926", cow: "#3d6040",
  dog: "#1c58a0", elephant: "#506079", horse: "#92552a", sheep: "#8a620f",
  spider: "#37357e", squirrel: "#08796f",
}));

for (const [species, color] of SPECIES_COLORS) {
  const item = document.createElement("li");
  const swatch = document.createElement("span");
  swatch.className = "species-swatch";
  swatch.style.setProperty("--species-color", color);
  swatch.setAttribute("aria-hidden", "true");
  item.append(swatch, species);
  $("speciesColors").appendChild(item);
}

function speciesColor(species) {
  return SPECIES_COLORS.get((species || "").trim().toLowerCase()) || "#475854";
}

const samplePhotos = [
  ["horse-portrait.jpg", "Horse portrait"],
  ["butterfly-color.jpg", "Butterfly close-up"],
  ["squirrel.webp", "Squirrel"],
  ["elephant.webp", "Elephant"],
  ["butterflies.jpg", "White butterflies"],
  ["butterfly-blue.jpg", "Blue butterfly"],
  ["horse-running.jpg", "Running horse"],
];

for (const [filename, label] of samplePhotos) {
  const url = "demo-photos/" + filename;
  const button = document.createElement("button");
  button.type = "button";
  button.innerHTML = `<img src="${url}" alt="" loading="lazy"><span>${label}</span>`;
  button.onclick = async () => {
    const userToken = token;
    const previousFile = selectedFile;
    button.disabled = true;
    try {
      const response = await fetch(url);
      if (!response.ok) throw new Error("Sample photo could not be loaded.");
      const blob = await response.blob();
      if (userToken !== token || previousFile !== selectedFile) return;
      setFile(new File([blob], filename, { type: blob.type }));
      $("dropzone").scrollIntoView({ behavior: "smooth", block: "center" });
      $("predictBtn").focus({ preventScroll: true });
    } catch (error) {
      toast(error.message, "error");
    } finally {
      button.disabled = false;
    }
  };
  $("samplePhotos").appendChild(button);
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
      <span class="conf-pill" style="background:${speciesColor(top.species)}">${pct}%</span>
    </div>`;

  if (!sure) {
    html += '<div class="alert alert-warning py-2 small mb-2">Low confidence – this photo may not be one of the trained species.</div>';
  }

  html += preds
    .map((p) => {
      const v = (p.confidence * 100).toFixed(1);
      return `
      <div class="rank-row">
        <span class="rank-name">${esc(p.species)}</span>
        <span class="rank-bar"><i class="rank-fill" style="width:${v}%;background:${speciesColor(p.species)}"></i></span>
        <span class="rank-pct">${v}%</span>
      </div>`;
    })
    .join("");

  if (res.species_info && res.mode !== "mock") {
    const info = res.species_info;
    html += `<article class="species-card" aria-label="About ${esc(top.species)}">
      <img src="${esc(res.image_path)}" alt="Your submitted photo">
      <div>
        <h6 class="text-capitalize">About ${esc(top.species)}</h6>
        <dl>
          <dt>Habitat</dt><dd>${esc(info.habitat)}</dd>
          <dt>Diet</dt><dd>${esc(info.diet)}</dd>
          <dt>Fun fact</dt><dd>${esc(info.fact)}</dd>
        </dl>
      </div>
    </article>`;
  }
  html += '<a class="prediction-location-link" href="#placeForm">Find a place on the map</a>';
  $("results").innerHTML = html;
  $("results").querySelector(".prediction-location-link").addEventListener("click", (event) => {
    event.preventDefault();
    $("placeForm").scrollIntoView({ block: "start" });
    $("placeQuery").focus({ preventScroll: true });
  });
}

/* ---------------- map ---------------- */
function pinIcon(species) {
  return L.divIcon({
    className: "",
    html: `<div class="map-pin" style="--species-color:${speciesColor(species)}"></div>`,
    iconSize: [23, 23],
    iconAnchor: [11, 23],
    popupAnchor: [0, -21],
  });
}

function updateDraftPin() {
  if (!picked || !map) return;
  const icon = pinIcon($("speciesCorrect").value);
  if (marker) marker.setLatLng(picked).setIcon(icon);
  else marker = L.marker(picked, { icon, zIndexOffset: 500, interactive: false }).addTo(map);
}
$("speciesCorrect").addEventListener("input", updateDraftPin);

function refreshSightingPins() {
  if (!sightingLayer) return;
  sightingLayer.clearLayers();
  for (const s of allSightings) {
    if (s.latitude == null) continue;
    const title = s.place_name ? `${s.species} · ${s.place_name}` : s.species;
    L.marker([s.latitude, s.longitude], { icon: pinIcon(s.species), title, alt: title })
      .bindPopup(esc(title)).addTo(sightingLayer);
  }
}

function showMap(editing) {
  $("saveCard").classList.remove("d-none");
  $("mapHeading").textContent = editing ? "Save as sighting" : "Sightings map";
  for (const id of ["predictionFields", "locationControls", "placeFields", "notesField", "saveBtn"]) {
    $(id).classList.toggle("d-none", !editing);
  }
  initMap();
}

function initMap() {
  if (!map) {
    map = L.map("map", { zoomControl: true, worldCopyJump: true }).setView([25.04, 102.71], 4);
    const osm = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
      maxZoom: 19,
    }).addTo(map);
    let tileErrors = 0;
    osm.on("tileerror", () => {
      if (++tileErrors === 5) {
        $("mapNote").classList.remove("d-none");
        $("mapNote").textContent = "Map tiles could not load. You can still search places, set pins and enter coordinates.";
      }
    });
    osm.on("tileload", () => {
      tileErrors = 0;
      $("mapNote").classList.add("d-none");
    });
    sightingLayer = L.layerGroup().addTo(map);
    refreshSightingPins();
    L.control.scale({ imperial: false }).addTo(map);
    map.on("click", (event) => {
      if (current) setLocation(event.latlng.wrap().lat, event.latlng.wrap().lng);
    });
  }
  requestAnimationFrame(() => map.invalidateSize());
}

function clearSearch() {
  ++placeSearch;
  $("placeSearchBtn").disabled = false;
  $("placeChoices").replaceChildren();
}

function cancelAddress() {
  ++addressLookup;
  addressPending = false;
  $("placeStatus").textContent = "";
}

function setLocation(lat, lng, name = "") {
  clearSearch();
  cancelAddress();
  picked = { lat, lng };
  updateDraftPin();
  $("pinInfo").textContent = lat.toFixed(5) + ", " + lng.toFixed(5);
  $("latInput").value = lat.toFixed(5);
  $("lngInput").value = lng.toFixed(5);
  $("placeName").disabled = false;
  $("placeName").value = name;
  if (!name) fillAddress(lat, lng);
}

async function fillAddress(lat, lng) {
  const lookup = ++addressLookup;
  addressPending = true;
  $("placeStatus").textContent = "Looking up the nearest address…";
  try {
    const place = await api(`/places/reverse?lat=${lat}&lon=${lng}`);
    if (lookup !== addressLookup) return;
    $("placeName").value = place ? place.name : "";
    $("placeStatus").textContent = place ? "" : "No nearby address found. You can enter a place name.";
  } catch (error) {
    if (lookup === addressLookup) $("placeStatus").textContent = error.message;
  } finally {
    if (lookup === addressLookup) addressPending = false;
  }
}
$("placeName").addEventListener("input", cancelAddress);

$("placeForm").onsubmit = async (event) => {
  event.preventDefault();
  const query = $("placeQuery").value.trim();
  if (query.length < 2) return;
  clearSearch();
  cancelAddress();
  const search = placeSearch;
  $("placeSearchBtn").disabled = true;
  $("placeStatus").textContent = "Searching…";
  try {
    const places = await api("/places/search?" + new URLSearchParams({ q: query }));
    if (search !== placeSearch) return;
    $("placeStatus").textContent = places.length ? "Choose a result to set the pin." : "No results found.";
    for (const place of places) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "btn btn-sm btn-outline-secondary";
      button.textContent = place.name;
      button.onclick = () => {
        setLocation(place.latitude, place.longitude, place.name);
        map.setView(picked, 12);
        $("placeName").focus({ preventScroll: true });
      };
      $("placeChoices").appendChild(button);
    }
  } catch (error) {
    if (search === placeSearch) $("placeStatus").textContent = error.message;
  } finally {
    if (search === placeSearch) $("placeSearchBtn").disabled = false;
  }
};

function locationFromInputs() {
  const latValue = $("latInput").value.trim();
  const lngValue = $("lngInput").value.trim();
  if (!latValue || !lngValue) return;
  const lat = Number(latValue);
  const lng = Number(lngValue);
  if (!Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) {
    return toast("Enter valid latitude and longitude values.", "error");
  }
  if (picked && lat === Number(picked.lat.toFixed(5)) && lng === Number(picked.lng.toFixed(5))) return;
  setLocation(lat, lng);
  map.setView(picked, 11);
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
  const previous = current;
  navigator.geolocation.getCurrentPosition(
    (pos) => {
      const latlng = { lat: pos.coords.latitude, lng: pos.coords.longitude };
      $("locateBtn").disabled = false;
      if (current !== previous) return;
      setLocation(latlng.lat, latlng.lng);
      map.setView(latlng, 12);
      toast("Location set from your device.", "ok");
    },
    () => {
      $("locateBtn").disabled = false;
      toast("Could not get your location. Click the map instead.", "error");
    },
    { enableHighAccuracy: true, timeout: 8000 }
  );
};

function clearLocation() {
  clearSearch();
  cancelAddress();
  $("placeQuery").value = "";
  $("placeName").value = "";
  $("placeName").disabled = true;
  picked = null;
  if (marker && map) {
    map.removeLayer(marker);
  }
  marker = null;
  $("pinInfo").textContent = "No location selected";
  $("latInput").value = "";
  $("lngInput").value = "";
}
$("clearPinBtn").onclick = clearLocation;

/* ---------------- save sighting ---------------- */
$("saveBtn").onclick = async () => {
  if (!current || !(current.predictions || []).length) return toast("Identify an image first.", "error");

  if (addressPending) return toast("Wait for the address or type a place name.", "info");
  const lat = $("latInput").value.trim();
  const lng = $("lngInput").value.trim();
  const pinMatches = picked && lat && lng &&
    Number(lat) === Number(picked.lat.toFixed(5)) && Number(lng) === Number(picked.lng.toFixed(5));
  if (picked ? !pinMatches : lat || lng) {
    return toast("Enter both coordinates or use Clear pin.", "error");
  }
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
        prediction_id: current.prediction_id,
        image_path: current.image_path,
        latitude: picked ? picked.lat : null,
        longitude: picked ? picked.lng : null,
        place_name: picked ? $("placeName").value : null,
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
    const userToken = token;
    const rows = await api("/sightings");
    if (userToken !== token) return;
    allSightings = rows || [];
    refreshSightingPins();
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
  loadFilterPrefs.savedSp = "";
}

function renderList() {
  const q = $("searchInput").value.trim().toLowerCase();
  const sp = $("speciesFilter").value;
  const sort = $("sortSelect").value;

  let rows = allSightings.filter((s) => {
    const matchQ = !q || s.species.toLowerCase().includes(q) || (s.notes || "").toLowerCase().includes(q) || (s.place_name || "").toLowerCase().includes(q);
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
      const loc = s.place_name || (s.latitude != null ? s.latitude.toFixed(3) + ", " + s.longitude.toFixed(3) : "no location");
      const date = (s.created_at || "").slice(0, 10);
      const img = s.image_path
        ? `<img class="thumb" src="${esc(s.image_path)}" alt="">`
        : `<div class="thumb">${MASCOT_SVG}</div>`;
      return `
      <div class="sighting-item" style="border-left-color:${speciesColor(s.species)}">
        ${img}
        <div class="flex-grow-1">
          <div class="d-flex justify-content-between align-items-start gap-2">
            <div>
              <div class="sp-name">${esc(s.species)}</div>
              <div class="meta">${esc(loc)} · ${esc(date)}</div>
            </div>
            <span class="conf-pill" style="background:${speciesColor(s.species)}">${conf}</span>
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
  $(id).addEventListener("input", () => {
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
  showMap(Boolean(current));
  map.setView([s.latitude, s.longitude], 13);
  $("saveCard").scrollIntoView({ behavior: "smooth", block: "center" });
}

/* Export from the API so place names and notes are escaped consistently. */
$("exportBtn").onclick = async () => {
  if (!allSightings.length) return toast("Nothing to export yet.", "error");
  try {
    const response = await fetch("/api/sightings/export.csv", {
      headers: { Authorization: "Bearer " + token },
    });
    if (!response.ok) throw new Error("Could not export sightings.");
    const url = URL.createObjectURL(await response.blob());
    const link = document.createElement("a");
    link.href = url;
    link.download = "sightings.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (error) {
    toast(error.message, "error");
  }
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
      .map((x) => {
        const c = speciesColor(x.species);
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
