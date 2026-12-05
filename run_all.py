"""Run the project modules and save every result (text + figures) into outputs/.

    python run_all.py            # all available modules
    python run_all.py 1 2 3      # only some modules
"""
import sys
import warnings
import json

warnings.filterwarnings("ignore")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from modules import common
from modules.common import OUT_DIR, LEVELS, COORDS, PLACE_NAMES, build_city, edge_list

LOG = []


def say(*a):
    line = " ".join(str(x) for x in a)
    print(line)
    LOG.append(line)


def head(t):
    say("\n" + "=" * 70 + f"\n{t}\n" + "=" * 70)


def save(fig, name):
    fig.savefig(OUT_DIR / name, dpi=130, bbox_inches="tight")
    plt.close(fig)
    say(f"[saved] outputs/{name}")


def draw_city(ax, graph, paths=(), title=""):
    for u, v in edge_list():
        (x1, y1), (x2, y2) = COORDS[u], COORDS[v]
        ax.plot([x1, x2], [y1, y2], color="#bbb", lw=2, zorder=1)
        ax.text((x1 + x2) / 2, (y1 + y2) / 2, dict(graph[u])[v], fontsize=7, color="#666", ha="center")
    for (path, color, label) in paths:
        xs, ys = zip(*[COORDS[n] for n in path])
        ax.plot(xs, ys, color=color, lw=4, alpha=0.8, label=label, zorder=2)
    for n, (x, y) in COORDS.items():
        ax.scatter(x, y, s=500, color="#1a73e8", zorder=3)
        ax.text(x, y, n, color="white", ha="center", va="center", fontweight="bold", zorder=4)
    ax.set_title(title)
    ax.axis("off")
    ax.legend(loc="lower left", fontsize=8)


# --------------------------------------------------------------------- modules
def module1():
    from modules import m01_agents as m
    head("MODULE 1: Intelligent agents and knowledge representation")
    say(pd.DataFrame(m.compare_agents()).to_string(index=False))
    kb, derived = m.demo_knowledge_base()
    say("\nKnowledge base inference (facts + rules):")
    for cond, concl in derived:
        say(f"  {' & '.join(cond)}  =>  {concl}")
    say("\nCourse topics:")
    for k, v in m.TOPIC_NOTES:
        say(f"  - {k}: {v}")


def module2():
    from modules import m02_search as m
    head("MODULE 2: Uninformed search (BFS / DFS / UCS) on the city map")
    g = build_city()
    rows, paths = [], []
    for name, f, col in (("BFS", m.bfs, "#34a853"), ("DFS", m.dfs, "#ea4335"), ("UCS", m.ucs, "#1a73e8")):
        r = f(g, "A", "G")
        rows.append({"Algorithm": name, "Route": "-".join(r["path"]), "Edges": r["hops"],
                     "Cost (min)": r["cost"], "Nodes expanded": r["expanded"]})
        paths.append((r["path"], col, name))
    say(pd.DataFrame(rows).to_string(index=False))
    fig, ax = plt.subplots(figsize=(6.5, 6))
    draw_city(ax, g, paths[::-1], "Routes A (City Hall) -> G (Airport)")
    save(fig, "m02_routes.png")
    acts, final = m.vacuum_solve()
    say(f"\nVacuum world: start (A,dirty,dirty) -> actions {acts} -> {final}")


def module3():
    from modules import m03_adversarial as m
    head("MODULE 3: Adversarial search (Minimax vs Alpha-Beta)")
    duel = m.TrafficDuel()
    c = m.compare(duel, duel.initial())
    say("Traffic duel :", json.dumps(c))
    tree = m.build_tree(duel, duel.initial(), True)
    say("\nGame tree (green times in seconds; X = pruned):")
    say("\n".join(m.render_tree(tree, max_depth=2)))
    t = m.TicTacToe()
    c2 = m.compare(t, m.tictactoe_state())
    say("\nTic-Tac-Toe  :", json.dumps(c2))
    # bar chart of explored nodes
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.4))
    for a, (title, res) in zip(ax, (("Traffic duel", c), ("Tic-Tac-Toe", c2))):
        vals = [res["minimax"]["nodes"], res["alphabeta"]["nodes"]]
        a.bar(["Minimax", "Alpha-Beta"], vals, color=["#9aa0a6", "#1a73e8"])
        a.set_title(f"{title}: nodes explored")
        for i, v in enumerate(vals):
            a.text(i, v, f"{v:,}", ha="center", va="bottom")
    fig.tight_layout()
    save(fig, "m03_nodes.png")


