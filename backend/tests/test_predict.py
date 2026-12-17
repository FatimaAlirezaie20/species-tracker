import os

from app import ml_client
from app.config import UPLOAD_DIR

from .conftest import PNG, add_sighting, upload


def test_predict_returns_top3_and_saves_image(client, auth, fake_ml):
    r = upload(client, auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "mock"
    assert [p["species"] for p in body["predictions"]] == ["dog", "cat", "horse"]
    assert body["image_path"].startswith("/api/uploads/") and body["image_path"].endswith(".png")
    assert body["prediction_id"] > 0
    assert body["uncertain"] is False          # top score 0.82 >= 0.6
    assert os.path.exists(os.path.join(UPLOAD_DIR, body["image_path"].rsplit("/", 1)[1]))
    # the saved image is served back
    assert client.get(body["image_path"]).content == PNG


def test_predict_rejects_non_images(client, auth, fake_ml):
    r = upload(client, auth, content=b"hello", content_type="text/plain", name="a.txt")
    assert r.status_code == 415
    assert fake_ml.calls == 0


def test_predict_rejects_empty_file(client, auth, fake_ml):
    assert upload(client, auth, content=b"").status_code == 400


def test_predict_rejects_large_file(client, auth, fake_ml):
    r = upload(client, auth, content=b"0" * (5 * 1024 * 1024 + 1))
    assert r.status_code == 413


def test_predict_ml_down(client, auth, fake_ml):
    fake_ml.error = ml_client.MLServiceError(503, "ML service is not available")
    r = upload(client, auth)
    assert r.status_code == 503
    assert r.json()["detail"] == "ML service is not available"


def test_predict_requires_login(client, fake_ml):
    assert upload(client, {}).status_code == 401


def test_ml_response_is_checked_and_sorted():
    body = {"predictions": [{"species": "Cat", "confidence": 0.2}, {"species": "dog", "confidence": 1.4}]}
    clean = ml_client._check_response(body)
    assert clean["mode"] == "real"
    assert clean["predictions"] == [{"species": "dog", "confidence": 1.0},
                                    {"species": "cat", "confidence": 0.2}]


def test_bad_ml_response_raises():
    for bad in [{}, {"predictions": []}, {"predictions": [{"species": "dog"}]}, []]:
        try:
            ml_client._check_response(bad)
        except ml_client.MLServiceError as e:
            assert e.status_code == 502
        else:
            raise AssertionError(f"accepted {bad}")


def test_save_sighting_from_prediction(client, auth, fake_ml):
    pred = upload(client, auth).json()
    s = add_sighting(client, auth, species="dog", confidence=0.82, prediction_id=pred["prediction_id"])
    assert s["image_path"] == pred["image_path"]

    # the image_path alone (what the current frontend sends) also links the prediction
    s2 = add_sighting(client, auth, image_path=pred["image_path"])
    assert s2["prediction_id"] == pred["prediction_id"]


def test_cannot_use_someone_elses_prediction(client, auth, other_auth, fake_ml):
    pred = upload(client, auth).json()
    r = client.post("/api/sightings", headers=other_auth,
                    json={"species": "dog", "confidence": 0.8, "prediction_id": pred["prediction_id"]})
    assert r.status_code == 404
    r = client.post("/api/sightings", headers=other_auth,
                    json={"species": "dog", "confidence": 0.8, "image_path": pred["image_path"]})
    assert r.status_code == 400


def test_image_path_must_be_an_upload(client, auth):
    r = client.post("/api/sightings", headers=auth,
                    json={"species": "dog", "confidence": 0.8, "image_path": "http://evil/x.png"})
    assert r.status_code == 422


def test_low_confidence_is_marked_uncertain(client, auth, fake_ml):
    fake_ml.result = {"mode": "real", "predictions": [
        {"species": "dog", "confidence": 0.26}, {"species": "cat", "confidence": 0.18},
        {"species": "butterfly", "confidence": 0.16}]}
    body = upload(client, auth).json()
    assert body["uncertain"] is True
    assert body["predictions"][0]["species"] == "dog"


def test_prediction_history(client, auth, other_auth, fake_ml):
    first = upload(client, auth).json()
    second = upload(client, auth).json()
    upload(client, other_auth)                          # another user's prediction
    add_sighting(client, auth, prediction_id=first["prediction_id"])

    r = client.get("/api/predictions", headers=auth)
    assert r.status_code == 200
    assert r.headers["X-Total-Count"] == "2"
    items = r.json()
    assert [p["id"] for p in items] == [second["prediction_id"], first["prediction_id"]]
    assert items[0]["saved"] is False and items[1]["saved"] is True
    assert items[0]["top_species"] == "dog" and len(items[0]["predictions"]) == 3

    unsaved = client.get("/api/predictions", headers=auth, params={"saved": "false"}).json()
    assert [p["id"] for p in unsaved] == [second["prediction_id"]]
    only_saved = client.get("/api/predictions", headers=auth, params={"saved": "true"}).json()
    assert [p["id"] for p in only_saved] == [first["prediction_id"]]


def test_get_one_prediction(client, auth, other_auth, fake_ml):
    pid = upload(client, auth).json()["prediction_id"]
    r = client.get(f"/api/predictions/{pid}", headers=auth)
    assert r.status_code == 200 and r.json()["image_path"].startswith("/api/uploads/")
    assert client.get(f"/api/predictions/{pid}", headers=other_auth).status_code == 404
    assert client.get("/api/predictions/9999", headers=auth).status_code == 404
