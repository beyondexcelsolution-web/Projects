import os
import io
import sys
import json
import tempfile
import threading
from datetime import datetime
import backup_manager

SCOPES = [
    "https://www.googleapis.com/auth/drive.file",
    "https://www.googleapis.com/auth/userinfo.email",
    "openid"
]

FOLDER_NAME = "Ampack_Papercup_Pro_Backups"
_auth_state = {
    "in_progress": False,
    "status": "idle",
    "message": ""
}
_auth_lock = threading.Lock()


def _get_base_dir():
    if getattr(sys, 'frozen', False):
        return getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def get_token_path():
    return os.path.join(backup_manager.get_app_data_dir(), "gdrive_token.json")


def get_client_secret_path():
    """Search user data dir first, then bundled app dir for Google OAuth desktop client JSON."""
    candidates = [
        os.path.join(backup_manager.get_app_data_dir(), "gdrive_client_secret.json"),
        os.path.join(_get_base_dir(), "gdrive_client_secret.json"),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "gdrive_client_secret.json"),
    ]
    for p in candidates:
        if os.path.exists(p):
            return p
    return ""


def save_client_secret_json(raw_json_str: str):
    """Validates and saves a Google OAuth Desktop client_secret.json into user app data."""
    try:
        parsed = json.loads(raw_json_str)
    except Exception as e:
        return False, f"Invalid JSON format: {e}"

    if not isinstance(parsed, dict) or ("installed" not in parsed and "web" not in parsed):
        return False, "Invalid Google OAuth JSON. Please upload the Desktop OAuth Client JSON from Google Cloud Console."

    dest = os.path.join(backup_manager.get_app_data_dir(), "gdrive_client_secret.json")
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(parsed, f, indent=2)
    return True, "Google Drive OAuth key saved! Now enter your Gmail ID and click Connect."


def _load_credentials():
    token_path = get_token_path()
    if not os.path.exists(token_path):
        return None
    try:
        from google.oauth2.credentials import Credentials
        from google.auth.transport.requests import Request
        creds = Credentials.from_authorized_user_file(token_path, SCOPES)
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
            with open(token_path, "w", encoding="utf-8") as tf:
                tf.write(creds.to_json())
        if creds and creds.valid:
            return creds
    except Exception:
        return None
    return None


def _build_drive_service(creds=None):
    if creds is None:
        creds = _load_credentials()
    if creds is None:
        return None
    from googleapiclient.discovery import build
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def _get_or_create_backup_folder(service):
    q = f"name='{FOLDER_NAME}' and mimeType='application/vnd.google-apps.folder' and trashed=false"
    res = service.files().list(q=q, spaces="drive", fields="files(id, name)", pageSize=5).execute()
    files = res.get("files", [])
    if files:
        return files[0]["id"]

    meta = {
        "name": FOLDER_NAME,
        "mimeType": "application/vnd.google-apps.folder"
    }
    created = service.files().create(body=meta, fields="id").execute()
    return created["id"]


def get_status():
    cfg = backup_manager.load_backup_settings()
    creds = _load_credentials()
    has_secret = bool(get_client_secret_path())
    with _auth_lock:
        auth_snap = dict(_auth_state)
    return {
        "connected": creds is not None,
        "has_client_secret": has_secret,
        "email": cfg.get("gdrive_email", ""),
        "daily_enabled": bool(cfg.get("gdrive_daily_enabled", True)),
        "last_backup_at": cfg.get("last_gdrive_backup_at", ""),
        "last_daily_date": cfg.get("last_gdrive_daily_date", ""),
        "folder_name": FOLDER_NAME,
        "auth_in_progress": auth_snap["in_progress"],
        "auth_status": auth_snap["status"],
        "auth_message": auth_snap["message"]
    }


def start_connect_flow(email_hint: str = ""):
    """Starts Google OAuth 2.0 loopback flow in background so user signs in with their Gmail ID."""
    secret_path = get_client_secret_path()
    email_clean = (email_hint or "").strip()
    if email_clean:
        backup_manager.save_backup_settings({"gdrive_email": email_clean})

    if not secret_path:
        return False, "Google Drive setup key (gdrive_client_secret.json) is not configured yet. Please upload it once using 'Setup Key' below."

    with _auth_lock:
        if _auth_state["in_progress"]:
            return True, "Sign-in window is already open in your browser. Please complete sign-in."
        _auth_state.update({
            "in_progress": True,
            "status": "connecting",
            "message": "Opening Google Sign-In in your browser..."
        })

    def _worker():
        try:
            from google_auth_oauthlib.flow import InstalledAppFlow
            from googleapiclient.discovery import build

            flow = InstalledAppFlow.from_client_secrets_file(secret_path, SCOPES)
            auth_kwargs = {"prompt": "consent", "access_type": "offline"}
            if email_clean:
                auth_kwargs["login_hint"] = email_clean

            creds = flow.run_local_server(
                host="127.0.0.1",
                port=0,
                open_browser=True,
                success_message="Ampack Papercup Pro connected to Google Drive! You can close this tab and return to the app.",
                **auth_kwargs
            )

            token_path = get_token_path()
            with open(token_path, "w", encoding="utf-8") as tf:
                tf.write(creds.to_json())

            # Fetch signed-in email & ensure backup folder exists
            connected_email = email_clean
            try:
                service = build("drive", "v3", credentials=creds, cache_discovery=False)
                about = service.about().get(fields="user(emailAddress)").execute()
                connected_email = about.get("user", {}).get("emailAddress") or email_clean
                _get_or_create_backup_folder(service)
            except Exception:
                pass

            backup_manager.save_backup_settings({
                "gdrive_email": connected_email,
                "gdrive_daily_enabled": True
            })

            with _auth_lock:
                _auth_state.update({
                    "in_progress": False,
                    "status": "connected",
                    "message": f"Connected to Google Drive ({connected_email})!"
                })
        except Exception as e:
            with _auth_lock:
                _auth_state.update({
                    "in_progress": False,
                    "status": "error",
                    "message": f"Google Drive sign-in cancelled or failed: {e}"
                })

    threading.Thread(target=_worker, daemon=True).start()
    return True, "Opening Google Sign-In in your browser..."


