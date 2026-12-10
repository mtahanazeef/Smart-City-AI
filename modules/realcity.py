"""Pakistan road-network model: major cities of every province joined by the real motorways
and national highways.

Cities are real (approximate GPS coordinates and 2023-census-order populations in millions);
road links are the real corridors (M-2, M-9, N-5, N-25, N-35 KKH ...).  Lengths are computed
from the coordinates times a road-circuity factor, so they are APPROXIMATE (+/- 10-15%).
Speeds come from the road class.  Congestion slows each road through a BPR-style delay, and big
cities add an urban transit delay that grows with population.

Adding a city or road is one line in CITIES / ROADS below.
"""
import math

# code: (name, province, lat, lon, population in millions)
CITIES = {
    # Sindh
    "KHI": ("Karachi", "Sindh", 24.8607, 67.0011, 20.4), "HYD": ("Hyderabad", "Sindh", 25.3960, 68.3578, 2.2),
    "SKR": ("Sukkur", "Sindh", 27.7052, 68.8574, 0.5), "LRK": ("Larkana", "Sindh", 27.5570, 68.2141, 0.5),
    "NWB": ("Nawabshah", "Sindh", 26.2483, 68.4100, 0.4), "MPK": ("Mirpur Khas", "Sindh", 25.5251, 69.0159, 0.3),
    "JCB": ("Jacobabad", "Sindh", 28.2769, 68.4514, 0.2), "THT": ("Thatta", "Sindh", 24.7461, 67.9244, 0.2),
    # Balochistan
    "QTA": ("Quetta", "Balochistan", 30.1798, 66.9750, 1.6), "GWD": ("Gwadar", "Balochistan", 25.1216, 62.3254, 0.2),
    "KZD": ("Khuzdar", "Balochistan", 27.8000, 66.6167, 0.2), "TBT": ("Turbat", "Balochistan", 26.0012, 63.0544, 0.2),
    "ZHB": ("Zhob", "Balochistan", 31.3408, 69.4493, 0.1), "SIB": ("Sibi", "Balochistan", 29.5430, 67.8773, 0.1),
    "CHM": ("Chaman", "Balochistan", 30.9210, 66.4597, 0.1), "HUB": ("Hub", "Balochistan", 25.0450, 66.8800, 0.3),
    # Punjab
    "LHE": ("Lahore", "Punjab", 31.5497, 74.3436, 13.0), "FSD": ("Faisalabad", "Punjab", 31.4504, 73.1350, 3.7),
    "RWP": ("Rawalpindi", "Punjab", 33.5651, 73.0169, 2.5), "MUX": ("Multan", "Punjab", 30.1575, 71.5249, 2.1),
    "GRW": ("Gujranwala", "Punjab", 32.1877, 74.1945, 2.3), "SKT": ("Sialkot", "Punjab", 32.4945, 74.5229, 0.7),
    "BWP": ("Bahawalpur", "Punjab", 29.3956, 71.6836, 0.8), "SGD": ("Sargodha", "Punjab", 32.0836, 72.6711, 0.7),
    "SKP": ("Sheikhupura", "Punjab", 31.7167, 73.9850, 0.5), "JHG": ("Jhang", "Punjab", 31.2681, 72.3181, 0.4),
    "GRT": ("Gujrat", "Punjab", 32.5731, 74.0789, 0.4), "RYK": ("Rahim Yar Khan", "Punjab", 28.4202, 70.2952, 0.4),
    "SWL": ("Sahiwal", "Punjab", 30.6682, 73.1114, 0.3), "DGK": ("Dera Ghazi Khan", "Punjab", 30.0489, 70.6455, 0.4),
    "OKR": ("Okara", "Punjab", 30.8138, 73.4534, 0.3), "KSR": ("Kasur", "Punjab", 31.1187, 74.4467, 0.4),
    "MWI": ("Mianwali", "Punjab", 32.5839, 71.5370, 0.2), "JLM": ("Jhelum", "Punjab", 32.9425, 73.7257, 0.2),
    "ATK": ("Attock", "Punjab", 33.7667, 72.3667, 0.1), "KWL": ("Khanewal", "Punjab", 30.3017, 71.9321, 0.2),
    # Islamabad Capital Territory
    "ISB": ("Islamabad", "Islamabad", 33.6844, 73.0479, 1.2),
    # Khyber Pakhtunkhwa
    "PEW": ("Peshawar", "Khyber Pakhtunkhwa", 34.0151, 71.5249, 2.3), "MDN": ("Mardan", "Khyber Pakhtunkhwa", 34.1989, 72.0231, 0.4),
    "ATD": ("Abbottabad", "Khyber Pakhtunkhwa", 34.1688, 73.2215, 0.2), "MNS": ("Mansehra", "Khyber Pakhtunkhwa", 34.3333, 73.2000, 0.1),
    "MGA": ("Mingora (Swat)", "Khyber Pakhtunkhwa", 34.7717, 72.3600, 0.4), "KHT": ("Kohat", "Khyber Pakhtunkhwa", 33.5869, 71.4414, 0.2),
    "BNU": ("Bannu", "Khyber Pakhtunkhwa", 32.9889, 70.6056, 0.1), "DIK": ("Dera Ismail Khan", "Khyber Pakhtunkhwa", 31.8626, 70.9019, 0.3),
    "NSR": ("Nowshera", "Khyber Pakhtunkhwa", 34.0153, 71.9747, 0.1), "CTL": ("Chitral", "Khyber Pakhtunkhwa", 35.8518, 71.7864, 0.05),
    "HRP": ("Haripur", "Khyber Pakhtunkhwa", 33.9946, 72.9333, 0.1),
    # Gilgit-Baltistan
    "GIL": ("Gilgit", "Gilgit-Baltistan", 35.9208, 74.3080, 0.2), "SKD": ("Skardu", "Gilgit-Baltistan", 35.2971, 75.6333, 0.05),
    "CHL": ("Chilas", "Gilgit-Baltistan", 35.4128, 74.0956, 0.05), "SST": ("Sost (Khunjerab)", "Gilgit-Baltistan", 36.6928, 74.8200, 0.01),
    # Azad Jammu & Kashmir
    "MZF": ("Muzaffarabad", "Azad Kashmir", 34.3700, 73.4711, 0.2), "MPR": ("Mirpur (AJK)", "Azad Kashmir", 33.1478, 73.7519, 0.4),
    "KTL": ("Kotli", "Azad Kashmir", 33.5183, 73.9022, 0.1),
}
NODES = {k: (v[0], v[2], v[3]) for k, v in CITIES.items()}          # code -> (name, lat, lon)
PROVINCE = {k: v[1] for k, v in CITIES.items()}
POP = {k: v[4] for k, v in CITIES.items()}

