"""Single-owner authentication.

There is one owner and no per-user permissions, so this only answers "may this
request in?". The password is stored as a salted scrypt hash. A logged-in
browser holds a signed, expiring session cookie; the MCP server and scripts
send an API token instead (``Authorization: Bearer ...``), stored as a SHA-256
hash. The cookie signing secret changes with the password, so changing the
password ends every existing session.
"""

import base64
import hashlib
import hmac
import logging
import os
import secrets
import time
from collections.abc import Mapping

from models import OwnerAuth
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

SESSION_COOKIE = "nc_session"
SESSION_SECONDS = 14 * 24 * 3600
MIN_PASSWORD_LENGTH = 12
_SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}
_OWNER_ID = 1


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode()


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **_SCRYPT)
    return f"scrypt${_b64(salt)}${_b64(digest)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _scheme, salt, expected = stored.split("$")
        digest = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), **_SCRYPT)
    except ValueError:
        return False
    return hmac.compare_digest(_b64(digest), expected)


def get_owner(db: Session) -> OwnerAuth | None:
    return db.get(OwnerAuth, _OWNER_ID)


def _new_secret() -> str:
    return secrets.token_urlsafe(32)


def ensure_owner(db: Session) -> str | None:
    """Create the owner record on first start.

    The password comes from NOVEL_CODEX_PASSWORD if set, otherwise it is
    generated. Returns the generated password so the caller can show it once,
    or None when nothing was generated (already set up, or chosen by the user).
    """
    if get_owner(db):
        return None
    # compose passes an empty string when the setting is unset
    chosen = os.getenv("NOVEL_CODEX_PASSWORD") or None
    if chosen is not None and len(chosen) < MIN_PASSWORD_LENGTH:
        raise RuntimeError(
            f"NOVEL_CODEX_PASSWORD must be at least {MIN_PASSWORD_LENGTH} characters long"
        )
    password = chosen or secrets.token_urlsafe(15)
    db.add(
        OwnerAuth(
            id=_OWNER_ID,
            password_hash=hash_password(password),
            session_secret=_new_secret(),
        )
    )
    try:
        db.commit()
    except IntegrityError:  # another process created it first
        db.rollback()
        return None
    return None if chosen else password


def set_password(db: Session, owner: OwnerAuth, new_password: str) -> None:
    """Replace the password and end every existing session."""
    owner.password_hash = hash_password(new_password)
    owner.session_secret = _new_secret()
    db.commit()


# ── Sessions ───────────────────────────────────────────────────────────────────


def _sign(secret: str, expiry: int) -> str:
    return hmac.new(secret.encode(), f"session:{expiry}".encode(), hashlib.sha256).hexdigest()


def make_session(owner: OwnerAuth) -> str:
    expiry = int(time.time()) + SESSION_SECONDS
    return f"{expiry}.{_sign(owner.session_secret, expiry)}"


def session_is_valid(owner: OwnerAuth, value: str | None) -> bool:
    if not value:
        return False
    expiry, _, signature = value.partition(".")
    if not expiry.isdigit() or int(expiry) < time.time():
        return False
    return hmac.compare_digest(signature, _sign(owner.session_secret, int(expiry)))


# ── API token ──────────────────────────────────────────────────────────────────


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_api_token(db: Session, owner: OwnerAuth) -> str:
    """Make a new token, replacing any existing one. It is only ever shown now."""
    token = f"nc_{secrets.token_urlsafe(32)}"
    owner.api_token_hash = _token_digest(token)
    db.commit()
    return token


def revoke_api_token(db: Session, owner: OwnerAuth) -> None:
    owner.api_token_hash = None
    db.commit()


def token_is_valid(owner: OwnerAuth, token: str) -> bool:
    return bool(owner.api_token_hash) and hmac.compare_digest(
        _token_digest(token), owner.api_token_hash or ""
    )


def authenticate(
    owner: OwnerAuth | None, headers: Mapping[str, str], cookies: Mapping[str, str]
) -> str | None:
    """How this request proves itself: "token", "session", or None."""
    if owner is None:
        return None
    scheme, _, token = headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and token_is_valid(owner, token):
        return "token"
    if session_is_valid(owner, cookies.get(SESSION_COOKIE)):
        return "session"
    return None


# ── Login throttling ───────────────────────────────────────────────────────────


class LoginLimiter:
    """Refuse further attempts from an address after repeated failures."""

    def __init__(self, max_failures: int = 5, window_seconds: int = 60):
        self.max_failures = max_failures
        self.window = window_seconds
        self._failures: dict[str, list[float]] = {}

    def _recent(self, key: str) -> list[float]:
        cutoff = time.monotonic() - self.window
        recent = [t for t in self._failures.get(key, []) if t > cutoff]
        if recent:
            self._failures[key] = recent
        else:
            self._failures.pop(key, None)
        return recent

    def retry_after(self, key: str) -> int:
        """Seconds to wait before trying again; 0 if allowed now."""
        recent = self._recent(key)
        if len(recent) < self.max_failures:
            return 0
        return max(1, int(recent[0] + self.window - time.monotonic()) + 1)

    def record_failure(self, key: str) -> None:
        self._recent(key)
        self._failures.setdefault(key, []).append(time.monotonic())

    def clear(self, key: str) -> None:
        self._failures.pop(key, None)
