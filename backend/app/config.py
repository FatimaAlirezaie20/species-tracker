"""Central place for settings read from environment variables.

Docker Compose passes these in (see docker-compose.yml / .env).
The defaults let the app and the tests run locally without Docker.
"""
import os

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./dev.db")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret")
ML_URL = os.getenv("ML_URL", "http://ml:8001")
UPLOAD_DIR = os.getenv("UPLOAD_DIR", "/app/uploads")

TOKEN_HOURS = int(os.getenv("TOKEN_HOURS", "12"))
MAX_UPLOAD_BYTES = 5 * 1024 * 1024          # 5 MB, same limit as the frontend
ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/gif", "image/bmp"}
ML_TIMEOUT_SECONDS = float(os.getenv("ML_TIMEOUT_SECONDS", "30"))
LOW_CONFIDENCE = 0.6                          # below this a prediction counts as "uncertain"
