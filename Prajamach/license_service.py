"""
30-Day (1-Month) Demo Trial & Full License Activation Service for Prajamach ERP.
- Tracks first-launch timestamp in BOTH SQLite (app_settings) AND Windows Registry
  (HKCU\\Software\\PrajamachGlobalERP) so reinstalling cannot easily reset the 30-day trial.
- Detects system clock rollback cleanly.
- Never deletes client data on expiry: entering a valid Full License Key immediately unlocks
  the software permanently with all client data intact.
"""

import hashlib
import hmac
import sys
import time
from datetime import datetime, timezone
from typing import Dict, Any

from database import get_db, get_setting, set_setting

DEMO_TRIAL_DAYS = 30
_LICENSE_SECRET = b"BeyondExcelSolutions::PrajamachERP::2026::FullLicense"
_REG_PATH = r"Software\PrajamachGlobalERP"


def generate_license_key(client_tag: str = "PRAJAMACH") -> str:
    """Generate a deterministic permanent full-license key (format: PGS-XXXX-XXXX-XXXX)."""
    tag = str(client_tag or "PRAJAMACH").strip().upper()
    digest = hmac.new(_LICENSE_SECRET, tag.encode("utf-8"), hashlib.sha256).hexdigest().upper()
    return f"PGS-{digest[0:4]}-{digest[4:8]}-{digest[8:12]}"


def verify_license_key(raw_key: str) -> bool:
    """Accept valid PGS-XXXX-XXXX-XXXX keys generated for PRAJAMACH / CLIENT / MASTER."""
    key = str(raw_key or "").strip().upper()
    if not key:
        return False
    for tag in ("PRAJAMACH", "PRAJAMACH-FULL", "BEYONDEXCEL-MASTER", "CLIENT-01"):
        if hmac.compare_digest(key, generate_license_key(tag)):
            return True
    return False


def _reg_read(name: str) -> str:
    if sys.platform != "win32":
        return ""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_PATH, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, name)
            return str(val or "").strip()
    except Exception:
        return ""


def _reg_write(name: str, value: str):
    if sys.platform != "win32":
        return
    try:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _REG_PATH) as k:
            winreg.SetValueEx(k, name, 0, winreg.REG_SZ, str(value))
    except Exception:
        pass


def _parse_ts(val: str) -> int:
    try:
        return int(float(val))
    except Exception:
        return 0


def get_license_status() -> Dict[str, Any]:
    """Return live 30-day Demo / Full License state."""
    now_ts = int(time.time())
    conn = get_db()
    try:
        saved_key = get_setting(conn, "license_key", "").strip() or _reg_read("LicenseKey")
        if saved_key and verify_license_key(saved_key):
            # Sync key to both stores
            if not get_setting(conn, "license_key", "").strip():
                set_setting(conn, "license_key", saved_key)
                conn.commit()
            _reg_write("LicenseKey", saved_key)
            return {
                "is_licensed": True,
                "is_demo": False,
                "expired": False,
                "days_left": 9999,
                "days_used": 0,
                "trial_days": DEMO_TRIAL_DAYS,
                "expires_on": "Permanent",
                "clock_tampered": False,
                "license_key": saved_key,
            }

        # Read earliest known start timestamp from DB & Registry (prevents reinstall reset)
        db_start = _parse_ts(get_setting(conn, "trial_start_ts", ""))
        reg_start = _parse_ts(_reg_read("TrialStartTs"))
        starts = [t for t in (db_start, reg_start) if t > 0]
        start_ts = min(starts) if starts else now_ts

        # Track highest seen timestamp to detect clock rollback
        db_last = _parse_ts(get_setting(conn, "trial_last_ts", ""))
        reg_last = _parse_ts(_reg_read("TrialLastTs"))
        last_ts = max([t for t in (db_last, reg_last, start_ts) if t > 0])

        clock_tampered = (now_ts + 7200) < last_ts  # Clock turned back > 2 hours
        effective_now = max(now_ts, last_ts)

        # Persist synced timestamps
        if db_start != start_ts or effective_now > db_last + 60:
            set_setting(conn, "trial_start_ts", str(start_ts))
            set_setting(conn, "trial_last_ts", str(effective_now))
            conn.commit()
        if reg_start != start_ts or effective_now > reg_last + 300:
            _reg_write("TrialStartTs", str(start_ts))
            _reg_write("TrialLastTs", str(effective_now))

        elapsed_sec = max(0, effective_now - start_ts)
        days_used = int(elapsed_sec // 86400)
        days_left = max(0, DEMO_TRIAL_DAYS - days_used)
        expiry_ts = start_ts + DEMO_TRIAL_DAYS * 86400
        expires_on = datetime.fromtimestamp(expiry_ts, tz=timezone.utc).strftime("%d-%b-%Y")
        expired = (elapsed_sec >= DEMO_TRIAL_DAYS * 86400) or clock_tampered

        return {
            "is_licensed": False,
            "is_demo": True,
            "expired": expired,
            "days_left": 0 if expired else days_left,
            "days_used": days_used,
            "trial_days": DEMO_TRIAL_DAYS,
            "expires_on": expires_on,
            "clock_tampered": clock_tampered,
            "license_key": "",
        }
    finally:
        conn.close()


def activate_license_key(raw_key: str) -> Dict[str, Any]:
    key = str(raw_key or "").strip().upper()
    if not verify_license_key(key):
        return {"ok": False, "error": "Invalid Activation Key. Please contact BeyondExcelSolutions."}
    conn = get_db()
    try:
        set_setting(conn, "license_key", key)
        conn.commit()
    finally:
        conn.close()
    _reg_write("LicenseKey", key)
    return {"ok": True, "message": "Software Activated & Permanently Unlocked! The 30-day lock has been removed."}
