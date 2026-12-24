import csv
import io
from datetime import date, datetime, time, timedelta
from enum import Enum
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Prediction, Sighting, User
from ..schemas import SightingCreate, SightingOut, SightingUpdate
from ..security import get_current_user

router = APIRouter(prefix="/api/sightings", tags=["sightings"])


class SortBy(str, Enum):
    newest = "newest"
    oldest = "oldest"
    confidence = "confidence"
    species = "species"


SORTS = {
    SortBy.newest: (Sighting.created_at.desc(), Sighting.id.desc()),
    SortBy.oldest: (Sighting.created_at.asc(), Sighting.id.asc()),
    SortBy.confidence: (Sighting.confidence.desc(), Sighting.id.desc()),
    SortBy.species: (Sighting.species.asc(), Sighting.created_at.desc()),
}


def own_sighting(sid: int, db: Session, user: User) -> Sighting:
    """Return the sighting only if it belongs to the user. Someone else's sighting
    gives the same 404 as a missing one, so ids of other users are not revealed."""
    s = db.get(Sighting, sid)
    if not s or s.user_id != user.id:
        raise HTTPException(404, "Sighting not found")
    return s


def check_image_and_prediction(data: dict, db: Session, user: User) -> dict:
    """prediction_id and image_path must come from this user's own /api/predict calls."""
    pred = None
    if data.get("prediction_id") is not None:
        pred = db.get(Prediction, data["prediction_id"])
        if not pred or pred.user_id != user.id:
            raise HTTPException(404, "Prediction not found")
        if data.get("image_path") and data["image_path"] != pred.image_path:
            raise HTTPException(400, "image_path does not match the prediction")
        data["image_path"] = pred.image_path
    elif data.get("image_path"):
        pred = (db.query(Prediction)
                .filter(Prediction.user_id == user.id, Prediction.image_path == data["image_path"])
                .first())
        if not pred:
            raise HTTPException(400, "image_path does not belong to one of your predictions")
        data["prediction_id"] = pred.id
    return data


def sighting_filters(
    species: Optional[str] = Query(None, max_length=100, description="Exact species, case-insensitive"),
    q: Optional[str] = Query(None, max_length=100, description="Text search in species, place and notes"),
    min_confidence: Optional[float] = Query(None, ge=0, le=1),
    max_confidence: Optional[float] = Query(None, ge=0, le=1),
    date_from: Optional[date] = Query(None, description="YYYY-MM-DD, inclusive"),
    date_to: Optional[date] = Query(None, description="YYYY-MM-DD, inclusive"),
    has_location: Optional[bool] = None,
    sort: SortBy = SortBy.newest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Shared by the list and the CSV export: builds the filtered, sorted query
    of the logged-in user's sightings from the query-string parameters."""
    if min_confidence is not None and max_confidence is not None and min_confidence > max_confidence:
        raise HTTPException(422, "min_confidence must not be greater than max_confidence")
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "date_from must not be after date_to")

    query = db.query(Sighting).filter(Sighting.user_id == user.id)
    if species:
        query = query.filter(Sighting.species == species.strip().lower())
    if q:
        query = query.filter(or_(Sighting.species.icontains(q, autoescape=True),
                                 Sighting.place_name.icontains(q, autoescape=True),
                                 Sighting.notes.icontains(q, autoescape=True)))
    if min_confidence is not None:
        query = query.filter(Sighting.confidence >= min_confidence)
    if max_confidence is not None:
        query = query.filter(Sighting.confidence <= max_confidence)
    if date_from:
        query = query.filter(Sighting.created_at >= datetime.combine(date_from, time.min))
    if date_to:
        query = query.filter(Sighting.created_at < datetime.combine(date_to + timedelta(days=1), time.min))
    if has_location is True:
        query = query.filter(Sighting.latitude.is_not(None))
    elif has_location is False:
        query = query.filter(Sighting.latitude.is_(None))
    return query.order_by(*SORTS[sort])


@router.get("", response_model=List[SightingOut])
def list_sightings(
    response: Response,
    query=Depends(sighting_filters),
    limit: Optional[int] = Query(None, ge=1, le=1000, description="Leave out to get all sightings"),
    offset: int = Query(0, ge=0),
):
    """The user's sightings with optional filters. The total number of matches
    (before limit/offset) is returned in the X-Total-Count header.
    Without limit every sighting is returned, because the frontend loads the
    whole list once and filters it in the browser."""
    response.headers["X-Total-Count"] = str(query.order_by(None).count())
    query = query.offset(offset)
    return query.limit(limit).all() if limit else query.all()


CSV_COLUMNS = ["id", "species", "confidence", "latitude", "longitude", "notes", "image_path", "created_at", "place_name"]


def _csv_cell(value):
    """Stop spreadsheet apps from running a note like '=HYPERLINK(...)' as a formula."""
    if value is None:
        return ""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


@router.get("/export.csv", response_class=StreamingResponse)
def export_csv(query=Depends(sighting_filters)):
    """Download the (filtered) sightings as a CSV file, e.g. to open in Excel."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_COLUMNS)
    for s in query.all():
        writer.writerow([_csv_cell(v) for v in (
            s.id, s.species, round(s.confidence, 4), s.latitude, s.longitude,
            s.notes, s.image_path, s.created_at.isoformat(timespec="seconds"), s.place_name)])
    filename = f"sightings-{date.today().isoformat()}.csv"
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{filename}"'})


@router.get("/species", response_model=List[str])
def species_list(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Distinct species the user has saved, for the frontend's filter dropdown."""
    rows = (db.query(Sighting.species).filter(Sighting.user_id == user.id)
            .distinct().order_by(Sighting.species).all())
    return [r[0] for r in rows]


@router.post("", status_code=201, response_model=SightingOut)
def create_sighting(s: SightingCreate, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    data = check_image_and_prediction(s.model_dump(), db, user)
    obj = Sighting(user_id=user.id, **data)
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get("/{sid}", response_model=SightingOut)
def get_sighting(sid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return own_sighting(sid, db, user)


@router.put("/{sid}", response_model=SightingOut)
def replace_sighting(sid: int, s: SightingCreate, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    """Full update: every field is replaced."""
    obj = own_sighting(sid, db, user)
    data = check_image_and_prediction(s.model_dump(), db, user)
    for k, v in data.items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return obj


@router.patch("/{sid}", response_model=SightingOut)
def edit_sighting(sid: int, s: SightingUpdate, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    """Partial update for the edit form: species, notes and location only."""
    obj = own_sighting(sid, db, user)
    data = s.model_dump(exclude_unset=True)
    if "latitude" in data and (data["latitude"], data["longitude"]) != (obj.latitude, obj.longitude):
        data.setdefault("place_name", None)
    if data.get("place_name") and data.get("latitude", obj.latitude) is None:
        raise HTTPException(422, "Place name requires a location")
    for k, v in data.items():
        setattr(obj, k, v)
    db.commit()
    db.refresh(obj)
    return obj


@router.delete("/{sid}", status_code=204)
def delete_sighting(sid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.delete(own_sighting(sid, db, user))
    db.commit()
    return Response(status_code=204)
