# Vehicle detection: making it more accurate, and adding Pakistani vehicles

## Where things stand (honest)
* The built-in detector is YOLOv5-nano trained on **COCO**. COCO knows car, bus, truck, motorcycle - it has **no
  rickshaw, Qingqi or loader-rickshaw class**. Those get missed or called "car"/"motorcycle"/"truck".
* **Pakistani bikes** (Honda CD70/CG125, Yamaha, Unique, ...) are all just *motorcycle* to the detector - that works today.
  If you want sub-types (e.g. scooty, heavy bike) you can add classes the same way as rickshaws.
* A rickshaw detector needs **labelled photos**. No Pakistani vehicle dataset could be downloaded when this was built,
  so no rickshaw model is shipped. Everything to make one yourself is in `tools/`; once
  `data/models/vehicles_pk.onnx` exists, the website and module 9 use it automatically.
* Detection accuracy has **not been scored** on labelled Pakistani images. `tools/evaluate.py` does that for you.

## A. Accuracy gains that need no new data (already built in)
| Technique | How | Cost |
|---|---|---|
| **Accurate mode** (website tick-box, or `analyze_image(..., tiles=True, flip=True)`) | Runs the network on 4 overlapping crops (finds small/far vehicles) and on a mirrored copy, merges with NMS, drops duplicate partial boxes | 4-8x slower |
| Confidence threshold | `conf=0.25` finds more (more false alarms); `0.5` is stricter | free |
| Larger input / model | export YOLOv5s/m or YOLOv8s at imgsz 960 | slower |
| Fixed camera | mask out sky/pavements, count only inside the road polygon | small code |
| Video | count over many frames and take the median instead of trusting one frame | free |
| Passenger-car units | `PCU` in `m09_vision_robotics.py` weights vehicles by road space (bike 0.4, rickshaw 0.8, bus 3). Rough values - tune them | free |

I checked tiles/flip by eye on 4 sample photos (they found a dark car the plain pass missed and, with the duplicate
filter, no longer double-count a bus). That is *not* a measured accuracy figure - use `tools/evaluate.py` on your photos.

## B. Adding rickshaws, Qingqi and loader rickshaws (needs your photos)
Classes (`tools/classes.py`): car, bus, truck, motorcycle, **rickshaw** (auto/CNG), **qingqi_rickshaw**
(motorcycle rickshaw), **loader_rickshaw** (cargo three-wheeler).

1. **Collect.** Film traffic with a phone/dashcam/CCTV (several roads, daytime/dusk/night, rain/dust, busy and quiet,
   different heights and angles). Only use footage you own or have permission to use. Public datasets (Roboflow
   Universe, Kaggle: search "rickshaw", "Pakistan traffic", "auto rickshaw detection") can add more - **check each licence**.
2. **Frames:** `python tools/extract_frames.py videos/ dataset/images --every 30`
3. **Pre-label:** `python tools/prelabel.py dataset/images dataset/labels` - fills cars/buses/trucks/bikes automatically.
4. **Fix and add rickshaws by hand** in labelImg, CVAT or Roboflow (YOLO format, class order from `classes.txt`).
   Tight boxes, label every vehicle incl. partly hidden ones. This step is the real work and what decides quality.
5. **Split:** `python tools/prepare_dataset.py dataset/images dataset/labels dataset/yolo` - groups frames by video so
   validation is honest, and warns about classes with too few examples.
6. **Train** (free Colab GPU is fine): `pip install ultralytics onnx`, then
   `python tools/train.py dataset/yolo/data.yaml --model yolov8s.pt --imgsz 960 --epochs 80`
7. **Evaluate:** `python tools/evaluate.py dataset/yolo/images/val dataset/yolo/labels/val` - per-class precision,
   recall, F1 and count error for plain / flip / tiles modes.
8. **Use it:** restart the website. The Vision tab shows "custom Pakistani-vehicle model" and counts every class.

### How much data?
Rough rule: **300-500 labelled boxes per class minimum, 1,500+ for dependable results**, spread over many scenes.
Rare classes (loader rickshaw) usually need extra effort. Do not judge the model on the frames it trained on.
Expect mistakes between rickshaw/qingqi/loader at distance and at night - check the confusion in `runs/`.

### Pipeline test I ran
`tools/` was smoke-tested: pre-label -> split -> a 1-epoch from-scratch train on 8 images -> ONNX export -> loaded by
`VehicleDetector` (YOLOv8 decoding, 7 classes). That model detects nothing (as expected); it only proved the plumbing.
It was deleted and is not part of the project.
