import os
import json
import time
import shutil
from datetime import datetime
from version import APP_NAME

TRIAL_DAYS = 30
DEMO_MODE = True


def get_data_dir():
    app_data = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    target_dir = os.path.join(app_data, APP_NAME)
    os.makedirs(target_dir, exist_ok=True)

    # Seamless one-time migration from legacy PrinterFlexERP folder if new DB does not exist yet
    new_db = os.path.join(target_dir, "vrishali_digital_erp.db")
    old_db = os.path.join(app_data, "PrinterFlexERP", "printer_flex.db")
    if not os.path.exists(new_db) and os.path.exists(old_db):
        try:
            shutil.copy2(old_db, new_db)
        except Exception:
            pass
    return target_dir


def get_license_file():
    return os.path.join(get_data_dir(), "license_15d.json")


def get_trial_status():
    if not DEMO_MODE:
        return {
            "is_valid": True,
            "is_activated": True,
            "days_remaining": 9999,
            "status_text": "Commercial License Active",
            "badge_text": "LICENSED",
            "trial_days": TRIAL_DAYS
        }

    path = get_license_file()
    now = time.time()

    if not os.path.exists(path):
        data = {
            "install_time": now,
            "trial_days": TRIAL_DAYS,
            "activated": False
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
            "expiry_date_str": expiry_str,
            "status_text": f"{TRIAL_DAYS}-Day Demo: {TRIAL_DAYS} Days Left",
            "badge_text": f"DEMO • {TRIAL_DAYS} DAYS LEFT",
            "trial_days": TRIAL_DAYS
        }

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {
            "install_time": now,
            "trial_days": TRIAL_DAYS,
            "activated": False
        }

    if data.get("activated", False):
        return {
            "is_valid": True,
            "is_activated": True,
            "days_remaining": 9999,
            "status_text": "Commercial License Active",
            "badge_text": "LICENSED",
            "trial_days": TRIAL_DAYS
        }

    install_time = data.get("install_time", now)
    stored_days = int(data.get("trial_days", TRIAL_DAYS) or TRIAL_DAYS)
    trial_days = max(stored_days, TRIAL_DAYS)
    if stored_days < TRIAL_DAYS:
        data["trial_days"] = trial_days
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass
    expiry_time = install_time + (trial_days * 86400)
    remaining_seconds = expiry_time - now
    expiry_str = datetime.fromtimestamp(expiry_time).strftime("%d %b %Y")

    if remaining_seconds <= 0:
        return {
            "is_valid": False,
            "is_activated": False,
            "days_remaining": 0,
            "expiry_date_str": expiry_str,
            "error": f"Your {trial_days}-Day Demo Trial for {APP_NAME} expired on {expiry_str}. Please contact support for full activation.",
            "status_text": "Demo Trial Expired",
            "badge_text": "DEMO EXPIRED",
            "trial_days": trial_days
        }

    days_left = max(1, int(remaining_seconds // 86400) + 1)
    if days_left > trial_days:
        days_left = trial_days

    return {
        "is_valid": True,
        "is_activated": False,
        "days_remaining": days_left,
        "expiry_date_str": expiry_str,
        "status_text": f"Demo Trial: {days_left} Days Left",
        "badge_text": f"DEMO • {days_left} DAYS LEFT",
        "trial_days": trial_days
    }


def activate_license_key(key):
    clean = (key or "").strip().upper()
    if clean in ("PFLX-PRO-FULL-2026", "VDERP-PRO-FULL-2026", "PFLX-FULL-2026") or (
        (clean.startswith("PFLX-") or clean.startswith("VDERP-")) and len(clean) >= 16
    ):
        path = get_license_file()
        data = {
            "install_time": time.time(),
            "trial_days": 3650,
            "activated": True,
            "license_key": clean
        }
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except Exception:
            pass
        return True, "Commercial License Successfully Activated!"
    return False, "Invalid activation key. Please contact support."
