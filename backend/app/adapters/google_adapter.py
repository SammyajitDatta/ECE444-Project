from dataclasses import dataclass

from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2 import id_token


class GoogleTokenError(ValueError):
    """The Google identity token could not be verified."""


@dataclass(frozen=True)
class GoogleIdentity:
    subject: str
    email: str
    first_name: str | None = None
    last_name: str | None = None


class GoogleAdapter:
    def __init__(self, client_id):
        if not client_id:
            raise ValueError("GOOGLE_CLIENT_ID must be configured")
        self._client_id = client_id

    def verify_id_token(self, token):
        try:
            claims = id_token.verify_oauth2_token(
                token, Request(), audience=self._client_id
            )
        except (ValueError, GoogleAuthError) as exc:
            raise GoogleTokenError("Invalid Google ID token") from exc
        subject, email = claims.get("sub"), claims.get("email")
        if (
            not subject
            or not isinstance(email, str)
            or not claims.get("email_verified")
        ):
            raise GoogleTokenError("Google account has no verified email")
        return GoogleIdentity(
            subject, email, claims.get("given_name"), claims.get("family_name")
        )
