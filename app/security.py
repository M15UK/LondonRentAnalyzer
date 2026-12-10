"""Password hashing, signed access tokens and a simple login lockout."""
import hashlib
import hmac
import secrets
import time
from collections import deque
from datetime import datetime, timedelta, timezone

import jwt

HASH_ITERATIONS = 200_000
ALGORITHM = "HS256"


def hash_password(password, salt=None):
    """Return (hash, salt) using PBKDF2 with SHA256. Plain passwords are never stored."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), HASH_ITERATIONS)
    return digest.hex(), salt


def verify_password(password, stored_hash, salt):
    candidate, _ = hash_password(password, salt)
    return hmac.compare_digest(candidate, stored_hash)


def create_token(user_id, username, secret, minutes):
    expires = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    payload = {"sub": str(user_id), "name": username, "exp": expires}
    return jwt.encode(payload, secret, algorithm=ALGORITHM)


def decode_token(token, secret):
    """Return the token payload, or None if it is invalid or expired."""
    try:
        return jwt.decode(token, secret, algorithms=[ALGORITHM])
    except jwt.PyJWTError:
        return None


class LoginLimiter:
    """Block a username for a while after too many failed logins."""

    def __init__(self, max_failures, window_seconds, clock=time.monotonic):
        self.max_failures = max_failures
        self.window = window_seconds
        self.clock = clock
        self.failures = {}

    def _recent(self, username):
        # .get keeps names that never failed out of memory
        attempts = self.failures.get(username, deque())
        cutoff = self.clock() - self.window
        while attempts and attempts[0] < cutoff:
            attempts.popleft()
        if not attempts:
            self.failures.pop(username, None)
        return attempts

    def is_blocked(self, username):
        return len(self._recent(username)) >= self.max_failures

    def record_failure(self, username):
        attempts = self._recent(username)
        attempts.append(self.clock())
        self.failures[username] = attempts

    def reset(self, username):
        self.failures.pop(username, None)
