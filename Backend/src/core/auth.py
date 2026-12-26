"""
Authentication utilities for Twiggy Genie
Opaque token system (works for REST API and future MCP server)
"""
import os
import secrets
import hashlib
from datetime import datetime, timedelta
from typing import Dict
import bcrypt
import httpx
from core.errors import TwiggyError
from utils.constants import TOKEN_EXPIRY_DAYS

GOOGLE_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"


def hash_password(password: str) -> str:
    """Hash password using bcrypt"""
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')


def verify_password(password: str, password_hash: str) -> bool:
    """Verify password against bcrypt hash"""
    return bcrypt.checkpw(password.encode('utf-8'), password_hash.encode('utf-8'))


def generate_token() -> str:
    """Generate opaque API token (32 bytes = 43 chars in URL-safe base64)"""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Hash token for storage (SHA-256)"""
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def get_token_expiry() -> datetime:
    """Get token expiry datetime (30 days from now)"""
    return datetime.utcnow() + timedelta(days=TOKEN_EXPIRY_DAYS)


def random_password_hash() -> str:
    """Password hash for OAuth-only users (they never use it to log in)"""
    return hash_password(secrets.token_urlsafe(32))


def verify_google_id_token(credential: str) -> Dict[str, str]:
    """Verify a Google ID token via tokeninfo and return its claims."""
    client_id = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    if not client_id:
        raise TwiggyError("GOOGLE_NOT_CONFIGURED", "Google sign-in is not configured", 503)
    try:
        resp = httpx.get(GOOGLE_TOKENINFO_URL, params={"id_token": credential}, timeout=10.0)
    except Exception as exc:
        raise TwiggyError("GOOGLE_AUTH_FAILED", "Could not verify Google credential", 502) from exc
    if resp.status_code != 200:
        raise TwiggyError("GOOGLE_AUTH_FAILED", "Invalid Google credential", 401)
    info = resp.json()
    if info.get("aud") != client_id:
        raise TwiggyError("GOOGLE_AUTH_FAILED", "Google credential audience mismatch", 401)
    if str(info.get("email_verified")).lower() != "true":
        raise TwiggyError("GOOGLE_AUTH_FAILED", "Google email is not verified", 401)
    if not info.get("email"):
        raise TwiggyError("GOOGLE_AUTH_FAILED", "Google credential missing email", 401)
    return info
