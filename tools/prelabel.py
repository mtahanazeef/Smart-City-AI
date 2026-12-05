"""Pre-label images with the stock COCO detector so you only have to FIX boxes instead of drawing all of them.
   python tools/prelabel.py dataset/images dataset/labels
Writes YOLO-format .txt files (class cx cy w h, normalised) using tools/classes.py ids.
Cars, buses, trucks and motorcycles are filled in. RICKSHAWS ARE NOT: the stock model has no such class, and it
often mislabels them as car / motorcycle / truck. Open the images in labelImg / CVAT / Roboflow, add the
rickshaw boxes and correct the wrong ones. Pre-labels are a starting point, not ground truth."""
import argparse, sys
from pathlib import Path
import cv2
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from modules.m09_vision_robotics import VehicleDetector
from tools.classes import COCO_TO_PK, PAKISTAN_CLASSES

ap = argparse.ArgumentParser()
ap.add_argument("images"); ap.add_argument("labels")
ap.add_argument("--conf", type=float, default=0.3)
a = ap.parse_args()
det = VehicleDetector(); det.__dict__["custom"] = False   # always the stock model here
coco_name = {i: n for i, n in det.id2name.items()}
name2pk = {coco_name[i]: PAKISTAN_CLASSES[j] for i, j in COCO_TO_PK.items() if i in coco_name}
out = Path(a.labels); out.mkdir(parents=True, exist_ok=True)
n_img = n_box = 0
for p in sorted(Path(a.images).iterdir()):
    img = cv2.imread(str(p))
    if img is None:
        continue
    H, W = img.shape[:2]
    lines = []
    for d in det.detect(img, a.conf):
        x, y, w, h = d["box"]
        cx, cy = min(max((x + w / 2) / W, 0), 1), min(max((y + h / 2) / H, 0), 1)
        lines.append(f"{PAKISTAN_CLASSES.index(name2pk[d['label']])} {cx:.6f} {cy:.6f} {min(w / W, 1):.6f} {min(h / H, 1):.6f}")
    (out / f"{p.stem}.txt").write_text("\n".join(lines) + ("\n" if lines else ""))
    n_img += 1; n_box += len(lines)
(out / "classes.txt").write_text("\n".join(PAKISTAN_CLASSES) + "\n")
print(f"{n_img} images, {n_box} pre-labelled boxes -> {out}  (now add/fix rickshaws by hand)")
