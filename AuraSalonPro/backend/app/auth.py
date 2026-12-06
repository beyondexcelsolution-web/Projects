import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any, Dict, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .database import get_db
from .models import User

SECRET_KEY = os.getenv("SALON_JWT_SECRET", "salon_pro_super_secret_change_in_prod_2026")
TOKEN_TTL_SECONDS = 60 * 60 * 24 * 7

security = HTTPBearer(auto_error=False)

# Default technician permissions: privacy lock ON by default (cannot see customer name/mobile)
DEFAULT_TECHNICIAN_PERMISSIONS: Dict[str, bool] = {
    "hide_customer_details": True,
    "can_create_visit": False,
    "can_collect_payment": False,
    "can_apply_discount": False,
    "can_view_inventory": True,
    "can_request_stock": True,
    "can_view_own_jobs": True,
    "can_send_reminders": False,
}

OWNER_PERMISSIONS: Dict[str, bool] = {
    "hide_customer_details": False,
    "can_create_visit": True,
    "can_collect_payment": True,
    "can_apply_discount": True,
    "can_view_inventory": True,
    "can_request_stock": True,
    "can_view_own_jobs": True,
    "can_send_reminders": True,
    "can_view_reports": True,
    "can_view_customers": True,
    "can_manage_staff": True,
    "can_manage_services": True,
    "can_view_prebookings": True,
}


def hash_password(password: str, salt: Optional[str] = None) -> str:
    actual_salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), actual_salt.encode("utf-8"), 100_000)
    return f"{actual_salt}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt, expected_hex = stored_hash.split("$", 1)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return hmac.compare_digest(digest.hex(), expected_hex)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_access_token(user: User) -> str:
    header = _b64url_encode(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode("utf-8"))
    now = int(time.time())
    payload = _b64url_encode(
        json.dumps(
            {
                "sub": str(user.id),
                "salon_id": user.salon_id,
                "role": user.role,
                "iat": now,
                "exp": now + TOKEN_TTL_SECONDS,
            },
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header}.{payload}".encode("ascii")
    sig = _b64url_encode(hmac.new(SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def decode_access_token(token: str) -> Dict[str, Any]:
    try:
        header_b64, payload_b64, sig_b64 = token.split(".")
        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = _b64url_encode(hmac.new(SECRET_KEY.encode("utf-8"), signing_input, hashlib.sha256).digest())
        if not hmac.compare_digest(sig_b64, expected_sig):
            raise ValueError("Invalid signature")
        payload = json.loads(_b64url_decode(payload_b64))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Token expired")
        return payload
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired authentication token: {exc}",
        ) from exc


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    payload = decode_access_token(credentials.credentials)
    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled or not found")
    return user


def require_owner(current_user: User = Depends(get_current_user)) -> User:
    if current_user.role != "owner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Owner access required.",
        )
    return current_user


def has_permission(user: User, perm_key: str) -> bool:
    if user.role == "owner":
        return True
    perms = user.permissions or {}
    return bool(perms.get(perm_key, False))


def should_hide_customer_details(user: User) -> bool:
    """Strictly hide customer name and mobile number from technicians unless Owner explicitly disables."""
    if user.role == "owner":
        return False
    perms = user.permissions or {}
    return bool(perms.get("hide_customer_details", True))


def require_permission(perm_key: str):
    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if not has_permission(current_user, perm_key):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permission denied: missing '{perm_key}'",
            )
        return current_user

    return _checker
