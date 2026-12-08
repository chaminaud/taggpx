"use strict";

// ------------------------------------------------------------------ état
const state = {
  dir: "",
  photos: [],          // [{path, name, datetime, lat, lon, alt, has_gps, raw, ...}]
  byPath: new Map(),
  selected: new Set(),
  active: null,        // dernière photo cliquée
  lastIndex: -1,
  pending: new Map(),  // path -> position GPX proposée
  ref: null,           // photo de référence (onglet "Autre photo")
  activeMeta: null,
  clip: null,          // position copiée (Ctrl+C / menu)
};

const $ = (s) => document.querySelector(s);
const $$ = (s) => Array.from(document.querySelectorAll(s));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
// nom de fichier, que le séparateur soit / (Linux, macOS) ou \ (Windows)
const baseName = (p) => String(p).split(/[\\/]/).pop();
const fmt = (n, d = 6) => (n == null ? "" : Number(n).toFixed(d));

// ------------------------------------------------------------------ API
async function api(method, url, body) {
  const opts = { method, headers: {} };
  if (body instanceof FormData) opts.body = body;
  else if (body !== undefined) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  const r = await fetch(url, opts);
  let data = null;
  try { data = await r.json(); } catch { /* vide */ }
  if (!r.ok) {
    const d = data && data.detail;
    throw new Error(typeof d === "string" ? d : JSON.stringify(d || r.statusText));
  }
  return data;
}
const qs = (o) => new URLSearchParams(o).toString();

function log(msg, cls = "info") {
  const el = document.createElement("div");
  el.className = cls;
  el.textContent = `${new Date().toLocaleTimeString()}  ${msg}`;
  $("#log").prepend(el);
}

function options() {
  return {
    backup: $("#opt-backup").checked,
    sidecar: $("#opt-sidecar").checked,
    geocode: $("#opt-geocode").checked,
  };
}

function selectedPaths() {
  return state.photos.filter((p) => state.selected.has(p.path)).map((p) => p.path);
}

function requireSelection() {
  const paths = selectedPaths();
  if (!paths.length) {
    log("Sélectionnez d'abord une ou plusieurs photos.", "err");
    return null;
  }
  return paths;
}

function reportResults(results, what) {
  let ok = 0;
  for (const r of results) {
    const name = baseName(r.path);
    if (r.ok) {
      ok++;
      const loc = r.location ? Object.values(r.location).filter(Boolean).slice(0, 3).join(", ") : "";
      log(`✔ ${name}${loc ? " — " + loc : ""}${r.message && !/image files/.test(r.message) ? " (" + r.message + ")" : ""}`, "ok");
    } else {
      log(`✘ ${name} : ${r.message}`, "err");
    }
  }
  if (what) log(`${what} : ${ok}/${results.length} fichier(s) modifié(s)`, ok === results.length ? "ok" : "err");
}

// ------------------------------------------------------------------ carte
const map = L.map("map", { worldCopyJump: true }).setView([46.6, 2.4], 5);
L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
  maxZoom: 19,
  attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
}).addTo(map);

const photoLayer = L.layerGroup().addTo(map);
const pendingLayer = L.layerGroup().addTo(map);
const trackLayer = L.layerGroup().addTo(map);
let pin = null;

function dotIcon(cls, size = 12) {
  return L.divIcon({ className: cls, iconSize: [size, size] });
}

function drawPhotoMarkers(fit = false) {
  photoLayer.clearLayers();
  const pts = [];
  for (const p of state.photos) {
    if (!p.has_gps) continue;
    const sel = state.selected.has(p.path);
    const m = L.marker([p.lat, p.lon], {
      icon: dotIcon("photo-marker" + (sel ? " selected" : ""), sel ? 14 : 11),
      zIndexOffset: sel ? 500 : 0,
      title: p.name,
    });
    m.bindTooltip(esc(p.name));
    m.on("click", () => { selectOnly(p.path); scrollToTile(p.path); });
    photoLayer.addLayer(m);
    pts.push([p.lat, p.lon]);
  }
  if (fit && pts.length) map.fitBounds(pts, { padding: [30, 30], maxZoom: 15 });
}

function setPin(lat, lon, { pan = false, fetchInfo = true } = {}) {
  if (!pin) {
    pin = L.marker([lat, lon], { draggable: true }).addTo(map);
    pin.on("dragend", () => {
      const ll = pin.getLatLng();
      setPin(ll.lat, ll.lng);
    });
  } else pin.setLatLng([lat, lon]);
  $("#pin-lat").value = fmt(lat);
  $("#pin-lon").value = fmt(L.Util.wrapNum(lon, [-180, 180], true));
  if (pan) map.setView([lat, lon], Math.max(map.getZoom(), 14));
  if (fetchInfo) refreshPinInfo();
}

let pinInfoSeq = 0;
async function refreshPinInfo() {
  const lat = parseFloat($("#pin-lat").value), lon = parseFloat($("#pin-lon").value);
  if (isNaN(lat) || isNaN(lon)) return;
  const seq = ++pinInfoSeq;
  if ($("#opt-autoelev").checked) {
    api("GET", "/api/elevation?" + qs({ lat, lon }))
      .then((d) => { if (seq === pinInfoSeq && d.elevation != null) $("#pin-alt").value = d.elevation; })
      .catch((e) => log("Altitude : " + e.message, "err"));
  }
  if ($("#opt-geocode").checked) {
    $("#pin-place").textContent = "…";
    try {
      const loc = await api("GET", "/api/geocode/reverse?" + qs({ lat, lon }));
      if (seq === pinInfoSeq) $("#pin-place").textContent = loc.display_name || "(lieu inconnu)";
    } catch (e) {
      $("#pin-place").textContent = "Localisation indisponible : " + e.message;
    }
  } else $("#pin-place").textContent = "";
}