def module4():
    from modules import m04_informed as m
    from modules import m02_search as m2
    head("MODULE 4: Informed search and optimisation")
    g = build_city()
    rows = []
    for name, f in (("BFS", m2.bfs), ("DFS", m2.dfs), ("UCS", m2.ucs), ("Greedy", m.greedy_best_first), ("A*", m.astar)):
        r = f(g, "A", "G")
        rows.append({"Algorithm": name, "Route": "-".join(r["path"]), "Cost (min)": r["cost"], "Expanded": r["expanded"]})
    say(pd.DataFrame(rows).to_string(index=False))
    h = m.hill_climb_route(g, "A", "G")
    say(f"\nHill climbing: {'-'.join(h['initial'])} ({h['initial_cost']}) -> {'-'.join(h['path'])} ({h['cost']})")
    stops = ["A", "B", "F", "H", "I"]
    say("TSP greedy :", m.tsp_greedy(g, "A", stops))
    say("TSP A*     :", m.tsp_astar(g, "A", stops))
    say("TSP brute  :", m.tsp_bruteforce(g, "A", stops), "(check: A* must match)")
    q = m.eight_queens_hill_climbing()
    say("\n8-Queens hill climbing:", q)
    s = m.scramble_puzzle()
    a, b = m.eight_puzzle_astar(s), m.eight_puzzle_bfs_expanded(s)
    say(f"8-Puzzle {s}: A* solves in {a['length']} moves expanding {a['expanded']} states; BFS expands {b['expanded']}")
    say("\n" + pd.DataFrame(m.THEORY_TABLE).to_string(index=False))
    fig, ax = plt.subplots(figsize=(6.5, 6))
    ar = m.astar(g, "A", "G")
    draw_city(ax, g, [(ar["path"], "#1a73e8", "A* route")], "A* optimal route A -> G")
    save(fig, "m04_astar.png")
    fig, ax = plt.subplots(figsize=(4, 4))
    board = np.zeros((8, 8))
    board[::2, ::2] = board[1::2, 1::2] = 1
    ax.imshow(board, cmap="Pastel1")
    for r, c in enumerate(q["solution"]):
        ax.text(c, r, "Q", ha="center", va="center", fontsize=18, fontweight="bold")
    ax.set_title("8 Queens solved by hill climbing")
    ax.axis("off")
    save(fig, "m04_queens.png")


def module5():
    from modules import m05_expert_fuzzy as m
    head("MODULE 5: Expert system and fuzzy logic")
    es = m.build_traffic_expert_system()
    facts, trace = es.infer({"rain": 1, "rush_hour": 0.9, "accident_reported": 0.9, "ambulance_detected": 1})
    say("Expert system trace:\n  " + "\n  ".join(trace))
    rows = []
    for name, v, d, w, e in (("Low traffic", 10, 15, 8, False), ("Medium", 50, 50, 50, False),
                             ("High", 90, 90, 100, False), ("Emergency", 50, 50, 50, True)):
        g, info = m.fuzzy_green_time(v, d, w, e)
        rows.append({"Scenario": name, "vehicles": v, "density %": d, "waiting s": w, "Green time (s)": g, "mode": info["mode"]})
    say("\n" + pd.DataFrame(rows).to_string(index=False))
    save(m.membership_figure(), "m05_membership.png")
    save(m.surface_figure(), "m05_surface.png")
    save(m.set_ops_figure(), "m05_setops.png")


def module6():
    from modules import m06_ml as m
    head("MODULE 6: Machine learning (SVM + K-Means) on the real I-94 data")
    df = common.load_data()
    say(f"Rows: {len(df):,}  period: {df.datetime.min().date()} to {df.datetime.max().date()}")
    q1, q2 = df.attrs["thresholds"]
    say(f"Levels from volume terciles: Low <= {q1:.0f} < Medium <= {q2:.0f} < High vehicles/hour")
    model, sc, res = m.train_svm(df)
    say(f"SVM accuracy {res['accuracy']:.3f} on {res['test_rows']:,} held-out rows ({res['n_support_vectors']} support vectors)")
    say(np.array(res["confusion"]))
    m.save_metrics({"svm_accuracy": res["accuracy"]})
    X, y, hh, dd, Z, acc = m.svm_boundary_data(df)
    fig, ax = plt.subplots(figsize=(7, 3.8))
    ax.contourf(hh, dd, Z, alpha=0.3, cmap="RdYlGn_r", levels=[-0.5, 0.5, 1.5, 2.5])
    ax.scatter(X[:, 0] + np.random.RandomState(0).uniform(-.3, .3, len(X)), X[:, 1], c=y, cmap="RdYlGn_r", s=5)
    ax.set_xlabel("hour of day"); ax.set_ylabel("day of week (0=Mon)"); ax.set_title("SVM decision regions (RBF kernel)")
    save(fig, "m06_svm_regions.png")
    d, summary = m.kmeans_patterns(df)
    say("\nK-Means patterns:\n" + summary.to_string())
    fig, ax = plt.subplots(figsize=(6, 3.8))
    sc_ = ax.scatter(d.hour + np.random.RandomState(1).uniform(-.3, .3, len(d)), d.traffic_volume, c=d.cluster, s=2, cmap="viridis")
    ax.set_xlabel("hour"); ax.set_ylabel("vehicles/hour"); ax.set_title("K-Means traffic clusters (k=3)")
    save(fig, "m06_kmeans.png")