def disconnect():
    token_path = get_token_path()
    if os.path.exists(token_path):
        try:
            os.remove(token_path)
        except Exception:
            pass
    with _auth_lock:
        _auth_state.update({"in_progress": False, "status": "idle", "message": "Disconnected from Google Drive."})
    return True, "Google Drive disconnected."


def backup_to_drive(db_path: str, label: str = "manual"):
    service = _build_drive_service()
    if service is None:
        return None, "Google Drive is not connected. Please connect your Gmail account first."

    # First create verified local snapshot
    meta, err = backup_manager.create_sqlite_backup(db_path, label=f"gdrive_{label}")
    if err:
        return None, err

    try:
        from googleapiclient.http import MediaFileUpload
        folder_id = _get_or_create_backup_folder(service)
        file_metadata = {
            "name": meta["filename"],
            "parents": [folder_id]
        }
        media = MediaFileUpload(meta["path"], mimetype="application/x-sqlite3", resumable=False)
        uploaded = service.files().create(
            body=file_metadata,
            media_body=media,
            fields="id, name, size, modifiedTime"
        ).execute()

        today_str = datetime.now().strftime("%Y-%m-%d")
        now_str = datetime.now().strftime("%d-%b-%Y %I:%M %p")
        updates = {"last_gdrive_backup_at": now_str}
        if label == "daily":
            updates["last_gdrive_daily_date"] = today_str
        backup_manager.save_backup_settings(updates)

        return {
            "id": uploaded.get("id"),
            "filename": uploaded.get("name"),
            "size_kb": round(int(uploaded.get("size", meta["size_bytes"])) / 1024.0, 1),
            "created_at": now_str,
            "folder_name": FOLDER_NAME
        }, None
    except Exception as e:
        return None, f"Google Drive upload failed: {e}"


def run_daily_drive_backup_if_connected(db_path: str):
    if _load_credentials() is None:
        return
    backup_to_drive(db_path, label="daily")


def list_drive_backups():
    service = _build_drive_service()
    if service is None:
        return [], "Google Drive is not connected."
    try:
        folder_id = _get_or_create_backup_folder(service)
        q = f"'{folder_id}' in parents and trashed=false"
        res = service.files().list(
            q=q,
            spaces="drive",
            fields="files(id, name, size, modifiedTime)",
            orderBy="modifiedTime desc",
            pageSize=30
        ).execute()
        items = []
        for f in res.get("files", []):
            if not str(f.get("name", "")).lower().endswith((".db", ".sqlite")):
                continue
            raw_time = str(f.get("modifiedTime", ""))[:19].replace("T", " ")
            try:
                dt = datetime.strptime(raw_time, "%Y-%m-%d %H:%M:%S")
                dt_str = dt.strftime("%d-%b-%Y %I:%M %p")
            except Exception:
                dt_str = raw_time
            items.append({
                "id": f.get("id"),
                "filename": f.get("name"),
                "size_kb": round(int(f.get("size", 0) or 0) / 1024.0, 1),
                "created_at": dt_str
            })
        return items, None
    except Exception as e:
        return [], f"Failed to load Google Drive backups: {e}"


def restore_from_drive(db_path: str, file_id: str):
    service = _build_drive_service()
    if service is None:
        return False, "Google Drive is not connected."

    tmp_fd, tmp_path = tempfile.mkstemp(suffix=".db", prefix="ampack_gdrive_restore_")
    os.close(tmp_fd)
    try:
        from googleapiclient.http import MediaIoBaseDownload
        req = service.files().get_media(fileId=file_id)
        with io.FileIO(tmp_path, "wb") as fh:
            downloader = MediaIoBaseDownload(fh, req)
            done = False
            while not done:
                _, done = downloader.next_chunk()

        ok, msg = backup_manager.restore_sqlite_backup(db_path, tmp_path)
        return ok, msg
    except Exception as e:
        return False, f"Failed to restore from Google Drive: {e}"
    finally:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass
