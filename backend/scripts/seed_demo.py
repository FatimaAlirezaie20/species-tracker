"""Create or refresh sample records for a dedicated local demo account."""
from datetime import timedelta
from getpass import getpass
from pathlib import Path
from shutil import copyfile

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import UPLOAD_DIR
from app.database import SessionLocal
from app.main import create_tables
from app.models import Sighting, User, utcnow
from app.routers.places import DEMO_CITIES
from app.security import hash_password, verify_password

SAMPLES = [
    ("horse", "horse-running.jpg", DEMO_CITIES[0], 0.96),
    ("butterfly", "butterfly-color.jpg", DEMO_CITIES[1], 0.92),
    ("elephant", "elephant.webp", DEMO_CITIES[2], 0.97),
    ("squirrel", "squirrel.webp", DEMO_CITIES[4], 0.88),
]


def seed(password, photos_dir=Path("/app/demo-photos")):
    if not 6 <= len(password) <= 100:
        raise ValueError("Use a demo password between 6 and 100 characters.")
    if not all((photos_dir / filename).is_file() for _, filename, _, _ in SAMPLES):
        raise ValueError("Demo photos are missing. Run this script through Docker Compose.")
    create_tables()
    with SessionLocal() as db, db.begin():
        account = select(User).where(User.username == "demo").with_for_update()
        user = db.scalar(account)
        if not user:
            try:
                with db.begin_nested():
                    user = User(username="demo", password_hash=hash_password(password))
                    db.add(user)
                    db.flush()
            except IntegrityError:
                user = db.scalar(account)
        if not user or not verify_password(password, user.password_hash):
            raise ValueError("The demo username already exists. Enter that account's password.")
        current = set(db.scalars(select(Sighting.image_path).where(Sighting.user_id == user.id)))
        now = utcnow()
        for i, (species, filename, city, score) in enumerate(SAMPLES):
            upload_name = f"demo-{filename}"
            image_path = f"/api/uploads/{upload_name}"
            copyfile(photos_dir / filename, Path(UPLOAD_DIR) / upload_name)
            if image_path not in current:
                db.add(Sighting(user_id=user.id, species=species, confidence=score,
                                image_path=image_path, latitude=city.latitude, longitude=city.longitude,
                                place_name=city.name, notes="Sample sighting for the classroom demo.",
                                created_at=now - timedelta(days=i * 3)))


if __name__ == "__main__":
    try:
        seed(getpass("Demo password: "))
    except ValueError as error:
        raise SystemExit(str(error)) from None
    print("Ready. Sign in as demo using the password you entered.")
