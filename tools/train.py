"""Fine-tune a YOLO model on your labelled data and install it into the website.
   python tools/train.py dataset/yolo/data.yaml --model yolov8s.pt --imgsz 960 --epochs 80
Needs:  pip install ultralytics   (a GPU is strongly advised - free Google Colab works; CPU is very slow)
Result: data/models/vehicles_pk.onnx + vehicles_pk.json. The website and module 9 then use it automatically.
Start from pretrained weights (yolov8s.pt) - that is what makes a few hundred photos per class enough."""
import argparse, json, shutil, sys
from pathlib import Path
import yaml
sys.path.insert(0, str(Path(__file__).resolve().parent))

ap = argparse.ArgumentParser()
ap.add_argument("data"); ap.add_argument("--model", default="yolov8s.pt")
ap.add_argument("--imgsz", type=int, default=960); ap.add_argument("--epochs", type=int, default=80)
ap.add_argument("--batch", type=int, default=16); ap.add_argument("--device", default=None)
ap.add_argument("--name", default="pk_vehicles")
a = ap.parse_args()
from ultralytics import YOLO
model = YOLO(a.model)
res = model.train(data=a.data, imgsz=a.imgsz, epochs=a.epochs, batch=a.batch, device=a.device, name=a.name,
                  patience=20, mosaic=1.0, degrees=5, hsv_v=0.5, fliplr=0.5, project="runs", exist_ok=True)
best = Path(res.save_dir) / "weights" / "best.pt"
onnx = Path(YOLO(str(best)).export(format="onnx", imgsz=a.imgsz, opset=12, simplify=False, dynamic=False))
names = yaml.safe_load(Path(a.data).read_text())["names"]
names = [names[i] for i in sorted(names)] if isinstance(names, dict) else list(names)
dest = Path(__file__).resolve().parents[1] / "data" / "models"
dest.mkdir(parents=True, exist_ok=True)
shutil.copy(onnx, dest / "vehicles_pk.onnx")
(dest / "vehicles_pk.json").write_text(json.dumps({"names": names, "imgsz": a.imgsz}))
print("installed ->", dest / "vehicles_pk.onnx", "classes:", names)
print("now run:  python tools/evaluate.py dataset/yolo/images/val dataset/yolo/labels/val")
