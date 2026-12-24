from datetime import datetime

from app.database import SessionLocal
from app.models import Sighting

from .conftest import add_sighting


def test_stats_empty(client, auth):
    s = client.get("/api/stats", headers=auth).json()
    assert s["total"] == 0 and s["most_common"] is None and s["by_species"] == []


def test_stats(client, auth, other_auth):
    add_sighting(client, auth, species="dog", confidence=0.9, latitude=1, longitude=1)
    add_sighting(client, auth, species="dog", confidence=0.5)
    cat = add_sighting(client, auth, species="cat", confidence=0.7)
    add_sighting(client, other_auth, species="cow", confidence=0.9)   # must not be counted
    with SessionLocal() as db:
        db.get(Sighting, cat["id"]).created_at = datetime(2025, 11, 3)
        db.commit()

    s = client.get("/api/stats", headers=auth).json()
    assert s["total"] == 3
    assert s["species_count"] == 2
    assert s["average_confidence"] == 0.7
    assert s["with_location"] == 1
    assert s["low_confidence"] == 1
    assert s["most_common"] == "dog"
    assert s["by_species"][0] == {"species": "dog", "count": 2, "average_confidence": 0.7}
    assert s["by_month"][0] == {"month": "2025-11", "count": 1}
    assert sum(m["count"] for m in s["by_month"]) == 3


def test_health(client, fake_ml):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "database": "ok", "ml": "ok", "ml_mode": "mock"}
