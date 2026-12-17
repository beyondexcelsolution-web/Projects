import json
import os
import sys
from pathlib import Path

# Support both normal Python execution and PyInstaller frozen .exe execution
if getattr(sys, "frozen", False):
    BUNDLE_DIR = Path(sys._MEIPASS)
    APP_DIR = Path(sys.executable).resolve().parent
else:
    BUNDLE_DIR = Path(__file__).resolve().parent
    APP_DIR = BUNDLE_DIR

BASE_DIR = BUNDLE_DIR
DATA_DIR = APP_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)
UPLOAD_DIR = APP_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


def load_firebase_preset() -> dict:
    """Load pre-bundled Firebase/WhatsApp/Company preset if present (APP_DIR overrides BUNDLE_DIR)."""
    for candidate in (APP_DIR / "firebase_preset.json", BUNDLE_DIR / "firebase_preset.json"):
        if candidate.exists():
            try:
                data = json.loads(candidate.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except Exception:
                pass
    return {}


class Config:
    APP_NAME = "Prajamach Global Solution"
    SECRET_KEY = os.environ.get("SECRET_KEY", "prajamach-erp-secret-key-change-in-prod-2026")
    DB_PATH = os.environ.get("PRAJAMACH_DB_PATH", str(DATA_DIR / "prajamach.db"))
    FIREBASE_CRED_PATH = os.environ.get(
        "FIREBASE_CRED_PATH",
        str(APP_DIR / "firebase_key.json")
        if (APP_DIR / "firebase_key.json").exists()
        else str(BUNDLE_DIR / "firebase_key.json"),
    )
    SYNC_INTERVAL_SECONDS = int(os.environ.get("SYNC_INTERVAL_SECONDS", "30"))
    PWA_PUBLIC_URL = os.environ.get("PWA_PUBLIC_URL", "")
    SERVER_HOST = os.environ.get("SERVER_HOST", "0.0.0.0")
    SERVER_PORT = int(os.environ.get("PORT", "5000"))
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024  # 8 MB max upload
