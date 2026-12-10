"use strict";
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const LV = {Low: "#2e9e5b", Medium: "#e0a100", High: "#d64545"};
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const fmt = n => Number(n).toLocaleString("en-US");
const hr = h => `${h}:00`;
let cityDelay = {}, NET = null, blocked = new Set(), tourStops = new Set(), lastRoute = null, anim = null;

async function api(url, body) {
  const opt = body ? {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)} : {};
  const r = await fetch(url, opt), j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.style.display = "block"; setTimeout(() => t.style.display = "none", 3500); }
const debounce = (f, ms = 250) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => f(...a), ms); }; };
const svgEl = (tag, attrs = {}, parent) => { const e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const k in attrs) e.setAttribute(k, attrs[k]); parent && parent.appendChild(e); return e; };

/* ---------- theme ---------- */
function setTheme(t, save) {
  document.documentElement.dataset.theme = t;
  $("#themeBtn").textContent = t === "dark" ? "\u2600" : "\u263E";
  $("#themeBtn").setAttribute("aria-pressed", t === "dark");
  if (save) { try { localStorage.setItem("theme", t); } catch (e) {} }
}
function redrawForTheme() {   // charts read colours when they are drawn, so redraw the visible one
  const t = ($("#tabs .on") || {}).dataset?.tab;
  if (t === "overview") loadOverview(); else if (t === "route") planRoute(); else if (t === "forecast") drawForecast();
  else if (t === "learning") drawLearning(); else if (t === "robot" && robotData) playRobot(); else if (t === "data") loadData();
}
document.addEventListener("DOMContentLoaded", () => {
  setTheme(document.documentElement.dataset.theme || "light");
  $("#themeBtn").onclick = () => { setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark", true); redrawForTheme(); };
});

/* ---------- tabs ---------- */
$("#tabs").addEventListener("click", e => {
  const t = e.target.dataset.tab; if (!t) return;
  $$("#tabs button").forEach(b => b.classList.toggle("on", b === e.target));
  $$(".tab").forEach(s => s.classList.toggle("on", s.id === t));
  if (t === "route") { ensureMap(); planRoute(); setTimeout(() => map.invalidateSize(), 50); } if (t === "signal") runSignal(); if (t === "forecast") drawForecast(); if (t === "vision") initVision(); if (t === "sim") simOpen(); else simPause(true); if (t === "robot") { rnOpen(); } if (t === "data") loadData(); if (t === "learning") drawLearning();
});

/* ---------- small chart helpers (plain SVG) ---------- */
function lineChart(el, series, labels, w = 560, h = 260) {
  const pad = {l: 46, r: 12, t: 12, b: 28}, max = Math.max(...series.flatMap(s => s.data)) * 1.08;
  const x = i => pad.l + i * (w - pad.l - pad.r) / (labels.length - 1), y = v => h - pad.b - v / max * (h - pad.t - pad.b);
  const svg = svgEl("svg", {viewBox: `0 0 ${w} ${h}`, width: "100%"});
  for (let k = 0; k <= 4; k++) {
    const v = max * k / 4, yy = y(v);
    svgEl("line", {x1: pad.l, x2: w - pad.r, y1: yy, y2: yy, stroke: css("--line")}, svg);
    svgEl("text", {x: pad.l - 6, y: yy + 4, "text-anchor": "end", "font-size": 11, fill: css("--mute")}, svg).textContent = fmt(Math.round(v / 100) * 100);
  }
  labels.forEach((l, i) => { if (i % 3 === 0) svgEl("text", {x: x(i), y: h - 8, "text-anchor": "middle", "font-size": 11, fill: css("--mute")}, svg).textContent = l; });
  series.forEach((s, si) => {
    svgEl("polyline", {points: s.data.map((v, i) => `${x(i)},${y(v)}`).join(" "), fill: "none", stroke: s.color, "stroke-width": 2.6, "stroke-linejoin": "round"}, svg);
    svgEl("text", {x: w - pad.r - 4, y: 16 + si * 16, "text-anchor": "end", "font-size": 12, fill: s.color, "font-weight": 600}, svg).textContent = s.name;
  });
  el.replaceChildren(svg);
}

/* ---------- Overview ---------- */
async function loadPakistan() {
  const el = $("#pkCard"); let d; try { d = await api("/api/pakistan"); } catch (e) { return; }
  if (!d.available) { el.hidden = true; return; }
  const mx = Math.max(...Object.values(d.mix_pct));
  el.innerHTML = `<h2>Real Pakistani traffic counts (Punjab C&amp;W, ${d.year})</h2>
    <p class="sub">${fmt(d.stations)} counting stations &middot; median ${fmt(d.median_aadt)} vehicles/day &middot; busiest ${fmt(d.max_aadt)}/day. Annual daily averages, not hourly.</p>
    <div class="grid2"><div><h3>What vehicles are on the road</h3>${Object.entries(d.mix_pct).map(([k, v]) => `<div class="imp" style="grid-template-columns:170px 1fr 52px"><span>${k}</span><div class="bar"><i style="width:${v / mx * 100}%"></i></div><b>${v}%</b></div>`).join("")}</div>
    <div><h3>Busiest stations</h3><table>${d.busiest.map(b => `<tr><td>${b.road}</td><td><b>${fmt(b.aadt)}</b></td></tr>`).join("")}</table></div></div>`;
  el.hidden = false;
}
async function loadOverview() {
  loadPakistan();
  const a = await api("/api/analytics");
  $("#kpis").innerHTML = [
    [fmt(Math.round(a.total_vehicles / 1e6)) + " M", "vehicles counted"], [fmt(a.avg_hourly), "average vehicles / hour"],
    [a.avg_density_pct + "%", "average road density"], [a.peak_hours.map(p => hr(p.hour)).join(", "), "busiest hours"],
    [fmt(a.rows), `hourly records, ${a.from.slice(0, 4)}-${a.to.slice(0, 4)}`]].map(([b, s]) => `<div class="kpi"><b>${b}</b><span>${s}</span></div>`).join("");
  lineChart($("#hourChart"), [{name: "Weekday", color: css("--acc"), data: a.weekday}, {name: "Weekend", color: "#e0a100", data: a.weekend}], [...Array(24).keys()].map(hr));
  const m = $("#modelBars"); m.innerHTML = "";
  Object.entries(a.models).forEach(([k, v]) => { if (v == null) return;
    m.insertAdjacentHTML("beforeend", `<div class="fz" style="grid-template-columns:170px 1fr 52px"><span>${k}</span><div class="bar"><i style="width:${v * 100}%;background:${k.startsWith("Baseline") ? "#9aa5b8" : css("--acc")}"></i></div><b>${(v * 100).toFixed(1)}%</b></div>`); });
  m.insertAdjacentHTML("beforeend", `<p class="hint">Levels: Low &le; ${fmt(a.thresholds[0])} &lt; Medium &le; ${fmt(a.thresholds[1])} &lt; High vehicles/hour. The ANN beats the "next hour = this hour" baseline.</p>`);
  const days = NET.days.map(d => d.slice(0, 3)), mx = Math.max(...a.heatmap.flat());
  let h = '<div class="heat"><div></div>' + [...Array(24).keys()].map(i => `<div style="color:var(--mute)">${i}</div>`).join("");
  a.heatmap.forEach((row, d) => { h += `<div style="color:var(--mute);text-align:left">${days[d]}</div>` + row.map((v, i) =>
    `<div title="${days[d]} ${hr(i)}: ${fmt(v)} veh/h" style="background:rgba(26,95,208,${(0.08 + 0.92 * v / mx).toFixed(2)});color:${v / mx > .55 ? "#fff" : "inherit"}">&nbsp;</div>`).join(""); });
  $("#heat").innerHTML = h + "</div>";
}

/* ---------- Map: real OpenStreetMap (Leaflet) + our AI road network on top ---------- */
let map = null, edgeLayer = null, routeLayer = null, nodeLayer = null, lastOpts = {}, routeToken = 0;
const fmtT = m => { const h = Math.floor(m / 60), mm = Math.round(m % 60); return h ? `${h} h ${String(mm).padStart(2, "0")} min` : `${mm} min`; };
const MAJOR = new Set(["KHI", "LHE", "ISB", "PEW", "QTA", "FSD", "MUX", "HYD", "GIL", "MZF", "GWD", "SKR", "GRW"]);
const colorFor = m => m < 1.06 ? "#2e9e5b" : m < 1.16 ? "#e0a100" : "#d64545";
const byId = () => Object.fromEntries(NET.nodes.map(n => [n.id, n]));

function ensureMap() {
  if (map) return;
  map = L.map("map", {zoomSnap: 0.25, minZoom: 4, maxZoom: 13, worldCopyJump: false});
  const mc = NET.map || {};
  L.tileLayer(mc.tile_url || "https://tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom: 19,
    attribution: (mc.attribution || '&copy; OpenStreetMap contributors') + (mc.osrm_url ? ' | routing: <a href="https://project-osrm.org">OSRM</a>' : "")}).addTo(map);
  edgeLayer = L.layerGroup().addTo(map); routeLayer = L.layerGroup().addTo(map); nodeLayer = L.layerGroup().addTo(map);
  resetView();
  map.on("zoomend", () => drawMap(lastOpts));
  $("#mapReset").onclick = resetView;
}
function resetView() { map.fitBounds(L.latLngBounds(NET.nodes.map(n => [n.lat, n.lon])).pad(0.05)); }

