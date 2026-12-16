import csv
import io
from datetime import date, datetime, timedelta

from app.database import SessionLocal
from app.models import Sighting

from .conftest import add_sighting


def test_create_and_get(client, auth):
    s = add_sighting(client, auth, species="  Dog ", confidence=0.91,
                     latitude=25.03, longitude=121.56, notes="near the park")
    assert s["species"] == "dog"           # trimmed and lower-cased
    r = client.get(f"/api/sightings/{s['id']}", headers=auth)
    assert r.status_code == 200
    assert r.json()["notes"] == "near the park"


def test_create_validation(client, auth):
    bad = [
        {"species": "", "confidence": 0.5},
        {"species": "dog", "confidence": 1.5},
        {"species": "dog", "confidence": 0.5, "latitude": 95, "longitude": 10},
        {"species": "dog", "confidence": 0.5, "latitude": 10},          # longitude missing
        {"species": "dog", "confidence": 0.5, "notes": "x" * 1001},
        {"confidence": 0.5},
    ]
    for body in bad:
        r = client.post("/api/sightings", headers=auth, json=body)
        assert r.status_code == 422, body
        assert isinstance(r.json()["detail"], str)


def test_patch_edits_only_sent_fields(client, auth):
    s = add_sighting(client, auth, notes="old", latitude=1, longitude=2)
    r = client.patch(f"/api/sightings/{s['id']}", headers=auth, json={"notes": "new"})
    assert r.status_code == 200
    body = r.json()
    assert body["notes"] == "new" and body["latitude"] == 1 and body["species"] == "dog"

    r = client.patch(f"/api/sightings/{s['id']}", headers=auth,
                     json={"species": "Cat", "latitude": None, "longitude": None})
    assert r.json()["species"] == "cat" and r.json()["latitude"] is None


def test_patch_validation(client, auth):
    s = add_sighting(client, auth)
    for body in [{"latitude": 10}, {"species": None}, {"species": "   "}, {"longitude": 200, "latitude": 0}]:
        r = client.patch(f"/api/sightings/{s['id']}", headers=auth, json=body)
        assert r.status_code == 422, body


def test_put_replaces_everything(client, auth):
    s = add_sighting(client, auth, notes="old", latitude=1, longitude=2)
    r = client.put(f"/api/sightings/{s['id']}", headers=auth, json={"species": "cow", "confidence": 0.4})
    assert r.status_code == 200
    assert r.json()["species"] == "cow" and r.json()["latitude"] is None and r.json()["notes"] == ""


def test_delete(client, auth):
    s = add_sighting(client, auth)
    assert client.delete(f"/api/sightings/{s['id']}", headers=auth).status_code == 204
    assert client.get(f"/api/sightings/{s['id']}", headers=auth).status_code == 404
    assert client.delete(f"/api/sightings/{s['id']}", headers=auth).status_code == 404


def test_users_cannot_see_or_change_each_other(client, auth, other_auth):
    s = add_sighting(client, auth)
    sid = s["id"]
    assert client.get(f"/api/sightings/{sid}", headers=other_auth).status_code == 404
    assert client.patch(f"/api/sightings/{sid}", headers=other_auth, json={"notes": "x"}).status_code == 404
    assert client.delete(f"/api/sightings/{sid}", headers=other_auth).status_code == 404
    assert client.get("/api/sightings", headers=other_auth).json() == []


def _set_created(sid, when):
    with SessionLocal() as db:
        db.get(Sighting, sid).created_at = when
        db.commit()


