"""Twilio X-Twilio-Signature validation for HTTP and WebSocket handshakes."""

from __future__ import annotations

from typing import Protocol

from twilio.request_validator import RequestValidator


class SignatureConfig(Protocol):
    @property
    def base_url(self) -> str: ...

    @property
    def enforce_signatures(self) -> bool: ...

    twilio_auth_token: str


def _public_url(base_url: str, path: str, query: str = "") -> str:
    url = f"{base_url}{path}"
    return f"{url}?{query}" if query else url


def http_url_candidates(
    base_url: str, path: str, query: str, request_url: str
) -> list[str]:
    candidates = {
        _public_url(base_url, path, query),
        request_url,
        request_url.replace("http://", "https://", 1),
    }
    return [url for url in candidates if url]


def ws_url_candidates(
    base_url: str, path: str, query: str, websocket_url: str
) -> list[str]:
    public = _public_url(base_url, path, query)
    candidates = {
        public,
        public.replace("https://", "wss://", 1),
        websocket_url,
        websocket_url.replace("ws://", "wss://", 1),
    }
    return [url for url in candidates if url]


def is_valid_signature(
    url: str,
    params: dict[str, str],
    signature: str,
    auth_token: str,
) -> bool:
    if not auth_token or not signature:
        return False
    validator = RequestValidator(auth_token)
    return bool(validator.validate(url, params, signature))


def validate_signature_candidates(
    urls: list[str],
    params: dict[str, str],
    signature: str,
    config: SignatureConfig,
) -> bool:
    if not config.enforce_signatures:
        return True
    if not signature:
        return False
    return any(
        is_valid_signature(url, params, signature, config.twilio_auth_token)
        for url in urls
    )


def compute_signature(
    url: str, params: dict[str, str], auth_token: str
) -> str:
    """Helper wrapper around Twilio's own signing algorithm."""
    return RequestValidator(auth_token).compute_signature(url, params)
