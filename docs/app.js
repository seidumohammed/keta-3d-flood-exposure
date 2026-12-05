"use strict";

const DATA_VERSION = 3;
const FLAGGED = [217, 95, 2];
const OTHER = [150, 160, 170];
const NO_DATA = [225, 225, 225];
// Height ramp, low to high (viridis).
const RAMP = [[68, 1, 84], [59, 82, 139], [33, 145, 140], [94, 201, 98], [253, 231, 37]];
const BREAKS = [2.5, 3.5, 4.5, 5.5];
// Standard deviation assumed for the terrain error: 4 m at 90 % / 1.645.
const SIGMA = 4 / 1.645;
const SELECTED = [11, 110, 122];
const HOME = { center: [0.9885, 5.911], zoom: 15, pitch: 60, bearing: -20 };
const STRIP = [[0.968, 5.88], [1.02, 5.96]];
const CHART_LINES = [
  { offset: -2, label: "ground 2 m lower", colour: "#a63603", dash: "4 3" },
  { offset: 0, label: "as modelled", colour: "#d95f02", dash: "" },
  { offset: 2, label: "ground 2 m higher", colour: "#55636d", dash: "1 3" },
];

const CLASSES = {
  height: { low: (p) => p.h !== null && p.h < 3, mid: (p) => p.h !== null && p.h >= 3 && p.h < 4.5,
    tall: (p) => p.h !== null && p.h >= 4.5, none: (p) => p.h === null },
  size: { small: (p) => p.a < 50, medium: (p) => p.a >= 50 && p.a <= 150, large: (p) => p.a > 150 },
};
const DEFAULTS = { level: 2, offset: 0, colour: "exposure", scale: 3, cells: false, show: "all" };
const allOf = (group) => new Set(Object.keys(CLASSES[group]));

const state = { ...DEFAULTS, height: allOf("height"), size: allOf("size"), data: null, terrain: null, selected: null };
const $ = (id) => document.getElementById(id);
const fmt = (n) => n.toLocaleString("en-GB");

/* ---------- shareable address ---------- */
const params = new URLSearchParams(location.hash.slice(1));
const number = (key, min, max, fallback) => {
  const v = params.has(key) ? Number(params.get(key)) : NaN;
  return Number.isFinite(v) ? Math.min(max, Math.max(min, v)) : fallback;
};
const quarter = (v) => Math.round(v * 4) / 4;
state.level = quarter(number("level", 0, 4, state.level));
state.offset = quarter(number("offset", -2, 2, state.offset));
state.scale = Math.round(number("scale", 1, 6, state.scale));
state.cells = params.get("cells") === "1";
if (["exposure", "chance", "height"].includes(params.get("colour"))) state.colour = params.get("colour");
if (["all", "flagged", "clear"].includes(params.get("show"))) state.show = params.get("show");
for (const group of ["height", "size"]) {
  if (params.has(group)) {
    state[group] = new Set(params.get(group).split(".").filter((v) => Object.hasOwn(CLASSES[group], v)));
  }
}

const map = new maplibregl.Map({
  container: "map",
  style: "https://tiles.openfreemap.org/styles/positron",
  center: [number("lng", -180, 180, HOME.center[0]), number("lat", -85, 85, HOME.center[1])],
  zoom: number("zoom", 9, 19, HOME.zoom),
  pitch: number("pitch", 0, 75, HOME.pitch),
  bearing: number("bearing", -180, 180, HOME.bearing),
  maxPitch: 75,
  preserveDrawingBuffer: true,
});
map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");
map.addControl(new maplibregl.ScaleControl(), "bottom-right");

const overlay = new deck.MapboxOverlay({
  interleaved: false,
  deviceProps: { webgl: { preserveDrawingBuffer: true } },
  onAfterRender: () => { if (state.capture) { const done = state.capture; state.capture = null; done(); } },
  layers: [],
  getTooltip: ({ object, layer }) => {
    if (!object || layer.id !== "buildings") return null;
    const { h, z } = object.properties;
    const height = h === null ? "not detected (drawn flat)" : `about ${h.toFixed(1)} m`;
    const ground = z === null ? "no data" : `about ${z.toFixed(1)} m, could be several metres off`;
    return { text: `Height: ${height}\nGround: ${ground}\nClick for details` };
  },
  onClick: ({ object, layer }) => {
    state.selected = object && layer.id === "buildings" ? object : null;
    render();
  },
});
map.addControl(overlay);

