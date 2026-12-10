# Deploying Smart City AI, and putting it on GitHub

The site is a Flask app (`webapp/app.py`) with no database server and no GPU. The whole repo is ~13 MB, so plain
Git is enough (no Git LFS). Deployment files are included: `requirements.txt`, `Procfile`, `Dockerfile`, `render.yaml`.

## 0. Run it on your own computer first
```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python run_server.py               # open http://localhost:5000
```
(If the first start says a model file is missing, run `python run_all.py` once; it rebuilds `outputs/`.)

## 1. Put the project on GitHub
1. Create an account at github.com and install Git (git-scm.com).
2. On GitHub click **New repository**, name it `smart-city-ai`, leave it **empty** (no README/.gitignore), click Create.
3. In the project folder:
```bash
git init
git add .
git commit -m "Smart City AI - first version"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/smart-city-ai.git
git push -u origin main
```
4. When Git asks for a password, GitHub does **not** accept your account password. Use either
   * a **Personal Access Token**: GitHub > Settings > Developer settings > Personal access tokens > generate with "repo" scope, paste it as the password; or
   * the GitHub CLI: `gh auth login`, then `gh repo create smart-city-ai --public --source=. --push`.
5. Later changes: `git add . && git commit -m "what changed" && git push`.
6. Pull it onto another computer/server: `git clone https://github.com/YOUR-USERNAME/smart-city-ai.git`, and update with `git pull`.

Check before pushing: the dataset (`data/traffic.csv`, I-94, public) and sample photos have their own licences - see the
README credits. Never commit passwords/API keys. Make the repo **private** if you are unsure.

## 2. Deploy
### Option A - Render (easiest, free tier, deploys from GitHub)
1. render.com > sign in with GitHub > **New > Web Service** > pick your repo.
2. It reads `render.yaml`. If you fill it in by hand: Runtime **Python 3**, Build `pip install -r requirements.txt`,
   Start `gunicorn webapp.app:app --bind 0.0.0.0:$PORT --workers 1 --threads 4 --timeout 180`.
3. Click Deploy. You get `https://smart-city-ai.onrender.com`. Every `git push` redeploys automatically.
Free-tier caveats: the service sleeps after ~15 min idle (first visit then takes ~30-60 s) and has 512 MB RAM - fine
for this app but keep to one worker. Files written at run time (the small RL cache) disappear on restart; they are rebuilt.

### Option B - Docker (any server, Railway, Fly.io, Google Cloud Run, Azure)
```bash
docker build -t smart-city-ai .
docker run -p 5000:5000 smart-city-ai          # http://localhost:5000
```
Push the image to your host, or let Railway / Fly / Cloud Run build it from the GitHub repo (they detect the `Dockerfile`).

### Option C - Your own VPS (Ubuntu, e.g. DigitalOcean / any Pakistani host)
```bash
sudo apt update && sudo apt install -y python3-venv nginx git
git clone https://github.com/YOUR-USERNAME/smart-city-ai.git && cd smart-city-ai
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/gunicorn webapp.app:app --bind 127.0.0.1:5000 --workers 1 --threads 4 --timeout 180
```
Keep it running with a systemd service, and put nginx in front (`proxy_pass http://127.0.0.1:5000;`,
`client_max_body_size 10m;` for photo uploads). Free HTTPS: `sudo apt install certbot python3-certbot-nginx && sudo certbot --nginx`.

### Option D - Hugging Face Spaces (free, Docker)
New Space > SDK **Docker** > push the repo. Spaces expects port 7860: set the `PORT` variable to `7860` in Space settings.

(Python's `python run_server.py` is the development server - do not use it for a public site; use gunicorn as above.)

## 3. Before you share it publicly
* **Map tiles:** the site loads tiles from tile.openstreetmap.org and routes from the public OSRM demo server. Both
  are for light use only. For a busy public site use a tile provider with a free key (MapTiler, Stadia, Thunderforest)
  and your own OSRM / a routing service - change the URLs in `webapp/static/app.js` (`tileLayer`, `osrmLeg`).
  Keep the OpenStreetMap attribution. The site works without OSRM (it falls back to the approximate roads).
* **Uploads:** the Vision tab accepts photos up to 8 MB and does not store them. It has no login or rate limit; if
  abuse is a worry, put it behind Cloudflare or add Flask-Limiter.
* **Honesty banner:** keep the "traffic pattern is American I-94 data" notice until you replace `data/traffic.csv`
  with Pakistani counts; the times are indicative, not navigation-grade.
* **Rickshaw model:** `data/models/vehicles_pk.onnx` + `.json` (from `tools/train.py`) are picked up automatically.
  Commit them (a few tens of MB; if over 100 MB use Git LFS) or copy them onto the server.
* **Secrets:** none are needed today. If you add any later, use the host's environment variables, not the repo.
* Test after deploying: open the Route, Signal and Vision tabs and upload one photo.

## 4. Settings you can change without editing code (environment variables on Render / Docker)
| Variable | Meaning | Default |
|---|---|---|
| `TILE_URL` | map tile server, e.g. `https://api.maptiler.com/maps/streets-v2/{z}/{x}/{y}.png?key=YOUR_KEY` | OpenStreetMap |
| `TILE_ATTRIBUTION` | credit line your tile provider requires | OpenStreetMap |
| `OSRM_URL` | road-routing server; set to an empty value to switch the real-road overlay off | public OSRM demo |

Built-in protection: per-visitor rate limits (10 photo analyses/min, 240 other requests/min), one image analysed at
a time, uploads checked and shrunk to 1600 px, server errors hidden from visitors (details only in the log), and
`/healthz` for uptime monitors. Limits live in `LIMITS` in `webapp/app.py`; they are kept in memory, so they assume one worker.

## 5. Tests
`pip install -r requirements.txt -r requirements-dev.txt && python -m pytest -q` (16 tests: pages, all search
algorithms, bad input, uploads, rate limit, error hiding, data importer). GitHub runs them on every push via
`.github/workflows/tests.yml`; the Actions tab shows a green tick or red cross.
