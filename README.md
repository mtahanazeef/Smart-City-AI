# AI-Based Smart City Management System

Term project built in parts. Real data: Metro Interstate (I-94) hourly traffic volume,
48,204 raw rows (40,573 after cleaning), Oct 2012 - Sep 2018 (`data/traffic.csv`; acknowledge the dataset source in your report).

## All 10 modules - working
| Module | Topic | File | Result |
|---|---|---|---|
| 1 | Agents + knowledge representation | `modules/m01_agents.py` | 4 agent types compared on the brief's traffic table; rule-based KB |
| 2 | BFS / DFS / UCS, Vacuum World | `modules/m02_search.py` | routes on city map (`outputs/m02_routes.png`) |
| 3 | Minimax / Alpha-Beta | `modules/m03_adversarial.py` | Tic-Tac-Toe 549,946 -> 18,297 nodes; traffic duel + game tree |
| 4 | Hill climbing, Greedy, A*, TSP, 8-Queens, 8-Puzzle | `modules/m04_informed.py` | TSP A* verified against brute force |
| 5 | Expert system + fuzzy logic | `modules/m05_expert_fuzzy.py` | certainty factors; scikit-fuzzy green-time controller |
| 6 | SVM + K-Means (real data) | `modules/m06_ml.py` | SVM 86.9% test accuracy |
| 7 | Neural network, backprop (NumPy) | `modules/m07_ann.py` | next-hour forecast 93.9% (persistence baseline 79.8%); gradient check passes |
| 8 | Q-learning signal control | `modules/m08_rl.py` | avg queue 8.9 vs 12.2 fixed-time; emergency delay 3.7 vs 14.4 steps |
| 9 | Computer vision + robotics | `modules/m09_vision_robotics.py` | pretrained YOLOv5n (OpenCV DNN) counts cars/buses/motorcycles/trucks in real photos and feeds the fuzzy signal; emergency robot plans (A*), senses unknown obstacles, re-plans: reached the goal in 5/5 scenarios, within 2-4 steps of optimal |
| 10 | Data science | `modules/m10_data_science.py` | SQLite store, cleaning of real data faults (7,629 duplicate hours, 0 K sensor values...), SQL + pandas analysis, feature importance, dashboard `outputs/m10_dashboard.png` |

## Run
    pip install -r requirements.txt
    python run_all.py          # all modules -> outputs/ (figures, run_log.txt, Q-table)
    python run_all.py 3 8      # selected modules

## Honest notes
* Data cleaning (module 10 / `common.clean_data`) is applied everywhere: it removed duplicate hours that would otherwise leak between train and test sets.
* The dataset has no speed/occupancy columns, so the ANN predicts NEXT-hour congestion from current volume, time and weather.
* Congestion levels (Low/Medium/High) are volume terciles. The SVM does not see volume (that would leak the label).
* The city map and the intersection simulator (module 8) are simulated; traffic volumes are real.
* Module 8: with an emergency vehicle on the red road the learned keep/switch values are nearly tied - a known weak spot.

## Part 2 - Pakistan smart-city website
Runs as a website for **Pakistan's 55 major cities** (all provinces + Islamabad, AJK, Gilgit-Baltistan) joined by 77 real
motorway / national-highway / mountain-road links (M-2, M-9, N-5, N-25, KKH ...):

    pip install -r requirements.txt
    python run_all.py              # once: runs all 10 modules, trains/saves the models the site uses (~25 s)
    python run_server.py           # open http://localhost:5000

| Page | What it does (AI used) |
|---|---|
| Overview | Traffic analytics (totals, peak hours, weekday/weekend curves, day x hour heatmap, model accuracy) |
| Route planner | A*/UCS/BFS/DFS/Greedy across Pakistan; the ANN forecast slows roads and big cities; zoom/pan map; click a road to close it (flood/accident); emergency mode; multi-city delivery tour (exact A* TSP vs greedy) |
| Signal control | Fuzzy green time + expert-system alerts + ANN forecast from sensor sliders |
| Forecast | 24-hour neural-network congestion forecast for any day / weather |
| Learning | Q-learning signal agent vs fixed timer |
| Vision | YOLO vehicle detection on sample or uploaded photos; one click sends the count to Signal control |
| Robot | animated emergency robot: plan, sense hidden obstacles, re-plan |
| Data science | cleaning report, analysis, SQL results, feature importance, model accuracy |

Files: `modules/realcity.py` (cities + roads - add a city/road with one line), `modules/routing.py`, `modules/agent.py`
(decision agent joining all modules), `webapp/` (Flask API + frontend; Leaflet is bundled in `webapp/static/vendor`).
Deploy: `pip install gunicorn && gunicorn -w 1 -b 0.0.0.0:8000 webapp.app:app`.

