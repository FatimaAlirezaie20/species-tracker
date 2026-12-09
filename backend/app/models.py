from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from .database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    sightings = relationship("Sighting", back_populates="user", cascade="all, delete")

class Sighting(Base):
    __tablename__ = "sightings"
    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    species = Column(String(100), nullable=False)
    confidence = Column(Float, nullable=False)
    image_path = Column(String(255))
    latitude = Column(Float)
    longitude = Column(Float)
    notes = Column(Text, default="")
    created_at = Column(DateTime, default=datetime.utcnow)
    user = relationship("User", back_populates="sightings")
