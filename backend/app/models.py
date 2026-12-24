"""Database tables.

users        - accounts (password stored as a salted PBKDF2 hash)
predictions  - every image the ML service classified (top-3 result kept as JSON)
sightings    - what the user saved: species, confidence, location, notes
"""
from datetime import datetime, timezone

from sqlalchemy import JSON, Column, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship

from .database import Base


def utcnow():
    """Current UTC time without tzinfo (stored the same way in SQLite and PostgreSQL)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False)

    sightings = relationship("Sighting", back_populates="user", cascade="all, delete-orphan")
    predictions = relationship("Prediction", back_populates="user", cascade="all, delete-orphan")


class Prediction(Base):
    __tablename__ = "predictions"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    image_path = Column(String(255), nullable=False)
    model_mode = Column(String(20), nullable=False, default="real")   # "real" or "mock"
    top_species = Column(String(100), nullable=False)
    top_confidence = Column(Float, nullable=False)
    results = Column(JSON, nullable=False)                             # the full top-3 list
    created_at = Column(DateTime, default=utcnow, nullable=False)

    user = relationship("User", back_populates="predictions")


class Sighting(Base):
    __tablename__ = "sightings"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    prediction_id = Column(Integer, ForeignKey("predictions.id", ondelete="SET NULL"), nullable=True)
    species = Column(String(100), nullable=False, index=True)
    confidence = Column(Float, nullable=False)
    image_path = Column(String(255))
    latitude = Column(Float)
    longitude = Column(Float)
    place_name = Column(String(255))
    notes = Column(Text, default="", nullable=False)
    created_at = Column(DateTime, default=utcnow, nullable=False, index=True)
    updated_at = Column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    user = relationship("User", back_populates="sightings")
    prediction = relationship("Prediction")