### Real map (free, no API key)
* Background map: **OpenStreetMap** tiles via Leaflet. Needs internet in the *browser*. Offline, the AI overlay still works on a blank map.
* The chosen route is redrawn along real roads and the real driving distance is shown, using the free public **OSRM** demo server
  (`router.project-osrm.org`). If it is unreachable the site falls back to straight links and shows "OSRM offline".
* Fair use: the OSM tile server and the OSRM demo are for light/personal use. For a public site use a tile provider with a free key
  (MapTiler, Stadia Maps, Thunderforest) - change the URL in `ensureMap()` in `webapp/static/app.js` - and self-host OSRM or use a paid routing API.
* The coloured road network is still our own 77 links; only the *selected* route uses OSRM geometry.

### Honest limits
* **The traffic data is American.** No open hourly Pakistani traffic dataset was available, so the time-of-day / weekday / weather
  pattern comes from 48,204 real hourly counts on I-94 (Minnesota) as a stand-in. To localise: put Pakistani counts (NHA / motorway
  toll data) in `data/traffic.csv` with the same columns and re-run `python run_all.py 6 7 8`.
* 55 major cities, not every town. Coordinates/populations are approximate; road lengths are computed from coordinates
  (known lengths for M-2, M-9, M-1), typically within 10-15%.
* Delay is an assumed formula (gentle BPR curve on open highways + population-based transit delay in cities), not calibrated.
  Times are indicative, not navigation-grade. Floods, fog, Friday prayers, toll plazas are not modelled.
* The signal-learning and robot demos run in simulators, not on real intersections or hardware.
* Vision: a photo is a snapshot, not a measured flow. No labelled ground truth was available, so detection accuracy was checked by eye, not scored. YOLO's COCO classes cover car/bus/motorcycle/truck only (no rickshaws, tractors or carts, which are common in Pakistan - fine-tune on local images to add them).

### Credits / licences (acknowledge in your report)
* Traffic data: Metro Interstate hourly traffic volume (I-94).
* Vehicle detector: YOLOv5n (Ultralytics, AGPL-3.0, trained on COCO), `data/models/yolov5n.onnx`.
* Sample photos in `data/vision/samples` come from public GitHub test-image sets (Ultralytics, Matterport Mask R-CNN); check their licences before redistributing. Replace them with your own camera images for the final submission.
* Map: (c) OpenStreetMap contributors; routing: OSRM demo server; maps library: Leaflet (BSD-2).


## Vehicle detection upgrade (accuracy + Pakistani vehicles)
* Website Vision tab: **Accurate mode** (tiling + flip test-time augmentation), per-class counts, road load in PCU.
* The stock COCO model cannot see rickshaws / Qingqi / loader rickshaws. `tools/` contains the full workflow
  (extract frames -> pre-label -> split -> train -> evaluate) and the site auto-loads `data/models/vehicles_pk.onnx`.
* Read `docs/VEHICLE_DETECTION_GUIDE.md`. No rickshaw model is shipped; it needs your labelled photos.

## Deploying / GitHub
See `docs/DEPLOYMENT.md` (GitHub steps, Render, Docker, VPS, Hugging Face Spaces; Procfile/Dockerfile/render.yaml included).

## Real-user features (added later)

- **Pakistan conditions** (`modules/pk_factors.py`): Friday prayer, Ramadan, fog (Punjab/KP, winter) and monsoon effects. These are expert assumptions, not fitted values.
- **Best time to leave**: `/api/departures` scores each hour of the day for a trip; the website draws the chart and recommends a departure.
- **Share**: copy a trip summary or a link that reopens the same plan.
- **Urdu (RTL)** via `webapp/static/i18n.js`, light/dark themes.
- **PWA**: `manifest.webmanifest`, `sw.js`, icons. `/healthz` for monitoring.
- **Tests**: `pip install -r requirements-dev.txt && pytest` (19 tests).
- **Community**: road reports (`/api/report`), trip feedback with live error statistics (`/api/feedback`), and live weather from Open-Meteo (`/api/weather`). Data is stored in `data/community.db`; on Render's free tier this is wiped on each deploy, so set `SMARTCITY_COMMUNITY_DB` to a persistent-disk path for real use.
- **3-day traffic simulation**: `/api/simulation` and the "3-day traffic" tab show simulated cars, buses, trucks, motorcycles and rickshaws travelling between cities for 72 hours. Their number and speed follow the hourly forecast; the vehicle mix is assumed. It is a simulation, not live tracking.
- **Delivery robot on the real road network** (`modules/robot_network.py`, `/api/robot2`): A* planning, sensing only the roads leaving the current city, hidden closures found on arrival, re-planning, fuel range with refuel stops, multi-stop trips, and a comparison with a robot that knew every closure. The original grid robot is kept in a collapsible panel.