function drawMap(opts = {}) {
  ensureMap(); lastOpts = opts; map.invalidateSize();
  edgeLayer.clearLayers(); routeLayer.clearLayers(); nodeLayer.clearLayers();
  if (anim) cancelAnimationFrame(anim);
  const N = byId(), z = map.getZoom();
  NET.edges.forEach(e => {
    const isB = blocked.has(e.id), m = (opts.mult || {})[e.id] || 1, w = ({motorway: 4, national: 3, provincial: 2.5, mountain: 2.5})[e.class];
    const line = L.polyline([[N[e.u].lat, N[e.u].lon], [N[e.v].lat, N[e.v].lon]], {color: isB ? "#555" : colorFor(m), weight: w, opacity: isB ? 0.9 : 0.75, dashArray: isB ? "4 8" : null}).addTo(edgeLayer);
    line.bindTooltip(`${e.road} (${e.class}): ${N[e.u].name} - ${N[e.v].name}, ${e.km} km. Click to ${isB ? "reopen" : "close"}`, {sticky: true});
    line.on("click", () => { isB ? blocked.delete(e.id) : blocked.add(e.id); planRoute(); });
  });
  const pts = opts.path ? opts.path.map(id => [N[id].lat, N[id].lon]) : null;
  if (pts) drawRouteLine(opts.geom || pts, opts);
  NET.nodes.forEach(n => {
    const on = opts.path && opts.path.includes(n.id), end = n.id === opts.start || n.id === opts.goal;
    const r = end ? 8 : 3.5 + Math.min(4, Math.sqrt(n.pop) * 0.9);
    const c = L.circleMarker([n.lat, n.lon], {radius: r, color: end || on ? "#fff" : "#444", weight: end || on ? 2 : 1,
      fillColor: end ? (n.id === opts.start ? "#2e9e5b" : "#d64545") : on ? "#1a5fd0" : (opts.cdelay ? delayColor(opts.cdelay[n.id] || 0) : "#fff"), fillOpacity: 1}).addTo(nodeLayer);
    c.bindTooltip(`<b>${n.name}</b><br>${n.province} &middot; ${n.pop >= 0.1 ? n.pop + " M people" : "small city"}` + (opts.cdelay ? `<br>city delay now: ~${Math.round(opts.cdelay[n.id] || 0)} min` : ""));
    if (end || on || MAJOR.has(n.id) || (n.pop >= 0.9 && z >= 6) || z >= 8)
      L.marker([n.lat, n.lon], {interactive: false, icon: L.divIcon({className: "city-label", html: n.name.replace(" (Swat)", "").replace(" (Khunjerab)", ""), iconSize: [0, 0], iconAnchor: [-8, 6]})}).addTo(nodeLayer);
  });
}
function drawRouteLine(coords, opts) {
  routeLayer.clearLayers();
  L.polyline(coords, {color: "#fff", weight: 9, opacity: 0.9, interactive: false}).addTo(routeLayer);
  L.polyline(coords, {color: "#1a5fd0", weight: 5, interactive: false}).addTo(routeLayer);
  const car = L.circleMarker(coords[0], {radius: 6, color: "#1a5fd0", weight: 3, fillColor: opts.emergency ? "#d64545" : "#fff", fillOpacity: 1, interactive: false}).addTo(routeLayer);
  const ll = coords.map(c => L.latLng(c[0], c[1])), seg = ll.slice(1).map((p, i) => ll[i].distanceTo(p)), tot = seg.reduce((a, b) => a + b, 0) || 1;
  const t0 = performance.now(), dur = 6000;
  const tick = now => { let d = ((now - t0) % dur) / dur * tot, i = 0; while (i < seg.length - 1 && d > seg[i]) { d -= seg[i]; i++; }
    const f = seg[i] ? Math.min(1, d / seg[i]) : 0; car.setLatLng([ll[i].lat + (ll[i + 1].lat - ll[i].lat) * f, ll[i].lng + (ll[i + 1].lng - ll[i].lng) * f]);
    anim = requestAnimationFrame(tick); };
  anim = requestAnimationFrame(tick);
}

/* Real road geometry + real driving distance from the free public OSRM service (graceful fallback if offline) */
const osrmCache = new Map();
async function osrmLeg(a, b) {
  const key = a + ">" + b; if (osrmCache.has(key)) return osrmCache.get(key);
  const base = (NET.map || {}).osrm_url; if (!base) return null;             // overlay switched off by the host
  const N = byId(), url = `${base}/route/v1/driving/${N[a].lon},${N[a].lat};${N[b].lon},${N[b].lat}?overview=simplified&geometries=geojson`;
  const ctl = new AbortController(), t = setTimeout(() => ctl.abort(), 7000);
  try {
    const j = await (await fetch(url, {signal: ctl.signal})).json(), r = j.routes && j.routes[0];
    const res = r ? {coords: r.geometry.coordinates.map(c => [c[1], c[0]]), km: r.distance / 1000, min: r.duration / 60} : null;
    osrmCache.set(key, res); return res;
  } catch (e) { return null; } finally { clearTimeout(t); }
}
async function addRealRoads(path, opts) {
  const token = ++routeToken, legs = await Promise.all(path.slice(1).map((c, i) => osrmLeg(path[i], c)));
  if (token !== routeToken || !legs.every(Boolean)) return null;            // stale or service unavailable -> keep straight links
  const coords = legs.flatMap((l, i) => i ? l.coords.slice(1) : l.coords), km = legs.reduce((s, l) => s + l.km, 0), min = legs.reduce((s, l) => s + l.min, 0);
  drawRouteLine(coords, opts); lastOpts = {...opts, geom: coords};
  return {km, min};
}

const notesHtml = n => (n || []).map(t => `<div class="alert note">${t}</div>`).join("");
const delayColor = m => m < 8 ? "#2e9e5b" : m < 25 ? "#e0a100" : "#d64545";      // minutes lost passing through a city

