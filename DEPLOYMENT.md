# Deployment guide

## Requirements
- Docker Desktop (Windows/Mac) or Docker Engine + Compose plugin (Linux), running
- About 4 GB free disk space (the ML image contains PyTorch)
- Free ports: 8080, 8000, 8001

## Install and run
```bash
git clone https://github.com/FatimaAlirezaie20/species-tracker.git
cd species-tracker
cp .env.example .env          # Windows PowerShell: copy .env.example .env
docker compose up --build
```
Wait until the log says the services are healthy (the first build takes several minutes), then open:

| What | URL |
|---|---|
| Web app | http://localhost:8080 |
| API docs (Swagger) | http://localhost:8000/docs |
| ML service health | http://localhost:8001/health |

## Configure
Edit `.env` (never commit it):

| Variable | Meaning |
|---|---|
| POSTGRES_USER / POSTGRES_PASSWORD / POSTGRES_DB | database account and name |
| SECRET_KEY | secret used to sign login tokens, use a long random text |

The ML service uses `ml/models/model.pt` and `ml/models/labels.json`.
If they are missing it runs in **mock mode** (random predictions).

## Architecture
```
Browser -> frontend (nginx :8080) --/api--> backend (FastAPI :8000) --> db (PostgreSQL)
                                                  \--> ml (FastAPI + PyTorch :8001)
```
Startup order (enforced by health checks): db and ml become healthy, then backend, then frontend.
Uploaded images live in the `uploads` volume, database files in the `pgdata` volume.

## Stop, restart, reset
```bash
docker compose stop              # stop, keep data
docker compose up -d             # start again in the background
docker compose down              # remove containers, keep data
docker compose down -v           # remove containers AND all data (clean reset)
docker compose ps                # status and health of every service
docker compose logs -f backend   # follow the log of one service
```

## Test the running system
```bash
python scripts/smoke_test.py                     # uses a tiny test image
python scripts/smoke_test.py --image dog.jpg     # use a real photo
```
It registers a user, uploads an image, saves, edits and deletes a sighting, and checks permissions.
Every line must say PASS. Backend unit tests (no Docker needed):
```bash
cd backend && pip install -r requirements-dev.txt && pytest
```
The GitHub Actions workflow (`.github/workflows/ci.yml`) runs the backend tests and builds the
images on every Pull Request.

## Troubleshooting
| Problem | Fix |
|---|---|
| `failed to resolve reference ... TLS handshake timeout` | Docker cannot reach Docker Hub. Turn on a system-wide VPN, set Docker Desktop > Settings > Resources > Proxies, or use a phone hotspot, then run again. |
| `port is already allocated` | Another program uses 8080, 8000 or 8001. Close it or change the left number in `ports:` of `docker-compose.yml`. |
| Backend keeps restarting after an update | The database tables changed. Reset once: `docker compose down -v`, then `docker compose up --build`. |
| Cannot save uploaded images (permission denied) | Old volume owned by root. Reset once with `docker compose down -v`. |
| App shows "Mock model: results are random" | `ml/models/model.pt` or `labels.json` is missing. Pull the latest `main` or copy the files from the ML member. |
| `ml` is unhealthy / takes long | PyTorch needs 30 to 60 seconds to start. Check `docker compose logs ml`. |
| `.env` error: variable is not set | Run `cp .env.example .env` first. |
| Changes not visible after editing code | Rebuild: `docker compose up --build`. |
