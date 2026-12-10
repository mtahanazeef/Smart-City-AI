import io
import cv2
import numpy as np


def test_pages_and_health(client):
    assert client.get("/").status_code == 200
    assert client.get("/healthz").get_json() == {"status": "ok"}
    r = client.get("/api/network").get_json()
    assert len(r["nodes"]) >= 50 and len(r["edges"]) >= 70 and "tile_url" in r["map"]


def test_route_and_algorithms(client):
    for algo in ("A*", "UCS", "BFS", "DFS", "Greedy"):
        r = client.get(f"/api/route?start=KHI&goal=ISB&algo={algo}&hour=8&dow=1")
        assert r.status_code == 200, (algo, r.get_json())
        assert r.get_json()["path"][0] == "KHI" and r.get_json()["path"][-1] == "ISB"
    # A* and UCS are optimal: same cost
    a = client.get("/api/route?start=LHE&goal=QTA&algo=A*").get_json()
    u = client.get("/api/route?start=LHE&goal=QTA&algo=UCS").get_json()
    assert abs(a["minutes"] - u["minutes"]) < 1e-6


def test_unknown_city_is_a_400_not_a_crash(client):
    r = client.get("/api/route?start=NOPE&goal=ISB")
    assert r.status_code == 400 and "unknown place" in r.get_json()["error"]


def test_signal_emergency_gets_longer_green(client):
    base = {"vehicles": 40, "density": 50, "waiting": 40}
    a = client.post("/api/signal", json=base).get_json()
    b = client.post("/api/signal", json={**base, "emergency": True}).get_json()
    assert b != a


def test_delivery_validation(client):
    assert client.post("/api/delivery", json={"start": "DT", "stops": []}).status_code == 400
    ok = client.post("/api/delivery", json={"start": "LHE", "stops": ["ISB", "FSD", "MUX"]})
    assert ok.status_code == 200


def test_other_endpoints(client):
    for u in ("/api/forecast", "/api/analytics", "/api/rl", "/api/datascience", "/api/robot?seed=3", "/api/pakistan", "/api/vision/samples"):
        assert client.get(u).status_code == 200, u


def test_vision_sample_and_bad_uploads(client):
    r = client.get("/api/vision/detect?sample=street_cars").get_json()
    assert r["counts"]["total"] >= 3 and r["image"].startswith("data:image/jpeg")
    assert client.get("/api/vision/detect?sample=../../etc/passwd").status_code == 400
    bad = client.post("/api/vision/upload", data={"image": (io.BytesIO(b"not an image at all"), "x.jpg")}, content_type="multipart/form-data")
    assert bad.status_code == 400
    assert client.post("/api/vision/upload").status_code == 400


def test_vision_upload_big_image_is_shrunk(client):
    img = np.full((3000, 4000, 3), 128, np.uint8)
    ok, buf = cv2.imencode(".jpg", img)
    r = client.post("/api/vision/upload", data={"image": (io.BytesIO(buf.tobytes()), "big.jpg")}, content_type="multipart/form-data")
    assert r.status_code == 200


def test_rate_limit(client, app_module):
    app_module.LIMITS["vision"] = (3, 60)
    try:
        codes = [client.get("/api/vision/detect?sample=city_bus").status_code for _ in range(5)]
    finally:
        app_module.LIMITS["vision"] = (10, 60)
    assert codes[:3] == [200] * 3 and codes[3:] == [429, 429]


def test_server_errors_do_not_leak_details(client, app_module, monkeypatch):
    def boom(*a, **k):
        raise Exception("secret path /home/x/db")
    monkeypatch.setattr(app_module.brain, "forecast", boom)
    r = client.get("/api/forecast")
    assert r.status_code == 500 and "secret" not in r.get_data(as_text=True)


def test_security_headers(client):
    r = client.get("/")
    assert r.headers["X-Content-Type-Options"] == "nosniff"


def test_pakistan_conditions_change_travel_times(client):
    def mins(**q):
        qs = "&".join(f"{k}={v}" for k, v in q.items())
        return client.get(f"/api/route?start=LHE&goal=ISB&algo=A*&{qs}").get_json()
    clear = mins(hour=3, dow=1, weather="clear")
    fog = mins(hour=3, dow=1, weather="fog")
    assert fog["minutes"] > clear["minutes"] * 1.3 and any("fog" in n.lower() for n in fog["forecast"]["notes"])
    assert mins(hour=13, dow=1, weather="fog")["minutes"] < fog["minutes"]            # fog lifts by midday
    fri, tue = mins(hour=12, dow=4, weather="clear"), mins(hour=12, dow=1, weather="clear")
    assert fri["minutes"] > tue["minutes"] and any("Friday" in n for n in fri["forecast"]["notes"])
    ram = mins(hour=17, dow=1, weather="clear", ramadan="true")
    assert ram["forecast"]["load"] > tue["forecast"]["load"] * 0.9 and any("Ramadan" in n for n in ram["forecast"]["notes"])
    assert "city_delay" in clear and len(clear["city_delay"]) >= 50


def test_pakistan_expert_rules(client):
    r = client.post("/api/signal?hour=13&dow=4&weather=fog", json={"vehicles": 40, "density": 50, "waiting": 40}).get_json()
    acts = {a["action"] for a in r["alerts"]}
    assert {"reduce speed limit", "extend green near mosques"} <= acts


def test_departure_advice_and_pwa_files(client):
    d = client.get("/api/departures?start=LHE&goal=ISB&dow=1&weather=clear").get_json()
    assert d["found"] and len(d["hours"]) == 24 and d["best"]["minutes"] <= d["worst"]["minutes"] and d["good_hours"]
    assert client.get("/api/departures?start=LHE&goal=NOPE").status_code == 400
    m = client.get("/manifest.webmanifest")
    assert m.status_code == 200 and b"Smart City" in m.data
    sw = client.get("/sw.js")
    assert sw.status_code == 200 and sw.headers["Service-Worker-Allowed"] == "/"
