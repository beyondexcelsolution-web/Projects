import os
import io
import csv
import json
import time
import requests
from datetime import datetime
import trial_manager

# Google Sheet Configuration
SHEET_ID = "1haqnondAWuEELvHLbkTO0CkojsU4-DsTmoKAR9R-rWI"
SHEET_CSV_URL = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid=0"

# App Identity
APP_ID = "com.papercuppro.erp"
CLIENT_ID = "Client_004"
CLIENT_NAME = "PaperCup Pro ERP"

# Current Installed App Version
CURRENT_VERSION_CODE = 1
CURRENT_VERSION_NAME = "1.0.0"

# Local Cache Path
LOCAL_DIR = os.path.join(os.environ.get('LOCALAPPDATA', os.path.expanduser('~')), 'PaperCupPro')
CACHE_FILE = os.path.join(LOCAL_DIR, '.cloud_sync_cache.json')
CACHE_TTL_SECONDS = 45  # Re-check Google Sheet every 45s or on manual sync

_memory_cache = {
    'timestamp': 0,
    'data': None
}

def fetch_google_sheet_rows(timeout=4):
    """Fetch raw CSV from Google Sheet and parse into dictionary list"""
    try:
        headers = {
            'User-Agent': 'PaperCupPro-Desktop-ERP/1.0',
            'Cache-Control': 'no-cache',
            'Pragma': 'no-cache'
        }
        res = requests.get(SHEET_CSV_URL, headers=headers, timeout=timeout)
        if res.status_code == 200 and res.text:
            reader = csv.DictReader(io.StringIO(res.text))
            rows = []
            for r in reader:
                # Clean keys and values
                clean_r = {str(k).strip(): str(v).strip() for k, v in r.items() if k}
                rows.append(clean_r)
            return rows, None
        return None, f"HTTP Status {res.status_code}"
    except Exception as e:
        return None, str(e)

def find_app_row(rows):
    """Find the specific client row for PaperCup Pro ERP"""
    if not rows:
        return None

    # 1. Match by Client_id (e.g. Client_004)
    for r in rows:
        if r.get('Client_id', '').upper() == CLIENT_ID.upper():
            return r

    # 2. Match by appId
    for r in rows:
        if r.get('appId', '').lower() == APP_ID.lower():
            return r

    # 3. Match by client_name containing 'PaperCup'
    for r in rows:
        c_name = r.get('client_name', '').lower().replace(' ', '')
        if 'papercup' in c_name:
            return r

    return None

def parse_release_notes(raw_notes):
    """Parse raw release notes string into clean list of points"""
    if not raw_notes:
        return [
            "Latest performance optimizations and security improvements",
            "Stability enhancements for costing and PDF/Excel generation"
        ]
    
    # Split by newlines or semicolons
    lines = raw_notes.replace('\\n', '\n').split('\n')
    cleaned = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        # Strip bullet points like "- ", "* ", "• " or numbered prefixes like "1. ", "2) ", "1 - "
        import re
        clean_line = re.sub(r'^(?:\d+[\.\)\-]\s*|[\*\-\•]\s*)', '', line).strip()
        if clean_line:
            cleaned.append(clean_line)
        else:
            cleaned.append(line)
            
    if not cleaned:
        cleaned = [raw_notes.strip()]
    return cleaned

