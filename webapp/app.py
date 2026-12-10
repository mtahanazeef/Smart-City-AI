"""Flask backend for the Smart City website.  Run:  python run_server.py  ->  http://localhost:5000"""
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import base64
import hashlib
import json
import urllib.request
import logging
import os
import threading
import time
from collections import defaultdict, deque

import cv2
import numpy as np
from flask import Flask, jsonify, render_template, request
from werkzeug.middleware.proxy_fix import ProxyFix

from modules import community, realcity, simulation
from modules.agent import DAYS, WEATHER, SmartCityBrain

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024        # uploads up to 8 MB
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1)              # real client IP behind Render / nginx (for rate limits)
log = logging.getLogger("smartcity")

# Map settings can be changed without touching code (set these environment variables on the host):
MAP_CONFIG = {"tile_url": os.environ.get("TILE_URL", "https://tile.openstreetmap.org/{z}/{x}/{y}.png"),
              "attribution": os.environ.get("TILE_ATTRIBUTION", '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'),
              "osrm_url": os.environ.get("OSRM_URL", "https://router.project-osrm.org")}   # "" turns real-road overlay off

# --- simple per-visitor rate limit (in memory; fine for one worker) ---
LIMITS = {"vision": (10, 60), "api": (240, 60), "write": (8, 600)}             # (requests, seconds)
_hits = defaultdict(deque)
_vision_lock = threading.Lock()                              # the detector is not thread-safe and uses a lot of RAM
MAX_SIDE = 1600                                              # uploads are shrunk to this many pixels on the long side
MAX_PIXELS = 40_000_000                                      # refuse absurd images before decoding them fully


def _limited(kind):
    n, window = LIMITS[kind]
    q, now = _hits[(kind, request.remote_addr)], time.time()
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= n:
        return True
    q.append(now)
    return False


@app.before_request
def guard():
    if not request.path.startswith("/api/"):
        return None
    if request.method == "POST" and request.path in ("/api/report", "/api/feedback") and _limited("write"):
        return jsonify({"error": "Too many submissions - please try again in a few minutes."}), 429
    kind = "vision" if request.path.startswith("/api/vision/") and request.path != "/api/vision/samples" else "api"
    if _limited(kind):
        return jsonify({"error": "Too many requests - please wait a minute and try again."}), 429
    return None


@app.after_request
def headers(r):
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    r.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.path.startswith("/api/"):
        r.headers.setdefault("Cache-Control", "no-store")
    return r
_detector = None
brain = SmartCityBrain()          # loads the real data + trained neural network once


def _args():
    a = {**request.args.to_dict(), **(request.get_json(silent=True) or {})}   # query string + JSON body
    g = a.get
    vol = g("volume")
    weather = g("weather", "clear")
    if weather not in WEATHER:
        weather = "clear"
    blocked = g("blocked", [])
    if isinstance(blocked, str):
        blocked = [b for b in blocked.split(",") if b]
    return {"hour": int(g("hour", 8)) % 24, "dow": int(g("dow", 1)) % 7, "weather": weather,
            "volume": None if vol in (None, "", "null") else float(vol),
            "blocked": blocked, "emergency": str(g("emergency", "false")).lower() == "true",
            "ramadan": str(g("ramadan", "false")).lower() == "true"}


def _node(code):
    if code not in realcity.NODES:
        raise ValueError(f"unknown place '{code}'")
    return code


@app.errorhandler(Exception)
def oops(e):
    if isinstance(e, RuntimeError) and str(e) == "busy":
        return jsonify({"error": "The detector is busy with another image - try again in a few seconds."}), 503
    code = getattr(e, "code", 400 if isinstance(e, (ValueError, KeyError)) else 500)
    if not isinstance(code, int) or code >= 500:
        log.exception("server error on %s", request.path)         # details go to the log, not to the visitor
        return jsonify({"error": "Something went wrong on the server. Please try again."}), 500
    msg = "That file is too large (max 8 MB)." if code == 413 else (e.description if hasattr(e, "description") else str(e))
    return jsonify({"error": msg}), code


@app.get("/healthz")
def healthz():
    return jsonify({"status": "ok"})


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/network")
def network():
    return jsonify({"nodes": [{"id": k, "name": v[0], "lat": v[1], "lon": v[2], "province": realcity.PROVINCE[k], "pop": realcity.POP[k]} for k, v in realcity.NODES.items()],
                    "edges": realcity.edge_table(), "days": DAYS, "weather": list(WEATHER),
                    "capacity": round(brain.capacity), "map": MAP_CONFIG})


