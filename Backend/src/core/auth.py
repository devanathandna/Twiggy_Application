"""
Authentication utilities for Twiggy Genie
Opaque token system (works for REST API and future MCP server)
"""
import secrets
import hashlib
from datetime import datetime, timedelta
import bcrypt
from utils.constants import TOKEN_EXPIRY_DAYS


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
