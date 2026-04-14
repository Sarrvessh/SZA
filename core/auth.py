"""SZA authentication helpers.
Password hashing uses PBKDF2-HMAC-SHA256 with per-user random salt.
"""

import base64
import hashlib
import hmac
import secrets

_SCHEME = "pbkdf2_sha256"
_ITERATIONS = 310000
_SALT_BYTES = 16


def _b64_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("utf-8")


def _b64_decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value.encode("utf-8"))


def hash_password(password: str) -> str:
    if not password:
        raise ValueError("Password cannot be empty")
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, _ITERATIONS)
    return f"{_SCHEME}${_ITERATIONS}${_b64_encode(salt)}${_b64_encode(digest)}"


def _verify_pbkdf2(password: str, stored_hash: str) -> bool:
    try:
        scheme, iterations_s, salt_b64, digest_b64 = stored_hash.split("$", 3)
        if scheme != _SCHEME:
            return False
        iterations = int(iterations_s)
        salt = _b64_decode(salt_b64)
        expected = _b64_decode(digest_b64)
    except Exception:
        return False

    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(actual, expected)


def _verify_legacy_sha256(password: str, stored_hash: str) -> bool:
    legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, stored_hash)


def verify_password(password: str, stored_hash: str) -> bool:
    if not stored_hash:
        return False
    if stored_hash.startswith(f"{_SCHEME}$"):
        return _verify_pbkdf2(password, stored_hash)
    return _verify_legacy_sha256(password, stored_hash)


def needs_rehash(stored_hash: str) -> bool:
    if not stored_hash or not stored_hash.startswith(f"{_SCHEME}$"):
        return True
    try:
        _, iterations_s, _, _ = stored_hash.split("$", 3)
        return int(iterations_s) < _ITERATIONS
    except Exception:
        return True
