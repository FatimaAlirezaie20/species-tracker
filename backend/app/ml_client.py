"""Talks to the ML service (ml/service/main.py).

Contract: POST {ML_URL}/predict with form field "file"
          -> {"mode": "real"|"mock", "predictions": [{"species", "confidence"}, ...]}
Kept in its own module so tests can replace predict_image() with a fake.
"""
import httpx

from .config import ML_TIMEOUT_SECONDS, ML_URL


class MLServiceError(Exception):
    """Raised when the ML service is down, slow, or answers with something unexpected."""

    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def _check_response(body) -> dict:
    preds = body.get("predictions") if isinstance(body, dict) else None
    if not isinstance(preds, list) or not preds:
        raise MLServiceError(502, "ML service returned an invalid response")
    clean = []
    for p in preds[:3]:
        try:
            conf = float(p["confidence"])
            species = str(p["species"]).strip().lower()
        except (KeyError, TypeError, ValueError):
            raise MLServiceError(502, "ML service returned an invalid response")
        clean.append({"species": species, "confidence": min(max(conf, 0.0), 1.0)})
    clean.sort(key=lambda p: -p["confidence"])
    return {"mode": body.get("mode", "real"), "predictions": clean}


async def predict_image(filename: str, data: bytes, content_type: str) -> dict:
    try:
        async with httpx.AsyncClient(timeout=ML_TIMEOUT_SECONDS) as client:
            r = await client.post(f"{ML_URL}/predict", files={"file": (filename, data, content_type)})
    except httpx.TimeoutException:
        raise MLServiceError(504, "ML service took too long to answer")
    except httpx.HTTPError:
        raise MLServiceError(503, "ML service is not available")
    if r.status_code == 400:
        raise MLServiceError(400, "The file could not be read as an image")
    if r.status_code != 200:
        raise MLServiceError(502, "ML service could not process the image")
    try:
        body = r.json()
    except ValueError:
        raise MLServiceError(502, "ML service returned an invalid response")
    return _check_response(body)


async def ml_health() -> dict | None:
    try:
        async with httpx.AsyncClient(timeout=3) as client:
            r = await client.get(f"{ML_URL}/health")
        return r.json() if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None