/* ---------- Route planner ---------- */
const nm = id => NET.nodes.find(n => n.id === id).name;
function routeQuery() {
  const p = new URLSearchParams({start: $("#rFrom").value, goal: $("#rTo").value, algo: $("#rAlgo").value, hour: $("#rHour").value,
    dow: $("#rDow").value, weather: $("#rWx").value, emergency: $("#rEmerg").checked, ramadan: $("#rRam").checked, blocked: [...blocked].join(",")});
  if ($("#rLive").checked) p.set("volume", $("#rVol").value); return p;
}
async function planRoute() {
  $("#rHourV").textContent = hr($("#rHour").value); $("#rVolV").textContent = fmt($("#rVol").value) + " veh/h"; $("#rVol").disabled = !$("#rLive").checked;
  if ($("#rFrom").value === $("#rTo").value) { $("#routeSummary").innerHTML = '<span class="err">Choose two different cities.</span>'; return; }
  try {
    const q = routeQuery(), r = await api("/api/route?" + q);
    drawBest();     lastRoute = r; communityUpdate(r); const f = r.forecast; cityDelay = r.city_delay || {}; $("#rNotes").innerHTML = notesHtml(f.notes);
    if (!r.found) { drawMap({mult: r.edge_mult, cdelay: r.city_delay, start: $("#rFrom").value, goal: $("#rTo").value}); $("#routeSummary").innerHTML = '<span class="err">No route: the closed roads cut these cities off.</span>'; $("#cmp").innerHTML = ""; return; }
    drawMap({mult: r.edge_mult, cdelay: r.city_delay, path: r.path, start: r.path[0], goal: r.path.at(-1), emergency: $("#rEmerg").checked});
    $("#routeSummary").innerHTML = `<div class="pill"><b>${fmtT(r.minutes)}</b>travel time (${r.algo})</div><div class="pill"><b>${fmt(Math.round(r.km))} km</b>distance (approx.)</div>
      <div class="pill ${r.delay_minutes > 30 ? "warn" : ""}"><b>+${fmtT(r.delay_minutes)}</b>traffic delay</div>
      <div class="pill"><b style="color:${LV[f.level]}">${f.level}</b>forecast next hour</div>
      <div class="pill"><b>${r.expanded}</b>cities examined</div>
      <div class="pill" id="osrmPill"><b>...</b>real road distance (OSRM)</div>
      <div style="flex-basis:100%;font-size:13.5px">${r.path.map(nm).join(" &rarr; ")}</div>`;
    addRealRoads(r.path, {mult: r.edge_mult, path: r.path, start: r.path[0], goal: r.path.at(-1), emergency: $("#rEmerg").checked}).then(x => {
      const p = $("#osrmPill"); if (p) p.innerHTML = x ? `<b>${fmt(Math.round(x.km))} km</b>real road distance (OSRM), ${fmtT(x.min)} no traffic` : `<b>n/a</b>real road distance (OSRM offline)`; });
    const c = await api("/api/compare?" + q), best = Math.min(...c.map(y => y.minutes));
    $("#cmp").innerHTML = `<table><tr><th>Algorithm</th><th>Time</th><th>Distance</th><th>Cities examined</th><th>Result</th></tr>` + c.map(x =>
      `<tr><td><b>${x.algo}</b></td><td>${fmtT(x.minutes)}</td><td>${fmt(Math.round(x.km))} km</td><td>${x.expanded}</td><td><span class="badge ${x.optimal ? "" : "no"}">${x.optimal ? "optimal" : "+" + fmtT(x.minutes - best) + " worse"}</span></td></tr>`).join("") + "</table>";
  } catch (e) { toast(e.message); }
}
async function planTour() {
  if (!tourStops.size) return toast("Add at least one delivery stop");
  try {
    const d = await api("/api/delivery", {...Object.fromEntries(routeQuery()), start: $("#rFrom").value, stops: [...tourStops]});
    $("#tourCard").hidden = false; const o = d.optimal, g = d.greedy;
    $("#tour").innerHTML = `<div class="summary"><div class="pill"><b>${fmtT(o.minutes)}</b>best loop (A*, exact)</div><div class="pill"><b>${fmtT(g.minutes)}</b>nearest-neighbour loop</div>
      <div class="pill"><b>${fmtT(d.saved_minutes)}</b>saved by exact search</div></div><p><b>Best:</b> ${o.tour.map(nm).join(" &rarr; ")}</p><p><b>Greedy:</b> ${g.tour.map(nm).join(" &rarr; ")}</p>`;
    const to = {mult: lastRoute && lastRoute.edge_mult, path: o.path, start: o.tour[0], goal: o.tour[0]}; drawMap(to); addRealRoads(o.path, to);
  } catch (e) { toast(e.message); }
}

/* ---------- Signals ---------- */
async function runSignal() {
  ["Veh", "Den", "Wait"].forEach(k => $("#s" + k + "V").textContent = $("#s" + k).value); $("#sHourV").textContent = hr($("#sHour").value);
  try {
    const r = await api("/api/signal?" + new URLSearchParams({hour: $("#sHour").value, dow: $("#sDow").value, weather: $("#sWx").value, ramadan: $("#sRam").checked}),
      {vehicles: +$("#sVeh").value, density: +$("#sDen").value, waiting: +$("#sWait").value, emergency: $("#sEm").checked, accident: $("#sAcc").checked, big_event: $("#sEvt").checked});
    const f = r.forecast, em = r.fuzzy.mode.startsWith("EMERG");
    $("#sOut").innerHTML = `<div class="big" style="color:${em ? "var(--bad)" : "var(--acc)"}">${r.green_seconds} s <span style="font-size:18px;font-weight:500;color:var(--mute)">green time${em ? " - EMERGENCY PRIORITY" : ""}</span></div>
      <div class="bar"><i style="width:${(r.green_seconds - 10) / 80 * 100}%"></i></div><div class="sub">Range 10 s (short) to 90 s (maximum)</div>${notesHtml(f.notes)}
      <p>Neural network: next-hour traffic will be <b style="color:${LV[f.level]}">${f.level}</b> (${f.probs.map((p, i) => ["Low", "Medium", "High"][i] + " " + Math.round(p * 100) + "%").join(", ")}).</p>`;
    const m = r.fuzzy.memberships;
    $("#sFuzzy").innerHTML = m ? Object.entries(m).map(([k, v]) => `<b>${k}</b>` + Object.entries(v).map(([t, d]) =>
      `<div class="fz"><span>${t}</span><div class="bar"><i style="width:${d * 100}%"></i></div><span>${d}</span></div>`).join("")).join("") : '<p class="hint">Emergency override bypasses the fuzzy rules.</p>';
    $("#sAlerts").innerHTML = (r.alerts.length ? r.alerts.map(a => `<div class="alert"><b>${a.action}</b> &middot; certainty ${Math.round(a.certainty * 100)}%</div>`).join("") : '<p class="hint">No alerts. Tick accident, ambulance, event, or choose rain / snow / rush hour.</p>')
      + (r.trace.length ? `<details><summary class="hint">Rules fired</summary><pre style="white-space:pre-wrap;font-size:12px">${r.trace.join("\n")}</pre></details>` : "");
  } catch (e) { toast(e.message); }
}

/* ---------- Forecast ---------- */
async function drawForecast() {
  try {
    const d = await api("/api/forecast?" + new URLSearchParams({dow: $("#fDow").value, weather: $("#fWx").value, ramadan: $("#fRam").checked})), w = 900, h = 300, pad = 46, mx = Math.max(...d.map(x => x.volume)) * 1.1;
    const svg = svgEl("svg", {viewBox: `0 0 ${w} ${h}`, width: "100%"}), bw = (w - pad) / 24;
    d.forEach((x, i) => { const bh = x.volume / mx * (h - 50);
      const r = svgEl("rect", {x: pad + i * bw + 3, y: h - 28 - bh, width: bw - 6, height: bh, rx: 4, fill: LV[x.level]}, svg);
      r.innerHTML = `<title>${hr(x.hour)}: ${fmt(x.volume)} veh/h now -> next hour ${x.level} (${Math.round(Math.max(...x.probs) * 100)}% sure)</title>`;
      svgEl("text", {x: pad + i * bw + bw / 2, y: h - 10, "text-anchor": "middle", "font-size": 11, fill: css("--mute")}, svg).textContent = x.hour; });
    for (let k = 0; k <= 4; k++) { const v = mx * k / 4; svgEl("text", {x: pad - 6, y: h - 28 - v / mx * (h - 50) + 4, "text-anchor": "end", "font-size": 11, fill: css("--mute")}, svg).textContent = fmt(Math.round(v / 100) * 100); }
    $("#fChart").replaceChildren(svg);
    $("#fNotes").innerHTML = notesHtml(await api("/api/route?" + new URLSearchParams({start: "LHE", goal: "ISB", hour: 12, dow: $("#fDow").value, weather: $("#fWx").value, ramadan: $("#fRam").checked})).then(r => r.forecast.notes).catch(() => []));
    $("#fChart").insertAdjacentHTML("beforeend", '<div class="legend"><span><i style="background:#2e9e5b"></i>Low</span><span><i style="background:#e0a100"></i>Medium</span><span><i style="background:#d64545"></i>High</span></div>');
  } catch (e) { toast(e.message); }
}

