from collections import Counter

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import LOW_CONFIDENCE
from ..database import get_db
from ..models import Sighting, User
from ..schemas import StatsOut
from ..security import get_current_user

router = APIRouter(prefix="/api", tags=["stats"])


@router.get("/stats", response_model=StatsOut)
def stats(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    mine = db.query(Sighting).filter(Sighting.user_id == user.id)

    # Counting and averaging per species is done by the database (GROUP BY).
    rows = (db.query(Sighting.species, func.count(Sighting.id), func.avg(Sighting.confidence))
            .filter(Sighting.user_id == user.id)
            .group_by(Sighting.species).all())
    by_species = sorted(
        ({"species": s, "count": c, "average_confidence": round(float(a or 0), 3)} for s, c, a in rows),
        key=lambda x: (-x["count"], x["species"]),
    )
    total = sum(x["count"] for x in by_species)
    avg = mine.with_entities(func.avg(Sighting.confidence)).scalar()

    # Grouping by month is done in Python because the SQL date functions differ
    # between PostgreSQL (production) and SQLite (tests).
    months = Counter(d.strftime("%Y-%m") for (d,) in mine.with_entities(Sighting.created_at))

    return {
        "total": total,
        "species_count": len(by_species),
        "average_confidence": round(float(avg or 0), 3),
        "with_location": mine.filter(Sighting.latitude.is_not(None)).count(),
        "low_confidence": mine.filter(Sighting.confidence < LOW_CONFIDENCE).count(),
        "most_common": by_species[0]["species"] if by_species else None,
        "by_species": by_species,
        "by_month": [{"month": m, "count": c} for m, c in sorted(months.items())],
    }
