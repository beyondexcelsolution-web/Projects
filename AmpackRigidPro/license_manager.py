"""
30-Day License Lock & Offline Activation Key Manager for Ampack Rigid Pro.
- Runs cleanly for 30 days from first launch (no 'Demo' branding).
- Stores tamper-resistant signed state in BOTH %LOCALAPPDATA%\\AmpackRigidPro\\.license_v1.dat
  and Windows Registry (HKCU\\Software\\AmpackRigidPro\\License_v1) so future app updates
  NEVER wipe an existing client's activation or reset the clock.
- Unlocks permanently offline the moment a valid Device-Bound Activation Key is entered.
"""
import os
import time
import json
import hmac
import base64
import hashlib
import platform
from datetime import datetime

try:
    import winreg
except Exception:
    winreg = None

TRIAL_DAYS = 30
TRIAL_SECONDS = TRIAL_DAYS * 86400

REG_SUBKEY = r"Software\AmpackRigidPro\License_v1"
LOCAL_DIR = os.path.join(
    os.environ.get("LOCALAPPDATA", os.path.expanduser("~")),
    "AmpackRigidPro",
)
LOCAL_FILE = os.path.join(LOCAL_DIR, ".license_v1.dat")

# Internal cryptographic secrets for license signing & offline key verification
_STATE_SALT = "AmpackRigidPro_LicenseState_Salt_2026_#91K"
_KEY_SECRET = b"AmpackRigidPro_ActivationKey_HMAC_Secret_2026_!7xQ"


def _get_raw_machine_guid() -> str:
    if winreg is not None:
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Cryptography",
                0,
                winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
            ) as k:
                guid = winreg.QueryValueEx(k, "MachineGuid")[0]
                if guid:
                    return str(guid).strip()
        except Exception:
            pass
    return f"{platform.node()}-{platform.machine()}" or "GenericRigidMachine"


def get_device_code(raw_guid: str = None) -> str:
    """Short, WhatsApp-friendly unique Device Code (e.g. RIGID-A4F8-91C2)."""
    guid = raw_guid if raw_guid is not None else _get_raw_machine_guid()
    digest = hashlib.sha256(f"RIGID_DEV:{guid}".encode("utf-8")).hexdigest().upper()
    return f"RIGID-{digest[:4]}-{digest[4:8]}"


def compute_activation_key(device_code: str) -> str:
    """Deterministic HMAC-SHA256 activation key for a given Device Code."""
    clean_code = str(device_code or "").strip().upper()
    sig = hmac.new(_KEY_SECRET, clean_code.encode("utf-8"), hashlib.sha256).hexdigest().upper()
    return f"AMPK-{sig[0:4]}-{sig[4:8]}-{sig[8:12]}"


def _normalize_key(key_str: str) -> str:
    alnum = "".join(ch for ch in str(key_str or "").upper() if ch.isalnum())
    if alnum.startswith("AMPK") and len(alnum) == 16:
        return f"AMPK-{alnum[4:8]}-{alnum[8:12]}-{alnum[12:16]}"
    return str(key_str or "").strip().upper()


def _sign_state(data: dict) -> str:
    raw = (
        f"{data.get('device_code')}|{data.get('first_run')}|{data.get('last_run')}|"
        f"{int(bool(data.get('activated')))}|{data.get('activation_key', '')}|{_STATE_SALT}"
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _encode(data: dict) -> str:
    return base64.b64encode(json.dumps(data).encode("utf-8")).decode("utf-8")


def _decode(val: str):
    try:
        return json.loads(base64.b64decode(val.encode("utf-8")).decode("utf-8"))
    except Exception:
        return None


def _read_registry():
    if winreg is None:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_SUBKEY, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, "LicenseToken")
            return _decode(val)
    except Exception:
        return None


def _write_registry(data: dict):
    if winreg is None:
        return False
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_SUBKEY) as k:
            winreg.SetValueEx(k, "LicenseToken", 0, winreg.REG_SZ, _encode(data))
            return True
    except Exception:
        return False


def _read_file():
    try:
        if os.path.exists(LOCAL_FILE):
            with open(LOCAL_FILE, "r", encoding="utf-8") as f:
                return _decode(f.read().strip())
    except Exception:
        return None
    return None


def _write_file(data: dict):
    try:
        os.makedirs(os.path.dirname(LOCAL_FILE), exist_ok=True)
        with open(LOCAL_FILE, "w", encoding="utf-8") as f:
            f.write(_encode(data))
        return True
    except Exception:
        return False


def _is_valid_record(rec, expected_device_code: str) -> bool:
    if not isinstance(rec, dict):
        return False
    if rec.get("device_code") != expected_device_code:
        return False
    return rec.get("checksum") == _sign_state(rec)