/* ---------- Learning ---------- */
async function drawLearning() {
  const r = await api("/api/rl");
  lineChart($("#rlCurve"), [{name: "average reward per training episode", color: css("--acc"), data: r.curve}], r.curve.map((_, i) => i * 20 + 50));
  const [f, q] = r.summary;
  $("#rlTable").innerHTML = `<table><tr><th>Controller</th><th>Avg vehicles waiting</th><th>Emergency vehicle delay (steps)</th><th>Reward</th></tr>` + [f, q].map(x =>
    `<tr><td><b>${x.index}</b></td><td>${x.avg_queue}</td><td>${x.emergency_delay_steps}</td><td>${fmt(x.reward)}</td></tr>`).join("") + "</table>";
  $("#rlDec").innerHTML = `<table><tr><th>Situation</th><th>Learned decision</th></tr>` + r.decisions.map(d => `<tr><td>${d.Situation}</td><td>${d["Learned decision"]}</td></tr>`).join("") + "</table>";
}

/* ---------- Vision ---------- */
let visionReady = false, lastVision = null;
function showVision(r) {
  lastVision = r; const c = r.counts, t = r.traffic;
  $("#vOut").innerHTML = `<div class="summary"><div class="pill"><b>${c.total}</b>vehicles found</div>
    ${Object.keys(c).filter(k => !["total", "pcu"].includes(k) && (c[k] > 0 || ["car", "bus", "motorcycle", "truck"].includes(k)))
      .map(k => `<div class="pill"><b>${c[k]}</b>${k.replace(/_/g, " ")}${c[k] === 1 ? "" : "s"}</div>`).join("")}
    <div class="pill" title="Passenger-car units: a bus counts 3, a motorcycle 0.4"><b>${c.pcu}</b>road load (PCU)</div>
    <div class="pill"><b style="color:${LV[t.level]}">${t.level}</b>traffic in view</div>
    <div class="pill"><b>${r.green_seconds} s</b>suggested green (fuzzy)</div></div>
    <button class="ghost" id="vUse">Send to Signal control</button>
    <p class="hint">Model: ${r.model}${r.model === "yolov5n.onnx" ? " (generic COCO model: no rickshaw class - see docs/VEHICLE_DETECTION_GUIDE.md)" : " (custom Pakistani-vehicle model)"}</p>
    <img alt="Detected vehicles with boxes" src="${r.image}">`;
  $("#vUse").onclick = () => { $("#sVeh").value = t.vehicles; $("#sDen").value = t.density; $("#sWait").value = t.waiting; $("#sEm").checked = false;
    document.querySelector('[data-tab=signal]').click(); toast("Camera reading sent to Signal control"); };
}
const acc = () => $("#vAcc") && $("#vAcc").checked ? "&accurate=1" : "";
async function detectSample() {
  $("#vOut").innerHTML = '<p class="hint">Detecting vehicles...</p>';
  try { showVision(await api("/api/vision/detect?sample=" + $("#vSample").value + acc())); } catch (e) { $("#vOut").innerHTML = `<p class="err">${e.message}</p>`; }
}
async function initVision() {
  if (visionReady) return; visionReady = true;
  const names = await api("/api/vision/samples"); fill("#vSample", names.map(n => [n, n.replace(/_/g, " ")]));
  $("#vSample").onchange = detectSample; $("#vAcc").onchange = detectSample;
  $("#vFile").onchange = async e => { const f = e.target.files[0]; if (!f) return; const fd = new FormData(); fd.append("image", f);
    $("#vOut").innerHTML = '<p class="hint">Detecting vehicles...</p>';
    try { const r = await fetch("/api/vision/upload?" + acc().slice(1), {method: "POST", body: fd}), j = await r.json(); if (!r.ok) throw new Error(j.error || "upload failed"); showVision(j); }
    catch (err) { $("#vOut").innerHTML = `<p class="err">${err.message}</p>`; } };
  detectSample();
}

/* ---------- Robot ---------- */
let robotData = null, robotAnim = null, seed = 0;
async function loadRobot() { if (!robotData) await newRobot(); }
async function newRobot() { seed = Math.floor(Math.random() * 9000); robotData = await api("/api/robot?seed=" + seed); playRobot(); }
function playRobot() {
  const r = robotData, cv = $("#rbCanvas"), ctx = cv.getContext("2d"), cs = Math.min(cv.width / r.w, cv.height / r.h), ox = (cv.width - cs * r.w) / 2;
  const P = ([x, y]) => [ox + (x + .5) * cs, (y + .5) * cs], cell = ([x, y], col) => { ctx.fillStyle = col; ctx.fillRect(ox + x * cs + 1, y * cs + 1, cs - 2, cs - 2); };
  if (robotAnim) cancelAnimationFrame(robotAnim);
  const known = new Set(r.obstacles.map(String)), found = new Set(), ev = r.events.filter(e => e.found);
  $("#rbStats").innerHTML = `<div class="pill"><b>${r.success ? "Reached" : "Failed"}</b>destination</div><div class="pill"><b>${r.steps}</b>steps driven</div><div class="pill"><b>${r.optimal_steps}</b>best possible (full knowledge)</div><div class="pill"><b>${r.replans}</b>re-plans</div>`;
  $("#rbLog").innerHTML = ev.map(e => `Step ${e.step}: sensed ${e.found.length} unexpected obstacle(s) at (${e.found.map(c => c.join(",")).join("; ")}) and re-planned.`).join("<br>");
  let i = 0, last = 0;
  const draw = () => {
    ctx.clearRect(0, 0, cv.width, cv.height);
    r.obstacles.forEach(c => cell(c, "#7a8699")); r.hidden.forEach(c => { if (found.has(String(c))) cell(c, "#d64545"); else { ctx.strokeStyle = "#d6454555"; ctx.strokeRect(ox + c[0] * cs + 3, c[1] * cs + 3, cs - 6, cs - 6); } });
    ctx.lineWidth = 2; ctx.strokeStyle = "#9aa5b8"; ctx.setLineDash([6, 5]); ctx.beginPath(); r.plan0.forEach((c, k) => { const [x, y] = P(c); k ? ctx.lineTo(x, y) : ctx.moveTo(x, y); }); ctx.stroke(); ctx.setLineDash([]);
    ctx.lineWidth = 4; ctx.strokeStyle = "#1a5fd0"; ctx.beginPath(); r.trajectory.slice(0, i + 1).forEach((c, k) => { const [x, y] = P(c); k ? ctx.lineTo(x, y) : ctx.moveTo(x, y); }); ctx.stroke();
    let [x, y] = P(r.start); ctx.fillStyle = "#2e9e5b"; ctx.beginPath(); ctx.arc(x, y, cs * .35, 0, 7); ctx.fill();
    [x, y] = P(r.goal); ctx.fillStyle = "#d64545"; ctx.font = `${cs * 1.1}px sans-serif`; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.fillText("★", x, y);
    [x, y] = P(r.trajectory[i]); ctx.fillStyle = "#fff"; ctx.strokeStyle = "#1a5fd0"; ctx.lineWidth = 4; ctx.beginPath(); ctx.arc(x, y, cs * .38, 0, 7); ctx.fill(); ctx.stroke();
  };
  const tick = t => { if (t - last > 90) { last = t; r.events.filter(e => e.found && e.step === i).forEach(e => e.found.forEach(c => found.add(String(c)))); draw(); if (i < r.trajectory.length - 1) i++; else return; } robotAnim = requestAnimationFrame(tick); };
  robotAnim = requestAnimationFrame(tick);
}

