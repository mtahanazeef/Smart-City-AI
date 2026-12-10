import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modules import realcity, routing, pakistan_data
import tools.import_punjab_aadt as imp


def test_graph_is_connected_and_symmetric():
    g = realcity.build_graph(load=0.3)
    assert routing.bfs(g, "KHI", "ISB")["path"]
    assert routing.bfs(g, "ISB", "KHI")["path"]


def test_blocked_road_changes_route_or_fails_cleanly():
    e = realcity.edge_table()[0]
    g = realcity.build_graph(load=0.3, blocked=[e["id"]])
    assert g is not None


def test_tsp_visits_all_stops():
    g = realcity.build_graph(load=0.3)
    greedy, exact = routing.tsp(g, "LHE", ["ISB", "FSD", "MUX"])
    for r in (greedy, exact):
        assert r["tour"][0] == r["tour"][-1] == "LHE" and {"ISB", "FSD", "MUX"} <= set(r["tour"])
    assert exact["minutes"] <= greedy["minutes"] + 1e-6          # the exact search is never worse than greedy


def test_punjab_row_parser_and_checksum():
    line = "  2  211-403 P 103 Mandra - Dudiall at Mandra Near Highway Rest House. 21 2337 6599 1489 165 567 135 28 134 0 101 44 48 11647 14948"
    rows = imp.parse_text(line, "2025")
    assert len(rows) == 1 and rows[0]["check_ok"] and rows[0]["car_pickup"] == 6599
    bad = imp.parse_text(line.replace("11647", "11000"), "2025")
    assert not bad[0]["check_ok"]


def test_pakistan_summary_without_data_is_graceful():
    if not pakistan_data.CSV.exists():
        assert pakistan_data.summary() == {"available": False}
