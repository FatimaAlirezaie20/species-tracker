from pathlib import Path

from fastapi import HTTPException
from sqlalchemy import text

from app.database import engine
from app.main import create_tables
from app.routers import places
from scripts.seed_demo import seed
from tests.conftest import add_sighting, upload


def test_sighting_place_is_saved_searchable_and_exported(client, auth):
    row = add_sighting(client, auth, latitude=34.526, longitude=69.1777,
                       place_name=" Kabul, Afghanistan ")
    assert row["place_name"] == "Kabul, Afghanistan"
    assert client.get("/api/sightings?q=Kabul", headers=auth).json()[0]["id"] == row["id"]
    assert '"Kabul, Afghanistan"' in client.get("/api/sightings/export.csv", headers=auth).text
    url = f"/api/sightings/{row['id']}"
    moved = client.patch(url, headers=auth, json={"latitude": 1.2, "longitude": 2.3})
    assert moved.json()["place_name"] is None
    cleared = client.patch(url, headers=auth, json={"latitude": None, "longitude": None,
                                                     "place_name": "Stray address"})
    assert cleared.status_code == 422


def test_lookup_and_species_info(client, auth, fake_ml, monkeypatch):
    async def reverse(path, params):
        assert path == "reverse"
        return [places.Place(name="Example address", latitude=params["lat"], longitude=params["lon"])]

    monkeypatch.setattr(places, "photon", reverse)
    found = client.get("/api/places/search?q=Kabul", headers=auth)
    assert found.json()[0]["name"] == "Kabul, Afghanistan"
    found = client.get("/api/places/reverse?lat=34.53&lon=69.17", headers=auth)
    assert found.json()["name"] == "Example address"

    async def unavailable(path, params):
        raise HTTPException(503, "Place lookup is unavailable.")

    monkeypatch.setattr(places, "photon", unavailable)
    fallback = client.get("/api/places/reverse?lat=34.56&lon=69.16", headers=auth)
    assert fallback.json()["name"] == "Kabul, Afghanistan"
    assert client.get("/api/places/reverse?lat=0&lon=0", headers=auth).status_code == 503
    info = upload(client, auth).json()["species_info"]
    assert set(info) == {"habitat", "diet", "fact"}


def test_migrate_existing_sightings_and_seed_demo_twice(client, auth):
    existing = add_sighting(client, auth, notes="Keep this observation")
    with engine.begin() as db:
        db.execute(text("ALTER TABLE sightings DROP COLUMN place_name"))
    create_tables()
    old = client.get(f"/api/sightings/{existing['id']}", headers=auth).json()
    assert old["notes"] == "Keep this observation" and old["place_name"] is None

    photos = Path(__file__).resolve().parents[2] / "frontend" / "demo-photos"
    seed("test-password", photos)
    seed("test-password", photos)
    login = client.post("/api/auth/login", data={"username": "demo", "password": "test-password"})
    demo_auth = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert len(client.get("/api/sightings", headers=demo_auth).json()) == 4
    assert len(client.get("/api/sightings", headers=auth).json()) == 1
