from dataclasses import dataclass

from google.auth.exceptions import GoogleAuthError, TransportError
from google.auth.transport.requests import Request
from google.oauth2 import id_token


class GoogleTokenError(ValueError):
    """The Google identity token could not be verified."""


class GoogleUnavailableError(RuntimeError):
    """Google signing keys could not be retrieved."""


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
                token, Request(), audience=self._client_id, clock_skew_in_seconds=60
            )
        except TransportError as exc:
            raise GoogleUnavailableError(
                "Could not reach Google to verify sign-in. Try again shortly."
            ) from exc
        except (ValueError, GoogleAuthError) as exc:
            reason = str(exc)
            if reason.startswith(("Token used too early", "Token expired")):
                raise GoogleTokenError(
                    "Google credential is outside its validity window. Check the server clock and sign in again."
                ) from exc
            if reason.startswith("Token has wrong audience"):
                raise GoogleTokenError(
                    "Google client ID mismatch. Reload ApplyPilot and try again."
                ) from exc
            raise GoogleTokenError(
                "Google could not verify this credential. Sign in with Google again."
            ) from exc
        subject, email = claims.get("sub"), claims.get("email")
        if (
            not subject
            or not isinstance(email, str)
            or claims.get("email_verified") is not True
        ):
            raise GoogleTokenError("Google account has no verified email")
        return GoogleIdentity(
            subject, email, claims.get("given_name"), claims.get("family_name")
        )