# class -> (free-flow km/h, circuity factor, typical share of the corridor load)
CLASSES = {"motorway": (110, 1.15, 1.00), "national": (75, 1.20, 0.85),
           "provincial": (55, 1.25, 0.65), "mountain": (42, 1.45, 0.50)}

# (city, city, road, class[, real road length in km])  - length is computed from coordinates unless given
ROADS = [
    # motorways
    ("KHI", "HYD", "M-9", "motorway", 165), ("LHE", "ISB", "M-2", "motorway", 367), ("ISB", "PEW", "M-1", "motorway", 170),
    ("FSD", "SKP", "M-3", "motorway"), ("SKP", "LHE", "M-2 / N-5", "motorway"), ("MUX", "KWL", "M-4", "motorway"),
    ("KWL", "JHG", "M-4", "motorway"), ("JHG", "FSD", "M-4", "motorway"), ("SKR", "RYK", "M-5", "motorway"),
    ("RYK", "BWP", "M-5", "motorway"), ("BWP", "MUX", "M-5", "motorway"), ("LHE", "SKT", "M-11", "motorway"),
    ("ISB", "HRP", "M-1 / M-15", "motorway"), ("HRP", "ATD", "M-15", "motorway"), ("MDN", "MGA", "M-16 Swat", "motorway"),
    ("PEW", "MDN", "M-1 / N-5", "motorway"),
    # national highways
    ("KHI", "THT", "N-5", "national"), ("THT", "HYD", "N-5", "national"), ("HYD", "NWB", "N-5", "national"),
    ("NWB", "SKR", "N-5", "national"), ("HYD", "MPK", "N-5 / N-55", "national"), ("NWB", "LRK", "N-55", "national"),
    ("LRK", "SKR", "N-55", "national"), ("SKR", "JCB", "N-65", "national"), ("JCB", "SIB", "N-65", "national"),
    ("SIB", "QTA", "N-65 Bolan", "national"), ("KHI", "HUB", "N-25", "national"), ("HUB", "KZD", "N-25", "national"),
    ("KZD", "QTA", "N-25", "national"), ("QTA", "CHM", "N-25", "national"), ("QTA", "ZHB", "N-50", "national"),
    ("ZHB", "DIK", "N-50", "national"), ("HUB", "GWD", "N-10 Coastal", "national"), ("GWD", "TBT", "N-10", "national"),
    ("TBT", "KZD", "N-85", "national"),
    ("LHE", "GRW", "N-5 GT Road", "national"), ("GRW", "GRT", "N-5", "national"), ("GRT", "JLM", "N-5", "national"),
    ("JLM", "RWP", "N-5", "national"), ("RWP", "ISB", "Islamabad Expressway", "national"), ("GRW", "SKT", "N-?", "national"),
    ("GRW", "SKP", "N-?", "national"), ("LHE", "KSR", "N-?", "national"), ("LHE", "OKR", "N-5", "national"),
    ("OKR", "SWL", "N-5", "national"), ("SWL", "KWL", "N-5", "national"), ("KWL", "MUX", "N-5", "national"),
    ("PEW", "NSR", "N-5", "national"), ("NSR", "ATK", "N-5", "national"), ("ATK", "RWP", "N-5", "national"),
    ("NSR", "MDN", "N-?", "national"), ("FSD", "SGD", "N-?", "national"), ("SGD", "JHG", "N-?", "national"),
    ("SGD", "MWI", "N-?", "national"), ("MWI", "DIK", "N-55 Indus Hwy", "national"), ("DIK", "BNU", "N-55", "national"),
    ("BNU", "KHT", "N-55", "national"), ("KHT", "PEW", "N-55", "national"), ("MUX", "DGK", "N-70", "national"),
    ("DGK", "DIK", "N-55", "national"), ("DGK", "RYK", "N-55 Indus Hwy", "national"), ("MPR", "JLM", "N-?", "national"),
    ("ISB", "MPR", "Kashmir Hwy", "national"), ("SWL", "FSD", "N-?", "national"),
    # provincial / link roads
    ("ATD", "MNS", "N-35 KKH", "provincial"), ("ATD", "MZF", "N-?", "provincial"), ("MNS", "MZF", "N-?", "provincial"),
    ("MPR", "KTL", "AJK road", "provincial"), ("KTL", "RWP", "AJK road", "provincial"), ("KHT", "ISB", "Kohat Rd", "provincial"),
    ("KSR", "OKR", "Link road", "provincial"), ("KSR", "SWL", "Link road", "provincial"),
    # mountain roads (Karakoram Highway and valleys)
    ("MNS", "CHL", "N-35 KKH", "mountain"), ("CHL", "GIL", "N-35 KKH", "mountain"), ("GIL", "SST", "N-35 KKH", "mountain"),
    ("GIL", "SKD", "Skardu Rd", "mountain"), ("MGA", "CTL", "N-45 Chitral", "mountain"),
]
MAX_SPEED = max(v[0] for v in CLASSES.values())
LOAD_LEVEL = (0.30, 0.65, 0.95)       # typical load (volume/capacity) of Low / Medium / High traffic


