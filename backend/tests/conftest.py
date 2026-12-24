"""Test setup: a throw-away SQLite database, a temp upload folder and a fake
ML service, so the tests run without Docker, PostgreSQL or PyTorch."""
import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="species-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["UPLOAD_DIR"] = os.path.join(_tmp, "uploads")
os.environ["SECRET_KEY"] = "test-secret-key-that-is-at-least-32-bytes"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import ml_client  # noqa: E402
from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

FAKE_RESULT = {"mode": "mock", "predictions": [
    {"species": "dog", "confidence": 0.82},
    {"species": "cat", "confidence": 0.12},
    {"species": "horse", "confidence": 0.06},
]}

# A tiny valid PNG (1x1 pixel) to upload.
PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def fake_ml(monkeypatch):
    """Replace the real ML call. Tests can set fake_ml.result or fake_ml.error."""
    class Fake:
        result = FAKE_RESULT
        error = None
        calls = 0

    async def predict_image(filename, data, content_type):
        Fake.calls += 1
        if Fake.error:
            raise Fake.error
        return ml_client._check_response(Fake.result)

    async def ml_health():
        return {"status": "ok", "mode": "mock"}

    monkeypatch.setattr(ml_client, "predict_image", predict_image)
    monkeypatch.setattr(ml_client, "ml_health", ml_health)
    return Fake


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def make_user(client, username="alice", password="secret123"):
    r = client.post("/api/auth/register", json={"username": username, "password": password})
    assert r.status_code == 201, r.text
    r = client.post("/api/auth/login", data={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def auth(client):
    return make_user(client)


@pytest.fixture
def other_auth(client):
    return make_user(client, "bob")


def upload(client, headers, content=PNG, content_type="image/png", name="dog.png"):
    return client.post("/api/predict", headers=headers, files={"file": (name, content, content_type)})


def add_sighting(client, headers, **fields):
    body = {"species": "dog", "confidence": 0.9, "notes": ""}
    body.update(fields)
    r = client.post("/api/sightings", headers=headers, json=body)
    assert r.status_code == 201, r.text
    return r.json()
