"use strict";
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const LV = {Low: "#2e9e5b", Medium: "#e0a100", High: "#d64545"};
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const fmt = n => Number(n).toLocaleString("en-US");
const hr = h => `${h}:00`;
let NET = null, blocked = new Set(), tourStops = new Set(), lastRoute = null, anim = null;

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
  if (t === "route") { ensureMap(); planRoute(); setTimeout(() => map.invalidateSize(), 50); } if (t === "signal") runSignal(); if (t === "forecast") drawForecast(); if (t === "vision") initVision(); if (t === "robot") loadRobot(); if (t === "data") loadData(); if (t === "learning") drawLearning();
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
async function loadOverview() {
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
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom: 19,
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors | routing: <a href="https://project-osrm.org">OSRM</a>'}).addTo(map);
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
      fillColor: end ? (n.id === opts.start ? "#2e9e5b" : "#d64545") : on ? "#1a5fd0" : "#fff", fillOpacity: 1}).addTo(nodeLayer);
    c.bindTooltip(`<b>${n.name}</b><br>${n.province} &middot; ${n.pop >= 0.1 ? n.pop + " M people" : "small city"}`);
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
  const N = byId(), url = `https://router.project-osrm.org/route/v1/driving/${N[a].lon},${N[a].lat};${N[b].lon},${N[b].lat}?overview=simplified&geometries=geojson`;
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

/* ---------- Route planner ---------- */
const nm = id => NET.nodes.find(n => n.id === id).name;
function routeQuery() {
  const p = new URLSearchParams({start: $("#rFrom").value, goal: $("#rTo").value, algo: $("#rAlgo").value, hour: $("#rHour").value,
    dow: $("#rDow").value, weather: $("#rWx").value, emergency: $("#rEmerg").checked, blocked: [...blocked].join(",")});
  if ($("#rLive").checked) p.set("volume", $("#rVol").value); return p;
}
async function planRoute() {
  $("#rHourV").textContent = hr($("#rHour").value); $("#rVolV").textContent = fmt($("#rVol").value) + " veh/h"; $("#rVol").disabled = !$("#rLive").checked;
  if ($("#rFrom").value === $("#rTo").value) { $("#routeSummary").innerHTML = '<span class="err">Choose two different cities.</span>'; return; }
  try {
    const q = routeQuery(), r = await api("/api/route?" + q);
    lastRoute = r; const f = r.forecast;
    if (!r.found) { drawMap({mult: r.edge_mult, start: $("#rFrom").value, goal: $("#rTo").value}); $("#routeSummary").innerHTML = '<span class="err">No route: the closed roads cut these cities off.</span>'; $("#cmp").innerHTML = ""; return; }
    drawMap({mult: r.edge_mult, path: r.path, start: r.path[0], goal: r.path.at(-1), emergency: $("#rEmerg").checked});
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
    const r = await api("/api/signal?" + new URLSearchParams({hour: $("#sHour").value, dow: $("#sDow").value, weather: $("#sWx").value}),
      {vehicles: +$("#sVeh").value, density: +$("#sDen").value, waiting: +$("#sWait").value, emergency: $("#sEm").checked, accident: $("#sAcc").checked, big_event: $("#sEvt").checked});
    const f = r.forecast, em = r.fuzzy.mode.startsWith("EMERG");
    $("#sOut").innerHTML = `<div class="big" style="color:${em ? "var(--bad)" : "var(--acc)"}">${r.green_seconds} s <span style="font-size:18px;font-weight:500;color:var(--mute)">green time${em ? " - EMERGENCY PRIORITY" : ""}</span></div>
      <div class="bar"><i style="width:${(r.green_seconds - 10) / 80 * 100}%"></i></div><div class="sub">Range 10 s (short) to 90 s (maximum)</div>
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
    const d = await api("/api/forecast?" + new URLSearchParams({dow: $("#fDow").value, weather: $("#fWx").value})), w = 900, h = 300, pad = 46, mx = Math.max(...d.map(x => x.volume)) * 1.1;
    const svg = svgEl("svg", {viewBox: `0 0 ${w} ${h}`, width: "100%"}), bw = (w - pad) / 24;
    d.forEach((x, i) => { const bh = x.volume / mx * (h - 50);
      const r = svgEl("rect", {x: pad + i * bw + 3, y: h - 28 - bh, width: bw - 6, height: bh, rx: 4, fill: LV[x.level]}, svg);
      r.innerHTML = `<title>${hr(x.hour)}: ${fmt(x.volume)} veh/h now -> next hour ${x.level} (${Math.round(Math.max(...x.probs) * 100)}% sure)</title>`;
      svgEl("text", {x: pad + i * bw + bw / 2, y: h - 10, "text-anchor": "middle", "font-size": 11, fill: css("--mute")}, svg).textContent = x.hour; });
    for (let k = 0; k <= 4; k++) { const v = mx * k / 4; svgEl("text", {x: pad - 6, y: h - 28 - v / mx * (h - 50) + 4, "text-anchor": "end", "font-size": 11, fill: css("--mute")}, svg).textContent = fmt(Math.round(v / 100) * 100); }
    $("#fChart").replaceChildren(svg);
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
  const re = debounce(planRoute); ["#rFrom", "#rTo", "#rAlgo", "#rDow", "#rWx", "#rEmerg", "#rLive"].forEach(s => $(s).addEventListener("change", re)); ["#rHour", "#rVol"].forEach(s => $(s).addEventListener("input", re));
  $("#rClear").onclick = () => { blocked.clear(); planRoute(); }; $("#rTour").onclick = planTour; $("#rbNew").onclick = newRobot; $("#rbPlay").onclick = () => robotData && playRobot();
  const rs = debounce(runSignal, 150); $$("#signal input,#signal select").forEach(e => e.addEventListener("input", rs));
  $$(".presets button").forEach(b => b.onclick = () => { const [v, d, w] = b.dataset.p.split(","); $("#sVeh").value = v; $("#sDen").value = d; $("#sWait").value = w; runSignal(); });
  ["#fDow", "#fWx"].forEach(s => $(s).addEventListener("change", drawForecast));
  await loadOverview();
}
init().catch(e => toast("Could not start: " + e.message));
