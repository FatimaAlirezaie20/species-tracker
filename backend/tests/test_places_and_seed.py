import math

import httpx
import pytest

from app.routers import places
from app.species_info import SPECIES_INFO, get_species_info
from scripts.seed_demo import seed
from tests.conftest import PNG


def test_malformed_geocoder_results_are_skipped(client, auth, monkeypatch):
    good = {"properties": {"name": "Lake", "country": "Kenya"}, "geometry": {"coordinates": [36.8, -1.2]}}
    features = [{"properties": None, "geometry": {"coordinates": [1, 2]}},
                {"properties": {}, "geometry": None}, good]
    real_client = httpx.AsyncClient
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"features": features}))
    monkeypatch.setattr(places.httpx, "AsyncClient", lambda **kw: real_client(transport=transport, **kw))
    monkeypatch.setattr(places, "_last_request", -math.inf)
    places._cache.clear()
    r = client.get("/api/places/search?q=lake", headers=auth)
    places._cache.clear()
    assert r.status_code == 200
    assert r.json() == [{"name": "Lake, Kenya", "latitude": -1.2, "longitude": 36.8}]


def test_species_info_covers_the_model_classes():
    assert set(SPECIES_INFO) == {"butterfly", "cat", "chicken", "cow", "dog",
                                 "elephant", "horse", "sheep", "spider", "squirrel"}
    assert get_species_info("dragon") is None


def test_seed_uses_photos_and_rejects_wrong_password(client, tmp_path):
    (tmp_path / "dog.png").write_bytes(PNG)
    assert seed("test-password", tmp_path) == 4
    token = client.post("/api/auth/login", data={"username": "demo", "password": "test-password"}).json()
    rows = client.get("/api/sightings", headers={"Authorization": f"Bearer {token['access_token']}"}).json()
    images = {r["species"]: r["image_path"] for r in rows}
    assert client.get(images["dog"]).content == PNG
    assert images["horse"] is None
    with pytest.raises(ValueError):
        seed("another-password", tmp_path)