map.on("click", (e) => setPin(e.latlng.lat, e.latlng.lng));

["#pin-lat", "#pin-lon"].forEach((s) => $(s).addEventListener("change", () => {
  const lat = parseFloat($("#pin-lat").value), lon = parseFloat($("#pin-lon").value);
  if (!isNaN(lat) && !isNaN(lon)) setPin(lat, lon, { pan: true });
}));

$("#btn-elev").onclick = async () => {
  const lat = parseFloat($("#pin-lat").value), lon = parseFloat($("#pin-lon").value);
  if (isNaN(lat) || isNaN(lon)) return log("Placez d'abord le repère.", "err");
  try {
    const d = await api("GET", "/api/elevation?" + qs({ lat, lon }));
    $("#pin-alt").value = d.elevation ?? "";
    if (d.elevation == null) log("Altitude inconnue à cet endroit", "err");
  } catch (e) { log("Altitude : " + e.message, "err"); }
};

// recherche de lieu
async function doSearch() {
  const q = $("#search").value.trim();
  if (!q) return;
  const ul = $("#search-results");
  ul.innerHTML = "<li class='muted'>Recherche…</li>";
  try {
    const res = await api("GET", "/api/geocode/search?" + qs({ q }));
    ul.innerHTML = "";
    if (!res.length) ul.innerHTML = "<li class='muted'>Aucun résultat</li>";
    for (const r of res) {
      const li = document.createElement("li");
      li.textContent = r.name;
      li.onclick = () => { setPin(r.lat, r.lon, { pan: true }); ul.innerHTML = ""; };
      ul.appendChild(li);
    }
  } catch (e) { ul.innerHTML = ""; log("Recherche : " + e.message, "err"); }
}
$("#btn-search").onclick = doSearch;
$("#search").addEventListener("keydown", (e) => { if (e.key === "Enter") doSearch(); });

// glisser une miniature sur la carte
const mapEl = $("#map");
mapEl.addEventListener("dragover", (e) => {
  if (e.dataTransfer.types.includes("application/x-taggpx")) { e.preventDefault(); mapEl.classList.add("dragover"); }
});
mapEl.addEventListener("dragleave", () => mapEl.classList.remove("dragover"));
mapEl.addEventListener("drop", async (e) => {
  mapEl.classList.remove("dragover");
  const raw = e.dataTransfer.getData("application/x-taggpx");
  if (!raw) return;
  e.preventDefault();
  const paths = JSON.parse(raw);
  const ll = map.mouseEventToLatLng(e);
  setPin(ll.lat, ll.lng, { fetchInfo: false });
  let alt = null;
  if ($("#opt-autoelev").checked) {
    try { alt = (await api("GET", "/api/elevation?" + qs({ lat: ll.lat, lon: ll.lng }))).elevation; } catch { /* sans altitude */ }
    $("#pin-alt").value = alt ?? "";
  }
  await geotag(paths.map((path) => ({ path, lat: ll.lat, lon: L.Util.wrapNum(ll.lng, [-180, 180], true), alt })), "Dépôt sur la carte");
  refreshPinInfo();
});

// ------------------------------------------------------------------ bibliothèque
async function openDir(dir) {
  try {
    const grid = $("#grid");
    const same = dir === state.dir;
    const scroll = grid.scrollTop;
    if (!same) grid.innerHTML = "<div class='empty'>Chargement…</div>";
    const d = await api("GET", "/api/browse?" + qs({ dir }));
    const keepSel = d.dir === state.dir;
    state.dir = d.dir;
    state.parent = d.parent;
    state.photos = d.photos;
    state.byPath = new Map(d.photos.map((p) => [p.path, p]));
    if (!keepSel) {
      state.selected.clear(); state.active = null; state.pending.clear(); pendingLayer.clearLayers();
      $("#btn-gpx-apply").disabled = true; $("#gpx-table").innerHTML = "";
    } else {
      for (const p of [...state.selected]) if (!state.byPath.has(p)) state.selected.delete(p);
    }
    $("#dir").value = d.dir;
    localStorage.setItem("taggpx.dir", d.dir);
    const sel = $("#subdirs");
    sel.innerHTML = `<option value="">Sous-dossiers (${d.subdirs.length})…</option>` +
      d.subdirs.map((s) => `<option value="${esc(s.path)}">${esc(s.name)}</option>`).join("") +
      (d.roots && d.roots.length > 1
        ? `<optgroup label="Lecteurs">${d.roots.map((r) => `<option value="${esc(r)}">${esc(r)}</option>`).join("")}</optgroup>`
        : "");
    renderGrid();
    if (keepSel) grid.scrollTop = scroll;
    drawPhotoMarkers(!keepSel);
  } catch (e) {
    $("#grid").innerHTML = `<div class='empty'>${esc(e.message)}</div>`;
    log(e.message, "err");
  }
}

function tileSub(p) {
  const parts = [];
  if (p.datetime) parts.push(p.datetime.replace(/^(\d{4}):(\d{2}):(\d{2})/, "$3/$2/$1").slice(0, 16));
  if (p.city || p.country) parts.push([p.city, p.country].filter(Boolean).join(", "));
  return parts.join(" · ");
}

function renderGrid() {
  const grid = $("#grid");
  grid.innerHTML = "";
  if (!state.photos.length) {
    grid.innerHTML = "<div class='empty'>Aucune photo dans ce dossier.</div>";
  }
  state.photos.forEach((p, i) => {
    const t = document.createElement("div");
    t.className = "tile";
    t.dataset.path = p.path;
    t.draggable = true;
    fillTile(t, p);
    t.addEventListener("click", (e) => onTileClick(e, state.byPath.get(p.path), i));
    t.addEventListener("dblclick", () => openLightbox(state.byPath.get(p.path)));
    t.addEventListener("contextmenu", (e) => { e.preventDefault(); openContextMenu(e, state.byPath.get(p.path)); });
    t.addEventListener("dragstart", (e) => {
      const paths = state.selected.has(p.path) ? selectedPaths() : [p.path];
      e.dataTransfer.setData("application/x-taggpx", JSON.stringify(paths));
      e.dataTransfer.effectAllowed = "copy";
    });
    grid.appendChild(t);
  });
  updateSelectionUI();
}

