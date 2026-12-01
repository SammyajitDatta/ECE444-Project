from base64 import urlsafe_b64encode

import requests
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials

GMAIL_SCOPE = "https://www.googleapis.com/auth/gmail.send"


def send_gmail(message, *, client_id, client_secret, refresh_token):
    credentials = Credentials(
        token=None,
        refresh_token=refresh_token,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=client_id,
        client_secret=client_secret,
        scopes=[GMAIL_SCOPE],
    )
    credentials.refresh(Request())
    response = requests.post(
        "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
        headers={"Authorization": f"Bearer {credentials.token}"},
        json={"raw": urlsafe_b64encode(message.as_bytes()).decode("ascii")},
        timeout=10,
    )
    response.raise_for_status()
