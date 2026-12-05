"""Module 9: Computer vision and robotics.

Vision   : YOLOv5-nano (pretrained on COCO) run through OpenCV's DNN module detects cars, buses,
           motorcycles and trucks in a photo, a video frame or a webcam frame.  The vehicle count
           feeds the fuzzy signal controller (module 5).
Robotics : a simulated autonomous emergency robot receives a destination, finds a route (A*),
           senses obstacles that were NOT on its map, re-plans, and reaches the destination.

Model: data/models/yolov5n.onnx  (Ultralytics YOLOv5 v7.0, GPL-3.0 / AGPL) - acknowledge it in your report.
"""
import heapq
import json
import random
from pathlib import Path

import cv2
import numpy as np

from .common import ROOT, OUT_DIR

MODEL = ROOT / "data" / "models" / "yolov5n.onnx"
CUSTOM_MODEL = ROOT / "data" / "models" / "vehicles_pk.onnx"     # made by tools/train.py
CUSTOM_META = ROOT / "data" / "models" / "vehicles_pk.json"      # {"names": [...], "imgsz": 960}
SAMPLES = ROOT / "data" / "vision" / "samples"
VEHICLES = {2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}          # COCO class ids used by YOLO


# ------------------------------------------------------------------ vision
# Passenger-car units: how much road space a vehicle type uses compared with one car.
# These are ROUGH values from road-capacity studies for South Asian mixed traffic - tune them for your roads.
PCU = {"car": 1.0, "motorcycle": 0.4, "rickshaw": 0.8, "qingqi_rickshaw": 1.0, "loader_rickshaw": 1.2,
       "bus": 3.0, "truck": 3.0}
PALETTE = {"car": (66, 133, 244), "motorcycle": (52, 168, 83), "bus": (234, 67, 53), "truck": (251, 188, 5),
           "rickshaw": (171, 71, 188), "qingqi_rickshaw": (255, 112, 67), "loader_rickshaw": (0, 172, 193)}