const thumbUrl = (p, size = 320) => "/api/thumb?" + qs({ path: p.path, size, v: p.mtime || 0 });

function fillTile(t, p) {
  const pend = state.pending.get(p.path);
  const badge = pend && !pend.error ? `<span class="badge pending">GPX</span>`
    : p.has_gps ? `<span class="badge gps" title="${fmt(p.lat, 5)}, ${fmt(p.lon, 5)}${p.alt != null ? " · " + Math.round(p.alt) + " m" : ""}">● GPS</span>`
    : `<span class="badge nogps">sans GPS</span>`;
  const img = t.querySelector("img");
  const src = thumbUrl(p);
  // on garde l'image existante si elle n'a pas changé (pas de clignotement)
  if (img && img.getAttribute("src") === src) {
    t.querySelectorAll(":scope > :not(img)").forEach((el) => el.remove());
  } else {
    t.innerHTML = `<img loading="lazy" src="${src}" alt="">`;
  }
  t.classList.toggle("clip", !!state.clip && state.clip.path === p.path);
  t.insertAdjacentHTML("beforeend", `${badge}${p.raw ? `<span class="kind">RAW${p.sidecar ? "+xmp" : ""}</span>` : ""}
    <div class="name" title="${esc(p.name)}">${esc(p.name)}</div>
    <div class="sub">${esc(tileSub(p))}</div>`);
}

const tileEl = (path) => $$(".tile").find((el) => el.dataset.path === path);

// remplace les infos de photos modifiées et met à jour leurs tuiles / marqueurs
function updatePhotos(entries) {
  for (const e of entries || []) {
    const i = state.photos.findIndex((p) => p.path === e.path);
    if (i < 0) continue;
    state.photos[i] = e;
    state.byPath.set(e.path, e);
    const t = tileEl(e.path);
    if (t) fillTile(t, e);
  }
  drawPhotoMarkers();
}

function setBusy(path, busy, ok) {
  const t = tileEl(path);
  if (!t) return;
  t.classList.toggle("busy", busy);
  if (!busy) {
    t.classList.toggle("failed", ok === false);
    if (ok) { t.classList.remove("done"); void t.offsetWidth; t.classList.add("done"); }
  }
}

function onTileClick(e, p, i) {
  if (e.shiftKey && state.lastIndex >= 0) {
    const [a, b] = [Math.min(state.lastIndex, i), Math.max(state.lastIndex, i)];
    if (!e.ctrlKey && !e.metaKey) state.selected.clear();
    for (let k = a; k <= b; k++) state.selected.add(state.photos[k].path);
  } else if (e.ctrlKey || e.metaKey) {
    if (state.selected.has(p.path)) state.selected.delete(p.path); else state.selected.add(p.path);
    state.lastIndex = i;
  } else {
    state.selected.clear();
    state.selected.add(p.path);
    state.lastIndex = i;
  }
  setActive(p.path);
  updateSelectionUI();
}

function selectOnly(path) {
  state.selected.clear();
  state.selected.add(path);
  state.lastIndex = state.photos.findIndex((p) => p.path === path);
  setActive(path);
  updateSelectionUI();
}

function scrollToTile(path) {
  const t = tileEl(path);
  if (t) t.scrollIntoView({ block: "nearest", behavior: "smooth" });
}

function updateSelectionUI() {
  for (const t of $$(".tile")) {
    t.classList.toggle("selected", state.selected.has(t.dataset.path));
    t.classList.toggle("active", t.dataset.path === state.active);
  }
  const n = state.selected.size;
  $("#sel-count").textContent = `${n} / ${state.photos.length} sélectionnée(s)`;
  $("#btn-apply-pin").textContent = `Appliquer aux ${n} photo(s) sélectionnée(s)`;
  drawPhotoMarkers();
}

$("#sel-all").onclick = () => { state.photos.forEach((p) => state.selected.add(p.path)); updateSelectionUI(); };
$("#sel-none").onclick = () => { state.selected.clear(); updateSelectionUI(); };
$("#sel-nogps").onclick = () => {
  state.selected.clear();
  state.photos.filter((p) => !p.has_gps).forEach((p) => state.selected.add(p.path));
  updateSelectionUI();
};
$("#zoom").oninput = (e) => $("#grid").style.setProperty("--size", e.target.value + "px");

$("#btn-open").onclick = () => openDir($("#dir").value.trim());
$("#dir").addEventListener("keydown", (e) => { if (e.key === "Enter") openDir($("#dir").value.trim()); });
$("#btn-up").onclick = () => { if (state.parent) openDir(state.parent); };
$("#subdirs").onchange = (e) => { if (e.target.value) openDir(e.target.value); };

document.addEventListener("keydown", (e) => {
  if (e.target.matches("input, textarea, select")) return;
  const mod = e.ctrlKey || e.metaKey;
  if (mod && e.key === "a") { e.preventDefault(); $("#sel-all").click(); }
  if (mod && !e.shiftKey && e.key === "c" && !window.getSelection().toString()) {
    const p = state.byPath.get(state.active);
    if (!p) return;
    e.preventDefault();
    if (!p.has_gps) return log(`${p.name} n'a pas de coordonnées GPS à copier.`, "err");
    copyPosition(p.path);
  }
  if (mod && !e.shiftKey && e.key === "v") { e.preventDefault(); pastePosition(); }
  if (e.key === "Escape") { $("#lightbox").hidden = true; closeContextMenu(); }
});

