"""
Backwards-compatible configuration wrapper re-exporting version.py constants.
"""

from version import (  # noqa: F401
    APP_NAME,
    APP_SLUG,
    APP_VERSION,
    CLIENT_PHONE_ID,
    PROJECT_FOLDER,
    RAW_BASE_URL,
    REMOTE_LOCK_URL,
    REPO_BRANCH,
    REPO_NAME,
    REPO_OWNER,
    UPDATE_METADATA_URL,
    VERSION_CODE,
)