/* ---------- Data science ---------- */
async function loadData() {
  if ($("#dsOut").dataset.done) return;
  try {
    const d = await api("/api/datascience"), a = d.analysis, p = d.preprocessing;
    const maxI = Math.max(...d.ml.importance.map(i => i.drop_in_accuracy));
    $("#dsOut").innerHTML = `
    <div class="card"><h2>1. Collection &amp; preprocessing</h2><p class="sub">Real problems found in the raw file, and what was done (stored in SQLite: tables <code>traffic_raw</code>, <code>traffic</code>)</p>
      <table><tr><th>Check</th><th>Found</th><th>Action</th></tr>${p.steps.map(s => `<tr><td>${s.step}</td><td>${fmt(s.found)}</td><td>${s.action}</td></tr>`).join("")}</table>
      <p class="hint">${fmt(p.rows_raw)} raw rows &rarr; ${fmt(p.rows_clean)} clean rows (${d.period[0]} to ${d.period[1]})</p></div>
    <div class="card"><h2>2. Analysis</h2><div class="summary">
      <div class="pill"><b>${fmt(Math.round(a.total_vehicles / 1e6))} M</b>total vehicles</div><div class="pill"><b>${fmt(a.avg_hourly)}</b>average per hour</div>
      <div class="pill"><b>${a.avg_density_pct}%</b>average density (of ${fmt(a.capacity_veh_per_h)} veh/h capacity)</div>
      <div class="pill"><b>${a.peak_hours.map(x => hr(x.hour)).join(", ")}</b>peak hours</div><div class="pill"><b>${a.busiest_day} / ${a.quietest_day}</b>busiest / quietest day</div>
      <div class="pill"><b>+${a.weekday_vs_weekend_pct}%</b>weekday vs weekend traffic</div><div class="pill"><b>${a.rain_effect_pct}%</b>effect of rain on volume</div></div>
      <p class="hint">Congestion levels are volume terciles, so each level covers about a third of the hours by construction. See the Overview tab for the day-by-hour heatmap.</p></div>
    <div class="grid2"><div class="card"><h2>3. What drives the forecast?</h2><p class="sub">Permutation importance: accuracy lost when a feature is shuffled (gradient boosting, ${(d.ml.gradient_boosting_accuracy * 100).toFixed(1)}% on future data)</p>
      ${d.ml.importance.slice(0, 7).map(i => `<div class="imp"><span>${i.feature}</span><div class="bar"><i style="width:${Math.max(1, i.drop_in_accuracy / maxI * 100)}%"></i></div><b>${i.drop_in_accuracy.toFixed(3)}</b></div>`).join("")}</div>
    <div class="card"><h2>4. Model performance</h2><p class="sub">Test accuracy on unseen data</p>${Object.entries(d.models).filter(([, v]) => v).map(([k, v]) => `<div class="fz" style="grid-template-columns:150px 1fr 52px"><span>${k}</span><div class="bar"><i style="width:${v * 100}%;background:${k.startsWith("Baseline") ? "#9aa5b8" : "var(--acc)"}"></i></div><b>${(v * 100).toFixed(1)}%</b></div>`).join("")}</div></div>
    <div class="card"><h2>5. The same questions in SQL</h2>${Object.entries(d.sql).map(([k, rows]) => `<details class="sql"><summary>${k}</summary><pre>${d.sql_text[k]}\n\n${rows.map(r => JSON.stringify(r)).join("\n")}</pre></details>`).join("")}</div>`;
    $("#dsOut").dataset.done = 1;
  } catch (e) { $("#dsOut").innerHTML = `<div class="card err">${e.message}</div>`; }
}

/* ---------- start-up ---------- */
function fill(sel, items, val) { $(sel).innerHTML = items.map(([v, t]) => `<option value="${v}">${t}</option>`).join(""); if (val != null) $(sel).value = val; }
const PROVS = ["Sindh", "Punjab", "Islamabad", "Khyber Pakhtunkhwa", "Balochistan", "Gilgit-Baltistan", "Azad Kashmir"];
function placeOptions(first) {
  return (first ? `<option value="">${first}</option>` : "") + PROVS.map(p => `<optgroup label="${p}">` + NET.nodes.filter(n => n.province === p)
    .sort((a, b) => a.name.localeCompare(b.name)).map(n => `<option value="${n.id}">${n.name}</option>`).join("") + "</optgroup>").join("");
}
function renderStops() {
  $("#stops").innerHTML = [...tourStops].map(id => `<span class="chip on" data-id="${id}" title="Remove">${nm(id)} &times;</span>`).join("") || '<span class="hint">No stops yet</span>';
}
async function init() {
  NET = await api("/api/network");
  const days = NET.days.map((d, i) => [i, d]), wx = NET.weather.map(w => [w, w[0].toUpperCase() + w.slice(1)]);
  ["#rFrom", "#rTo"].forEach(s => $(s).innerHTML = placeOptions()); $("#rFrom").value = "KHI"; $("#rTo").value = "ISB";
  $("#stopAdd").innerHTML = placeOptions("Add a delivery stop..."); renderStops();
  ["#rDow", "#sDow", "#fDow"].forEach(s => fill(s, days, 1)); ["#rWx", "#sWx", "#fWx"].forEach(s => fill(s, wx, "clear"));
  $("#stopAdd").addEventListener("change", e => { const id = e.target.value; e.target.value = ""; if (!id) return;
    if (id === $("#rFrom").value) return toast("That is the starting city"); if (tourStops.size >= 6) return toast("Maximum 6 stops"); tourStops.add(id); renderStops(); });
  $("#stops").addEventListener("click", e => { const id = e.target.dataset.id; if (id) { tourStops.delete(id); renderStops(); } });
  const re = debounce(planRoute); ["#rFrom", "#rTo", "#rAlgo", "#rDow", "#rWx", "#rEmerg", "#rRam", "#rLive"].forEach(s => $(s).addEventListener("change", re)); ["#rHour", "#rVol"].forEach(s => $(s).addEventListener("input", re));
  $("#rClear").onclick = () => { blocked.clear(); planRoute(); }; $("#rTour").onclick = planTour; $("#rbNew").onclick = newRobot; $("#rbPlay").onclick = () => robotData && playRobot();
  const rs = debounce(runSignal, 150); $$("#signal input,#signal select").forEach(e => e.addEventListener("input", rs));
  $$(".presets button").forEach(b => b.onclick = () => { const [v, d, w] = b.dataset.p.split(","); $("#sVeh").value = v; $("#sDen").value = d; $("#sWait").value = w; runSignal(); });
  ["#fDow", "#fWx", "#fRam"].forEach(s => $(s).addEventListener("change", drawForecast));
  const linked = readLink(); showAdvisory(); if (linked) { $('#tabs [data-tab="route"]').click(); }
    await loadOverview();
}
init().catch(e => toast("Could not start: " + e.message));


/* ---------- useful-for-real-users extras ---------- */
const pad2 = n => String(n).padStart(2, "0");
function hourLabel(h) { return pad2(h) + ":00"; }

async function drawBest() {
  const box = $("#bestChart"); if (!box || $("#rFrom").value === $("#rTo").value) return;
  try {
    const q = new URLSearchParams({start: $("#rFrom").value, goal: $("#rTo").value, dow: $("#rDow").value, weather: $("#rWx").value,
      ramadan: $("#rRam").checked, blocked: [...blocked].join(",")});
    const d = await api("/api/departures?" + q);
    if (!d.found) { $("#bestTxt").innerHTML = '<p class="hint">No route with the current road closures.</p>'; box.innerHTML = ""; return; }
    const cur = +$("#rHour").value, now = d.hours[cur].minutes, mx = Math.max(...d.hours.map(x => x.minutes)), mn = Math.min(...d.hours.map(x => x.minutes));
    const save = Math.round(now - d.best.minutes);
    $("#bestTxt").innerHTML = save >= 5
      ? `<p><b>Leave around ${hourLabel(d.best.hour)}</b> to save about <b>${fmtT(save)}</b> compared with ${hourLabel(cur)}. Good departure hours: ${rangesOf(d.good_hours)}.</p>`
      : `<p><b>${hourLabel(cur)} is already one of the best times</b> for this trip (the best is ${fmtT(Math.round(d.best.minutes))}; worst ${fmtT(Math.round(d.worst.minutes))}).</p>`;
    const m = new Date().getMonth() + 1, fogSeason = (m === 12 || m <= 2) && $("#rWx").value !== "fog";
    if (fogSeason && (d.best.hour >= 21 || d.best.hour <= 10))
      $("#bestTxt").insertAdjacentHTML("beforeend", '<div class="alert">It is fog season: night and early-morning departures (21:00-10:00) can be slowed or stopped by fog on Punjab motorways. Set Weather = Fog to see that effect before choosing a late-night start.</div>');
    const W = 720, H = 190, bw = W / 24, top = 16, base = H - 26, span = Math.max(1, mx - mn * 0.9);
    const bars = d.hours.map((x, i) => {
      const hgt = Math.max(6, (x.minutes - mn * 0.9) / span * (base - top));
      const good = d.good_hours.includes(x.hour), c = x.hour === cur ? "var(--acc)" : good ? "#2e9e5b" : x.level === "High" ? "#d64545" : "#e0a100";
      return `<rect x="${i * bw + 3}" y="${base - hgt}" width="${bw - 6}" height="${hgt}" rx="3" fill="${c}" opacity="${x.hour === cur ? 1 : .85}"><title>${hourLabel(x.hour)}: ${fmtT(Math.round(x.minutes))}</title></rect>`
        + (i % 3 === 0 ? `<text x="${i * bw + bw / 2}" y="${H - 8}" text-anchor="middle" font-size="11" fill="var(--mute)">${x.hour}</text>` : "");
    }).join("");
    box.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Travel time by departure hour">${bars}</svg>
      <div class="legend"><span><i style="background:#2e9e5b"></i>best hours</span><span><i style="background:var(--acc)"></i>your choice</span><span><i style="background:#d64545"></i>heavy traffic</span><span>Hour of departure &rarr; travel time</span></div>
      <p class="hint">Conditions at departure are used for the whole trip, so very long journeys are approximate.</p>`;
  } catch (e) { /* the main route card already shows errors */ }
}
function rangesOf(hs) {
  const out = []; let a = hs[0], p = hs[0];
  for (let i = 1; i <= hs.length; i++) { if (hs[i] === p + 1) { p = hs[i]; continue; } out.push(a === p ? hourLabel(a) : hourLabel(a) + "-" + hourLabel((p + 1) % 24)); a = p = hs[i]; }
  return out.join(", ");
}

