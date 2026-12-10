"""Pakistan-specific conditions layered on top of the learned model.

IMPORTANT: these are EXPERT ASSUMPTIONS written from general knowledge of Pakistani road conditions, not effects
learned from data (no Pakistani hourly dataset was available). Every number below can be edited. They change how
slow roads and cities are in the route planner and which alerts the signal expert system raises.

  fog          dense winter fog on the Punjab / Islamabad plains, worst 21:00-10:00; motorways slow or close
  monsoon      heavy rain: mountain and provincial roads slow (landslides, flooded underpasses), cities flood
  friday_prayer  Friday 12:00-14:00: traffic jams around mosques in every city (automatic)
  ramadan      shifted daily rhythm: late start, pre-iftar rush 16-18h, quiet iftar 19-20h, busy late night
"""
FOG_PROVINCES = {"Punjab", "Islamabad", "ICT"}                    # plains where winter fog is common
FOG_HOURS = set(range(21, 24)) | set(range(0, 11))
FRIDAY = (12, 14)

# Ramadan load multiplier by hour (1.0 = the usual pattern)
RAMADAN = {**{h: 0.65 for h in range(6, 10)}, **{h: 0.9 for h in range(10, 15)}, 15: 1.1, 16: 1.3, 17: 1.4, 18: 1.35,
           19: 0.45, 20: 0.6, 21: 1.1, 22: 1.2, 23: 1.2, 0: 1.15, 1: 1.1, 2: 0.9, 3: 0.7, 4: 0.5}

MONSOON_ROAD = {"motorway": 1.05, "national": 1.15, "provincial": 1.35, "mountain": 1.6}
FOG_ROAD = {"motorway": 2.2, "national": 1.45, "provincial": 1.25, "mountain": 1.0}


def conditions(hour, dow, weather, ramadan=False):
    """-> {"load_mult","urban_mult","road_mult":{class: x},"fog_provinces":[...],"notes":[...]}"""
    load, urban, road, notes, fog = 1.0, 1.0, {}, [], []
    if weather == "fog" and hour in FOG_HOURS:
        road = dict(FOG_ROAD); fog = sorted(FOG_PROVINCES)
        notes.append("Dense fog on the Punjab / Islamabad plains: motorways ~2x slower (they are often closed at night and dawn).")
    elif weather == "fog":
        notes.append("Fog is usually lifting by late morning: no extra delay assumed at this hour.")
    if weather == "monsoon":
        road = dict(MONSOON_ROAD); urban = 1.5
        notes.append("Monsoon: flooded underpasses in cities (+50% city delay) and landslide risk on mountain roads (+60%).")
    if dow == 4 and FRIDAY[0] <= hour < FRIDAY[1]:
        urban *= 1.35; load *= 1.1
        notes.append("Friday prayer (12:00-14:00): congestion around mosques, +35% city delay.")
    if ramadan:
        m = RAMADAN.get(hour, 1.0)
        load *= m
        notes.append(f"Ramadan timings: traffic at this hour is about {m:.2f}x the usual level"
                     + (" (pre-iftar rush)" if hour in (16, 17, 18) else " (iftar, streets quiet)" if hour in (19, 20) else "") + ".")
    return {"load_mult": round(load, 3), "urban_mult": round(urban, 3), "road_mult": road, "fog_provinces": fog, "notes": notes}
