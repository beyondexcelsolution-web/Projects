"""
Application configuration: version, client ID, and silent update/license endpoints.
Note: Repo details stay internal to Python backend and are never displayed in UI.
"""

APP_NAME = "Medical Wholesaler Management"
APP_VERSION = "1.0.1"
CLIENT_PHONE_ID = "7063347379"
PROJECT_FOLDER = f"MedicalWholesaler_{CLIENT_PHONE_ID}"

# Connected repository coordinates (updated before pushing / building installer)
REPO_OWNER = "beyondexcelsolution-web"
REPO_NAME = "Projects"
REPO_BRANCH = "main"

RAW_BASE_URL = f"https://raw.githubusercontent.com/{REPO_OWNER}/{REPO_NAME}/{REPO_BRANCH}/{PROJECT_FOLDER}"
UPDATE_MANIFEST_URL = f"{RAW_BASE_URL}/update_manifest.json"
REMOTE_LOCK_URL = f"{RAW_BASE_URL}/license_control.json"
