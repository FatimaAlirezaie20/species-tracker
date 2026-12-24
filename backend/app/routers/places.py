"""Search places and look up a nearby address for a user-selected pin."""
import asyncio
import math
import os
import time
from collections import OrderedDict

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..security import get_current_user

router = APIRouter(prefix="/api/places", tags=["places"], dependencies=[Depends(get_current_user)])
PHOTON_URL = os.getenv("PHOTON_URL", "https://photon.komoot.io").rstrip("/")
_cache = OrderedDict()
_lock = asyncio.Lock()
_last_request = -math.inf


class Place(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


# These city centers also let the classroom demo run with no geocoder connection.
DEMO_CITIES = [
    Place(name="Kabul, Afghanistan", latitude=34.5260, longitude=69.1777),
    Place(name="Kunming, China", latitude=25.0406, longitude=102.7123),
    Place(name="Nairobi, Kenya", latitude=-1.2864, longitude=36.8172),
    Place(name="Rabat, Morocco", latitude=34.0209, longitude=-6.8416),
    Place(name="Paris, France", latitude=48.8566, longitude=2.3522),
]


def parse_feature(feature):
    props = feature["properties"]
    lng, lat = feature["geometry"]["coordinates"]
    street = " ".join(str(props[key]) for key in ("housenumber", "street") if props.get(key))
    parts = [props.get("name"), street, props.get("district"), props.get("city"),
             props.get("state"), props.get("country")]
    name = ", ".join(dict.fromkeys(str(part) for part in parts if part))
    return Place(name=name[:255], latitude=lat, longitude=lng)


async def photon(path, params):
    global _last_request
    key = (path, tuple(sorted(params.items())))
    async with _lock:
        now = time.monotonic()
        if key in _cache:
            expires, places = _cache[key]
            if expires > now:
                _cache.move_to_end(key)
                return places
        if now - _last_request < 1:
            raise HTTPException(429, "Place lookup is busy. Try again in a moment.")
        _last_request = now

    try:
        async with httpx.AsyncClient(timeout=6, headers={"User-Agent": "SpeciesTracker/1.1"}) as client:
            response = await client.get(f"{PHOTON_URL}/{path}", params=params)
            response.raise_for_status()
        features = response.json()["features"]
        if not isinstance(features, list):
            raise ValueError("Expected a feature list")
        places = []
        for feature in features:
            try:
                places.append(parse_feature(feature))
            except (AttributeError, ValueError, KeyError, TypeError):
                continue
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        raise HTTPException(503, "Place lookup is unavailable. You can still set a pin and enter a place name.") from None

    async with _lock:
        _cache[key] = (time.monotonic() + 3600, places)
        _cache.move_to_end(key)
        if len(_cache) > 256:
            _cache.popitem(last=False)
    return places


@router.get("/search", response_model=list[Place])
async def search(q: str = Query(min_length=2, max_length=120)):
    query = " ".join(q.casefold().split())
    if len(query) < 2:
        return []
    matches = [city for city in DEMO_CITIES if query in (city.name.casefold(), city.name.split(",")[0].casefold())]
    if matches:
        return matches
    return await photon("api", {"q": query, "limit": 5, "lang": "en"})


def nearby_demo_city(lat, lon):
    for city in DEMO_CITIES:
        # Use the city label within about 11 km of its center during an outage.
        longitude_delta = (lon - city.longitude) * math.cos(math.radians(city.latitude))
        if math.hypot(lat - city.latitude, longitude_delta) < 0.10:
            return city
    return None


@router.get("/reverse", response_model=Place | None)
async def reverse(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180)):
    try:
        results = await photon("reverse", {"lat": round(lat, 5), "lon": round(lon, 5),
                                           "limit": 1, "lang": "en"})
    except HTTPException:
        fallback = nearby_demo_city(lat, lon)
        if fallback:
            return fallback
        raise
    return results[0] if results else nearby_demo_city(lat, lon)