/* ---------- screening logic ---------- */
// True ground = terrain model + offset, so something is wet when k <= level - offset.
const wet = (k, level, offset) => k !== null && k <= level - offset;
const isLow = (p, level = state.level, offset = state.offset) => wet(p.k, level, offset);
// Buildings passing the height and area filters; counts, chart and CSV use these.
const inGroup = (p, group) => [...state[group]].some((name) => CLASSES[group][name](p));
// The lists are cached because deck.gl rebuilds every building when it is handed a new array.
const cached = (keyOf, make) => {
  let key;
  let value;
  return () => {
    const next = keyOf();
    if (next !== key) {
      key = next;
      value = make();
    }
    return value;
  };
};
const filterKey = () => `${[...state.height].sort()}|${[...state.size].sort()}`;
const selection = cached(filterKey, () =>
  state.data.features.filter((f) => inGroup(f.properties, "height") && inGroup(f.properties, "size")));
const drawn = cached(
  () => `${filterKey()}|${state.show}|${state.show === "all" ? "" : `${state.level},${state.offset}`}`,
  () => state.show === "all" ? selection()
    : selection().filter((f) => f.properties.z !== null && isLow(f.properties) === (state.show === "flagged")));
const countLow = (level, offset, list) => list.reduce((n, f) => n + isLow(f.properties, level, offset), 0);

function erf(x) {
  const t = 1 / (1 + 0.3275911 * Math.abs(x));
  const poly = t * (0.254829592 + t * (-0.284496736 + t * (1.421413741 + t * (-1.453152027 + t * 1.061405429))));
  return Math.sign(x) * (1 - poly * Math.exp(-x * x));
}
// Chance the true ground is below the water level. Ignores whether water can reach it.
const chanceBelow = (z) => 0.5 * (1 + erf((state.level - (z + state.offset)) / (SIGMA * Math.SQRT2)));
const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * t));

function colourOf(f) {
  const p = f.properties;
  if (f === state.selected) return SELECTED;
  if (state.colour === "height") {
    if (p.h === null) return NO_DATA;
    const i = BREAKS.findIndex((b) => p.h < b);
    return RAMP[i === -1 ? RAMP.length - 1 : i];
  }
  if (p.z === null) return NO_DATA;
  if (state.colour === "chance") return mix(OTHER, FLAGGED, chanceBelow(p.z));
  return isLow(p) ? FLAGGED : OTHER;
}

/* ---------- panel ---------- */
function legend() {
  let rows;
  if (state.colour === "height") {
    rows = [["under 2.5 m", RAMP[0]], ["2.5 to 3.5 m", RAMP[1]], ["3.5 to 4.5 m", RAMP[2]],
      ["4.5 to 5.5 m", RAMP[3]], ["5.5 m and over", RAMP[4]], ["height not detected", NO_DATA]];
  } else if (state.colour === "chance") {
    rows = [["ground very unlikely to be below the level", OTHER], ["about even", mix(OTHER, FLAGGED, 0.5)],
      ["very likely below the level", FLAGGED], ["no terrain value", NO_DATA]];
  } else {
    rows = [["below the water level and linked to water", FLAGGED], ["not flagged (not the same as safe)", OTHER],
      ["no terrain value", NO_DATA]];
  }
  const note = state.colour === "chance"
    ? '<p class="note">Assumes a normal terrain error with standard deviation 2.4 m. Ignores whether water can reach the spot.</p>'
    : "";
  $("legend").innerHTML = rows
    .map(([text, c]) => `<div><i style="background:rgb(${c.join(",")})"></i>${text}</div>`)
    .join("") + note;
}

const CHART_LEVELS = Array.from({ length: 17 }, (_, i) => i / 4);
const chartCounts = cached(filterKey, () =>
  CHART_LINES.map(({ offset }) => CHART_LEVELS.map((level) => countLow(level, offset, selection()))));