function openLightbox(p) {
  const lb = $("#lightbox");
  lb.querySelector("img").src = thumbUrl(p, 1280);
  lb.querySelector(".caption").textContent = `${p.name}  ${tileSub(p)}`;
  lb.hidden = false;
}
$("#lightbox").onclick = () => { $("#lightbox").hidden = true; };

// ------------------------------------------------------------------ photo active / EXIF
async function setActive(path) {
  state.active = path;
  const p = state.byPath.get(path);
  if (p && p.has_gps && !map.getBounds().contains([p.lat, p.lon])) map.panTo([p.lat, p.lon]);
  $("#exif-active").textContent = p ? p.path : "";
  try {
    const meta = await api("GET", "/api/meta?" + qs({ path }));
    if (state.active !== path) return;
    state.activeMeta = meta;
    renderMeta();
    fillCommonForm(meta);
  } catch (e) { log("Lecture EXIF : " + e.message, "err"); }
}

// ------------------------------------------------------------------ recherche dans les EXIF
// insensible à la casse et aux accents ; plusieurs mots = tous présents (nom, valeur ou groupe)
const fold = (c) => c.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();

function searchTerms() {
  return fold($("#tag-filter").value).split(/\s+/).filter(Boolean);
}

// surligne les termes dans le texte (en gardant le texte d'origine, accents compris)
function highlight(text, terms) {
  text = String(text ?? "");
  if (!terms.length) return esc(text);
  let norm = "";
  const idx = [];  // position dans norm -> position dans text
  for (let i = 0; i < text.length; i++) {
    const f = fold(text[i]);
    for (const ch of f) { norm += ch; idx.push(i); }
  }
  const marks = new Array(text.length).fill(false);
  for (const t of terms) {
    let from = 0, at;
    while ((at = norm.indexOf(t, from)) !== -1) {
      for (let k = at; k < at + t.length; k++) marks[idx[k]] = true;
      from = at + t.length;
    }
  }
  let out = "", open = false;
  for (let i = 0; i < text.length; i++) {
    if (marks[i] !== open) { out += marks[i] ? "<mark>" : "</mark>"; open = marks[i]; }
    out += esc(text[i]);
  }
  return out + (open ? "</mark>" : "");
}

function renderMeta() {
  const box = $("#exif-groups");
  const meta = state.activeMeta;
  const count = $("#tag-count");
  if (!meta) { box.innerHTML = ""; count.textContent = ""; return; }
  const terms = searchTerms();
  const sections = [["", meta.groups]];
  if (meta.sidecar) sections.push(["sidecar .xmp · ", meta.sidecar.groups]);
  let html = "", total = 0, found = 0;
  for (const [prefix, groups] of sections) {
    for (const [g, tags] of Object.entries(groups)) {
      const gName = prefix + g;
      const rows = [];
      for (const [k, v] of Object.entries(tags)) {
        total++;
        const val = Array.isArray(v) ? v.join(", ") : String(v);
        const hay = fold(`${gName} ${k} ${val}`);
        if (terms.every((t) => hay.includes(t))) rows.push([k, val]);
      }
      if (!rows.length) continue;
      found += rows.length;
      const open = terms.length || /^(GPS|IFD0|ExifIFD|XMP|IPTC|Composite)/.test(g) ? " open" : "";
      html += `<details${open}><summary>${highlight(gName, terms)} <span class="muted">(${rows.length})</span></summary><table>` +
        rows.map(([k, val]) => `<tr><td data-tag="${esc(g + ":" + k)}" data-value="${esc(val)}" title="Cliquer pour modifier ce tag">${highlight(k, terms)}</td><td>${highlight(val, terms)}</td></tr>`).join("") +
        `</table></details>`;
    }
  }
  count.textContent = terms.length ? `${found} / ${total} tags` : `${total} tags`;
  box.innerHTML = html || `<p class='muted'>${terms.length ? "Aucun tag ne correspond." : "Aucun tag."}</p>`;
}
$("#tag-filter").addEventListener("input", renderMeta);
$("#tag-filter").addEventListener("keydown", (e) => {
  if (e.key === "Escape") { e.target.value = ""; renderMeta(); }
  if (e.key === "Enter") {  // Entrée : ouvre l'éditeur sur le premier résultat
    const td = $("#exif-groups td[data-tag]");
    if (td) td.click();
  }
});

// Ctrl+F : ouvre l'onglet EXIF et place le curseur dans la recherche
document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && e.key === "f") {
    e.preventDefault();
    $$(".tabs button").find((b) => b.dataset.tab === "tab-exif").click();
    $("#tag-filter").focus();
    $("#tag-filter").select();
  }
});
$("#exif-groups").addEventListener("click", (e) => {
  const td = e.target.closest("td[data-tag]");
  if (!td) return;
  $("#exif-edit").open = true;
  $("#tag-name").value = td.dataset.tag;
  $("#tag-value").value = td.dataset.value;
  $("#tag-value").focus();
});

