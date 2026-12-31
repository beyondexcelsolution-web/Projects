"""
Application version and client-isolated update/license configuration.
Change CLIENT_PHONE_ID when deploying for a different client so each client
gets an independent update feed and remote license control with zero clashes.
"""

APP_NAME = "Medical Wholesaler Management"
APP_SLUG = "MedicalWholesalerManagement"
APP_VERSION = "1.0.14"
VERSION_CODE = 114

CLIENT_PHONE_ID = "7063347379"
PROJECT_FOLDER = f"MedicalWholesaler_{CLIENT_PHONE_ID}"

REPO_OWNER = "beyondexcelsolution-web"
REPO_NAME = "Projects"
REPO_BRANCH = "main"

RAW_BASE_URL = f"https://raw.githubusercontent.com/{REPO_OWNER}/{REPO_NAME}/{REPO_BRANCH}/{PROJECT_FOLDER}"
UPDATE_METADATA_URL = f"{RAW_BASE_URL}/version.json"
REMOTE_LOCK_URL = f"{RAW_BASE_URL}/license_control.json"
