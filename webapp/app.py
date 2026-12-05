"""Flask backend for the Smart City website.  Run:  python run_server.py  ->  http://localhost:5000"""
import sys
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import base64

import cv2
import numpy as np
from flask import Flask, jsonify, render_template, request

from modules import realcity
from modules.agent import DAYS, WEATHER, SmartCityBrain

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024        # uploads up to 8 MB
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
            "blocked": blocked, "emergency": str(g("emergency", "false")).lower() == "true"}


def _node(code):
    if code not in realcity.NODES:
        raise ValueError(f"unknown place '{code}'")
    return code


@app.errorhandler(Exception)
def oops(e):
    code = getattr(e, "code", 400 if isinstance(e, (ValueError, KeyError)) else 500)
    return jsonify({"error": str(e)}), code


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/network")
def network():
    return jsonify({"nodes": [{"id": k, "name": v[0], "lat": v[1], "lon": v[2], "province": realcity.PROVINCE[k], "pop": realcity.POP[k]} for k, v in realcity.NODES.items()],
                    "edges": realcity.edge_table(), "days": DAYS, "weather": list(WEATHER),
                    "capacity": round(brain.capacity)})


@app.get("/api/route")
def route():
    a = _args()
    s, t = _node(request.args["start"]), _node(request.args["goal"])
    r = brain.route(s, t, request.args.get("algo", "A*"), a["hour"], a["dow"], a["weather"], a["volume"],
                    a["emergency"], a["blocked"])
    load = r["forecast"]["load"]
    r["edge_mult"] = {e["id"]: round(realcity.congestion_multiplier(load, e["load_share"]), 3)
                      for e in realcity.edge_table()}
    r.pop("order", None)
    return jsonify(r)


@app.get("/api/compare")
def compare():
    a = _args()
    return jsonify(brain.compare(_node(request.args["start"]), _node(request.args["goal"]),
                                 a["hour"], a["dow"], a["weather"], a["volume"], a["blocked"]))


@app.post("/api/delivery")
def delivery():
    a = _args()
    body = request.get_json(silent=True) or {}
    stops = [_node(x) for x in body.get("stops", [])]
    if not 1 <= len(stops) <= 7:
        raise ValueError("choose between 1 and 7 delivery stops")
    return jsonify(brain.delivery(_node(body.get("start", "DT")), stops, a["hour"], a["dow"], a["weather"], a["volume"]))


@app.post("/api/signal")
def signal():
    a, b = _args(), (request.get_json(silent=True) or {})
    return jsonify(brain.signal(float(b.get("vehicles", 40)), float(b.get("density", 50)), float(b.get("waiting", 40)),
                                bool(b.get("emergency")), a["hour"], a["dow"], a["weather"],
                                bool(b.get("accident")), bool(b.get("big_event"))))


@app.get("/api/forecast")
def forecast():
    a = _args()
    return jsonify(brain.daily_forecast(a["dow"], a["weather"]))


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
    _detector = _detector or v.VehicleDetector()
    r = v.analyze_image(img, _detector, tiles=accurate, flip=accurate)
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
    img = cv2.imdecode(np.frombuffer(f.read(), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("that file is not a readable image (use JPG or PNG)")
    return jsonify(_vision_result(img, request.args.get("accurate") == "1"))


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
