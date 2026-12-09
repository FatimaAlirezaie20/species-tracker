import os, time, uuid
from typing import Optional
import httpx
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from .database import Base, engine, get_db
from .models import User, Sighting
from .auth import hash_password, verify_password, create_token, get_current_user

ML_URL = os.getenv("ML_URL", "http://ml:8001")
UPLOAD_DIR = "/app/uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

app = FastAPI(title="Species Tracker API")
app.mount("/api/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")

@app.on_event("startup")
def startup():
    for _ in range(20):
        try:
            Base.metadata.create_all(engine)
            return
        except OperationalError:
            time.sleep(2)

# ---------- schemas ----------
class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6, max_length=100)

class SightingIn(BaseModel):
    species: str
    confidence: float = Field(ge=0, le=1)
    image_path: Optional[str] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    notes: str = ""

def to_dict(s: Sighting):
    return {"id": s.id, "species": s.species, "confidence": s.confidence,
            "image_path": s.image_path, "latitude": s.latitude,
            "longitude": s.longitude, "notes": s.notes,
            "created_at": s.created_at.isoformat()}

# ---------- health ----------
@app.get("/api/health")
def health():
    return {"status": "ok"}

# ---------- auth ----------
@app.post("/api/auth/register", status_code=201)
def register(c: Credentials, db: Session = Depends(get_db)):
    if db.query(User).filter(User.username == c.username).first():
        raise HTTPException(409, "Username already taken")
    db.add(User(username=c.username, password_hash=hash_password(c.password)))
    db.commit()
    return {"message": "registered"}

@app.post("/api/auth/login")
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.username == form.username).first()
    if not user or not verify_password(form.password, user.password_hash):
        raise HTTPException(401, "Wrong username or password")
    return {"access_token": create_token(user.id), "token_type": "bearer"}

# ---------- predict ----------
@app.post("/api/predict")
async def predict(file: UploadFile = File(...), user: User = Depends(get_current_user)):
    data = await file.read()
    if len(data) > 5 * 1024 * 1024:
        raise HTTPException(413, "Image larger than 5 MB")
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(f"{ML_URL}/predict", files={"file": (file.filename, data, file.content_type)})
    except httpx.HTTPError:
        raise HTTPException(503, "ML service is not available")
    if r.status_code != 200:
        raise HTTPException(400, "ML service could not process the image")
    ext = os.path.splitext(file.filename or "")[1].lower() or ".jpg"
    name = f"{uuid.uuid4().hex}{ext}"
    with open(os.path.join(UPLOAD_DIR, name), "wb") as f:
        f.write(data)
    result = r.json()
    result["image_path"] = f"/api/uploads/{name}"
    return result

# ---------- sightings CRUD ----------
@app.post("/api/sightings", status_code=201)
def create_sighting(s: SightingIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    obj = Sighting(user_id=user.id, **s.model_dump())
    db.add(obj); db.commit(); db.refresh(obj)
    return to_dict(obj)

@app.get("/api/sightings")
def list_sightings(species: Optional[str] = None, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    q = db.query(Sighting).filter(Sighting.user_id == user.id)
    if species:
        q = q.filter(Sighting.species == species)
    return [to_dict(s) for s in q.order_by(Sighting.created_at.desc()).all()]

def own_sighting(sid: int, db: Session, user: User) -> Sighting:
    s = db.get(Sighting, sid)
    if not s or s.user_id != user.id:
        raise HTTPException(404, "Sighting not found")
    return s

@app.put("/api/sightings/{sid}")
def update_sighting(sid: int, s: SightingIn, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    obj = own_sighting(sid, db, user)
    for k, v in s.model_dump().items():
        setattr(obj, k, v)
    db.commit(); db.refresh(obj)
    return to_dict(obj)

@app.delete("/api/sightings/{sid}", status_code=204)
def delete_sighting(sid: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    db.delete(own_sighting(sid, db, user)); db.commit()

# ---------- stats ----------
@app.get("/api/stats")
def stats(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = (db.query(Sighting.species, func.count(Sighting.id))
            .filter(Sighting.user_id == user.id).group_by(Sighting.species).all())
    total = sum(c for _, c in rows)
    avg = db.query(func.avg(Sighting.confidence)).filter(Sighting.user_id == user.id).scalar()
    return {"total": total, "average_confidence": round(avg or 0, 3),
            "by_species": [{"species": s, "count": c} for s, c in sorted(rows, key=lambda x: -x[1])]}