@app.get("/api/departures")
def departures():
    a = _args()
    s, t = _node(request.args["start"]), _node(request.args["goal"])
    return jsonify(brain.departure_profile(s, t, a["dow"], a["weather"], a["ramadan"], a["blocked"]))


@app.get("/api/simulation")
def sim():
    a = _args()
    return jsonify(simulation.build(brain, a["dow"], a["weather"], a["ramadan"]))


def _who():
    """Anonymous reporter id: a one-way hash of the IP, so two reports from one person do not count as two people."""
    return hashlib.sha256(f"{request.remote_addr}|{os.environ.get('REPORT_SALT', 'smartcity')}".encode()).hexdigest()[:16]


@app.post("/api/report")
def report():
    a = request.get_json(silent=True) or {}
    edge = a.get("edge", "")
    if edge not in {e["id"] for e in realcity.edge_table()}:
        raise ValueError("unknown road")
    community.add_report(edge, a.get("kind", ""), _who(), str(a.get("note", "")))
    return jsonify({"ok": True, "message": "Thank you - your report will affect routes for the next few hours."})


@app.get("/api/reports")
def reports():
    names = {e["id"]: e["road"] for e in realcity.edge_table()}
    return jsonify([{**r, "road": names.get(r["edge"], r["edge"])} for r in community.active()])


@app.post("/api/feedback")
def feedback():
    a = request.get_json(silent=True) or {}
    community.add_feedback(_node(a.get("start")), _node(a.get("goal")), int(a.get("hour", 0)) % 24, int(a.get("dow", 0)) % 7,
                           str(a.get("weather", "clear"))[:12], float(a["predicted"]), float(a["actual"]))
    return jsonify({"ok": True, **community.feedback_stats()})


@app.get("/api/feedback/stats")
def feedback_stats():
    return jsonify(community.feedback_stats())


_wx_cache = {}


@app.get("/api/weather")
def live_weather():
    """Current weather for a city from Open-Meteo (free, no key), mapped to this app's weather names. Cached 10 minutes."""
    code = _node(request.args.get("city", ""))
    hit = _wx_cache.get(code)
    if hit and time.time() - hit[0] < 600:
        return jsonify(hit[1])
    _, lat, lon = realcity.NODES[code]
    url = (f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
           "&current=temperature_2m,precipitation,cloud_cover,weather_code,visibility")
    try:
        with urllib.request.urlopen(url, timeout=4) as r:
            cur = json.load(r)["current"]
    except Exception:
        return jsonify({"error": "Live weather is not available right now - choose the weather yourself."}), 503
    out = {"weather": community.weather_from_open_meteo(cur, time.localtime().tm_mon), "temp_c": cur.get("temperature_2m"),
           "rain_mm": cur.get("precipitation"), "source": "Open-Meteo"}
    _wx_cache[code] = (time.time(), out)
    return jsonify(out)


@app.get("/manifest.webmanifest")
def manifest():
    return app.send_static_file("manifest.webmanifest")


@app.get("/sw.js")
def service_worker():
    r = app.send_static_file("sw.js")
    r.headers["Service-Worker-Allowed"] = "/"; r.headers["Cache-Control"] = "no-cache"
    return r


@app.get("/api/route")
def route():
    a = _args()
    s, t = _node(request.args["start"]), _node(request.args["goal"])
    r = brain.route(s, t, request.args.get("algo", "A*"), a["hour"], a["dow"], a["weather"], a["volume"],
                    a["emergency"], a["blocked"], a["ramadan"])
    load = r["forecast"]["load"]
    eff = r["forecast"].get("effects")
    r["edge_mult"] = {e["id"]: round(realcity.congestion_multiplier(load, e["load_share"]) * realcity.road_factor(e, eff), 3)
                      for e in realcity.edge_table()}
    ux = (eff or {}).get("urban_mult", 1.0)
    r["city_delay"] = {c: round(realcity.urban_delay_min(c, load) * ux, 1) for c in realcity.NODES}
    r.pop("order", None)
    return jsonify(r)


@app.get("/api/compare")
def compare():
    a = _args()
    return jsonify(brain.compare(_node(request.args["start"]), _node(request.args["goal"]),
                                 a["hour"], a["dow"], a["weather"], a["volume"], a["blocked"], a["ramadan"]))


