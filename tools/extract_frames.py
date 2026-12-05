"""Turn traffic videos (phone, dashcam, CCTV) into still frames for labelling.
   python tools/extract_frames.py videos/ dataset/images --every 30
Keeps frames at least `--every` frames apart so you don't label 500 near-identical pictures."""
import argparse
from pathlib import Path
import cv2

ap = argparse.ArgumentParser()
ap.add_argument("videos", help="a video file or a folder of videos")
ap.add_argument("out")
ap.add_argument("--every", type=int, default=30, help="keep one frame every N frames (30 = 1/second at 30 fps)")
a = ap.parse_args()
src = Path(a.videos)
vids = [src] if src.is_file() else sorted(p for p in src.iterdir() if p.suffix.lower() in {".mp4", ".mov", ".avi", ".mkv", ".webm"})
out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
total = 0
for v in vids:
    cap, n = cv2.VideoCapture(str(v)), 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        if n % a.every == 0:
            cv2.imwrite(str(out / f"{v.stem}_{n:06d}.jpg"), f, [cv2.IMWRITE_JPEG_QUALITY, 92]); total += 1
        n += 1
    cap.release()
    print(f"{v.name}: {n} frames read")
print(f"saved {total} images to {out}")