def _load_or_init_state(now: int, device_code: str):
    reg_rec = _read_registry()
    file_rec = _read_file()

    reg_ok = _is_valid_record(reg_rec, device_code)
    file_ok = _is_valid_record(file_rec, device_code)

    if reg_ok and file_ok:
        # Merge conservatively: earliest first_run, latest last_run, preserve activation
        activated = bool(reg_rec.get("activated") or file_rec.get("activated"))
        act_key = reg_rec.get("activation_key") or file_rec.get("activation_key") or ""
        act_at = reg_rec.get("activated_at") or file_rec.get("activated_at") or ""
        state = {
            "device_code": device_code,
            "first_run": min(int(reg_rec.get("first_run", now)), int(file_rec.get("first_run", now))),
            "last_run": max(int(reg_rec.get("last_run", now)), int(file_rec.get("last_run", now))),
            "activated": activated,
            "activation_key": act_key,
            "activated_at": act_at,
        }
        return state, False
    elif reg_ok:
        _write_file(reg_rec)
        return dict(reg_rec), False
    elif file_ok:
        _write_registry(file_rec)
        return dict(file_rec), False
    elif (reg_rec is not None and not reg_ok) or (file_rec is not None and not file_ok):
        # Stored state exists but was manually tampered with
        return None, True
    else:
        state = {
            "device_code": device_code,
            "first_run": now,
            "last_run": now,
            "activated": False,
            "activation_key": "",
            "activated_at": "",
        }
        state["checksum"] = _sign_state(state)
        _write_file(state)
        _write_registry(state)
        return state, False


def get_license_status() -> dict:
    """Returns current 30-day lock status or permanent Activated status."""
    now = int(time.time())
    device_code = get_device_code()
    state, tampered = _load_or_init_state(now, device_code)

    if tampered or state is None:
        return {
            "status": "LOCKED",
            "is_locked": True,
            "is_activated": False,
            "device_code": device_code,
            "trial_days": TRIAL_DAYS,
            "days_left": 0,
            "hours_left": 0,
            "expiry_date_str": "Expired",
            "message": "License verification failed. Please enter your Activation Key to unlock.",
        }

    # Check if permanently activated with a valid key for this device
    if state.get("activated"):
        stored_key = _normalize_key(state.get("activation_key", ""))
        expected_key = compute_activation_key(device_code)
        if hmac.compare_digest(stored_key, expected_key):
            return {
                "status": "ACTIVATED",
                "is_locked": False,
                "is_activated": True,
                "device_code": device_code,
                "trial_days": TRIAL_DAYS,
                "days_left": 99999,
                "hours_left": 0,
                "activated_at": state.get("activated_at", ""),
                "expiry_date_str": "Lifetime",
                "message": "Full License Activated (Lifetime)",
            }

    first_run = int(state.get("first_run", now))
    last_run = int(state.get("last_run", now))

    # Clock rollback protection (5 min tolerance)
    if now < last_run - 300:
        return {
            "status": "LOCKED",
            "is_locked": True,
            "is_activated": False,
            "device_code": device_code,
            "trial_days": TRIAL_DAYS,
            "days_left": 0,
            "hours_left": 0,
            "expiry_date_str": "Locked",
            "message": "System date/clock mismatch detected. Enter Activation Key to unlock.",
        }

    # Persist latest run timestamp
    if now > last_run:
        state["last_run"] = now
        state["checksum"] = _sign_state(state)
        _write_file(state)
        _write_registry(state)

    expiry_ts = first_run + TRIAL_SECONDS
    remaining = expiry_ts - now
    expiry_str = datetime.fromtimestamp(expiry_ts).strftime("%d-%b-%Y")

    if remaining <= 0:
        return {
            "status": "LOCKED",
            "is_locked": True,
            "is_activated": False,
            "device_code": device_code,
            "trial_days": TRIAL_DAYS,
            "days_left": 0,
            "hours_left": 0,
            "expiry_date_str": expiry_str,
            "message": "Your 30-day period has ended. Enter Activation Key to unlock.",
        }

    days_left = remaining // 86400
    hours_left = (remaining % 86400) // 3600
    return {
        "status": "ACTIVE",
        "is_locked": False,
        "is_activated": False,
        "device_code": device_code,
        "trial_days": TRIAL_DAYS,
        "days_left": int(days_left),
        "hours_left": int(hours_left),
        "expiry_date_str": expiry_str,
        "message": f"30-Day Lock Active ({int(days_left)} Days {int(hours_left)} Hours left — Valid till {expiry_str})",
    }


def activate_with_key(input_key: str) -> tuple:
    """Validates and permanently unlocks the app offline using the client's Activation Key."""
    device_code = get_device_code()
    normalized = _normalize_key(input_key)
    expected = compute_activation_key(device_code)

    if not normalized or not hmac.compare_digest(normalized, expected):
        return False, "Invalid Activation Key for this PC. Please check your key or verify Device Code."

    now = int(time.time())
    state, _ = _load_or_init_state(now, device_code)
    if not state:
        state = {
            "device_code": device_code,
            "first_run": now,
            "last_run": now,
        }
    state["activated"] = True
    state["activation_key"] = expected
    state["activated_at"] = datetime.now().strftime("%d-%b-%Y %I:%M %p")
    state["last_run"] = max(now, int(state.get("last_run", now)))
    state["checksum"] = _sign_state(state)

    _write_file(state)
    _write_registry(state)
    return True, "Activation Successful! App is now permanently unlocked."