function chart(list) {
  const total = Math.max(1, list.filter((f) => f.properties.z !== null).length);
  const levels = CHART_LEVELS;
  const x = (level) => 36 + (level / 4) * 250;
  const y = (n) => 100 - (n / total) * 90;
  const grid = [0, 0.5, 1].map((share) => {
    const at = y(share * total);
    return `<line x1="36" x2="286" y1="${at}" y2="${at}" stroke="#d8dee3"/>` +
      `<text x="32" y="${at + 3}" text-anchor="end">${share * 100}%</text>`;
  });
  const ticks = [0, 1, 2, 3, 4].map((v) => `<text x="${x(v)}" y="113" text-anchor="middle">${v} m</text>`);
  const counts = chartCounts();
  const lines = CHART_LINES.map(({ label, colour, dash }, line) => {
    const points = levels.map((l, i) => `${x(l)},${y(counts[line][i])}`).join(" ");
    return `<polyline points="${points}" fill="none" stroke="${colour}" stroke-width="2" stroke-dasharray="${dash}">` +
      `<title>${label}</title></polyline>`;
  });
  const key = CHART_LINES.map(({ label, colour, dash }, i) =>
    `<line x1="${6 + i * 98}" x2="${22 + i * 98}" y1="127" y2="127" stroke="${colour}" stroke-width="2" stroke-dasharray="${dash}"/>` +
    `<text x="${25 + i * 98}" y="130" font-size="8.5">${label}</text>`);
  const marker = `<line x1="${x(state.level)}" x2="${x(state.level)}" y1="10" y2="100" stroke="#1c2328" stroke-dasharray="2 2"/>`;
  $("chart").innerHTML =
    `<svg viewBox="0 0 300 134" role="img" aria-label="Share of buildings flagged against water level for three terrain shifts">` +
    `${grid.join("")}${ticks.join("")}${marker}${lines.join("")}${key.join("")}</svg>`;
}

function card() {
  const f = state.selected;
  $("card").hidden = !f;
  if (!f) return;
  const p = f.properties;
  const [lng, lat] = f.geometry.coordinates[0][0];
  const first = p.k === null ? null : p.k + state.offset;
  const rows = [
    ["Height", p.h === null ? "not detected" : `about ${p.h.toFixed(1)} m`],
    ["Footprint", `${fmt(p.a)} m²`],
    ["Volume", p.h === null ? "unknown" : `about ${fmt(Math.round(p.a * p.h))} m³`],
    ["Ground", p.z === null ? "no data" : `${(p.z + state.offset).toFixed(1)} m above geoid`],
    ["Flagged from", first === null ? "not within the tested range" : first < 0 ? "below 0 m" : `${first.toFixed(2)} m water`],
    ["Chance below", p.z === null ? "unknown" : `${Math.round(100 * chanceBelow(p.z))} % at ${state.level} m`],
    ["Location", `${lat.toFixed(5)}, ${lng.toFixed(5)}`],
  ];
  const osm = `https://www.openstreetmap.org/${p.id[0] === "w" ? "way" : "relation"}/${encodeURIComponent(p.id.slice(1))}`;
  $("card-body").innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("") +
    `<dt>Source</dt><dd><a href="${osm}" target="_blank" rel="noopener">OpenStreetMap</a></dd>`;
}

function inView() {
  if (!state.data) return;
  const bounds = map.getBounds();
  let seen = 0;
  let low = 0;
  for (const f of selection()) {
    if (f.properties.z === null || !bounds.contains(f.geometry.coordinates[0][0])) continue;
    seen += 1;
    low += isLow(f.properties);
  }
  $("in-view").textContent = `In the current view: about ${fmt(low)} of ${fmt(seen)} flagged.`;
}

/* ---------- drawing ---------- */
function cellPolygon([col, row]) {
  const [x0, y0] = state.terrain.origin;
  const [dx, dy] = state.terrain.cell;
  const w = x0 + col * dx;
  const n = y0 + row * dy;
  return [[w, n], [w + dx, n], [w + dx, n + dy], [w, n + dy]];
}

function layers(shown) {
  const list = [];
  if (state.cells && state.terrain) {
    list.push(new deck.SolidPolygonLayer({
      id: "cells",
      data: state.terrain.cells,
      getPolygon: cellPolygon,
      getFillColor: (c) => (wet(c[2], state.level, state.offset) ? [43, 123, 186, 110] : [0, 0, 0, 0]),
      updateTriggers: { getFillColor: [state.level, state.offset] },
    }));
  }
  list.push(new deck.GeoJsonLayer({
    id: "buildings",
    data: shown,
    extruded: true,
    stroked: false,
    pickable: true,
    getElevation: (f) => (f.properties.h === null ? 0.2 : f.properties.h),
    material: { ambient: 0.55, diffuse: 0.6 },
    elevationScale: state.scale,
    getFillColor: colourOf,
    updateTriggers: { getFillColor: [state.level, state.offset, state.colour, state.selected] },
  }));
  return list;
}