def test_filters(client, auth):
    a = add_sighting(client, auth, species="dog", confidence=0.95, notes="big brown dog", latitude=1, longitude=1)
    b = add_sighting(client, auth, species="cat", confidence=0.40, notes="on the roof")
    c = add_sighting(client, auth, species="dog", confidence=0.70, notes="100% sure")
    _set_created(a["id"], datetime(2026, 1, 10, 12))
    _set_created(b["id"], datetime(2026, 2, 5, 8))
    _set_created(c["id"], datetime(2026, 3, 1, 23, 59))

    def ids(**params):
        r = client.get("/api/sightings", headers=auth, params=params)
        assert r.status_code == 200, r.text
        return [s["id"] for s in r.json()]

    assert ids() == [c["id"], b["id"], a["id"]]                       # newest first
    assert ids(sort="oldest") == [a["id"], b["id"], c["id"]]
    assert ids(sort="confidence") == [a["id"], c["id"], b["id"]]
    assert ids(species="DOG") == [c["id"], a["id"]]
    assert ids(q="roof") == [b["id"]]
    assert ids(q="%") == [c["id"]]                                     # % is matched literally
    assert ids(min_confidence=0.6) == [c["id"], a["id"]]
    assert ids(max_confidence=0.5) == [b["id"]]
    assert ids(date_from="2026-02-01") == [c["id"], b["id"]]
    assert ids(date_to="2026-03-01") == [c["id"], b["id"], a["id"]]  # date_to is inclusive
    assert ids(date_from="2026-02-01", date_to="2026-02-28") == [b["id"]]
    assert ids(has_location=True) == [a["id"]]
    assert ids(has_location=False) == [c["id"], b["id"]]


def test_pagination_and_total_header(client, auth):
    for i in range(5):
        add_sighting(client, auth, notes=str(i))
    r = client.get("/api/sightings", headers=auth, params={"limit": 2, "offset": 1})
    assert r.headers["X-Total-Count"] == "5"
    assert [s["notes"] for s in r.json()] == ["3", "2"]


def test_bad_filters(client, auth):
    for params in [{"min_confidence": 0.9, "max_confidence": 0.1},
                   {"date_from": "2026-05-01", "date_to": "2026-04-01"},
                   {"date_from": "yesterday"}, {"sort": "random"}, {"limit": 0}]:
        r = client.get("/api/sightings", headers=auth, params=params)
        assert r.status_code == 422, params


def test_species_list(client, auth):
    add_sighting(client, auth, species="dog")
    add_sighting(client, auth, species="cat")
    add_sighting(client, auth, species="dog")
    assert client.get("/api/sightings/species", headers=auth).json() == ["cat", "dog"]


def test_export_csv(client, auth, other_auth):
    add_sighting(client, auth, species="dog", confidence=0.9, latitude=1.5, longitude=2.5, notes="good, boy")
    add_sighting(client, auth, species="cat", confidence=0.4, notes="=HYPERLINK(\"x\")")
    add_sighting(client, other_auth, species="cow")             # must not be exported

    r = client.get("/api/sightings/export.csv", headers=auth)
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert "attachment" in r.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(r.text)))
    assert rows[0][:3] == ["id", "species", "confidence"]
    assert sorted(row[1] for row in rows[1:]) == ["cat", "dog"]
    dog = next(row for row in rows if row[1] == "dog")
    assert dog[3:6] == ["1.5", "2.5", "good, boy"]                # comma kept inside one cell
    cat = next(row for row in rows if row[1] == "cat")
    assert cat[5].startswith("'=")                                # formula neutralised


def test_export_csv_uses_filters(client, auth):
    add_sighting(client, auth, species="dog")
    add_sighting(client, auth, species="cat")
    r = client.get("/api/sightings/export.csv", headers=auth, params={"species": "cat"})
    rows = list(csv.reader(io.StringIO(r.text)))
    assert [row[1] for row in rows[1:]] == ["cat"]
    assert client.get("/api/sightings/export.csv").status_code == 401


def test_list_returns_everything_without_limit(client, auth):
    # The frontend calls GET /api/sightings with no parameters and expects all rows.
    for i in range(60):
        add_sighting(client, auth, notes=str(i))
    r = client.get("/api/sightings", headers=auth)
    assert len(r.json()) == 60
    assert r.headers["X-Total-Count"] == "60"
