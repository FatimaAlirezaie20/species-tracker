# Species Tracker

Upload an animal photo, an ML model (MobileNetV2, Animals-10) identifies the species, and you save it as a sighting with a map location.

**Stack:** HTML/Bootstrap/Leaflet frontend, FastAPI backend, PostgreSQL, PyTorch ML service, Docker Compose.

## Run
```bash
cp .env.example .env      # Windows: copy .env.example .env
docker compose up --build
```
Open http://localhost:8080 (API docs: http://localhost:8000/docs).
Without `ml/models/model.pt` the ML service runs in **mock mode** (random predictions).

## Services
| Service | Port | Folder |
|---|---|---|
| frontend (nginx) | 8080 | frontend/ |
| backend (FastAPI) | 8000 | backend/ |
| ml (FastAPI + PyTorch) | 8001 | ml/ |
| db (PostgreSQL) | 5432 (internal) | |

## API
| Method | Endpoint | Description |
|---|---|---|
| POST | /api/auth/register | create user |
| POST | /api/auth/login | get JWT |
| POST | /api/predict | image -> top 3 species |
| GET/POST | /api/sightings | list / create |
| PUT/DELETE | /api/sightings/{id} | update / delete (own only) |
| GET | /api/stats | statistics |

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