/* trip summary for sharing (WhatsApp is the most used app, so plain text) */
function tripText() {
  const r = lastRoute; if (!r || !r.found) return "";
  const dn = $("#rDow").selectedOptions[0].textContent, wx = $("#rWx").selectedOptions[0].textContent;
  const names = r.path.map(nm).join(" > ");
  const best = $("#bestTxt").innerText.replace(/\s+/g, " ").trim();
  return `Trip: ${nm($("#rFrom").value)} to ${nm($("#rTo").value)}\n${dn} ${hourLabel(+$("#rHour").value)}, weather: ${wx}\nTime: ${fmtT(r.minutes)} (${fmt(Math.round(r.km))} km, +${fmtT(r.delay_minutes)} traffic)\nVia: ${names}\n` +
    (r.forecast.notes || []).map(n => "- " + n).join("\n") + (best ? "\n" + best : "") + `\nEstimate only, not live traffic. ${tripLink()}`;
}
function tripLink() {
  const p = new URLSearchParams({from: $("#rFrom").value, to: $("#rTo").value, hour: $("#rHour").value, dow: $("#rDow").value, wx: $("#rWx").value, ram: $("#rRam").checked ? 1 : 0});
  return location.origin + location.pathname + "#route?" + p;
}
async function copyText(t, ok) {
  try { await navigator.clipboard.writeText(t); toast(ok); }
  catch (e) { const a = document.createElement("textarea"); a.value = t; document.body.appendChild(a); a.select(); try { document.execCommand("copy"); toast(ok); } catch (_) { toast("Could not copy"); } a.remove(); }
}
function readLink() {
  const m = location.hash.match(/^#route\?(.*)$/); if (!m) return false;
  const p = new URLSearchParams(m[1]), set = (id, v) => { if (v != null && $(id) && [...$(id).options || []].some(o => o.value === v)) $(id).value = v; };
  set("#rFrom", p.get("from")); set("#rTo", p.get("to")); set("#rDow", p.get("dow")); set("#rWx", p.get("wx"));
  if (p.get("hour")) { $("#rHour").value = p.get("hour"); }
  $("#rRam").checked = p.get("ram") === "1"; return true;
}

/* seasonal advisories from today's date (general local knowledge, not live data) */
function ramadanNow() { try { return +new Intl.DateTimeFormat("en-u-ca-islamic-umalqura", {month: "numeric"}).formatToParts(new Date()).find(x => x.type === "month").value === 9; } catch (e) { return false; } }
function advisories() {
  const m = new Date().getMonth() + 1, out = [];
  if (m === 12 || m === 1 || m === 2) out.push("Fog season: dense fog on the Punjab plains and motorways at night and early morning (about 21:00-10:00). Motorways are often closed; leave after 10:00 if you can. Pick Weather = Fog to see the effect.");
  if (m >= 7 && m <= 9) out.push("Monsoon season: flooded underpasses and landslides on hill roads are likely. Pick Weather = Monsoon to see the effect, and check local news before travelling.");
  if (ramadanNow()) out.push("Ramadan: traffic peaks before iftar and is quiet during it. Ramadan timings are switched on.");
  return out;
}
function showAdvisory() {
  $("#advisory").innerHTML = advisories().map(t => `<div class="alert">${t}</div>`).join("");
  if (ramadanNow() && !location.hash.startsWith("#route")) { $("#rRam").checked = true; $("#sRam").checked = true; $("#fRam").checked = true; }
}
function useNow() {
  const d = new Date(), dow = (d.getDay() + 6) % 7;                       // JS: Sunday = 0; the model: Monday = 0
  $("#rDow").value = dow; $("#rHour").value = d.getHours(); $("#rDow").dispatchEvent(new Event("change")); $("#rHour").dispatchEvent(new Event("input"));
}
document.addEventListener("DOMContentLoaded", () => {
  $("#shCopy").onclick = () => { const t = tripText(); t ? copyText(t, "Trip summary copied") : toast("Plan a trip first"); };
  $("#shWa").onclick = () => { const t = tripText(); t ? window.open("https://wa.me/?text=" + encodeURIComponent(t), "_blank", "noopener") : toast("Plan a trip first"); };
  $("#shLink").onclick = () => copyText(tripLink(), "Link copied");
  $("#rNow").onclick = useNow;
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
});


/* ---------- community: road reports, trip feedback, live weather ---------- */
async function communityUpdate(r) {
  const sel = $("#cRoad"); if (!sel || !r || !r.found) return;
  const keep = sel.value, roads = (NET.edges || []).reduce((m, e) => (m[e.id] = e.road, m), {});
  sel.innerHTML = (r.edges || []).map((id, i) => `<option value="${id}">${i + 1}. ${roads[id] || id}</option>`).join("");
  if (keep && [...sel.options].some(o => o.value === keep)) sel.value = keep;
  try {
    const list = await api("/api/reports");
    $("#cActive").innerHTML = list.length ? "Active reports: " + list.map(x => `${x.label} on ${x.road} (${x.minutes_ago} min ago${x.people > 1 ? ", " + x.people + " people" : ""})`).join("; ")
      : "No active reports right now.";
    const st = await api("/api/feedback/stats");
    $("#fbStats").textContent = st.n ? `${st.n} trips reported so far. Average estimate error: ${st.mean_abs_error_pct}% (${st.bias_pct > 0 ? "we over-estimate" : "we under-estimate"} by ${Math.abs(st.bias_pct)}% on average).` : "No trips reported yet. Be the first.";
  } catch (e) { /* the reports panel is optional; the planner keeps working */ }
}
document.addEventListener("click", async ev => {
  const id = ev.target.id;
  try {
    if (id === "cSend") {
      const res = await api("/api/report", {edge: $("#cRoad").value, kind: $("#cKind").value});
      toast(res.message); planRoute();
    } else if (id === "fbSend") {
      if (!lastRoute || !lastRoute.found) return toast("Plan a trip first");
      const actual = +$("#fbMin").value; if (!actual) return toast("Enter the actual minutes");
      await api("/api/feedback", {start: $("#rFrom").value, goal: $("#rTo").value, hour: +$("#rHour").value, dow: +$("#rDow").value,
        weather: $("#rWx").value, predicted: lastRoute.minutes, actual});
      $("#fbMin").value = ""; toast("Thank you - recorded"); communityUpdate(lastRoute);
    } else if (id === "rLiveWx") {
      const w = await api("/api/weather?city=" + $("#rFrom").value);
      $("#rWx").value = w.weather; planRoute();
      toast(`Live weather in ${nm($("#rFrom").value)}: ${w.weather}, ${Math.round(w.temp_c)}\u00b0C`);
    }
  } catch (e) { toast(e.message); }
});


/* ---------- 3-day traffic simulation (a simulation driven by the hourly forecast, not live tracking) ---------- */
const SIM = {map: null, data: null, vehicles: [], t: 0, last: 0, playing: true, raf: 0, edgeLines: {}, lastHour: -1, layer: null};
const VT = {car: {c: "#2563eb", v: 80}, bus: {c: "#f59e0b", v: 65}, truck: {c: "#7c3aed", v: 55}, motorcycle: {c: "#10b981", v: 60}, rickshaw: {c: "#ef4444", v: 30}};
const MIX_LONG = {car: 50, truck: 27, bus: 18, motorcycle: 5}, MIX_SHORT = {car: 38, motorcycle: 30, rickshaw: 22, bus: 5, truck: 5};
function pickType(short, hour) {
  const mix = {...(short ? MIX_SHORT : MIX_LONG)}; if (hour < 6) mix.truck *= 2;
  let r = Math.random() * Object.values(mix).reduce((a, b) => a + b, 0);
  for (const k in mix) { if ((r -= mix[k]) < 0) return k; } return "car";
}
function simMakeVehicle(randomPos) {
  const R = SIM.data.routes, rt = R[Math.floor(Math.random() * R.length)], hour = Math.floor(SIM.t) % 24;
  const type = pickType(rt.short, hour), v = VT[type].v * (0.9 + Math.random() * 0.2);
  const dot = L.circleMarker([0, 0], {radius: type === "bus" || type === "truck" ? 4.5 : 3.2, color: "#fff", weight: 0.8, fillColor: VT[type].c, fillOpacity: 1, renderer: SIM.canvas}).addTo(SIM.layer);
  return {rt, type, v, dist: randomPos ? Math.random() * rt.total : 0, dot, speed: v};
}
function simPlace(veh) {
  const rt = veh.rt, N = SIM.nodes; let d = veh.dist, i = 0;
  while (i < rt.km.length - 1 && d > rt.km[i]) { d -= rt.km[i]; i++; }
  const f = Math.min(1, Math.max(0, d / rt.km[i])), a = N[rt.path[i]], b = N[rt.path[i + 1]];
  veh.dot.setLatLng([a.lat + (b.lat - a.lat) * f, a.lon + (b.lon - a.lon) * f]); veh.edge = rt.edges[i];
}
function simSeed() {
  SIM.vehicles.forEach(v => SIM.layer.removeLayer(v.dot)); SIM.vehicles = [];
  const h = SIM.data.hours[Math.min(71, Math.floor(SIM.t))], n = Math.round(Math.max(20, h.density * 4.5));
  for (let i = 0; i < n; i++) { const v = simMakeVehicle(true); simPlace(v); SIM.vehicles.push(v); }
}
function simColourRoads(h) {
  NET.edges.forEach(e => { const l = SIM.edgeLines[e.id]; if (l) l.setStyle({color: colorFor(h.mult[e.id] || 1)}); });
}
async function simLoad() {
  const q = new URLSearchParams({dow: $("#mDow").value, weather: $("#mWx").value, ramadan: $("#mRam").checked});
  SIM.data = await api("/api/simulation?" + q); SIM.t = 0; SIM.lastHour = -1;
  $("#mAssume").textContent = SIM.data.assumptions; simSeed();
}
async function simOpen() {
  if (!SIM.map) {
    SIM.nodes = byId();
    SIM.map = L.map("simMap", {zoomSnap: 0.25, minZoom: 4, maxZoom: 12}); SIM.canvas = L.canvas({padding: 0.2});
    const mc = NET.map || {};
    L.tileLayer(mc.tile_url || "https://tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom: 19, attribution: mc.attribution || "&copy; OpenStreetMap contributors"}).addTo(SIM.map);
    SIM.map.fitBounds(L.latLngBounds(NET.nodes.map(n => [n.lat, n.lon])).pad(0.05));
    NET.edges.forEach(e => { const a = SIM.nodes[e.u], b = SIM.nodes[e.v];
      SIM.edgeLines[e.id] = L.polyline([[a.lat, a.lon], [b.lat, b.lon]], {color: "#2e9e5b", weight: 2.5, opacity: 0.7}).bindTooltip(`${e.road}: ${a.name} - ${b.name}`, {sticky: true}).addTo(SIM.map); });
    NET.nodes.filter(n => n.pop >= 1.2).forEach(n => L.marker([n.lat, n.lon], {interactive: false, icon: L.divIcon({className: "city-label", html: n.name, iconSize: [0, 0], iconAnchor: [-6, 6]})}).addTo(SIM.map));
    SIM.layer = L.layerGroup().addTo(SIM.map);
    const days = NET.days.map((d, i) => [i, d]), wx = NET.weather.map(w => [w, w[0].toUpperCase() + w.slice(1)]);
    fill("#mDow", days, 4); fill("#mWx", wx, "clear");
    const reload = () => simLoad().catch(e => toast(e.message));
    ["#mDow", "#mWx", "#mRam"].forEach(s => $(s).addEventListener("change", reload));
    $("#mPlay").onclick = () => SIM.playing ? simPause(false) : simPlay();
    $("#mReset").onclick = reload;
    $("#mSlide").addEventListener("input", e => { SIM.t = +e.target.value; if (SIM.data) simSeed(); });
    await simLoad();
  }
  setTimeout(() => SIM.map.invalidateSize(), 50); simPlay();
}
function simPause(hide) { SIM.playing = false; cancelAnimationFrame(SIM.raf); if (!hide && $("#mPlay")) $("#mPlay").textContent = "Play"; }
function simPlay() { SIM.playing = true; SIM.last = performance.now(); $("#mPlay").textContent = "Pause"; cancelAnimationFrame(SIM.raf); SIM.raf = requestAnimationFrame(simTick); }
function simTick(now) {
  if (!SIM.playing) return;
  const dt = Math.max(0, Math.min(0.1, (now - SIM.last) / 1000)) * (+$("#mSpeed").value || 0.5); SIM.last = now;   // sim hours advanced
  const D = SIM.data; if (D) {
    SIM.t = (SIM.t + dt) % 72; const hi = Math.floor(SIM.t), h = D.hours[hi];
    if (hi !== SIM.lastHour) { SIM.lastHour = hi; simColourRoads(h); }
    const spawn = h.density * 0.9 * dt;                      // vehicles leaving per sim hour grows with the forecast density
    let n = Math.floor(spawn) + (Math.random() < spawn % 1 ? 1 : 0);
    while (n-- > 0 && SIM.vehicles.length < 450) SIM.vehicles.push(simMakeVehicle(false));
    const alive = [], cnt = {car: 0, bus: 0, truck: 0, motorcycle: 0, rickshaw: 0}; let sp = 0;
    for (const v of SIM.vehicles) {
      const m = h.mult[v.edge || v.rt.edges[0]] || 1; v.speed = v.v / m; v.dist += v.speed * dt;
      if (v.dist >= v.rt.total) { SIM.layer.removeLayer(v.dot); continue; }
      simPlace(v); alive.push(v); cnt[v.type]++; sp += v.speed;
    }
    SIM.vehicles = alive;
    const worst = Object.entries(h.mult).sort((a, b) => b[1] - a[1])[0], we = NET.edges.find(e => e.id === worst[0]);
    $("#mClock").textContent = h.label + `  (${h.level} traffic, ${Math.round(h.density)}% of capacity)`;
    $("#mSlide").value = SIM.t;
    $("#mStats").innerHTML = `<div class="pill"><b>${alive.length}</b>vehicles shown</div><div class="pill"><b>${alive.length ? Math.round(sp / alive.length) : 0} km/h</b>average speed</div>` +
      Object.keys(cnt).map(k => `<div class="pill"><b style="color:${VT[k].c}">${cnt[k]}</b>${k === "bus" ? "buses" : k + "s"}</div>`).join("") +
      `<div style="flex-basis:100%;font-size:13px">Slowest road now: ${we ? we.road : worst[0]} (${Math.round((worst[1] - 1) * 100)}% slower)</div>`;
    $("#mNotes").innerHTML = notesHtml(h.notes);
  }
  SIM.raf = requestAnimationFrame(simTick);
}


/* ---------- delivery robot on the real road network ---------- */
const RN = {map: null, data: null, layer: null, trail: null, raf: 0, edgeLines: {}, cityOpts: ""};
async function rnOpen() {
  if (!RN.map) {
    RN.nodes = byId();
    RN.map = L.map("rnMap", {zoomSnap: 0.25, minZoom: 4, maxZoom: 12});
    const mc = NET.map || {};
    L.tileLayer(mc.tile_url || "https://tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom: 19, attribution: mc.attribution || "&copy; OpenStreetMap contributors"}).addTo(RN.map);
    RN.map.fitBounds(L.latLngBounds(NET.nodes.map(n => [n.lat, n.lon])).pad(0.05));
    NET.edges.forEach(e => { const a = RN.nodes[e.u], b = RN.nodes[e.v];
      RN.edgeLines[e.id] = L.polyline([[a.lat, a.lon], [b.lat, b.lon]], {color: "#8a97ad", weight: 2, opacity: 0.6}).bindTooltip(`${e.road}: ${a.name} - ${b.name}`, {sticky: true}).addTo(RN.map); });
    NET.nodes.filter(n => n.pop >= 1.2).forEach(n => L.marker([n.lat, n.lon], {interactive: false, icon: L.divIcon({className: "city-label", html: n.name, iconSize: [0, 0], iconAnchor: [-6, 6]})}).addTo(RN.map));
    RN.layer = L.layerGroup().addTo(RN.map);
    const days = NET.days.map((d, i) => [i, d]), wx = NET.weather.map(w => [w, w[0].toUpperCase() + w.slice(1)]);
    fill("#rnDow", days, 1); fill("#rnWx", wx, "clear");
    $("#rnFrom").innerHTML = placeOptions(); $("#rnFrom").value = "KHI";
    ["#rnS1", "#rnS2", "#rnS3"].forEach((s, i) => { $(s).innerHTML = placeOptions(i ? "None" : ""); });
    $("#rnS1").value = "LHE"; $("#rnS2").value = "PEW";
    $("#rnHour").addEventListener("input", () => $("#rnHourV").textContent = hr($("#rnHour").value));
    $("#rnHaz").addEventListener("input", () => $("#rnHazV").textContent = $("#rnHaz").value);
    $("#rnRun").onclick = () => rnRun(true); $("#rnReplay").onclick = () => RN.data && rnPlay();
    $("#rnShow").addEventListener("change", () => RN.data && rnPlay());
    $("#rbNew").onclick = newRobot; $("#rbPlay").onclick = () => robotData && playRobot();
    rnRun(true);
  }
  setTimeout(() => RN.map.invalidateSize(), 50);
}
async function rnRun(newSeed) {
  if (newSeed) RN.seed = Math.floor(Math.random() * 90000);
  const stops = ["#rnS1", "#rnS2", "#rnS3"].map(s => $(s).value).filter(Boolean);
  const q = new URLSearchParams({start: $("#rnFrom").value, stops: stops.join(","), hour: $("#rnHour").value, dow: $("#rnDow").value,
    weather: $("#rnWx").value, seed: RN.seed, fuel: $("#rnFuel").value, hazards: $("#rnHaz").value});
  try { RN.data = await api("/api/robot2?" + q); rnPlay(); } catch (e) { toast(e.message); }
}
function rnPlay() {
  cancelAnimationFrame(RN.raf); RN.layer.clearLayers();
  const d = RN.data, r = d.robot, N = RN.nodes, nm2 = id => N[id].name;
  NET.edges.forEach(e => RN.edgeLines[e.id].setStyle({color: d.known_closed.includes(e.id) ? "#555" : "#8a97ad", dashArray: d.known_closed.includes(e.id) ? "4 8" : null, weight: 2}));
  if ($("#rnShow").checked) d.hidden.forEach(id => RN.edgeLines[id].setStyle({color: "#d64545", weight: 3, dashArray: "2 6"}));
  const ll = id => [N[id].lat, N[id].lon];
  if (r.first_plan) L.polyline(r.first_plan.map(ll), {color: "#9aa5b8", weight: 5, opacity: 0.7, dashArray: "8 8"}).addTo(RN.layer);
  [d.start, ...d.stops].forEach((id, i) => L.circleMarker(ll(id), {radius: 9, color: "#fff", weight: 2, fillColor: i ? "#d64545" : "#2e9e5b", fillOpacity: 1}).bindTooltip(i ? "Destination " + i : "Start", {permanent: false}).addTo(RN.layer));
  const trail = L.polyline([ll(d.start)], {color: "#1a5fd0", weight: 4}).addTo(RN.layer);
  const bot = L.circleMarker(ll(d.start), {radius: 8, color: "#fff", weight: 2, fillColor: "#1a5fd0", fillOpacity: 1}).addTo(RN.layer);
  const hh = m => `${Math.floor(m / 60)} h ${String(Math.round(m % 60)).padStart(2, "0")} min`;
  const extra = d.extra_minutes;
  $("#rnStats").innerHTML = `<div class="pill"><b>${r.success ? "Delivered" : "Failed"}</b>${r.success ? "all stops" : "robot got stuck"}</div><div class="pill"><b>${hh(r.minutes)}</b>trip time</div><div class="pill"><b>${fmt(r.km)} km</b>driven</div>
    <div class="pill"><b>${r.replans}</b>re-plans</div><div class="pill"><b>${r.refuels.length}</b>refuels</div>
    <div class="pill"><b>${d.ideal.success ? hh(d.ideal.minutes) : "n/a"}</b>if it had known every closure</div>
    ${extra != null ? `<div class="pill ${extra > 120 ? "warn" : ""}"><b>+${hh(Math.max(0, extra))}</b>cost of not knowing</div>` : ""}`;
  $("#rnLog").innerHTML = "";
  const pts = r.traj, log = r.log; let i = 0, f = 0, last = performance.now(), shown = 0;
  const logLine = e => ({found: () => `Found a closed road at ${nm2(e.city)}: ${NET.edges.find(x => x.id === e.edge).road}.`, replan: () => `Re-planned at ${nm2(e.city)}.`,
    refuel: () => `Refuelled at ${nm2(e.city)}.`, arrive: () => `Delivered at ${nm2(e.city)}.`, stuck: () => `Stuck at ${nm2(e.city)}: no reachable route with the fuel stations available.`})[e.type]() + ` (${hh(e.t)} into the trip)`;
  const flushLog = t => { while (shown < log.length && log[shown].t <= t) { const e = log[shown++];
    if (e.type === "found") RN.edgeLines[e.edge].setStyle({color: "#d64545", weight: 4, dashArray: null});
    if (e.type === "refuel") L.circleMarker(ll(e.city), {radius: 6, color: "#fff", weight: 1.5, fillColor: "#e0a100", fillOpacity: 1}).addTo(RN.layer);
    $("#rnLog").insertAdjacentHTML("beforeend", logLine(e) + "<br>"); } };
  const tick = now => {
    const a = pts[i], b = pts[i + 1]; if (!b) { flushLog(1e9); return; }
    f += (now - last) / 650; last = now;
    if (b.refuel || a.city === b.city) { f = 1; }
    const A = ll(a.city), B = ll(b.city), k = Math.min(1, f), p = [A[0] + (B[0] - A[0]) * k, A[1] + (B[1] - A[1]) * k];
    bot.setLatLng(p);
    if (f >= 1) { trail.addLatLng(B); flushLog(b.t); i++; f = 0; }
    RN.raf = requestAnimationFrame(tick);
  };
  RN.raf = requestAnimationFrame(tick);
}
