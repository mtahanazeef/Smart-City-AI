"""Score the detector against hand-labelled images: per-class precision / recall / F1 at IoU 0.5, and the
vehicle-count error. Compares plain, flip and tiles+flip so you can SEE whether accuracy modes help on YOUR data.
   python tools/evaluate.py dataset/yolo/images/val dataset/yolo/labels/val
Uses whichever model the website would use (custom if installed, else stock COCO - which scores 0 on rickshaws,
which is exactly the gap a custom model closes). Always evaluate on images the model was NOT trained on."""
import argparse, sys
from pathlib import Path
import cv2
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from modules.m09_vision_robotics import VehicleDetector
from classes import PAKISTAN_CLASSES


def iou(a, b):
    ax2, ay2, bx2, by2 = a[0] + a[2], a[1] + a[3], b[0] + b[2], b[1] + b[3]
    iw, ih = max(0, min(ax2, bx2) - max(a[0], b[0])), max(0, min(ay2, by2) - max(a[1], b[1]))
    inter = iw * ih
    return inter / (a[2] * a[3] + b[2] * b[3] - inter + 1e-9)


def load_gt(path, W, H):
    out = []
    if path.exists():
        for line in path.read_text().splitlines():
            if line.strip():
                c, cx, cy, w, h = line.split()[:5]
                out.append((PAKISTAN_CLASSES[int(c)], ((float(cx) - float(w) / 2) * W, (float(cy) - float(h) / 2) * H, float(w) * W, float(h) * H)))
    return out


def score(det, images, labels, **kw):
    tp, fp, fn, count_err = {}, {}, {}, []
    for p in images:
        img = cv2.imread(str(p)); H, W = img.shape[:2]
        gt = load_gt(labels / f"{p.stem}.txt", W, H)
        pred = det.detect(img, **kw)
        used = set()
        for d in sorted(pred, key=lambda d: -d["conf"]):
            best, bj = 0.5, None
            for j, (cl, bx) in enumerate(gt):
                if j not in used and cl == d["label"] and iou(d["box"], bx) >= best:
                    best, bj = iou(d["box"], bx), j
            if bj is None:
                fp[d["label"]] = fp.get(d["label"], 0) + 1
            else:
                used.add(bj); tp[d["label"]] = tp.get(d["label"], 0) + 1
        for j, (cl, _) in enumerate(gt):
            if j not in used:
                fn[cl] = fn.get(cl, 0) + 1
        count_err.append(abs(len(pred) - len(gt)))
    return tp, fp, fn, sum(count_err) / max(1, len(count_err))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("images"); ap.add_argument("labels"); ap.add_argument("--conf", type=float, default=0.35)
    a = ap.parse_args()
    imgs = [p for p in sorted(Path(a.images).iterdir()) if p.suffix.lower() in {".jpg", ".jpeg", ".png"}]
    det = VehicleDetector()
    print(f"model: {det.model_name}   images: {len(imgs)}")
    for mode, kw in (("plain", {}), ("flip", {"flip": True}), ("tiles+flip", {"tiles": True, "flip": True})):
        tp, fp, fn, mae = score(det, imgs, Path(a.labels), conf=a.conf, **kw)
        print(f"\n[{mode}]  count error per image (MAE): {mae:.2f}")
        print(f"{'class':<18}{'prec':>7}{'recall':>8}{'F1':>7}{'TP':>5}{'FP':>5}{'FN':>5}")
        for c in PAKISTAN_CLASSES:
            t, f, n = tp.get(c, 0), fp.get(c, 0), fn.get(c, 0)
            if t + f + n == 0:
                continue
            pr, rc = t / (t + f) if t + f else 0, t / (t + n) if t + n else 0
            print(f"{c:<18}{pr:>7.2f}{rc:>8.2f}{(2 * pr * rc / (pr + rc) if pr + rc else 0):>7.2f}{t:>5}{f:>5}{n:>5}")
