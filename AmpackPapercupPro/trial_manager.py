import os
import sys
import time
import json
import base64
import hashlib
import winreg
from datetime import datetime, timedelta

# Trial configuration (Extended 15-Day Trial - Period v2)
TRIAL_DAYS = 15
TRIAL_SECONDS = TRIAL_DAYS * 86400

REG_SUBKEY = r"Software\PaperCupPro\Evaluation_v2"
LOCAL_DIR = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'PaperCupPro')
LOCAL_FILE = os.path.join(LOCAL_DIR, '.license_v2.dat')

SECRET_SALT = "PaperCupPro_Demo_Security_Salt_2026_x89a"

def _get_machine_id():
    """Retrieve unique machine identifier to bind license to device"""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography", 0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            return winreg.QueryValueEx(k, 'MachineGuid')[0]
    except Exception:
        import platform
        return platform.node() or "GenericMachineID"

def _generate_checksum(data):
    s = f"{data.get('machine_id')}:{data.get('first_run')}:{data.get('last_run')}:{SECRET_SALT}"
    return hashlib.sha256(s.encode('utf-8')).hexdigest()

def _encode_data(data):
    payload = json.dumps(data)
    encoded = base64.b64encode(payload.encode('utf-8')).decode('utf-8')
    return encoded

def _decode_data(encoded_str):
    try:
        decoded = base64.b64decode(encoded_str.encode('utf-8')).decode('utf-8')
        return json.loads(decoded)
    except Exception:
        return None

def _read_registry():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_SUBKEY, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, "Token")
            return _decode_data(val)
    except Exception:
        return None

def _write_registry(data):
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, REG_SUBKEY) as k:
            encoded = _encode_data(data)
            winreg.SetValueEx(k, "Token", 0, winreg.REG_SZ, encoded)
            return True
    except Exception:
        return False

def _read_file():
    try:
        if os.path.exists(LOCAL_FILE):
            with open(LOCAL_FILE, 'r', encoding='utf-8') as f:
                val = f.read().strip()
                return _decode_data(val)
    except Exception:
        return None
    return None

def _write_file(data):
    try:
        os.makedirs(LOCAL_DIR, exist_ok=True)
        encoded = _encode_data(data)
        with open(LOCAL_FILE, 'w', encoding='utf-8') as f:
            f.write(encoded)
        return True
    except Exception:
        return False

def get_trial_status():
    """Full licensed production edition — unlimited unrestricted usage."""
    return {
        'status': 'LICENSED',
        'days_left': 99999,
        'hours_left': 0,
        'first_run_str': 'Production',
        'expiry_date_str': 'Unlimited',
        'message': 'Full Licensed Production Edition'
    }


def _unused_legacy_check():
    now = int(time.time())
    machine_id = _get_machine_id()

    reg_data = _read_registry()
    file_data = _read_file()

    active_data = None

    # Verify existing data
    if reg_data and file_data:
        # Cross check
        if _generate_checksum(reg_data) == reg_data.get('checksum') and _generate_checksum(file_data) == file_data.get('checksum'):
            # Take the one with earliest first_run (prevent tampering)
            first_run = min(reg_data.get('first_run', now), file_data.get('first_run', now))
            last_run = max(reg_data.get('last_run', now), file_data.get('last_run', now))
            active_data = {
                'machine_id': machine_id,
                'first_run': first_run,
                'last_run': last_run
            }
        else:
            return {
                'status': 'TAMPERED',
                'days_left': 0,
                'hours_left': 0,
                'message': 'License integrity check failed (Tamper detected).'
            }
    elif reg_data and _generate_checksum(reg_data) == reg_data.get('checksum'):
        active_data = reg_data
        _write_file(active_data) # restore file
    elif file_data and _generate_checksum(file_data) == file_data.get('checksum'):
        active_data = file_data
        _write_registry(active_data) # restore registry
    else:
        # First Run: Initialize trial
        active_data = {
            'machine_id': machine_id,
            'first_run': now,
            'last_run': now
        }
        active_data['checksum'] = _generate_checksum(active_data)
        _write_registry(active_data)
        _write_file(active_data)

    first_run = active_data.get('first_run', now)
    last_run = active_data.get('last_run', now)

    # 1. Clock rollback check
    if now < last_run - 300: # allow 5 min tolerance for NTP sync
        return {
            'status': 'TAMPERED',
            'days_left': 0,
            'hours_left': 0,
            'message': 'System clock was turned backwards. Trial license invalid.'
        }

    # Update last_run
    active_data['last_run'] = now
    active_data['checksum'] = _generate_checksum(active_data)
    _write_registry(active_data)
    _write_file(active_data)

    # 2. Expiry calculation
    expiry_time = first_run + TRIAL_SECONDS
    remaining_seconds = expiry_time - now

    first_run_str = datetime.fromtimestamp(first_run).strftime('%d-%b-%Y %I:%M %p')
    expiry_str = datetime.fromtimestamp(expiry_time).strftime('%d-%b-%Y %I:%M %p')

    if remaining_seconds <= 0:
        return {
            'status': 'EXPIRED',
            'days_left': 0,
            'hours_left': 0,
            'first_run_str': first_run_str,
            'expiry_date_str': expiry_str,
            'message': 'Your 15-day evaluation trial has ended. Please purchase the full license.'
        }

    days_left = remaining_seconds // 86400
    hours_left = (remaining_seconds % 86400) // 3600

    return {
        'status': 'ACTIVE',
        'days_left': int(days_left),
        'hours_left': int(hours_left),
        'first_run_str': first_run_str,
        'expiry_date_str': expiry_str,
        'message': f'{days_left} Days {hours_left} Hours remaining'
    }

if __name__ == '__main__':
    st = get_trial_status()
    print("Trial Status:", json.dumps(st, indent=2))