def module7():
    from modules import m07_ann as m
    head("MODULE 7: Neural network (backpropagation) - next-hour congestion")
    df = common.load_data()
    ex = m.one_update_demo(df)
    say("One forward pass + one weight update:", json.dumps(ex))
    Xs, y, p, hist, acc = m.perceptron_demo(df)
    say(f"Perceptron (Low vs High): accuracy {acc:.3f}, epochs to converge {len(hist)}")
    model, h, res = m.train_ann(df)
    say(f"ANN {res['architecture']}: test accuracy {res['accuracy']:.3f} "
        f"(persistence baseline {res['persistence_baseline']:.3f}, majority {res['majority_baseline']:.3f})")
    say(np.array(res["confusion"]))
    from modules.m06_ml import save_metrics
    save_metrics({"ann_accuracy": res["accuracy"], "persistence_baseline": res["persistence_baseline"]})
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.6))
    ax[0].plot(h["loss"]); ax[0].set_title("Training loss (cross-entropy)"); ax[0].set_xlabel("epoch")
    ax[1].plot(h["train_acc"], label="train"); ax[1].plot(h["val_acc"], label="test"); ax[1].legend()
    ax[1].set_title("Accuracy"); ax[1].set_xlabel("epoch")
    fig.tight_layout()
    save(fig, "m07_training.png")


def module8():
    from modules import m08_rl as m
    head("MODULE 8: Reinforcement learning (Q-learning signal agent)")
    agent, rewards = m.train(3000)
    summary = m.evaluate(agent)
    say(summary.to_string())
    say("\nLearned decisions:\n" + pd.DataFrame(m.example_decisions(agent)).to_string(index=False))
    qt = m.q_table_frame(agent)
    qt.to_csv(OUT_DIR / "m08_q_table.csv", index=False)
    say(f"\nQ-table: {len(qt)} visited states saved to outputs/m08_q_table.csv")
    save(m.reward_figure(rewards), "m08_reward.png")
    save(m.comparison_figure(summary), "m08_comparison.png")


def module9():
    import cv2
    from modules import m09_vision_robotics as m
    head("MODULE 9: Computer vision (YOLO vehicle detection) and robotics")
    det = m.VehicleDetector()
    rows = []
    for f in sorted(m.SAMPLES.glob("*.jpg")):
        img = cv2.imread(str(f))
        r = m.analyze_image(img, det)
        rows.append({"image": f.name, **{k: v for k, v in r["counts"].items()}, "traffic": r["traffic"]["level"], "fuzzy green (s)": r["green_seconds"]})
        cv2.imwrite(str(OUT_DIR / f"m09_{f.stem}_detected.jpg"), m.annotate(img, r["detections"]))
    say(pd.DataFrame(rows).to_string(index=False))
    say("[saved] outputs/m09_*_detected.jpg   (note: no ground-truth labels, so accuracy is checked by eye, not measured)")
    say("\nRobot (A* + sensing + re-planning), 5 random city scenarios:")
    res = []
    for seed in range(5):
        r = m.simulate_robot(seed)
        res.append({"seed": seed, "reached goal": r["success"], "steps": r["steps"], "best possible": r["optimal_steps"], "re-plans": r["replans"]})
        if seed == 0:
            save(m.robot_figure(r), "m09_robot.png")
    say(pd.DataFrame(res).to_string(index=False))


def module10():
    from modules import m10_data_science as m
    head("MODULE 10: Data science (collection -> preprocessing -> analysis -> visualisation -> ML)")
    rep = m.run_pipeline(use_cache=False)
    say("Preprocessing (real problems found in the raw file):")
    for st in rep["preprocessing"]["steps"]:
        say(f"  - {st['step']}: {st['found']:,}  ->  {st['action']}")
    say(f"  rows: {rep['preprocessing']['rows_raw']:,} raw -> {rep['preprocessing']['rows_clean']:,} clean")
    a = rep["analysis"]
    say("\nAnalysis:", json.dumps({k: v for k, v in a.items() if k != "heatmap"}))
    say("\nSQL (SQLite database data/smartcity.db):")
    for name, rows in rep["sql"].items():
        say(f"  {name}: {rows}")
    say("\nFeature importance (gradient boosting, test acc %.3f):" % rep["ml"]["gradient_boosting_accuracy"])
    for i in rep["ml"]["importance"][:5]:
        say(f"  {i['feature']:12s} {i['drop_in_accuracy']:.3f}")
    say("\nModel performance:", rep["models"])
    save(m.dashboard_figure(rep, common.load_data()), "m10_dashboard.png")


MODULES = {1: module1, 2: module2, 3: module3, 4: module4, 5: module5, 6: module6, 7: module7, 8: module8, 9: module9, 10: module10}

if __name__ == "__main__":
    wanted = [int(a) for a in sys.argv[1:]] or sorted(MODULES)
    for n in wanted:
        MODULES[n]()
    (OUT_DIR / "run_log.txt").write_text("\n".join(LOG))
    print("\nDone. Results in outputs/")
