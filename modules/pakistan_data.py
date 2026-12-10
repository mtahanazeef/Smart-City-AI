"""Real Pakistani traffic counts (Punjab C&W Traffic Summary, imported by tools/import_punjab_aadt.py).
Annual-average DAILY counts per station and vehicle class - real, but NOT hourly."""
from pathlib import Path
import pandas as pd

CSV = Path(__file__).resolve().parents[1] / "data" / "pakistan" / "punjab_aadt.csv"
GROUPS = {"Motorcycles & rickshaws": ["motorcycle_rickshaw"], "Cars & pickups": ["car_pickup"],
          "Minibuses & wagons": ["minibus_wagon"], "Buses": ["bus"],
          "Trucks": ["truck_2ax", "truck_3ax", "truck_4ax", "truck_5ax", "truck_6ax"],
          "Tractors & trailers": ["tractor", "tractor_trolley", "trailer"]}


def summary():
    if not CSV.exists():
        return {"available": False}
    d = pd.read_csv(CSV)
    d = d[(d.check_ok) & (d.motorized_total > 0)]                    # keep only rows whose class columns add up
    if d.empty:
        return {"available": False}
    latest = d[d.year == d.year.max()] if d.year.notna().any() else d
    mix = {k: int(latest[c].to_numpy().sum()) for k, c in GROUPS.items()}
    tot = sum(mix.values()) or 1
    top = latest.nlargest(8, "motorized_total")
    return {"available": True, "years": sorted(int(y) for y in d.year.dropna().unique()), "year": int(latest.year.max()) if latest.year.notna().any() else None,
            "stations": int(len(latest)), "median_aadt": int(latest.motorized_total.median()), "max_aadt": int(latest.motorized_total.max()),
            "mix_pct": {k: round(100 * v / tot, 1) for k, v in mix.items()},
            "busiest": [{"station": r.station, "road": r.description, "aadt": int(r.motorized_total)} for r in top.itertuples()]}