function render() {
  const { level, offset: o } = state;
  $("level-text").textContent = `${level} m`;
  $("scale-text").textContent = `${state.scale}×`;
  for (const key of ["level", "offset"]) {
    document.querySelectorAll(`button[data-${key}]`).forEach((b) =>
      b.setAttribute("aria-pressed", String(Number(b.dataset[key]) === state[key])));
  }
  $("offset-text").textContent = o === 0
    ? "0 m: terrain model taken as it is."
    : `The true ground is ${Math.abs(o)} m ${o > 0 ? "higher" : "lower"} than the model says.`;
  legend();
  card();
  if (!state.data) return;

  const list = selection();
  const filtered = list.length !== state.data.features.length;
  const total = list.filter((f) => f.properties.z !== null).length;
  const now = countLow(level, o, list);
  $("count").textContent = fmt(now);
  $("count-text").textContent =
    `of ${fmt(total)} ${filtered ? "filtered " : ""}buildings (${total ? Math.round((100 * now) / total) : 0} %) are flagged at ${level} m`;
  $("range").textContent =
    `At this water level, shifting the terrain by 2 m either way gives ${fmt(countLow(level, 2, list))} to ${fmt(countLow(level, -2, list))}.`;
  inView();
  chart(list);
  $("filter-state").textContent = filtered || state.show !== "all" ? "(on)" : "";
  overlay.setProps({ layers: layers(drawn()) });
}

/* ---------- actions ---------- */
function shareUrl() {
  const c = map.getCenter();
  const hash = new URLSearchParams({
    level: state.level, offset: state.offset, colour: state.colour, scale: state.scale,
    cells: state.cells ? 1 : 0, lng: c.lng.toFixed(5), lat: c.lat.toFixed(5),
    show: state.show, height: [...state.height].join("."), size: [...state.size].join("."),
    zoom: map.getZoom().toFixed(2), pitch: map.getPitch().toFixed(0), bearing: map.getBearing().toFixed(0),
  });
  return `${location.origin}${location.pathname}#${hash}`;
}

function csvText() {
  const head = "osm_id,longitude,latitude,height_m,modelled_ground_m,footprint_m2,water_level_m,terrain_offset_m";
  const rows = selection().filter((f) => isLow(f.properties)).map((f) => {
    const p = f.properties;
    const [lng, lat] = f.geometry.coordinates[0][0];
    return [p.id, lng, lat, p.h ?? "", p.z ?? "", p.a, state.level, state.offset].join(",");
  });
  return [head, ...rows].join("\n") + "\n";
}

