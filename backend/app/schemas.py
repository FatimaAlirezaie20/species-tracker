"""Request and response shapes (Pydantic). FastAPI validates every request
against these and returns 422 with a readable message when something is wrong."""
from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# ---------- auth ----------
class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=6, max_length=100)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    created_at: datetime


# ---------- predictions ----------
class SpeciesScore(BaseModel):
    species: str
    confidence: float = Field(ge=0, le=1)


class SpeciesInfo(BaseModel):
    habitat: str
    diet: str
    fact: str


class PredictionOut(BaseModel):
    prediction_id: int
    mode: str
    image_path: str
    species_info: SpeciesInfo | None = None
    uncertain: bool      # True when the top confidence is below LOW_CONFIDENCE
    predictions: List[SpeciesScore]


class PredictionHistoryOut(BaseModel):
    """One past /api/predict call, read back from the predictions table."""
    id: int
    mode: str
    image_path: str
    top_species: str
    top_confidence: float
    predictions: List[SpeciesScore]
    saved: bool          # True when a sighting was saved from this prediction
    created_at: datetime


# ---------- sightings ----------
def _clean_species(v):
    if v is None:
        return v
    v = v.strip().lower()
    if not v:
        raise ValueError("species must not be empty")
    return v


def _check_location(lat, lng):
    if (lat is None) != (lng is None):
        raise ValueError("latitude and longitude must be given together")


class SightingCreate(BaseModel):
    species: str = Field(min_length=1, max_length=100)
    confidence: float = Field(ge=0, le=1)
    image_path: Optional[str] = Field(default=None, max_length=255)
    prediction_id: Optional[int] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    place_name: Optional[str] = Field(default=None, max_length=255)
    notes: str = Field(default="", max_length=1000)

    @field_validator("place_name")
    @classmethod
    def clean_place(cls, value):
        return (value or "").strip() or None

    _species = field_validator("species")(_clean_species)

    @field_validator("image_path")
    @classmethod
    def image_from_our_uploads(cls, v):
        if v and not v.startswith("/api/uploads/"):
            raise ValueError("image_path must come from /api/predict")
        return v

    @model_validator(mode="after")
    def location_pair(self):
        _check_location(self.latitude, self.longitude)
        if self.place_name and self.latitude is None:
            raise ValueError("Place name requires a location")
        return self


class SightingUpdate(BaseModel):
    """Used by PATCH (edit form): every field is optional, only sent fields change.
    To clear a location send both latitude and longitude as null."""
    species: Optional[str] = Field(default=None, min_length=1, max_length=100)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    place_name: Optional[str] = Field(default=None, max_length=255)
    notes: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("place_name")
    @classmethod
    def clean_place(cls, value):
        return (value or "").strip() or None

    _species = field_validator("species")(_clean_species)

    @model_validator(mode="after")
    def location_pair(self):
        sent = self.model_fields_set
        if ("latitude" in sent) != ("longitude" in sent):
            raise ValueError("latitude and longitude must be updated together")
        _check_location(self.latitude, self.longitude)
        if "species" in sent and self.species is None:
            raise ValueError("species cannot be null")
        if "notes" in sent and self.notes is None:
            self.notes = ""
        return self


class SightingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    species: str
    confidence: float
    image_path: Optional[str]
    prediction_id: Optional[int]
    latitude: Optional[float]
    longitude: Optional[float]
    place_name: Optional[str]
    notes: str
    created_at: datetime
    updated_at: datetime


# ---------- stats ----------
class SpeciesCount(BaseModel):
    species: str
    count: int
    average_confidence: float


class MonthCount(BaseModel):
    month: str          # "2026-12"
    count: int


class StatsOut(BaseModel):
    total: int
    species_count: int
    average_confidence: float
    with_location: int
    low_confidence: int
    most_common: Optional[str]
    by_species: List[SpeciesCount]
    by_month: List[MonthCount]
