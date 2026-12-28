import json
import os
import shutil
import sys
import time
from datetime import datetime

TRIAL_FOLDER_NAME = "SmartOrderPro"
APP_DISPLAY = "SmartOrder Pro"
TRIAL_DAYS = 30
DEMO_MODE = True


def get_bundle_dir() -> str:
    """Directory containing bundled read-only assets (static/, version.json, ORDERS SHEET.xlsx, app_icon.ico)."""
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_data_dir() -> str:
    """
    Writable user data directory:
    - Frozen EXE: %APPDATA%/SmartOrderPro (never inside Program Files install dir)
    - Source mode: project root folder
    """
    if getattr(sys, "frozen", False):
        app_data = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        target = os.path.join(app_data, TRIAL_FOLDER_NAME)
        os.makedirs(target, exist_ok=True)
        # Migrate from %LOCALAPPDATA%/SmartOrderPro if earlier build wrote there
        local_data = os.environ.get("LOCALAPPDATA")
        if local_data:
            old_dir = os.path.join(local_data, TRIAL_FOLDER_NAME)
            old_db = os.path.join(old_dir, "smart_order_decider.db")
            new_db = os.path.join(target, "smart_order_decider.db")
            if os.path.exists(old_db) and not os.path.exists(new_db):
                try:
                    shutil.copy2(old_db, new_db)
                except Exception:
                    pass
        return target
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get_license_file() -> str:
    app_data = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA") or get_data_dir()
    base = os.path.join(app_data, TRIAL_FOLDER_NAME)
    os.makedirs(base, exist_ok=True)
    return os.path.join(base, "license_30d.json")


def get_trial_status() -> dict:
    if not DEMO_MODE:
        return {
            "is_valid": True,
            "is_activated": True,
            "days_remaining": 9999,
            "hours_remaining": 9999,
            "status_text": "Commercial License Active",
            "badge_text": "LICENSED",
            "trial_days": TRIAL_DAYS,
        }

    path = get_license_file()
    now = time.time()

    if not os.path.exists(path):
        legacy_activated = False
        legacy_key = ""
        legacy_path = os.path.join(os.path.dirname(path), "license_15d.json")
        if os.path.exists(legacy_path):
            try:
                with open(legacy_path, "r", encoding="utf-8") as lf:
                    ldata = json.load(lf)
                if ldata.get("activated"):
                    legacy_activated = True
                    legacy_key = ldata.get("license_key", "")
            except Exception:
                pass
        data = {
            "install_time": now,
            "trial_days": 3650 if legacy_activated else TRIAL_DAYS,
            "activated": legacy_activated,
            **({"license_key": legacy_key} if legacy_key else {}),
        }
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass
        if legacy_activated:
            return {
                "is_valid": True,
                "is_activated": True,
                "days_remaining": 9999,
                "hours_remaining": 9999,
                "status_text": "Commercial License Active",
                "badge_text": "ACTIVATED",
                "trial_days": TRIAL_DAYS,
            }
        expiry_str = datetime.fromtimestamp(now + TRIAL_DAYS * 86400).strftime("%d %b %Y")
        return {
            "is_valid": True,
            "is_activated": False,
            "days_remaining": TRIAL_DAYS,
            "hours_remaining": TRIAL_DAYS * 24,
            "expiry_date_str": expiry_str,
            "status_text": f"30-Day Trial Active ({TRIAL_DAYS}d left · Expires {expiry_str})",
            "badge_text": f"{TRIAL_DAYS}d left",
            "trial_days": TRIAL_DAYS,
        }

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {"install_time": now, "trial_days": TRIAL_DAYS, "activated": False}

    if data.get("activated", False):
        return {
            "is_valid": True,
            "is_activated": True,
            "days_remaining": 9999,
            "hours_remaining": 9999,
            "status_text": "Commercial License Active",
            "badge_text": "LICENSED",
            "trial_days": TRIAL_DAYS,
        }

    install_time = float(data.get("install_time", now))
    trial_days = int(data.get("trial_days", TRIAL_DAYS))
    expiry_time = install_time + (trial_days * 86400)
    remaining_seconds = expiry_time - now
    expiry_str = datetime.fromtimestamp(expiry_time).strftime("%d %b %Y")

    if remaining_seconds <= 0:
        return {
            "is_valid": False,
            "is_activated": False,
            "days_remaining": 0,
            "hours_remaining": 0,
            "expiry_date_str": expiry_str,
            "error": (
                f"Your {trial_days}-day evaluation period for {APP_DISPLAY} ended on {expiry_str}. "
                f"Enter your Activation Key below to unlock all features permanently."
            ),
            "status_text": "Activation Required (30-Day Period Ended)",
            "badge_text": "ACTIVATION REQUIRED",
            "trial_days": trial_days,
        }

    days_left = int(remaining_seconds // 86400)
    hours_left = int((remaining_seconds % 86400) // 3600)
    total_days_ceil = max(1, days_left + (1 if hours_left > 0 else 0))
    if total_days_ceil > trial_days:
        total_days_ceil = trial_days

    return {
        "is_valid": True,
        "is_activated": False,
        "days_remaining": total_days_ceil,
        "hours_remaining": hours_left,
        "expiry_date_str": expiry_str,
        "status_text": f"30-Day Trial Active ({days_left}d {hours_left}h left · Expires {expiry_str})",
        "badge_text": f"{total_days_ceil}d left",
        "trial_days": trial_days,
    }


def activate_license_key(key: str) -> tuple:
    clean = (key or "").strip().upper()
    if clean in ("SMRT-PRO-FULL-2026", "BEYOND-PRO-2026") or (
        clean.startswith("SMRT-") and len(clean) >= 16
    ):
        path = get_license_file()
        data = {
            "install_time": time.time(),
            "trial_days": 3650,
            "activated": True,
            "license_key": clean,
        }
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass
        return True, "Full Commercial License Activated Successfully!"
    return False, "Invalid activation key. Please contact Beyond Excel Solution."