def haversine_km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (NODES[a][1], NODES[a][2], NODES[b][1], NODES[b][2]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def edge_key(u, v):
    return "-".join(sorted((u, v)))


def edge_table():
    rows = []
    for u, v, name, cls, *real_km in ROADS:
        speed, circ, load = CLASSES[cls]
        km = float(real_km[0]) if real_km else round(haversine_km(u, v) * circ, 1)
        rows.append({"id": edge_key(u, v), "u": u, "v": v, "road": name, "class": cls, "km": km,
                     "free_flow_min": round(km / speed * 60, 2), "load_share": load, "measured": False})
    return rows


def congestion_multiplier(load, edge_load_share, severity=1.0):
    """BPR-style delay on open intercity roads: travel time = free-flow * (1 + 0.15 * x^3), x = load * road share.
    (Gentle on purpose: long-distance highways flow freely; most delay happens in and around cities, see urban_delay_min.)"""
    x = min(1.2, load * edge_load_share)
    return 1.0 + 0.15 * severity * x ** 3


def urban_delay_min(code, load, severity=1.0):
    """Minutes lost passing through a city: grows with sqrt(population) and with traffic load."""
    return 3.0 * math.sqrt(POP[code]) * load * severity


def road_factor(e, effects):
    """Extra slow-down on one road from Pakistan conditions (fog only on the plains, monsoon on all roads)."""
    if not effects:
        return 1.0
    x = effects.get("road_mult", {}).get(e["class"], 1.0) * effects.get("edge_mult", {}).get(e["id"], 1.0)   # + community reports
    fog = effects.get("fog_provinces")
    if fog and not (PROVINCE[e["u"]] in fog or PROVINCE[e["v"]] in fog):
        return effects.get("edge_mult", {}).get(e["id"], 1.0)
    return x


def build_graph(load=0.0, emergency=False, blocked=(), effects=None):
    """Adjacency {city: [(neighbour, minutes, edge_id), ...]} for the current traffic load.
    Emergency vehicles feel only ~35% of congestion and urban delay (sirens, cleared lanes)."""
    blocked, sev = set(blocked), (0.35 if emergency else 1.0)
    g = {n: [] for n in NODES}
    for e in edge_table():
        if e["id"] in blocked:
            continue
        m = congestion_multiplier(load, e["load_share"], sev)
        urban = (urban_delay_min(e["u"], load, sev) + urban_delay_min(e["v"], load, sev)) / 2
        road_x = urban_x = 1.0
        if effects:                       # Pakistan conditions (fog, monsoon, Friday prayer) - see modules/pk_factors.py
            road_x = road_factor(e, effects)
            urban_x = effects.get("urban_mult", 1.0)
        minutes = round(e["free_flow_min"] * m * road_x * (0.9 if emergency else 1.0) + urban * urban_x, 3)
        g[e["u"]].append((e["v"], minutes, e["id"]))
        g[e["v"]].append((e["u"], minutes, e["id"]))
    return g


def heuristic(a, b):
    """Straight-line distance at the fastest road speed (minutes): never overestimates, so A* stays optimal."""
    return haversine_km(a, b) / MAX_SPEED * 60 * 0.9
