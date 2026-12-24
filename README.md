# Species Tracker

Upload an animal photo, an ML model (MobileNetV2, Animals-10) identifies the species, and you save it as a sighting with a map location.

**Stack:** HTML/Bootstrap/Leaflet frontend, FastAPI backend, PostgreSQL, PyTorch ML service, Docker Compose.

## Run on Windows

Extract this ZIP into a new folder and open the folder containing
`docker-compose.yml` in VS Code. Start Docker Desktop, then use PowerShell:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d --build --wait
docker compose exec backend python -m scripts.seed_demo
```

Choose a demo password when asked. Open http://localhost:8180 and sign in
as `demo`. This package uses a separate Docker project and database.

## Run on Linux or macOS
```bash
cp .env.example .env      # Windows: copy .env.example .env
docker compose up --build
```
Open http://localhost:8180 (API docs: http://localhost:8181/docs).
Without `ml/models/model.pt` the ML service runs in **mock mode** (random predictions).

## Classroom demo

1. Start the app using the Run commands above.
2. Open a second terminal in the project folder and run:
   ```bash
   docker compose exec backend python -m scripts.seed_demo
   ```
3. Choose a password when prompted. Open http://localhost:8180 and log in as
   `demo` with that password. The account starts with four sample sightings.
   Run the command again with the same password to restore any deleted samples.
   The records are illustrative and use example locations and confidence scores.
4. Choose a sample photo and click **Identify**. Check its species card, then
   search for **Kabul** and choose a result. To try automatic address lookup,
   click another point on the map. Click **Save sighting** and check the place
   in **My sightings**, on the map, or in the CSV.

The map tiles and general place and address lookup use internet services. Five
demo cities are included for offline search. Nearby clicks can fall back to a
city name when the service is unavailable. The place name is editable. Live searches
use the [Photon demo server](https://github.com/komoot/photon#demo-server) for
occasional use. Set `PHOTON_URL` in `.env` to use your own Photon server.

## Services
| Service | Port | Folder |
|---|---|---|
| frontend (nginx) | 8180 (local) | frontend/ |
| backend (FastAPI) | 8181 (local) | backend/ |
| ml (FastAPI + PyTorch) | 8001 (internal) | ml/ |
| db (PostgreSQL) | 5432 (internal) | |

## API
| Method | Endpoint | Description |
|---|---|---|
| GET | /api/health | backend + database + ML status (503 if the database is down) |
| POST | /api/auth/register | create user |
| POST | /api/auth/login | get JWT |
| GET | /api/auth/me | current user |
| POST | /api/predict | image -> top 3 species, plus `prediction_id`, `image_path`, `uncertain` (top score < 0.6) and `species_info` (habitat, diet, fact; null for unknown species) |
| GET | /api/predictions | your past predictions, newest first (`saved=true/false`, `limit`, `offset`) |
| GET | /api/predictions/{id} | one past prediction with its top 3 |
| GET | /api/sightings | list with filters (see below); total count in `X-Total-Count` header |
| POST | /api/sightings | create |
| GET | /api/sightings/export.csv | download sightings as CSV (same filters as the list) |
| GET | /api/sightings/species | distinct species the user has saved (for a filter dropdown) |
| GET | /api/sightings/{id} | one sighting |
| PATCH | /api/sightings/{id} | edit form: change only `species`, `notes`, `latitude`+`longitude`, `place_name` |
| PUT | /api/sightings/{id} | replace the whole sighting |
| DELETE | /api/sightings/{id} | delete |
| GET | /api/places/search | find places by name (`q`) |
| GET | /api/places/reverse | nearest address for a pin (`lat`, `lon`) |
| GET | /api/stats | totals, per species, per month, low-confidence count |

Sightings are private: every sightings endpoint only sees the logged-in user's rows.

**List filters** (`GET /api/sightings`, all optional): `species`, `q` (text in species/place/notes),
`min_confidence`, `max_confidence`, `date_from`, `date_to` (`YYYY-MM-DD`, inclusive),
`has_location` (`true`/`false`), `sort` (`newest`|`oldest`|`confidence`|`species`),
`limit` (1-1000; leave out to get all), `offset`.

**Errors** always come back as `{"detail": "readable message"}` (validation errors also include
an `errors` list). Main codes: 401 not logged in, 404 not found / not yours, 409 username taken,
413 image > 5 MB, 415 not an image, 422 invalid input, 503/504 ML service down or too slow.

**Backend tests** (no Docker needed, uses SQLite and a fake ML service):
```bash
cd backend
pip install -r requirements-dev.txt
pytest
```
**Demo data** (optional): creates the user `demo` with 4 sightings; running it twice adds nothing.
Photos are optional too: put `dog.jpg`, `elephant.jpg`, `horse.jpg`, `butterfly.jpg` in `frontend/demo-photos`.
```bash
docker compose cp backend/scripts backend:/app/scripts
docker compose cp frontend/demo-photos backend:/tmp/demo-photos   # skip if you have no photos
docker compose exec -e DEMO_PASSWORD=choose-a-password backend python -m scripts.seed_demo /tmp/demo-photos
```
Place search sends the search text or pin coordinates to the public Photon service (photon.komoot.io).

If you ran an older version before, reset the database once so new tables/columns are created:
`docker compose down -v`.

ML contract: `POST /predict` (image) returns `{"predictions":[{"species","confidence"}, ...]}`.
Model file: `ml/models/model.pt` = MobileNetV2 `state_dict` (classifier[1] = Linear(1280, N)), plus `ml/models/labels.json` (list of class names).

## Team
| Member | Role | Branch |
|---|---|---|
| 1 | Frontend | feature/frontend |
| 2 | Backend | feature/backend |
| 3 | ML | feature/ml |
| 4 | DevOps | feature/devops |

Work on your own branch, open a Pull Request, and get a review before merging into `main`.

Full deployment guide: see DEPLOYMENT.md
