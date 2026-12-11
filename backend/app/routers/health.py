from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from .. import ml_client
from ..database import get_db

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health(db: Session = Depends(get_db)):
    """200 when the database answers; ML status is reported but optional."""
    try:
        db.execute(text("SELECT 1"))
        database = "ok"
    except Exception:
        database = "unavailable"
    ml = await ml_client.ml_health()
    body = {
        "status": "ok" if database == "ok" else "degraded",
        "database": database,
        "ml": "ok" if ml else "unavailable",
        "ml_mode": ml.get("mode") if ml else None,
    }
    return JSONResponse(status_code=200 if database == "ok" else 503, content=body)
