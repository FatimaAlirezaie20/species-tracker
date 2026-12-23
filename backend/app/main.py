"""Species Tracker API: creates the app, the tables, and plugs in the routers."""
import logging
import os
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import inspect, text
from sqlalchemy.exc import OperationalError

from . import models  # noqa: F401  (registers the tables on Base)
from .config import UPLOAD_DIR
from .database import Base, engine
from .errors import register_error_handlers
from .routers import auth, health, places, predict, sightings, stats

log = logging.getLogger("species-tracker")
os.makedirs(UPLOAD_DIR, exist_ok=True)


def create_tables(retries: int = 20, wait: float = 2) -> None:
    """PostgreSQL may still be starting when the backend starts, so retry."""
    for attempt in range(1, retries + 1):
        try:
            with engine.begin() as db:
                if db.dialect.name == "postgresql":
                    db.execute(text("SELECT pg_advisory_xact_lock(509428310)"))
                Base.metadata.create_all(db)
                columns = inspect(db).get_columns("sightings")
                if not any(column["name"] == "place_name" for column in columns):
                    db.execute(text("ALTER TABLE sightings ADD COLUMN place_name VARCHAR(255)"))
            return
        except OperationalError:
            log.warning("Database not ready (attempt %d/%d)", attempt, retries)
            time.sleep(wait)
    raise RuntimeError("Could not connect to the database")


@asynccontextmanager
async def lifespan(app: FastAPI):
    create_tables()
    yield


app = FastAPI(title="Species Tracker API", version="1.0.0", lifespan=lifespan)
register_error_handlers(app)
app.mount("/api/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

for r in (health.router, auth.router, predict.router, places.router, sightings.router, stats.router):
    app.include_router(r)