// champs courants : clé -> tags lus (ordre de préférence) / écrits
const COMMON = {
  title: { read: ["XMP-dc:Title", "IPTC:ObjectName"], write: ["XMP-dc:Title", "IPTC:ObjectName"] },
  description: { read: ["XMP-dc:Description", "IFD0:ImageDescription", "IPTC:Caption-Abstract"], write: ["EXIF:ImageDescription", "XMP-dc:Description", "IPTC:Caption-Abstract"] },
  artist: { read: ["IFD0:Artist", "XMP-dc:Creator", "IPTC:By-line"], write: ["EXIF:Artist", "XMP-dc:Creator", "IPTC:By-line"] },
  copyright: { read: ["IFD0:Copyright", "XMP-dc:Rights", "IPTC:CopyrightNotice"], write: ["EXIF:Copyright", "XMP-dc:Rights", "IPTC:CopyrightNotice"] },
  keywords: { read: ["XMP-dc:Subject", "IPTC:Keywords"], write: ["XMP-dc:Subject", "IPTC:Keywords"], list: true },
  rating: { read: ["XMP-xmp:Rating"], write: ["XMP-xmp:Rating"] },
  datetime: { read: ["ExifIFD:DateTimeOriginal", "XMP-exif:DateTimeOriginal", "XMP-photoshop:DateCreated", "QuickTime:CreateDate", "PNG:CreationTime"], write: ["DateTimeOriginal", "CreateDate"] },
  offset: { read: ["ExifIFD:OffsetTimeOriginal"], write: ["OffsetTimeOriginal", "OffsetTimeDigitized", "OffsetTime"] },
};

function findTag(groups, full) {
  const [g, k] = full.split(":");
  return groups[g] ? groups[g][k] : undefined;
}

function fillCommonForm(meta) {
  const form = $("#common-form");
  const groups = { ...meta.groups };
  if (meta.sidecar) for (const [g, t] of Object.entries(meta.sidecar.groups)) groups[g] = { ...(groups[g] || {}), ...t };
  for (const [key, def] of Object.entries(COMMON)) {
    let v = "";
    for (const t of def.read) {
      const x = findTag(groups, t);
      if (x !== undefined && x !== "") { v = Array.isArray(x) ? x.join(", ") : String(x); break; }
    }
    const el = form.elements[key];
    el.value = v;
    el.dataset.orig = v;
    el.classList.remove("dirty");
  }
}

$("#common-form").addEventListener("input", (e) => {
  const el = e.target;
  el.classList.toggle("dirty", el.value !== el.dataset.orig);
});

$("#common-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const paths = requireSelection();
  if (!paths) return;
  const form = e.target;
  const tags = {};
  for (const [key, def] of Object.entries(COMMON)) {
    const el = form.elements[key];
    if (el.value === (el.dataset.orig ?? "")) continue;
    let v = el.value.trim();
    let value = def.list ? v.split(",").map((s) => s.trim()).filter(Boolean) : (v === "" ? null : v);
    if (key === "datetime" && v && !/^\d{4}:\d{2}:\d{2} \d{2}:\d{2}(:\d{2})?$/.test(v)) {
      return log("Date attendue au format AAAA:MM:JJ HH:MM:SS", "err");
    }
    for (const t of def.write) tags[t] = value;
  }
  if (!Object.keys(tags).length) return log("Aucun champ modifié.", "info");
  await writeTags(paths, tags, "Métadonnées");
});

$("#btn-tag-write").onclick = async () => {
  const paths = requireSelection();
  if (!paths) return;
  const name = $("#tag-name").value.trim();
  if (!name) return log("Indiquez un nom de tag.", "err");
  if (/[\s=<>]/.test(name)) return log("Nom de tag invalide.", "err");
  const v = $("#tag-value").value;
  await writeTags(paths, { [name]: v === "" ? null : v }, `Tag ${name}`);
};

// Traite les éléments un par un : la tuile en cours tourne, puis est mise à jour
// dès que sa photo est écrite. send(item) renvoie {results, photos}.
let running = null;
async function runBatch(what, items, pathOf, send) {
  if (running) return log("Un traitement est déjà en cours.", "err");
  running = { stop: false };
  const bar = $("#progress");
  bar.hidden = false;
  const prog = bar.querySelector("progress");
  prog.max = items.length;
  const all = [];
  let touchedActive = false;
  try {
    for (let i = 0; i < items.length; i++) {
      if (running.stop) { log(`${what} : arrêté après ${i} photo(s)`, "err"); break; }
      const path = pathOf(items[i]);
      prog.value = i;
      bar.querySelector(".label").textContent = `${what} : ${i + 1}/${items.length} — ${baseName(path)}`;
      setBusy(path, true);
      try {
        const r = await send(items[i]);
        updatePhotos(r.photos);
        reportResults(r.results, null);
        all.push(...r.results);
        setBusy(path, false, r.results.every((x) => x.ok));
      } catch (e) {
        all.push({ path, ok: false, message: e.message });
        log(`✘ ${baseName(path)} : ${e.message}`, "err");
        setBusy(path, false, false);
      }
      if (path === state.active) touchedActive = true;
    }
  } finally {
    running = null;
    bar.hidden = true;
  }
  const ok = all.filter((r) => r.ok).length;
  log(`${what} : ${ok}/${all.length} fichier(s) modifié(s)`, ok === all.length ? "ok" : "err");
  if (touchedActive) setActive(state.active);
}
$("#btn-stop").onclick = () => { if (running) running.stop = true; };

async function writeTags(paths, tags, what) {
  const o = options();
  await runBatch(what, paths, (p) => p,
    (path) => api("POST", "/api/meta", { paths: [path], tags, backup: o.backup, sidecar: o.sidecar }));
}

// ------------------------------------------------------------------ géotag (commun)
async function geotag(items, what) {
  if (!items.length) return;
  const o = options();
  await runBatch(what, items, (it) => it.path,
    (it) => api("POST", "/api/geotag", { items: [it], geocode: o.geocode, backup: o.backup, sidecar: o.sidecar }));
}

// onglet Carte
$("#btn-apply-pin").onclick = async () => {
  const paths = requireSelection();
  if (!paths) return;
  const lat = parseFloat($("#pin-lat").value), lon = parseFloat($("#pin-lon").value);
  if (isNaN(lat) || isNaN(lon)) return log("Placez d'abord le repère sur la carte.", "err");
  const altV = $("#pin-alt").value, dirV = $("#pin-dir").value;
  const alt = altV === "" ? null : parseFloat(altV);
  const direction = dirV === "" ? null : parseFloat(dirV);
  await geotag(paths.map((path) => ({ path, lat, lon, alt, direction })), "Position carte");
};

