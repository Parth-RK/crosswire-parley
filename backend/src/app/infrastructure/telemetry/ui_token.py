"""Short-lived HMAC-SHA256 token signer for authenticating /ws/ui/{caller_id}."""

from __future__ import annotations

import base64
import hashlib
import hmac
import time

DEFAULT_UI_TOKEN_TTL_SECONDS = 1800


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _sign(secret: bytes, caller_id: str, expires_at: int) -> str:
    payload = f"{caller_id}:{expires_at}".encode()
    digest = hmac.new(secret, payload, hashlib.sha256).digest()
    return _b64encode(digest)


class UITokenSigner:
    """Issue and verify expiring HMAC tokens bound to one caller_id."""

    def __init__(
        self,
        secret: str,
        *,
        ttl_seconds: int = DEFAULT_UI_TOKEN_TTL_SECONDS,
    ) -> None:
        if not secret:
            raise ValueError("UI token signing secret must be non-empty")
        self._secret = secret.encode("utf-8")
        self._ttl_seconds = ttl_seconds

    def issue(self, caller_id: str, *, now: int | None = None) -> tuple[str, int]:
        expires_at = (int(time.time()) if now is None else now) + self._ttl_seconds
        sig = _sign(self._secret, caller_id, expires_at)
        return f"{expires_at}.{sig}", expires_at

    def verify(self, caller_id: str, token: str, *, now: int | None = None) -> bool:
        if not caller_id or not token or "." not in token:
            return False
        exp_raw, sig = token.split(".", 1)
        if not (exp_raw.isascii() and exp_raw.isdigit() and len(exp_raw) <= 12) or not sig:
            return False
        expires_at = int(exp_raw)
        current = int(time.time()) if now is None else now
        if expires_at < current:
            return False
        expected = _sign(self._secret, caller_id, expires_at)
        return hmac.compare_digest(sig.encode(), expected.encode())
