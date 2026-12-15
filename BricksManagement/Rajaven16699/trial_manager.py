import json
import os
import sys
import time
from datetime import datetime

TRIAL_FOLDER_NAME = "BricksPlantManager"
APP_DISPLAY = "Bricks Plant Manager"
TRIAL_DAYS = 15
DEMO_MODE = True


def get_bundle_dir() -> str:
    if getattr(sys, "frozen", False):
        return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(sys.executable)))
    return os.path.dirname(os.path.abspath(__file__))


def get_appdata_dir() -> str:
    appdata = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    target = os.path.join(appdata, TRIAL_FOLDER_NAME)
    os.makedirs(target, exist_ok=True)
    return target


def get_license_file() -> str:
    return os.path.join(get_appdata_dir(), "license_15d.json")


def get_trial_status() -> dict:
    if not DEMO_MODE:
        return {
            "is_valid": True,
            "is_activated": True,
            "days_remaining": 9999,
            "hours_remaining": 9999,
            "expiry_date_str": "Lifetime",
            "status_text": "Commercial License Active",
            "badge_text": "LICENSED",
            "trial_days": TRIAL_DAYS,
        }

    path = get_license_file()
    now = time.time()

    if not os.path.exists(path):
        data = {
            "install_time": now,
            "last_seen": now,
            "trial_days": TRIAL_DAYS,
            "activated": False,
        }
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass
        expiry_str = datetime.fromtimestamp(now + TRIAL_DAYS * 86400).strftime("%d %b %Y")
        return {
            "is_valid": True,
            "is_activated": False,
            "days_remaining": TRIAL_DAYS,
            "hours_remaining": 0,
            "expiry_date_str": expiry_str,
            "status_text": f"15-Day Demo: {TRIAL_DAYS}d 0h left",
            "badge_text": f"Demo: {TRIAL_DAYS}d left",
            "trial_days": TRIAL_DAYS,
        }

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {"install_time": now, "last_seen": now, "trial_days": TRIAL_DAYS, "activated": False}

    if data.get("activated", False):
        return {
            "is_valid": True,
            "is_activated": True,
            "days_remaining": 9999,
            "hours_remaining": 9999,
            "expiry_date_str": "Lifetime",
            "status_text": "Commercial License Active",
            "badge_text": "LICENSED",
            "trial_days": TRIAL_DAYS,
        }

    install_time = float(data.get("install_time", now))
    last_seen = float(data.get("last_seen", now))
    trial_days = int(data.get("trial_days", TRIAL_DAYS))

    # Clock rollback protection (> 24 hours backwards)
    clock_tampered = now < (last_seen - 86400)
    if not clock_tampered and now > last_seen:
        data["last_seen"] = now
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass

    expiry_time = install_time + (trial_days * 86400)
    remaining_seconds = expiry_time - now
    expiry_str = datetime.fromtimestamp(expiry_time).strftime("%d %b %Y")

    if clock_tampered or remaining_seconds <= 0:
        return {
            "is_valid": False,
            "is_activated": False,
            "days_remaining": 0,
            "hours_remaining": 0,
            "expiry_date_str": expiry_str,
            "error": (
                f"Your {trial_days}-Day Demo Period for {APP_DISPLAY} ended on {expiry_str}. "
                f"Please contact Beyond Excel Solution to activate the full commercial license."
            ),
            "status_text": "15-Day Demo Expired",
            "badge_text": "DEMO EXPIRED",
            "trial_days": trial_days,
        }

    days_left = int(remaining_seconds // 86400)
    hours_left = int((remaining_seconds % 86400) // 3600)
    days_ceil = min(trial_days, max(1, days_left + (1 if hours_left > 0 else 0)))

    return {
        "is_valid": True,
        "is_activated": False,
        "days_remaining": days_ceil,
        "hours_remaining": hours_left,
        "expiry_date_str": expiry_str,
        "status_text": f"15-Day Demo: {days_left}d {hours_left}h left",
        "badge_text": f"Demo: {days_left}d {hours_left}h left",
        "trial_days": trial_days,
    }


def activate_license_key(key: str) -> tuple:
    clean = (key or "").strip().upper()
    valid_keys = {
        "BRK-PRO-2026",
        "BEYOND-BRK-2026",
        "RAJAVEN-16699-FULL",
    }
    if clean in valid_keys or (clean.startswith("BRK-") and len(clean) >= 14):
        path = get_license_file()
        data = {
            "install_time": time.time(),
            "last_seen": time.time(),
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