$("#btn-clear-gps").onclick = async () => {
  const paths = requireSelection();
  if (paths) await clearGps(paths);
};

async function clearGps(paths) {
  if (!confirm(`Supprimer les coordonnées GPS de ${paths.length} photo(s) ?`)) return;
  const o = options();
  await runBatch("Effacement GPS", paths, (p) => p,
    (path) => api("POST", "/api/clear-gps", { paths: [path], backup: o.backup, sidecar: o.sidecar }));
}

// ------------------------------------------------------------------ onglet GPX
(function initTz() {
  const sel = $("#gpx-tz");
  const here = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  let zones = [];
  try { zones = Intl.supportedValuesOf("timeZone"); } catch { zones = [here, "UTC"]; }
  if (!zones.includes("UTC")) zones.unshift("UTC");
  sel.innerHTML = zones.map((z) => `<option${z === here ? " selected" : ""}>${esc(z)}</option>`).join("");
})();

function parseHMS(s) {
  const m = String(s).trim().match(/^([+-])?(\d+)(?::(\d{1,2}))?(?::(\d{1,2}))?$/);
  if (!m) return null;
  const sign = m[1] === "-" ? -1 : 1;
  return sign * ((+m[2]) * 3600 + (+(m[3] || 0)) * 60 + (+(m[4] || 0)));
}

function gpxOffset() {
  const v = parseHMS($("#gpx-offset").value);
  $("#gpx-offset").classList.toggle("invalid", v === null);
  return v;
}

let trackInfo = null;
function showTrackInfo() {
  const info = trackInfo;
  if (!info || !info.count) { $("#gpx-info").textContent = "Aucune trace chargée."; return; }
  const off = gpxOffset() || 0;
  const shift = (iso) => new Date(new Date(iso).getTime() + off * 1000).toLocaleString();
  $("#gpx-info").textContent = `${info.files.join(", ")} — ${info.count} points, du ${shift(info.start)} au ${shift(info.end)}` +
    (off ? ` (heures décalées de ${$("#gpx-offset").value.trim()})` : "");
}

function drawTrack(info) {
  trackLayer.clearLayers();
  const all = [];
  for (const seg of info.segments || []) {
    if (seg.length < 2) continue;
    L.polyline(seg, { color: "#e5534b", weight: 3, opacity: .85 }).addTo(trackLayer);
    all.push(...seg);
  }
  trackInfo = info;
  showTrackInfo();
  return all;
}

$("#gpx-file").onchange = async (e) => {
  const files = e.target.files;
  if (!files.length) return;
  const fd = new FormData();
  for (const f of files) fd.append("files", f);
  try {
    const info = await api("POST", "/api/gpx", fd);
    const pts = drawTrack(info);
    if (pts.length) map.fitBounds(pts, { padding: [20, 20] });
    info.errors.forEach((m) => log(m, "err"));
    log(`GPX chargé : ${info.count} points`, "ok");
  } catch (err) { log("GPX : " + err.message, "err"); }
  e.target.value = "";
};

$("#gpx-offset").addEventListener("input", showTrackInfo);
$("#gpx-offset").addEventListener("change", () => {
  localStorage.setItem("taggpx.gpx-offset", $("#gpx-offset").value);
  if (state.pending.size) $("#btn-gpx-preview").click();  // recalcul de l'aperçu
});
$("#gpx-offset").value = localStorage.getItem("taggpx.gpx-offset") || "+00:00:00";

$("#btn-gpx-download").onclick = () => {
  const offset = gpxOffset();
  if (offset === null) return log("Décalage GPX : format ±HH:MM:SS", "err");
  if (!trackInfo || !trackInfo.count) return log("Aucune trace GPX chargée.", "err");
  const a = document.createElement("a");
  a.href = "/api/gpx/download?" + qs({ offset });
  a.click();
};

$("#btn-gpx-clear").onclick = async () => {
  drawTrack(await api("DELETE", "/api/gpx"));
  state.pending.clear(); pendingLayer.clearLayers(); $("#gpx-table").innerHTML = "";
  $("#btn-gpx-apply").disabled = true;
  renderGrid();
};

$("#btn-gpx-preview").onclick = async () => {
  const paths = selectedPaths().length ? selectedPaths() : state.photos.map((p) => p.path);
  if (!paths.length) return log("Aucune photo.", "err");
  const camoffset = parseHMS($("#gpx-camoffset").value);
  if (camoffset === null) return log("Correction horloge : format ±HH:MM:SS", "err");
  const gpx_offset = gpxOffset();
  if (gpx_offset === null) return log("Décalage GPX : format ±HH:MM:SS", "err");
  try {
    const r = await api("POST", "/api/gpx/match", {
      paths,
      tz: $("#gpx-tz").value,
      use_photo_offset: $("#gpx-useoffset").checked,
      camera_offset: camoffset,
      gpx_offset,
      tolerance: parseFloat($("#gpx-tol").value || 0) * 60,
      max_gap: parseFloat($("#gpx-gap").value || 0) * 60,
    });
    state.pending.clear();
    pendingLayer.clearLayers();
    let ok = 0;
    const rows = [];
    for (const m of r.matches) {
      state.pending.set(m.path, m);
      const name = m.baseName(path);
      const t = m.time_utc ? new Date(m.time_utc).toLocaleString() : "";
      if (m.error) {
        rows.push(`<tr><td>${esc(name)}</td><td>${esc(t)}</td><td class="err" colspan="2">${esc(m.error)}</td></tr>`);
        continue;
      }
      ok++;
      L.marker([m.lat, m.lon], { icon: dotIcon("pending-marker", 11), title: name })
        .bindTooltip(`${esc(name)}<br>${esc(t)}`).addTo(pendingLayer);
      const how = { exact: "exact", interpolated: "interpolé", nearest: `proche (${Math.round(m.delta_s)} s)` }[m.method];
      rows.push(`<tr><td>${esc(name)}</td><td>${esc(t)}</td><td>${fmt(m.lat, 5)}, ${fmt(m.lon, 5)}${m.alt != null ? " · " + Math.round(m.alt) + " m" : ""}</td><td>${how}</td></tr>`);
    }
    $("#gpx-table").innerHTML = `<tr><th>Photo</th><th>Heure (locale navigateur)</th><th>Position</th><th>Méthode</th></tr>` + rows.join("");
    $("#btn-gpx-apply").disabled = ok === 0;
    $("#btn-gpx-apply").textContent = `Écrire les positions (${ok})`;
    log(`GPX : ${ok}/${r.matches.length} photo(s) positionnée(s)`, ok ? "ok" : "err");
    renderGrid();
    const b = pendingLayer.getLayers().map((l) => l.getLatLng());
    if (b.length) map.fitBounds(b, { padding: [30, 30], maxZoom: 16 });
  } catch (e) { log("GPX : " + e.message, "err"); }
};

