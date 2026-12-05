"""Split labelled images into train / val and write data.yaml for training.
   python tools/prepare_dataset.py dataset/images dataset/labels dataset/yolo --val 0.2
Images from the same video are kept TOGETHER (grouped by file-name prefix before the last '_'), otherwise
near-identical neighbouring frames leak into validation and the score looks better than reality.
Also prints how many boxes each class has so you can see what's missing."""
import argparse, random, shutil
from collections import Counter, defaultdict
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from classes import PAKISTAN_CLASSES

ap = argparse.ArgumentParser()
ap.add_argument("images"); ap.add_argument("labels"); ap.add_argument("out")
ap.add_argument("--val", type=float, default=0.2); ap.add_argument("--seed", type=int, default=0)
a = ap.parse_args()
imgs = [p for p in sorted(Path(a.images).iterdir()) if p.suffix.lower() in {".jpg", ".jpeg", ".png"} and (Path(a.labels) / f"{p.stem}.txt").exists()]
groups = defaultdict(list)
for p in imgs:
    groups[p.stem.rsplit("_", 1)[0]].append(p)
keys = sorted(groups); random.Random(a.seed).shuffle(keys)
n_val = max(1, round(len(keys) * a.val)) if len(keys) > 1 else 0
val_keys = set(keys[:n_val])
out = Path(a.out); count = {"train": Counter(), "val": Counter()}; nimg = Counter()
for k, ps in groups.items():
    split = "val" if k in val_keys else "train"
    for p in ps:
        for sub in ("images", "labels"):
            (out / sub / split).mkdir(parents=True, exist_ok=True)
        shutil.copy(p, out / "images" / split / p.name)
        lab = Path(a.labels) / f"{p.stem}.txt"
        shutil.copy(lab, out / "labels" / split / lab.name)
        nimg[split] += 1
        for line in lab.read_text().splitlines():
            if line.strip():
                count[split][int(line.split()[0])] += 1
(out / "data.yaml").write_text(f"path: {out.resolve()}\ntrain: images/train\nval: images/val\nnames:\n" + "".join(f"  {i}: {n}\n" for i, n in enumerate(PAKISTAN_CLASSES)))
print(f"{nimg['train']} train / {nimg['val']} val images")
print(f"{'class':<18}{'train':>7}{'val':>6}")
for i, n in enumerate(PAKISTAN_CLASSES):
    t, v = count["train"][i], count["val"][i]
    flag = "   <-- too few (aim for 300+ train boxes)" if t < 300 else ""
    print(f"{n:<18}{t:>7}{v:>6}{flag}")
