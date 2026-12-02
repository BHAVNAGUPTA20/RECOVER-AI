"""Password hashing, opaque session tokens and field-level encryption."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.types import Text, TypeDecorator

from .config import get_settings

# ---------------------------------------------------------------- passwords
_ALGO = "pbkdf2_sha256"


def hash_password(password: str, iterations: int | None = None) -> str:
    iterations = iterations or get_settings().password_iterations
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{_ALGO}${iterations}${base64.b64encode(salt).decode()}${base64.b64encode(dk).decode()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_b64, hash_b64 = stored.split("$")
        if algo != _ALGO:
            return False
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), base64.b64decode(salt_b64), int(iters))
        return hmac.compare_digest(dk, base64.b64decode(hash_b64))
    except Exception:
        return False


PASSWORD_POLICY = "At least 10 characters, including an upper-case letter, a lower-case letter, a digit and a symbol."


def password_meets_policy(pw: str) -> bool:
    return (
        len(pw) >= 10
        and any(c.isupper() for c in pw)
        and any(c.islower() for c in pw)
        and any(c.isdigit() for c in pw)
        and any(not c.isalnum() for c in pw)
    )


# ---------------------------------------------------------------- tokens
def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_digest(token: str) -> str:
    """Only digests of session / reset tokens are stored server-side."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------- field encryption
def _fernet() -> Fernet:
    raw = get_settings().field_encryption_key.encode("utf-8")
    key = base64.urlsafe_b64encode(hashlib.sha256(raw).digest())
    return Fernet(key)


def encrypt_value(value: str | None) -> str | None:
    if value is None:
        return None
    return "enc:" + _fernet().encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_value(value: str | None) -> str | None:
    if value is None:
        return None
    if not value.startswith("enc:"):
        return value  # legacy plaintext (e.g. imported before encryption was enabled)
    try:
        return _fernet().decrypt(value[4:].encode("ascii")).decode("utf-8")
    except InvalidToken:
        return "[undecryptable]"


class EncryptedText(TypeDecorator):
    """Transparent application-level encryption for directly identifying fields.

    Complements (does not replace) storage-level encryption at rest and TLS in transit.
    """

    impl = Text
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return encrypt_value(value)

    def process_result_value(self, value, dialect):
        return decrypt_value(value)