$("#btn-gpx-apply").onclick = async () => {
  const items = [...state.pending.values()].filter((m) => !m.error)
    .map((m) => ({ path: m.path, lat: m.lat, lon: m.lon, alt: m.alt, time_utc: m.time_utc }));
  state.pending.clear();
  pendingLayer.clearLayers();
  $("#btn-gpx-apply").disabled = true;
  await geotag(items, "GPX");
};

// ------------------------------------------------------------------ onglet Autre photo
$("#btn-ref-active").onclick = () => {
  if (!state.active) return log("Cliquez d'abord sur une photo.", "err");
  $("#ref-path").value = state.active;
  $("#btn-ref-load").click();
};

$("#btn-ref-load").onclick = async () => {
  const path = $("#ref-path").value.trim();
  if (!path) return;
  state.ref = null;
  $("#btn-ref-apply").disabled = true;
  try {
    const r = await api("GET", "/api/source?" + qs({ path }));
    state.ref = { path, ...r };
    const loc = Object.values(r.location || {}).filter(Boolean).join(", ");
    $("#ref-info").textContent = `${fmt(r.lat)}, ${fmt(r.lon)}${r.alt != null ? " · " + r.alt.toFixed(1) + " m" : ""}` +
      `${r.direction != null ? " · dir. " + r.direction + "°" : ""}${loc ? " — " + loc : ""}`;
    setPin(r.lat, r.lon, { pan: true, fetchInfo: false });
    if (r.alt != null) $("#pin-alt").value = r.alt;
    $("#btn-ref-apply").disabled = false;
  } catch (e) {
    $("#ref-info").textContent = e.message;
    log("Photo de référence : " + e.message, "err");
  }
};

$("#btn-ref-apply").onclick = async () => {
  const paths = requireSelection();
  if (!paths || !state.ref) return;
  await copyPositionTo(state.ref, paths);
};

// ------------------------------------------------------------------ copie rapide de position

async function readPosition(path) {
  const r = await api("GET", "/api/source?" + qs({ path }));
  return { path, ...r };
}

// copie la position de ref (résultat de readPosition) vers paths (sauf ref elle-même)
async function copyPositionTo(ref, paths) {
  const copyLoc = $("#ref-copyloc").checked && ref.location && Object.keys(ref.location).length;
  const items = paths.filter((p) => p !== ref.path).map((path) => ({
    path, lat: ref.lat, lon: ref.lon, alt: ref.alt,
    direction: $("#ref-copydir").checked ? ref.direction : null,
    location: copyLoc ? ref.location : null,
  }));
  if (!items.length) return log("Sélectionnez d'autres photos que la photo source.", "err");
  await geotag(items, "Position de " + baseName(ref.path));
}

async function syncFrom(path, targets) {
  try {
    await copyPositionTo(await readPosition(path), targets);
  } catch (e) { log(e.message, "err"); }
}

async function copyPosition(path) {
  try {
    state.clip = await readPosition(path);
    $$(".tile").forEach((t) => t.classList.toggle("clip", t.dataset.path === path));
    const loc = Object.values(state.clip.location || {}).filter(Boolean).slice(0, 2).join(", ");
    log(`Position de ${baseName(path)} copiée (${fmt(state.clip.lat, 5)}, ${fmt(state.clip.lon, 5)}${loc ? " — " + loc : ""}). Ctrl+V pour la coller sur les photos sélectionnées.`, "ok");
  } catch (e) { log(e.message, "err"); }
}

async function pastePosition() {
  if (!state.clip) return log("Aucune position copiée (Ctrl+C sur une photo géolocalisée).", "err");
  const paths = requireSelection();
  if (paths) await copyPositionTo(state.clip, paths);
}

// bouton « Synchroniser » : la photo géolocalisée de la sélection sert de source
$("#btn-sync").onclick = async () => {
  const paths = requireSelection();
  if (!paths) return;
  const withGps = paths.map((p) => state.byPath.get(p)).filter((p) => p.has_gps);
  const distinct = new Set(withGps.map((p) => `${p.lat.toFixed(6)},${p.lon.toFixed(6)}`));
  if (!withGps.length) {
    return log("Aucune photo géolocalisée dans la sélection : ajoutez la photo source (Ctrl+clic), ou faites un clic droit dessus.", "err");
  }
  let src = withGps[0];
  if (distinct.size > 1) {
    if (state.active && state.byPath.get(state.active)?.has_gps && paths.includes(state.active)) src = state.byPath.get(state.active);
    else return log("Plusieurs positions différentes dans la sélection : faites un clic droit sur la photo source → « Appliquer sa position… ».", "err");
  }
  const others = paths.filter((p) => p !== src.path);
  if (!others.length) return log("Sélectionnez aussi les photos à géolocaliser.", "err");
  if (distinct.size > 1 && !confirm(`Remplacer la position de ${others.length} photo(s) par celle de ${src.name} ?`)) return;
  await syncFrom(src.path, others);
};

