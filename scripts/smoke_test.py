"""End-to-end smoke test for a running Species Tracker stack.

Uses only the Python standard library, so it runs on any computer with Python 3.

    docker compose up --build            # in another terminal
    python scripts/smoke_test.py         # tests http://localhost:8080/api
    python scripts/smoke_test.py --image my_dog.jpg --url http://localhost:8000/api

It registers a new user, logs in, uploads an image, saves / edits / lists / deletes
a sighting, checks stats and checks that another user cannot touch the data.
Exit code 0 = everything passed, 1 = at least one check failed.
"""
import argparse
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid

# 1x1 pixel PNG, used when no --image is given
TINY_PNG = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010802000000907753de"
    "0000000c49444154789c63b05910050002520137d0ae4ef30000000049454e44ae426082"
)

failures = 0


def check(name, ok, info=""):
    global failures
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({info})" if info and not ok else ""))
    if not ok:
        failures += 1


def call(base, method, path, token=None, json_body=None, form=None, file=None):
    """Send one request. Returns (status_code, parsed_json_or_None)."""
    headers, data = {}, None
    if token:
        headers["Authorization"] = "Bearer " + token
    if json_body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(json_body).encode()
    elif form is not None:
        data = urllib.parse.urlencode(form).encode()
    elif file is not None:
        name, content, ctype = file
        boundary = uuid.uuid4().hex
        headers["Content-Type"] = "multipart/form-data; boundary=" + boundary
        data = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{name}\"\r\n"
                f"Content-Type: {ctype}\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode()
    req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    except urllib.error.URLError as e:
        print(f"Cannot reach {base}: {e.reason}\nIs 'docker compose up' running?")
        sys.exit(2)
    try:
        return status, json.loads(raw) if raw else None
    except ValueError:
        return status, None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", default="http://localhost:8080/api", help="API base URL")
    ap.add_argument("--image", help="image file to upload (default: a 1x1 PNG)")
    a = ap.parse_args()
    base = a.url.rstrip("/")

    if a.image:
        with open(a.image, "rb") as f:
            content = f.read()
        ctype = "image/png" if a.image.lower().endswith(".png") else "image/jpeg"
        image = (a.image.replace("\\", "/").split("/")[-1], content, ctype)
    else:
        image = ("tiny.png", TINY_PNG, "image/png")

    user = "smoke_" + uuid.uuid4().hex[:8]
    pw = "secret123"

    s, body = call(base, "GET", "/health")
    check("health endpoint answers 200", s == 200, f"status {s} {body}")

    s, _ = call(base, "POST", "/auth/register", json_body={"username": user, "password": pw})
    check("register new user (201)", s == 201, f"status {s}")
    s, _ = call(base, "POST", "/auth/register", json_body={"username": user, "password": pw})
    check("duplicate username rejected (409)", s == 409, f"status {s}")
    s, _ = call(base, "POST", "/auth/login", form={"username": user, "password": "wrong-password"})
    check("wrong password rejected (401)", s == 401, f"status {s}")
    s, body = call(base, "POST", "/auth/login", form={"username": user, "password": pw})
    token = (body or {}).get("access_token")
    check("login returns a token", s == 200 and bool(token), f"status {s}")
    if not token:
        sys.exit(1)

    s, _ = call(base, "GET", "/sightings")
    check("sightings without token rejected (401)", s == 401, f"status {s}")

    s, pred = call(base, "POST", "/predict", token, file=image)
    ok = s == 200 and isinstance(pred, dict) and pred.get("predictions")
    check("predict returns top predictions", bool(ok), f"status {s} {pred}")
    if not ok:
        sys.exit(1)
    top = pred["predictions"][0]
    print(f"       -> {top['species']} {top['confidence']:.2f} (mode: {pred.get('mode')})")

    s, _ = call(base, "POST", "/predict", token, file=("notes.txt", b"not an image", "text/plain"))
    check("non-image upload rejected (4xx)", 400 <= s < 500, f"status {s}")

    sighting = {"species": top["species"], "confidence": top["confidence"],
                "image_path": pred.get("image_path"), "latitude": 25.04, "longitude": 121.56,
                "notes": "smoke test"}
    s, saved = call(base, "POST", "/sightings", token, json_body=sighting)
    check("save sighting (201)", s == 201 and isinstance(saved, dict) and "id" in saved, f"status {s} {saved}")
    if s != 201:
        sys.exit(1)
    sid = saved["id"]

    s, items = call(base, "GET", "/sightings", token)
    check("saved sighting appears in the list", s == 200 and any(i["id"] == sid for i in items or []), f"status {s}")

    s, upd = call(base, "PUT", f"/sightings/{sid}", token, json_body=dict(sighting, notes="edited"))
    check("edit sighting", s == 200 and (upd or {}).get("notes") == "edited", f"status {s} {upd}")

    s, st = call(base, "GET", "/stats", token)
    check("stats count the sighting", s == 200 and (st or {}).get("total", 0) >= 1, f"status {s} {st}")

    other = "smoke_" + uuid.uuid4().hex[:8]
    call(base, "POST", "/auth/register", json_body={"username": other, "password": pw})
    _, b2 = call(base, "POST", "/auth/login", form={"username": other, "password": pw})
    t2 = (b2 or {}).get("access_token")
    s, _ = call(base, "DELETE", f"/sightings/{sid}", t2)
    check("another user cannot delete it (404)", s == 404, f"status {s}")

    s, _ = call(base, "DELETE", f"/sightings/{sid}", token)
    check("owner deletes sighting (204)", s == 204, f"status {s}")
    s, items = call(base, "GET", "/sightings", token)
    check("deleted sighting is gone", s == 200 and not any(i["id"] == sid for i in items or []), f"status {s}")

    print("\nSMOKE TEST " + ("FAILED: %d check(s)" % failures if failures else "PASSED"))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
