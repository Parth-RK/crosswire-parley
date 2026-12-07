"""Twilio Voice JS SDK AccessToken + VoiceGrant issuer."""

from __future__ import annotations

from dataclasses import dataclass

from twilio.jwt.access_token import AccessToken
from twilio.jwt.access_token.grants import VoiceGrant

DEFAULT_TOKEN_TTL_SECONDS = 1800


class TwilioNotConfiguredError(RuntimeError):
    """Raised when Voice SDK credentials are missing."""


@dataclass(frozen=True, slots=True)
class IssuedToken:
    token: str
    identity: str


class TwilioTokenIssuer:
    """Mint short-lived VoiceGrant JWTs for Browser SDK callers."""

    def __init__(
        self,
        *,
        account_sid: str,
        api_key_sid: str,
        api_key_secret: str,
        twiml_app_sid: str,
        ttl_seconds: int = DEFAULT_TOKEN_TTL_SECONDS,
    ) -> None:
        self._account_sid = account_sid
        self._api_key_sid = api_key_sid
        self._api_key_secret = api_key_secret
        self._twiml_app_sid = twiml_app_sid
        self._ttl_seconds = ttl_seconds

    @property
    def is_configured(self) -> bool:
        return all(
            (
                self._account_sid,
                self._api_key_sid,
                self._api_key_secret,
                self._twiml_app_sid,
            )
        )

    def issue(self, caller_id: str) -> IssuedToken:
        if not self.is_configured:
            raise TwilioNotConfiguredError(
                "Twilio Voice SDK credentials are not configured"
            )
        access_token = AccessToken(
            self._account_sid,
            self._api_key_sid,
            self._api_key_secret,
            identity=caller_id,
            ttl=self._ttl_seconds,
        )
        access_token.add_grant(
            VoiceGrant(
                outgoing_application_sid=self._twiml_app_sid,
                incoming_allow=True,
            )
        )
        return IssuedToken(token=access_token.to_jwt(), identity=caller_id)