// menu contextuel
function closeContextMenu() { $("#ctxmenu").hidden = true; }

function openContextMenu(e, p) {
  const menu = $("#ctxmenu");
  const others = selectedPaths().filter((x) => x !== p.path);
  const sel = selectedPaths();
  const entries = [];
  const add = (label, fn, { disabled = false, kbd = "" } = {}) => entries.push({ label, fn, disabled, kbd });
  if (p.has_gps) {
    add(`📍 Appliquer sa position aux ${others.length} photo(s) sélectionnée(s)`, () => syncFrom(p.path, others), { disabled: !others.length });
    add("Copier la position", () => copyPosition(p.path), { kbd: "Ctrl+C" });
  }
  if (state.clip) {
    const targets = sel.includes(p.path) ? sel : [p.path];
    add(`Coller la position de ${baseName(state.clip.path)} sur ${targets.length} photo(s)`,
      () => copyPositionTo(state.clip, targets), { kbd: "Ctrl+V", disabled: targets.every((x) => x === state.clip.path) });
  }
  if (p.has_gps) {
    entries.push("hr");
    add("Centrer la carte sur cette photo", () => map.setView([p.lat, p.lon], Math.max(map.getZoom(), 15)));
    add("Placer le repère de la carte ici", () => { setPin(p.lat, p.lon, { pan: true }); if (p.alt != null) $("#pin-alt").value = p.alt; });
    add("Utiliser comme photo de référence", () => {
      $("#ref-path").value = p.path; $("#btn-ref-load").click();
      $$(".tabs button").find((b) => b.dataset.tab === "tab-photo").click();
    });
  }
  entries.push("hr");
  const clearTargets = sel.includes(p.path) ? sel : [p.path];
  add(`Effacer le GPS (${clearTargets.length} photo(s))`, () => clearGps(clearTargets),
    { disabled: !clearTargets.some((x) => state.byPath.get(x)?.has_gps) });

  menu.innerHTML = `<div class="head">${esc(p.name)}${p.has_gps ? ` — ${fmt(p.lat, 5)}, ${fmt(p.lon, 5)}` : " — sans GPS"}</div>`;
  for (const it of entries) {
    if (it === "hr") { menu.appendChild(document.createElement("hr")); continue; }
    const b = document.createElement("button");
    b.disabled = it.disabled;
    b.innerHTML = `${esc(it.label)}${it.kbd ? `<kbd>${it.kbd}</kbd>` : ""}`;
    b.onclick = () => { closeContextMenu(); it.fn(); };
    menu.appendChild(b);
  }
  menu.hidden = false;
  const { innerWidth: W, innerHeight: H } = window;
  const r = menu.getBoundingClientRect();
  menu.style.left = Math.min(e.clientX, W - r.width - 4) + "px";
  menu.style.top = Math.min(e.clientY, H - r.height - 4) + "px";
}
document.addEventListener("click", (e) => { if (!e.target.closest("#ctxmenu")) closeContextMenu(); });
document.addEventListener("scroll", closeContextMenu, true);
window.addEventListener("blur", closeContextMenu);

// ------------------------------------------------------------------ onglet Dates
$("#btn-shift").onclick = async () => {
  const paths = requireSelection();
  if (!paths) return;
  const secs = (+$("#shift-d").value) * 86400 + (+$("#shift-h").value) * 3600 + (+$("#shift-m").value) * 60 + (+$("#shift-s").value);
  if (!secs) return log("Décalage nul.", "info");
  const seconds = secs * parseInt($("#shift-sign").value, 10);
  if (!confirm(`Décaler les dates de ${paths.length} photo(s) de ${seconds > 0 ? "+" : "−"}${Math.abs(secs)} s ?`)) return;
  const o = options();
  await runBatch("Décalage des dates", paths, (p) => p,
    (path) => api("POST", "/api/shift-dates", { paths: [path], seconds, backup: o.backup, sidecar: o.sidecar }));
};

// ------------------------------------------------------------------ onglets, options, démarrage
$$(".tabs button").forEach((b) => b.addEventListener("click", () => {
  $$(".tabs button").forEach((x) => x.classList.toggle("active", x === b));
  $$(".panel").forEach((p) => p.classList.toggle("active", p.id === b.dataset.tab));
}));

for (const id of ["opt-backup", "opt-sidecar", "opt-geocode", "opt-autoelev"]) {
  const el = document.getElementById(id);
  const saved = localStorage.getItem("taggpx." + id);
  if (saved !== null) el.checked = saved === "1";
  el.addEventListener("change", () => localStorage.setItem("taggpx." + id, el.checked ? "1" : "0"));
}

(async function init() {
  try {
    const s = await api("GET", "/api/status");
    const st = $("#status");
    if (s.exiftool) { st.textContent = `ExifTool ${s.exiftool_version}`; st.className = "status ok"; }
    else { st.textContent = "ExifTool introuvable !"; st.className = "status err"; log("ExifTool n'est pas installé : sudo dnf install perl-Image-ExifTool", "err"); }
    const info = await api("GET", "/api/gpx");
    if (info.count) drawTrack(info);
    await openDir(localStorage.getItem("taggpx.dir") || s.default_dir);
  } catch (e) { log(e.message, "err"); }
})();