function download() {
  if (!state.data) return;
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([csvText()], { type: "text/csv" }));
  link.download = `keta_screening_level${state.level}_offset${state.offset}.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
  $("action-text").textContent = "CSV saved. It is a screening list from open data, not a list of flooded buildings.";
}

// Make every control show the current state.
function syncControls() {
  for (const key of ["level", "offset", "scale"]) $(key).value = state[key];
  $("cells").checked = state.cells;
  for (const key of ["colour", "show"]) {
    document.querySelector(`input[name="${key}"][value="${state[key]}"]`).checked = true;
  }
  for (const group of ["height", "size"]) {
    document.querySelectorAll(`input[name="${group}"]`).forEach((el) => { el.checked = state[group].has(el.value); });
  }
}

let timer = null;
function stopPlay() {
  clearInterval(timer);
  timer = null;
  $("play").textContent = "Play";
  $("play").setAttribute("aria-pressed", "false");
}
function togglePlay() {
  if (timer) return stopPlay();
  if (state.level >= 4) state.level = 0;
  $("play").textContent = "Pause";
  $("play").setAttribute("aria-pressed", "true");
  syncControls();
  render();
  timer = setInterval(() => {
    state.level = Math.min(4, state.level + 0.25);
    syncControls();
    render();
    if (state.level >= 4) stopPlay();
  }, 500);
}

function reset() {
  stopPlay();
  Object.assign(state, DEFAULTS, { height: allOf("height"), size: allOf("size"), selected: null });
  history.replaceState(null, "", location.pathname);
  $("action-text").textContent = "";
  syncControls();
  render();
  map.easeTo(HOME);
}

// Basemap and buildings are two canvases; draw both onto one and add the settings and credits.
function saveImage() {
  state.capture = () => {
    const base = map.getCanvas();
    const out = document.createElement("canvas");
    out.width = base.width;
    out.height = base.height;
    const ctx = out.getContext("2d");
    ctx.drawImage(base, 0, 0);
    document.querySelectorAll("#map canvas").forEach((c) => {
      if (c !== base) ctx.drawImage(c, 0, 0, out.width, out.height);
    });
    const size = Math.max(12, Math.round(out.width / 90));
    ctx.fillStyle = "rgba(255,255,255,0.9)";
    ctx.fillRect(0, out.height - size * 3.4, out.width, size * 3.4);
    ctx.fillStyle = "#1c2328";
    ctx.font = `${size}px system-ui, sans-serif`;
    ctx.fillText(`Keta screening view, not a flood forecast. Water ${state.level} m above EGM2008, terrain shift ${state.offset} m, colour: ${{ exposure: "low ground", chance: "chance below", height: "height" }[state.colour]}.${$("filter-state").textContent ? " Filters on." : ""}`, size, out.height - size * 2);
    ctx.fillText("© OpenStreetMap contributors, OpenMapTiles, OpenFreeMap. Google Open Buildings. Copernicus WorldDEM-30 © DLR, Airbus.", size, out.height - size * 0.6);
    out.toBlob((blob) => {
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `keta_view_level${state.level}.png`;
      link.click();
      URL.revokeObjectURL(link.href);
      $("action-text").textContent = "Image saved.";
    });
  };
  map.triggerRepaint();
  overlay.setProps({ layers: layers(drawn()) });
}

syncControls();

for (const key of ["colour", "show"]) {
  document.querySelectorAll(`input[name="${key}"]`).forEach((el) =>
    el.addEventListener("change", () => { state[key] = el.value; render(); }));
}
for (const group of ["height", "size"]) {
  document.querySelectorAll(`input[name="${group}"]`).forEach((el) =>
    el.addEventListener("change", () => {
      if (el.checked) state[group].add(el.value);
      else state[group].delete(el.value);
      state.selected = null;
      render();
    }));
}
for (const key of ["level", "offset"]) {
  document.querySelectorAll(`button[data-${key}]`).forEach((b) =>
    b.addEventListener("click", () => { stopPlay(); state[key] = Number(b.dataset[key]); syncControls(); render(); }));
}
$("level").addEventListener("pointerdown", stopPlay);
$("play").addEventListener("click", togglePlay);
$("reset").addEventListener("click", reset);
$("image").addEventListener("click", () => { if (state.data) saveImage(); });
for (const key of ["level", "offset", "scale"]) {
  $(key).addEventListener("input", (e) => { state[key] = Number(e.target.value); render(); });
}
$("cells").addEventListener("change", (e) => { state.cells = e.target.checked; render(); });
$("card-close").addEventListener("click", () => { state.selected = null; render(); });
$("view-3d").addEventListener("click", () => map.easeTo({ pitch: map.getPitch() > 5 ? 0 : HOME.pitch, bearing: map.getPitch() > 5 ? 0 : HOME.bearing }));
// Fit the strip into the part of the map that the panel does not cover.
$("view-all").addEventListener("click", () => {
  const panel = $("panel").getBoundingClientRect();
  const padding = { top: 30, right: 30, bottom: 30, left: 30 };
  if (window.innerWidth > 640) padding.left += panel.right;
  else padding.bottom += panel.height;
  map.fitBounds(STRIP, { padding, pitch: 0, bearing: 0 });
});
$("share").addEventListener("click", async () => {
  const url = shareUrl();
  history.replaceState(null, "", url);
  try {
    await navigator.clipboard.writeText(url);
    $("action-text").textContent = "Link to this view copied.";
  } catch {
    $("action-text").textContent = "Copy the link from the address bar.";
  }
});
$("download").addEventListener("click", download);
map.on("moveend", () => {
  inView();
  $("view-3d").textContent = map.getPitch() > 5 ? "Top view" : "3D view";
});

const load = (url) => fetch(url).then((r) => {
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
});

render();
load(`data/buildings.geojson?v=${DATA_VERSION}`)
  .then((data) => { state.data = data; render(); })
  .catch((err) => { $("count-text").textContent = `Could not load buildings (${err.message}).`; });
load(`data/terrain.json?v=${DATA_VERSION}`)
  .then((terrain) => { state.terrain = terrain; render(); })
  .catch(() => { $("cells").disabled = true; });
