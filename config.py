"""Application configuration. Override values with environment variables."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

CLASSES = [
    "no_defect",
    "missing_component",
    "soldering_defect",
    "open_track",
    "surface_scratch",
    "misalignment",
]
CLASS_LABELS = {
    "no_defect": "No defect",
    "missing_component": "Missing component",
    "soldering_defect": "Soldering defect",
    "open_track": "Broken / open track",
    "surface_scratch": "Surface scratch",
    "misalignment": "Component misalignment",
}
# Rule-based severity per defect category (a lookup table, NOT a model output).
SEVERITY_BY_CLASS = {
    "no_defect": "None",
    "missing_component": "High",
    "open_track": "High",
    "soldering_defect": "Medium",
    "misalignment": "Medium",
    "surface_scratch": "Low",
}


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-me")
    DATABASE = os.environ.get("DATABASE_PATH", str(BASE_DIR / "pcb_inspection.db"))
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", str(BASE_DIR / "uploads"))
    REPORT_FOLDER = os.environ.get("REPORT_FOLDER", str(BASE_DIR / "reports"))
    MODEL_PATH = os.environ.get(
        "MODEL_PATH", str(BASE_DIR / "models" / "artifacts" / "pcb_model.joblib")
    )
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024  # 8 MB per request
    ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}
    CONFIDENCE_THRESHOLD = 0.50  # below this the result is "REVIEW"
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = os.environ.get("SESSION_COOKIE_SECURE", "0") == "1"
    PERMANENT_SESSION_LIFETIME = 60 * 60 * 2  # seconds
    CSRF_ENABLED = True
    LOGIN_MAX_FAILURES = 5
    LOGIN_LOCK_SECONDS = 300
