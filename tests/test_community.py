import pytest
from modules import community


@pytest.fixture(autouse=True)
def db(tmp_path, monkeypatch):
    monkeypatch.setenv("SMARTCITY_COMMUNITY_DB", str(tmp_path / "c.db"))


def test_flood_closes_only_with_two_people(client):
    edge = client.get("/api/route?start=LHE&goal=ISB").get_json()["edges"][0]
    community.add_report(edge, "flood", "a")
    mult, closed = community.effects()
    assert edge in mult and edge not in closed          # one person: slows only
    community.add_report(edge, "flood", "b")
    assert edge in community.effects()[1]               # two people: closed


def test_duplicate_report_rejected():
    community.add_report("KHI-HYD", "jam", "a")
    with pytest.raises(ValueError):
        community.add_report("KHI-HYD", "jam", "a")


def test_report_changes_route_time(client):
    base = client.get("/api/route?start=LHE&goal=ISB").get_json()
    r = client.post("/api/report", json={"edge": base["edges"][0], "kind": "accident"})
    assert r.status_code == 200
    after = client.get("/api/route?start=LHE&goal=ISB").get_json()
    assert after["minutes"] >= base["minutes"]
    assert any("reports" in n for n in after["forecast"]["notes"])


def test_bad_report_rejected(client):
    assert client.post("/api/report", json={"edge": "nope", "kind": "jam"}).status_code == 400
    assert client.post("/api/report", json={"edge": "KHI-HYD", "kind": "zzz"}).status_code == 400


def test_feedback_stats(client):
    r = client.post("/api/feedback", json={"start": "LHE", "goal": "ISB", "hour": 8, "dow": 1, "weather": "clear", "predicted": 300, "actual": 360})
    assert r.get_json()["mean_abs_error_pct"] == 16.7
    assert client.post("/api/feedback", json={"start": "LHE", "goal": "ISB", "predicted": 300, "actual": 0}).status_code == 400


def test_weather_mapping():
    f = community.weather_from_open_meteo
    assert f({"weather_code": 45}, 12) == "fog"
    assert f({"weather_code": 61, "precipitation": 5}, 8) == "monsoon"
    assert f({"weather_code": 61, "precipitation": 5}, 1) == "rain"
    assert f({"weather_code": 3, "cloud_cover": 80}, 5) == "cloudy"
    assert f({"weather_code": 0, "cloud_cover": 5}, 5) == "clear"


def test_simulation_endpoint(client):
    d = client.get("/api/simulation?dow=4&weather=fog&ramadan=true").get_json()
    assert len(d["hours"]) == 72 and len(d["routes"]) > 40
    assert d["hours"][8]["density"] > d["hours"][3]["density"]          # rush hour busier than 3 am
    assert all(abs(sum(r["km"]) - r["total"]) < 0.2 for r in d["routes"])
