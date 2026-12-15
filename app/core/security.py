import base64
import hashlib
import hmac
import re
import secrets
import struct
import time
from datetime import datetime, timedelta, timezone

import jwt
from cryptography.fernet import Fernet

from app.core.config import get_settings
from app.core.errors import DomainError
from app.core.ids import new_uuid

ALGORITHM = "HS256"


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def hash_id_number(value: str) -> str:
    return sha256_hex(re.sub(r"\s+", "", value).upper())


def encrypt_field(value: str) -> bytes:
    return Fernet(get_settings().FIELD_ENCRYPTION_KEY.encode()).encrypt(value.encode("utf-8"))


def decrypt_field(data: bytes | memoryview) -> str:
    if isinstance(data, memoryview):
        data = bytes(data)
    return Fernet(get_settings().FIELD_ENCRYPTION_KEY.encode()).decrypt(data).decode("utf-8")


def create_token(
    subject: str,
    token_type: str,
    role: str | None = None,
    session_id: str | None = None,
    expires_minutes: int | None = None,
    expires_days: int | None = None,
    extra: dict | None = None,
) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    if expires_days is not None:
        exp = now + timedelta(days=expires_days)
    else:
        exp = now + timedelta(minutes=expires_minutes or settings.JWT_ACCESS_MINUTES)
    payload = {"sub": str(subject), "typ": token_type, "iat": int(now.timestamp()), "exp": int(exp.timestamp()), "jti": new_uuid()}
    if role:
        payload["role"] = role
    if session_id:
        payload["sid"] = str(session_id)
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=ALGORITHM)


def decode_token(token: str, expected_type: str | None = None) -> dict:
    if not token:
        raise DomainError(401, "unauthorized", "Authentication required")
    try:
        payload = jwt.decode(token, get_settings().JWT_SECRET, algorithms=[ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise DomainError(401, "token_expired", "Token has expired")
    except jwt.InvalidTokenError:
        raise DomainError(401, "invalid_token", "Invalid token")
    if expected_type and payload.get("typ") != expected_type:
        raise DomainError(401, "invalid_token", "Invalid token type")
    return payload


_revoked_jtis: set[str] = set()


def revoke_jti(jti: str | None) -> None:
    if jti:
        _revoked_jtis.add(str(jti))


def is_revoked(jti: str | None) -> bool:
    return bool(jti) and str(jti) in _revoked_jtis


def clear_revocations() -> None:
    _revoked_jtis.clear()


def new_otp() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def generate_token_urlsafe(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def qr_token_for_code(code: str) -> str:
    key = get_settings().JWT_SECRET.encode("utf-8")
    return hmac.new(key, f"gate-pass:{code}".encode("utf-8"), hashlib.sha256).hexdigest()


def _totp_code(secret: bytes, counter: int, digits: int = 6) -> str:
    digest = hmac.new(secret, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(value % (10**digits)).zfill(digits)


def generate_totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def verify_totp(secret_b32: str, code: str, window: int = 1) -> bool:
    if not code or not code.isdigit():
        return False
    padded = secret_b32.upper() + "=" * (-len(secret_b32) % 8)
    secret = base64.b32decode(padded)
    counter = int(time.time()) // 30
    return any(hmac.compare_digest(_totp_code(secret, counter + w), code) for w in range(-window, window + 1))


def totp_uri(secret_b32: str, email: str, issuer: str = "LeakeyBid") -> str:
    return f"otpauth://totp/{issuer}:{email}?secret={secret_b32}&issuer={issuer}&period=30&digits=6"
