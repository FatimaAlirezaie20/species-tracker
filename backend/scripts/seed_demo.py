"""Create a "demo" user with four example sightings. Safe to run more than once.

    DEMO_PASSWORD=choose-a-password python -m scripts.seed_demo [photo_folder]

A photo named after the species (dog.jpg, elephant.png, ...) is used when the
folder has one; otherwise that sighting is saved without a picture.
"""
import os
import shutil
import sys
import uuid
from pathlib import Path

from app.config import UPLOAD_DIR
from app.database import SessionLocal
from app.main import create_tables
from app.models import Prediction, Sighting, User
from app.security import hash_password, verify_password

USERNAME = "demo"
EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp")

# species, confidence, latitude, longitude, place, notes
SIGHTINGS = [
    ("dog", 0.97, 34.5260, 69.1777, "Kabul, Afghanistan", "Demo: dog resting near the market"),
    ("elephant", 0.94, -1.2864, 36.8172, "Nairobi, Kenya", "Demo: elephant seen on a park visit"),
    ("horse", 0.88, 34.0209, -6.8416, "Rabat, Morocco", "Demo: horse near the old town"),
    ("butterfly", 0.55, 25.0406, 102.7123, "Kunming, China", "Demo: blurry photo, low confidence"),
]


def find_photo(folder, species):
    for ext in EXTENSIONS:
        path = Path(folder) / f"{species}{ext}"
        if path.is_file():
            return path
    return None


def seed(password: str, photos) -> int:
    """Add the demo sightings that are missing. Returns how many were added."""
    create_tables()
    added = 0
    with SessionLocal() as db:
        user = db.query(User).filter(User.username == USERNAME).first()
        if user is None:
            user = User(username=USERNAME, password_hash=hash_password(password))
            db.add(user)
            db.flush()
        elif not verify_password(password, user.password_hash):
            raise ValueError(f'User "{USERNAME}" already exists with a different password')

        for species, confidence, lat, lng, place, notes in SIGHTINGS:
            if db.query(Sighting).filter_by(user_id=user.id, species=species, notes=notes).first():
                continue
            sighting = Sighting(user_id=user.id, species=species, confidence=confidence,
                                latitude=lat, longitude=lng, place_name=place, notes=notes)
            photo = find_photo(photos, species) if photos else None
            if photo:
                name = f"{uuid.uuid4().hex}{photo.suffix}"
                shutil.copyfile(photo, Path(UPLOAD_DIR) / name)
                sighting.image_path = f"/api/uploads/{name}"
                sighting.prediction = Prediction(
                    user_id=user.id, image_path=sighting.image_path, model_mode="demo",
                    top_species=species, top_confidence=confidence,
                    results=[{"species": species, "confidence": confidence}])
            db.add(sighting)
            added += 1
        db.commit()
    return added


if __name__ == "__main__":
    demo_password = os.getenv("DEMO_PASSWORD", "")
    if not 6 <= len(demo_password) <= 100:
        sys.exit("Set DEMO_PASSWORD to a password of 6 to 100 characters")
    try:
        count = seed(demo_password, sys.argv[1] if len(sys.argv) > 1 else None)
    except ValueError as error:
        sys.exit(str(error))
    print(f'Added {count} demo sightings for user "{USERNAME}"')
