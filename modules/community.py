"""Community data: road reports from users, "how long did it really take?" feedback, and live-weather mapping.

Stored in SQLite (data/community.db, or the path in SMARTCITY_COMMUNITY_DB). On Render's free tier the disk is wiped on every
deploy, so set that variable to a persistent disk path (or move to a hosted database) to keep reports for good.
Reports expire after a few hours; they only slow a road down or, when two different people agree, close it.
"""
import os
import sqlite3
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KINDS = {  # kind -> (hours it stays active, slow-down multiplier, label)
    "jam": (2, 1.6, "Heavy jam"), "accident": (3, 2.0, "Accident"),
    "flood": (6, 2.5, "Flooded road"), "closure": (6, 3.0, "Road closed / roadworks"),
}
CLOSE_AT = 2          # distinct reporters needed before a flood/closure removes the road from routing


def _db():
    path = os.environ.get("SMARTCITY_COMMUNITY_DB", str(ROOT / "data" / "community.db"))
    con = sqlite3.connect(path, timeout=5)
    con.row_factory = sqlite3.Row
    con.executescript("""
      CREATE TABLE IF NOT EXISTS reports(id INTEGER PRIMARY KEY, ts REAL, edge TEXT, kind TEXT, who TEXT, note TEXT);
      CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY, ts REAL, start TEXT, goal TEXT, hour INT, dow INT,
                                          weather TEXT, predicted REAL, actual REAL);""")
    return con


def add_report(edge, kind, who, note=""):
    if kind not in KINDS:
        raise ValueError("unknown report type")
    now = time.time()
    with _db() as con:
        dup = con.execute("SELECT 1 FROM reports WHERE edge=? AND kind=? AND who=? AND ts>?",
                          (edge, kind, who, now - 1800)).fetchone()
        if dup:
            raise ValueError("You already reported this road recently - thank you.")
        con.execute("INSERT INTO reports(ts,edge,kind,who,note) VALUES(?,?,?,?,?)", (now, edge, kind, who, note[:140]))


def active():
    now, out = time.time(), {}
    with _db() as con:
        for r in con.execute("SELECT * FROM reports WHERE ts>?", (now - 6 * 3600,)):
            hrs = KINDS[r["kind"]][0]
            if now - r["ts"] <= hrs * 3600:
                d = out.setdefault((r["edge"], r["kind"]), {"edge": r["edge"], "kind": r["kind"], "who": set(), "last": 0})
                d["who"].add(r["who"]); d["last"] = max(d["last"], r["ts"])
    return [{"edge": d["edge"], "kind": d["kind"], "label": KINDS[d["kind"]][2], "people": len(d["who"]),
             "minutes_ago": int((now - d["last"]) / 60)} for d in out.values()]


def effects():
    """(edge multipliers, edges to close) from the active reports."""
    mult, closed = {}, set()
    for r in active():
        if r["kind"] in ("flood", "closure") and r["people"] >= CLOSE_AT:
            closed.add(r["edge"])
        else:
            mult[r["edge"]] = max(mult.get(r["edge"], 1.0), KINDS[r["kind"]][1])
    return mult, closed


def add_feedback(start, goal, hour, dow, weather, predicted, actual):
    if not (1 <= actual <= 3000 and 1 <= predicted <= 3000):
        raise ValueError("Trip time must be between 1 minute and 50 hours.")
    with _db() as con:
        con.execute("INSERT INTO feedback(ts,start,goal,hour,dow,weather,predicted,actual) VALUES(?,?,?,?,?,?,?,?)",
                    (time.time(), start, goal, hour, dow, weather, predicted, actual))


def feedback_stats():
    with _db() as con:
        rows = con.execute("SELECT predicted, actual FROM feedback").fetchall()
    if not rows:
        return {"n": 0}
    errs = [abs(r["predicted"] - r["actual"]) / r["actual"] * 100 for r in rows]
    bias = sum((r["predicted"] - r["actual"]) / r["actual"] * 100 for r in rows) / len(rows)
    return {"n": len(rows), "mean_abs_error_pct": round(sum(errs) / len(errs), 1), "bias_pct": round(bias, 1)}


def weather_from_open_meteo(cur, month):
    """Map Open-Meteo 'current' values to this app's weather names (fog / monsoon / rain / cloudy / clear)."""
    code, rain = int(cur.get("weather_code", 0)), float(cur.get("precipitation", 0) or 0)
    vis, cloud = cur.get("visibility"), float(cur.get("cloud_cover", 0) or 0)
    if code in (45, 48) or (vis is not None and vis < 1000):
        return "fog"
    if rain >= 2.5 and 6 <= month <= 9:
        return "monsoon"
    if rain >= 0.2 or 51 <= code <= 67 or 80 <= code <= 82 or code >= 95:
        return "rain"
    return "cloudy" if cloud >= 60 else "clear"