def color_for(label):
    if label in PALETTE:
        return PALETTE[label]
    h = abs(hash(label))
    return (60 + h % 160, 60 + (h // 7) % 160, 60 + (h // 49) % 160)


class VehicleDetector:
    """YOLO vehicle detector on OpenCV DNN.

    * Default: pretrained COCO YOLOv5n (car, motorcycle, bus, truck).
    * If data/models/vehicles_pk.onnx + vehicles_pk.json exist (made by tools/train.py) the custom model
      is used automatically, with its own class names (rickshaw, qingqi_rickshaw, loader_rickshaw ...).
    * Understands both YOLOv5 (N x 5+nc) and YOLOv8/11 (4+nc x N) ONNX outputs.
    """

    def __init__(self, path=None, meta=None):
        if path is None:
            path, meta = (CUSTOM_MODEL, CUSTOM_META) if CUSTOM_MODEL.exists() and CUSTOM_META.exists() else (MODEL, None)
        if not Path(path).exists():
            raise FileNotFoundError(f"{path} missing - download yolov5n.onnx (see README)")
        self.custom = meta is not None
        if self.custom:
            m = json.loads(Path(meta).read_text())
            self.id2name = {i: n for i, n in enumerate(m["names"])}
            self.imgsz = int(m.get("imgsz", 640))
        else:
            self.id2name, self.imgsz = dict(VEHICLES), 640
        self.net = cv2.dnn.readNetFromONNX(str(path))
        self.model_name = Path(path).name

    @staticmethod
    def _letterbox(img, size):
        h, w = img.shape[:2]
        r = min(size / h, size / w)
        nh, nw = round(h * r), round(w * r)
        top, left = (size - nh) // 2, (size - nw) // 2
        canvas = np.full((size, size, 3), 114, np.uint8)
        canvas[top:top + nh, left:left + nw] = cv2.resize(img, (nw, nh))
        return canvas, r, left, top

    def _infer(self, img, conf):
        """One forward pass. Returns boxes (x, y, w, h in the given image's pixels), scores, class ids."""
        canvas, r, left, top = self._letterbox(img, self.imgsz)
        self.net.setInput(cv2.dnn.blobFromImage(canvas, 1 / 255.0, (self.imgsz, self.imgsz), swapRB=True))
        out = np.squeeze(self.net.forward())
        if out.shape[0] < out.shape[1]:                          # YOLOv8 layout (4+nc, N) -> (N, 4+nc)
            out = out.T
        nc = len(self.id2name) if self.custom else 80
        if out.shape[1] == 5 + nc:                               # YOLOv5 layout: x y w h objectness classes...
            cls_scores = out[:, 5:] * out[:, 4:5]
        elif out.shape[1] == 4 + nc:                             # YOLOv8 layout: x y w h classes...
            cls_scores = out[:, 4:]
        else:
            raise ValueError(f"model output has {out.shape[1]} values per box; expected {5 + nc} or {4 + nc} "
                             f"for {nc} classes - does vehicles_pk.json list the right class names?")
        cls = cls_scores.argmax(1)
        score = cls_scores[np.arange(len(out)), cls]
        keep = np.isin(cls, list(self.id2name)) & (score > conf)
        out, cls, score = out[keep], cls[keep], score[keep]
        boxes = np.stack([(out[:, 0] - out[:, 2] / 2 - left) / r, (out[:, 1] - out[:, 3] / 2 - top) / r,
                          out[:, 2] / r, out[:, 3] / r], 1) if len(out) else np.zeros((0, 4))
        return boxes, score, cls

    def detect(self, img_bgr, conf=0.35, iou=0.45, tiles=False, flip=False):
        """Returns [{'label','conf','box':[x,y,w,h]}, ...].

        tiles=True : also run on four overlapping crops, so small / distant vehicles are seen at ~2x size
        flip=True  : also run on the mirrored image and merge (test-time augmentation)
        Both cost extra time (5x / 2x) and usually find more small vehicles; measure with tools/evaluate.py."""
        H, W = img_bgr.shape[:2]
        parts = [self._infer(img_bgr, conf)]
        src = [0]                                                # 0 = whole-image pass, 1 = tile crop
        if flip:
            b, s, c = self._infer(np.ascontiguousarray(img_bgr[:, ::-1]), conf)
            if len(b):
                b[:, 0] = W - b[:, 0] - b[:, 2]
            parts.append((b, s, c))
            src.append(0)
        if tiles and max(H, W) >= 640:
            tw, th = int(W * 0.6), int(H * 0.6)
            for y0 in (0, H - th):
                for x0 in (0, W - tw):
                    b, s, c = self._infer(img_bgr[y0:y0 + th, x0:x0 + tw], conf)
                    if not len(b):
                        continue
                    b[:, 0] += x0
                    b[:, 1] += y0
                    # drop boxes cut by an interior tile border (they are partial vehicles)
                    cut = ((b[:, 0] <= x0 + 3) & (x0 > 0)) | ((b[:, 0] + b[:, 2] >= x0 + tw - 3) & (x0 + tw < W)) | \
                          ((b[:, 1] <= y0 + 3) & (y0 > 0)) | ((b[:, 1] + b[:, 3] >= y0 + th - 3) & (y0 + th < H))
                    parts.append((b[~cut], s[~cut], c[~cut]))
                    src.append(1)
        boxes = np.concatenate([p[0] for p in parts])
        score = np.concatenate([p[1] for p in parts])
        cls = np.concatenate([p[2] for p in parts])
        origin = np.concatenate([np.full(len(p[0]), k) for p, k in zip(parts, src)])
        if not len(boxes):
            return []
        idx = [int(i) for i in np.array(cv2.dnn.NMSBoxesBatched(boxes.tolist(), score.tolist(), cls.astype(int).tolist(), conf, iou)).flatten()]
        idx = self._drop_contained(boxes, score, cls, idx, origin)
        return [{"label": self.id2name[int(cls[i])], "conf": round(float(score[i]), 2),
                 "box": [int(v) for v in boxes[i]]} for i in idx]

    @staticmethod
    def _drop_contained(boxes, score, cls, idx, origin, ioa=0.8):
        """Cross-scale clean-up: a TILE-derived box of the same class lying >80% inside a stronger box is a
        duplicate (a big vehicle seen whole AND as a partial crop). Normal NMS misses these because their IoU is
        low. Whole-image boxes are never dropped this way, so overlapping motorcycles in dense traffic survive."""
        keep = []
        for i in sorted(idx, key=lambda k: -score[k]):
            x, y, w, h = boxes[i]
            dup = False
            for j in keep:
                if cls[j] != cls[i] or origin[i] != 1:
                    continue
                X, Y, W_, H_ = boxes[j]
                inter = max(0, min(x + w, X + W_) - max(x, X)) * max(0, min(y + h, Y + H_) - max(y, Y))
                if inter / max(1e-6, w * h) > ioa:
                    dup = True
                    break
            if not dup:
                keep.append(i)
        return keep


def annotate(img_bgr, dets):
    out = img_bgr.copy()
    for d in dets:
        x, y, w, h = d["box"]
        c = color_for(d["label"])[::-1]
        cv2.rectangle(out, (x, y), (x + w, y + h), c, 2)
        cv2.putText(out, f"{d['label']} {d['conf']:.2f}", (x, max(14, y - 4)), cv2.FONT_HERSHEY_SIMPLEX, 0.5, c, 2, cv2.LINE_AA)
    return out


def count_vehicles(dets, labels=None):
    """Counts per class, the total, and the load in passenger-car units (PCU)."""
    counts = {k: 0 for k in (labels or VEHICLES.values())}
    for d in dets:
        counts[d["label"]] = counts.get(d["label"], 0) + 1
    counts["total"] = sum(counts.values())
    counts["pcu"] = round(sum(PCU.get(k, 1.0) * v for k, v in counts.items() if k not in ("total",)), 1)
    return counts


def traffic_from_count(total, pcu=None):
    """Map a vehicle count in view to the inputs of the fuzzy signal controller (module 5).
    The level uses PCU, so ten motorcycles weigh less than ten buses."""
    load = total if pcu is None else pcu
    level = "Low" if load < 4 else "Medium" if load < 10 else "High"
    return {"level": level, "vehicles": min(100, total * 5), "density": min(100, load * 8), "waiting": min(120, load * 6)}


def analyze_image(img_bgr, detector=None, conf=0.35, tiles=False, flip=False):
    from .m05_expert_fuzzy import fuzzy_green_time
    detector = detector or VehicleDetector()
    dets = detector.detect(img_bgr, conf, tiles=tiles, flip=flip)
    counts = count_vehicles(dets, list(detector.id2name.values()))
    t = traffic_from_count(counts["total"], counts["pcu"])
    green, _ = fuzzy_green_time(t["vehicles"], t["density"], t["waiting"])
    return {"detections": dets, "counts": counts, "traffic": t, "green_seconds": green, "model": detector.model_name}


def analyze_video(path, every=15, max_frames=40, detector=None, **kw):
    """Sample a video (or webcam index 0) every N frames; returns per-frame vehicle counts."""
    detector = detector or VehicleDetector()
    cap, n, res = cv2.VideoCapture(path), 0, []
    while cap.isOpened() and len(res) < max_frames:
        ok, frame = cap.read()
        if not ok:
            break
        if n % every == 0:
            res.append({"frame": n, **count_vehicles(detector.detect(frame, **kw), list(detector.id2name.values()))})
        n += 1
    cap.release()
    return res


# ---------------------------------------------------------------- robotics
def astar_grid(blocked, start, goal, w, h):
    """4-connected A* on a grid. Returns (path, nodes_expanded)."""
    pq, best, parent, exp = [(abs(start[0] - goal[0]) + abs(start[1] - goal[1]), 0, start)], {start: 0}, {start: None}, 0
    while pq:
        _, g, cur = heapq.heappop(pq)
        if g > best.get(cur, 1e9):
            continue
        exp += 1
        if cur == goal:
            path = []
            while cur:
                path.append(cur)
                cur = parent[cur]
            return path[::-1], exp
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (cur[0] + dx, cur[1] + dy)
            if 0 <= n[0] < w and 0 <= n[1] < h and n not in blocked and g + 1 < best.get(n, 1e9):
                best[n], parent[n] = g + 1, cur
                heapq.heappush(pq, (g + 1 + abs(n[0] - goal[0]) + abs(n[1] - goal[1]), g + 1, n))
    return None, exp


def make_scenario(seed=0, w=32, h=20):
    """City blocks (known to the robot) + hidden obstacles (accident, flooded road) placed ON its first route."""
    rng = random.Random(seed)
    for _ in range(200):
        start, goal = (1, rng.randrange(2, h - 2)), (w - 2, rng.randrange(2, h - 2))
        known = set()
        for _ in range(9):                                       # buildings
            bw, bh, bx, by = rng.randint(2, 5), rng.randint(2, 6), rng.randrange(3, w - 6), rng.randrange(1, h - 7)
            known |= {(x, y) for x in range(bx, bx + bw) for y in range(by, by + bh)}
        known -= {start, goal}
        path, _ = astar_grid(known, start, goal, w, h)
        if path and len(path) > 25:
            hidden = {path[len(path) // 3], path[len(path) // 3 + 1], path[2 * len(path) // 3]}
            return {"w": w, "h": h, "start": start, "goal": goal, "known": known, "hidden": hidden}
    raise RuntimeError("could not build a scenario")


def simulate_robot(seed=0, sensor_range=2, max_steps=400):
    """Receive destination -> plan route -> drive; sense unknown obstacles; re-plan; reach goal."""
    sc = make_scenario(seed)
    w, h, start, goal = sc["w"], sc["h"], sc["start"], sc["goal"]
    known, hidden = set(sc["known"]), set(sc["hidden"])
    plan0, exp0 = astar_grid(known, start, goal, w, h)
    path, pos, traj, events, replans, expanded = plan0, start, [start], [], 0, exp0
    for step in range(max_steps):
        if pos == goal:
            break
        seen = {c for c in hidden if abs(c[0] - pos[0]) <= sensor_range and abs(c[1] - pos[1]) <= sensor_range}
        new = seen - known
        if new:
            known |= new
            events.append({"step": step, "pos": pos, "found": sorted(new)})
        if any(c in known for c in path):                       # route blocked -> re-plan from where we stand
            path, e = astar_grid(known, pos, goal, w, h)
            expanded += e
            replans += 1
            events.append({"step": step, "pos": pos, "replan": path})
            if not path:
                break
        pos = path[path.index(pos) + 1]
        traj.append(pos)
    optimal, _ = astar_grid(known | hidden, start, goal, w, h)  # best possible with full knowledge
    return {"w": w, "h": h, "start": start, "goal": goal, "obstacles": sorted(sc["known"]), "hidden": sorted(hidden),
            "plan0": plan0, "trajectory": traj, "events": events, "replans": replans, "success": traj[-1] == goal,
            "steps": len(traj) - 1, "optimal_steps": len(optimal) - 1 if optimal else None, "expanded": expanded}


def robot_figure(r):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(10, 6.4))
    ax.set_xlim(-0.5, r["w"] - 0.5)
    ax.set_ylim(r["h"] - 0.5, -0.5)
    ax.set_aspect("equal")
    for x, y in r["obstacles"]:
        ax.add_patch(plt.Rectangle((x - .5, y - .5), 1, 1, color="#7a8699"))
    for x, y in r["hidden"]:
        ax.add_patch(plt.Rectangle((x - .5, y - .5), 1, 1, color="#d64545"))
    px, py = zip(*r["plan0"])
    ax.plot(px, py, "--", color="#9aa5b8", lw=2, label="first plan")
    tx, ty = zip(*r["trajectory"])
    ax.plot(tx, ty, color="#1a5fd0", lw=3, label="actual drive")
    ax.scatter(*r["start"], s=160, c="#2e9e5b", zorder=5, label="start")
    ax.scatter(*r["goal"], s=160, c="#d64545", marker="*", zorder=5, label="destination")
    for e in r["events"]:
        if "found" in e:
            ax.annotate("obstacle sensed", e["pos"], xytext=(0, 14), textcoords="offset points", fontsize=8, ha="center", color="#a32a2a")
    ax.set_title(f"Emergency robot: {r['steps']} steps, {r['replans']} re-plans (best possible with full knowledge: {r['optimal_steps']})")
    ax.legend(loc="upper center", ncol=4, bbox_to_anchor=(0.5, -0.02), fontsize=8)
    ax.set_xticks([]); ax.set_yticks([])
    fig.tight_layout()
    return fig
