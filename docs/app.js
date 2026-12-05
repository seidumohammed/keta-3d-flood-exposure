"use strict";

const FLAGGED = [217, 95, 2];
const OTHER = [150, 160, 170];
const NO_DATA = [225, 225, 225];
// Height ramp, low to high (viridis).
const RAMP = [[68, 1, 84], [59, 82, 139], [33, 145, 140], [94, 201, 98], [253, 231, 37]];
const BREAKS = [2.5, 3.5, 4.5, 5.5];

const state = { level: 2, offset: 0, colour: "exposure", scale: 3, data: null };
const $ = (id) => document.getElementById(id);
const fmt = (n) => n.toLocaleString("en-GB");

const map = new maplibregl.Map({
  container: "map",
  style: "https://tiles.openfreemap.org/styles/positron",
  center: [0.9885, 5.911],
  zoom: 15,
  pitch: 60,
  bearing: -20,
  maxPitch: 75,
});
map.addControl(new maplibregl.NavigationControl({ visualizePitch: true }), "top-right");

const overlay = new deck.MapboxOverlay({
  interleaved: false,
  layers: [],
  getTooltip: ({ object }) => {
    if (!object) return null;
    const { h, z } = object.properties;
    const height = h === null ? "not detected (drawn flat)" : `about ${h.toFixed(1)} m`;
    const ground = z === null ? "no data" : `about ${z.toFixed(1)} m, could be several metres off`;
    return { text: `Height: ${height}\nGround: ${ground}` };
  },
});
map.addControl(overlay);

// True ground = terrain model + offset, so a building is wet when k <= level - offset.
const isLow = (p, offset = state.offset) => p.k !== null && p.k <= state.level - offset;

function colourOf({ properties: p }) {
  if (state.colour === "height") {
    if (p.h === null) return NO_DATA;
    const i = BREAKS.findIndex((b) => p.h < b);
    return RAMP[i === -1 ? RAMP.length - 1 : i];
  }
  if (p.z === null) return NO_DATA;
  return isLow(p) ? FLAGGED : OTHER;
}

function legend() {
  const rows = state.colour === "height"
    ? [["under 2.5 m", RAMP[0]], ["2.5 to 3.5 m", RAMP[1]], ["3.5 to 4.5 m", RAMP[2]],
       ["4.5 to 5.5 m", RAMP[3]], ["5.5 m and over", RAMP[4]], ["height not detected", NO_DATA]]
    : [["below the water level and linked to water", FLAGGED], ["not flagged (not the same as safe)", OTHER],
       ["no terrain value", NO_DATA]];
  $("legend").innerHTML = rows
    .map(([text, c]) => `<div><i style="background:rgb(${c.join(",")})"></i>${text}</div>`)
    .join("");
}

function render() {
  $("scale-text").textContent = `${state.scale}×`;
  const o = state.offset;
  $("offset-text").textContent = o === 0
    ? "0 m: terrain model taken as it is."
    : `The true ground is ${Math.abs(o)} m ${o > 0 ? "higher" : "lower"} than the model says.`;
  legend();
  if (!state.data) return;

  const features = state.data.features;
  const count = (offset) => features.reduce((n, f) => n + isLow(f.properties, offset), 0);
  const total = features.filter((f) => f.properties.z !== null).length;
  const now = count(o);
  $("count").textContent = fmt(now);
  $("count-text").textContent =
    `of ${fmt(total)} buildings (${Math.round((100 * now) / total)} %) are flagged at ${state.level} m`;
  $("range").textContent =
    `At this water level, shifting the terrain by 2 m either way gives ${fmt(count(2))} to ${fmt(count(-2))}.`;

  overlay.setProps({
    layers: [
      new deck.GeoJsonLayer({
        id: "buildings",
        data: state.data,
        extruded: true,
        stroked: false,
        pickable: true,
        getElevation: (f) => (f.properties.h === null ? 0.2 : f.properties.h),
        material: { ambient: 0.55, diffuse: 0.6 },
        elevationScale: state.scale,
        getFillColor: colourOf,
        updateTriggers: { getFillColor: [state.level, state.offset, state.colour] },
      }),
    ],
  });
}

document.querySelectorAll('input[name="level"]').forEach((el) =>
  el.addEventListener("change", () => { state.level = Number(el.value); render(); }));
document.querySelectorAll('input[name="colour"]').forEach((el) =>
  el.addEventListener("change", () => { state.colour = el.value; render(); }));
$("offset").addEventListener("input", (e) => { state.offset = Number(e.target.value); render(); });
$("scale").addEventListener("input", (e) => { state.scale = Number(e.target.value); render(); });

render();
fetch("data/buildings.geojson")
  .then((r) => {
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return r.json();
  })
  .then((data) => { state.data = data; render(); })
  .catch((err) => { $("count-text").textContent = `Could not load buildings (${err.message}).`; });