@app.post("/api/delivery")
def delivery():
    a = _args()
    body = request.get_json(silent=True) or {}
    stops = [_node(x) for x in body.get("stops", [])]
    if not 1 <= len(stops) <= 7:
        raise ValueError("choose between 1 and 7 delivery stops")
    return jsonify(brain.delivery(_node(body.get("start", "DT")), stops, a["hour"], a["dow"], a["weather"], a["volume"], a["ramadan"]))


@app.post("/api/signal")
def signal():
    a, b = _args(), (request.get_json(silent=True) or {})
    return jsonify(brain.signal(float(b.get("vehicles", 40)), float(b.get("density", 50)), float(b.get("waiting", 40)),
                                bool(b.get("emergency")), a["hour"], a["dow"], a["weather"],
                                bool(b.get("accident")), bool(b.get("big_event")), a["ramadan"]))


@app.get("/api/forecast")
def forecast():
    a = _args()
    return jsonify(brain.daily_forecast(a["dow"], a["weather"], a["ramadan"]))


@app.get("/api/pakistan")
def pakistan_counts():
    from modules import pakistan_data
    return jsonify(pakistan_data.summary())


@app.get("/api/analytics")
def analytics():
    return jsonify(brain.analytics())


@app.get("/api/rl")
def rl():
    return jsonify(brain.rl())


def _vision_result(img, accurate=False):
    """Run YOLO on a BGR image and package counts, fuzzy green time and the annotated picture."""
    global _detector
    from modules import m09_vision_robotics as v
    if not _vision_lock.acquire(timeout=15):
        raise RuntimeError("busy")                                # becomes a friendly 503 below
    try:
        _detector = _detector or v.VehicleDetector()
        r = v.analyze_image(img, _detector, tiles=accurate, flip=accurate)
    finally:
        _vision_lock.release()
    pic = v.annotate(img, r["detections"])
    if pic.shape[1] > 960:
        pic = cv2.resize(pic, (960, int(pic.shape[0] * 960 / pic.shape[1])))
    ok, buf = cv2.imencode(".jpg", pic, [cv2.IMWRITE_JPEG_QUALITY, 85])
    r["image"] = "data:image/jpeg;base64," + base64.b64encode(buf).decode()
    r["detections"] = len(r["detections"])
    return r


@app.get("/api/vision/samples")
def vision_samples():
    from modules import m09_vision_robotics as v
    return jsonify(sorted(f.stem for f in v.SAMPLES.glob("*.jpg")))


@app.get("/api/vision/detect")
def vision_detect():
    from modules import m09_vision_robotics as v
    name = request.args.get("sample", "")
    path = v.SAMPLES / f"{name}.jpg"
    if not name.isidentifier() or not path.exists():
        raise ValueError("unknown sample image")
    return jsonify(_vision_result(cv2.imread(str(path)), request.args.get("accurate") == "1"))


@app.post("/api/vision/upload")
def vision_upload():
    f = request.files.get("image")
    if not f:
        raise ValueError("no image uploaded")
    data = f.read()
    if data[:3] != b"\xff\xd8\xff" and data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("that file is not a JPG or PNG image")
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("that file is not a readable image (use JPG or PNG)")
    if img.shape[0] * img.shape[1] > MAX_PIXELS:
        raise ValueError("image is too large (over 40 megapixels)")
    side = max(img.shape[:2])
    if side > MAX_SIDE:
        k = MAX_SIDE / side
        img = cv2.resize(img, (int(img.shape[1] * k), int(img.shape[0] * k)), interpolation=cv2.INTER_AREA)
    return jsonify(_vision_result(img, request.args.get("accurate") == "1"))


@app.get("/api/robot2")
def robot_network():
    from modules import robot_network as rn
    a = _args()
    start = _node(request.args["start"])
    stops = [_node(x) for x in request.args.get("stops", "").split(",") if x][:3]
    if not stops or start in stops:
        raise ValueError("choose at least one destination that is different from the start")
    return jsonify(rn.simulate(brain, start, stops, a["hour"], a["dow"], a["weather"], int(request.args.get("seed", 0)) % 100000,
                               max(400, min(1500, int(request.args.get("fuel", 900)))), max(0, min(10, int(request.args.get("hazards", 5))))))


@app.get("/api/robot")
def robot():
    from modules import m09_vision_robotics as v
    return jsonify(v.simulate_robot(int(request.args.get("seed", 0)) % 10000))


@app.get("/api/datascience")
def datascience():
    from modules import m10_data_science as ds
    return jsonify(ds.run_pipeline(use_cache=True))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