def read_local_cache():
    """Read cached cloud sync info from disk"""
    try:
        if os.path.exists(CACHE_FILE):
            with open(CACHE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
    except Exception:
        pass
    return None

def write_local_cache(data):
    """Write cloud sync info to disk for offline access"""
    try:
        os.makedirs(LOCAL_DIR, exist_ok=True)
        with open(CACHE_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
    except Exception:
        pass

def get_cloud_config(force_refresh=False):
    """
    Retrieves cloud configuration from Google Sheet.
    Includes caching and offline fallback.
    """
    global _memory_cache
    now = time.time()

    if not force_refresh and _memory_cache['data'] and (now - _memory_cache['timestamp'] < CACHE_TTL_SECONDS):
        return _memory_cache['data']

    # Fetch from Google Sheets
    rows, err = fetch_google_sheet_rows()
    sheet_connected = (rows is not None and len(rows) > 0)
    app_row = find_app_row(rows) if sheet_connected else None

    if app_row:
        # Successfully fetched from Google Sheet
        status_val = app_row.get('status', 'ACTIVE').strip().upper()
        expiry_val = app_row.get('expiry_date', 'Lifetime').strip()
        msg_val = app_row.get('message', '').strip() or "Please contact support for software licensing."
        contact_val = app_row.get('contact', '').strip() or "7021705408"
        apk_url = app_row.get('apkUrl', '').strip()
        release_notes_raw = app_row.get('releaseNotes', '').strip()
        force_update_val = app_row.get('forceUpdate', 'FALSE').strip().upper() == 'TRUE'

        try:
            version_code = int(app_row.get('versionCode', '1') or '1')
        except ValueError:
            version_code = CURRENT_VERSION_CODE

        version_name = app_row.get('versionName', '').strip() or f"1.{version_code}.0"

        # Check update availability
        has_update = version_code > CURRENT_VERSION_CODE
        release_notes_list = parse_release_notes(release_notes_raw)

        # Check license mode: PROD vs DEMO vs SUSPENDED
        is_prod = status_val in ['PROD', 'PRODUCTION', 'ACTIVE', 'LIFETIME'] and (expiry_val.lower() == 'lifetime' or not _is_date_expired(expiry_val))
        is_suspended = status_val in ['SUSPENDED', 'EXPIRED', 'LOCKED', 'BLOCKED', 'PENDING'] or (expiry_val.lower() != 'lifetime' and _is_date_expired(expiry_val))
        is_demo = status_val in ['DEMO', 'TRIAL'] and not is_suspended

        config = {
            'online': True,
            'sheet_connected': True,
            'client_row_found': True,
            'client_id': app_row.get('Client_id', CLIENT_ID),
            'client_name': app_row.get('client_name', CLIENT_NAME),
            'raw_status': status_val,
            'status': 'PROD' if is_prod else ('SUSPENDED' if is_suspended else 'DEMO'),
            'expiry_date': expiry_val,
            'is_prod': is_prod,
            'is_demo': is_demo,
            'is_suspended': is_suspended,
            'message': msg_val,
            'contact': contact_val,
            'current_version_code': CURRENT_VERSION_CODE,
            'current_version_name': CURRENT_VERSION_NAME,
            'remote_version_code': version_code,
            'remote_version_name': version_name,
            'has_update': has_update,
            'force_update': force_update_val and has_update,
            'download_url': apk_url,
            'release_notes_raw': release_notes_raw,
            'release_notes': release_notes_list,
            'last_checked': datetime.now().strftime('%d-%b-%Y %I:%M:%S %p'),
            'source': 'Google Sheet Live'
        }

        # Cache memory & disk
        _memory_cache = {'timestamp': now, 'data': config}
        write_local_cache(config)
        return config

    # If Google Sheet was connected but Client_004 is not yet added to sheet
    local_trial = trial_manager.get_trial_status()
    if sheet_connected:
        config = {
            'online': True,
            'sheet_connected': True,
            'client_row_found': False,
            'client_id': CLIENT_ID,
            'client_name': CLIENT_NAME,
            'raw_status': 'PENDING_SHEET_ROW',
            'status': 'DEMO',
            'expiry_date': local_trial.get('expiry_date_str', '7 Days'),
            'is_prod': False,
            'is_demo': True,
            'is_suspended': local_trial.get('status') != 'ACTIVE',
            'message': 'Connected to Google Sheet. Add "Client_004" row to control license and updates remotely.',
            'contact': '7021705408',
            'current_version_code': CURRENT_VERSION_CODE,
            'current_version_name': CURRENT_VERSION_NAME,
            'remote_version_code': CURRENT_VERSION_CODE,
            'remote_version_name': CURRENT_VERSION_NAME,
            'has_update': False,
            'force_update': False,
            'download_url': '',
            'release_notes_raw': '',
            'release_notes': [
                "3-Digit Precision implemented for all per-cup costing and blanks",
                "Landed Paper & Daily/Monthly requirements in clean 2 digits",
                "Master Carton Capacity with loose piece & leftover calculator",
                "Dynamic Margin Lock (Rate 1 to 9) with hide/unhide power"
            ],
            'last_checked': datetime.now().strftime('%d-%b-%Y %I:%M:%S %p'),
            'source': 'Google Sheet Connected (Row Pending)'
        }
        _memory_cache = {'timestamp': now, 'data': config}
        write_local_cache(config)
        return config

def _is_date_expired(date_str):
    """Helper to check if a date string is in the past"""
    if not date_str or date_str.lower() in ['lifetime', 'active', 'none']:
        return False
    formats = ['%Y-%m-%d', '%d-%m-%Y', '%d/%m/%Y', '%Y/%m/%d', '%d-%b-%Y']
    for fmt in formats:
        try:
            d = datetime.strptime(date_str.strip(), fmt)
            return d < datetime.now()
        except ValueError:
            continue
    return False

def get_effective_license():
    """
    Returns effective unified license status combining Google Sheet and local trial:
    - If Google Sheet says PROD/ACTIVE -> 100% Full PROD License (Lifetime)
    - If Google Sheet says SUSPENDED -> Block Access
    - If Google Sheet says DEMO -> Enforce demo with countdown
    """
    cloud = get_cloud_config()
    
    if cloud['is_prod']:
        return {
            'mode': 'PROD',
            'status': 'ACTIVE',
            'can_use': True,
            'badge_text': 'PROD: Lifetime Active',
            'badge_color': 'emerald',
            'expiry_date_str': cloud['expiry_date'],
            'message': 'Production license active. All enterprise features unlocked.',
            'contact': cloud['contact'],
            'has_update': cloud['has_update'],
            'remote_version': cloud['remote_version_name'],
            'download_url': cloud['download_url'],
            'force_update': cloud['force_update'],
            'online': cloud.get('online', False)
        }

    if cloud['is_suspended']:
        return {
            'mode': 'SUSPENDED',
            'status': 'SUSPENDED',
            'can_use': False,
            'badge_text': 'Access Suspended',
            'badge_color': 'red',
            'expiry_date_str': cloud['expiry_date'],
            'message': cloud['message'],
            'contact': cloud['contact'],
            'has_update': cloud['has_update'],
            'remote_version': cloud['remote_version_name'],
            'download_url': cloud['download_url'],
            'force_update': cloud['force_update'],
            'online': cloud.get('online', False)
        }

    # DEMO Mode
    local_trial = trial_manager.get_trial_status()
    days_left = local_trial.get('days_left', 0)
    hours_left = local_trial.get('hours_left', 0)
    trial_active = local_trial.get('status') == 'ACTIVE'

    return {
        'mode': 'DEMO',
        'status': 'ACTIVE' if trial_active else 'EXPIRED',
        'can_use': trial_active,
        'badge_text': f'Demo: {days_left}d {hours_left}h left' if trial_active else 'Demo Expired',
        'badge_color': 'amber' if trial_active else 'red',
        'days_left': days_left,
        'hours_left': hours_left,
        'first_run_str': local_trial.get('first_run_str', ''),
        'expiry_date_str': local_trial.get('expiry_date_str', cloud['expiry_date']),
        'message': cloud['message'] if not trial_active else f'{days_left} Days {hours_left} Hours remaining in evaluation demo.',
        'contact': cloud['contact'],
        'has_update': cloud['has_update'],
        'remote_version': cloud['remote_version_name'],
        'download_url': cloud['download_url'],
        'force_update': cloud['force_update'],
        'online': cloud.get('online', False)
    }

if __name__ == '__main__':
    print("Testing cloud sync...")
    cfg = get_cloud_config(force_refresh=True)
    print("Cloud Config:", json.dumps(cfg, indent=2))
    lic = get_effective_license()
    print("Effective License:", json.dumps(lic, indent=2))
