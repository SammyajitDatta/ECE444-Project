from datetime import UTC, datetime, timedelta
from unittest.mock import Mock

from google.auth.exceptions import TransportError

from app.adapters.google_adapter import GoogleIdentity
from app.extensions import db
from app.models.password_reset import PasswordReset


def test_google_login_and_link(api, monkeypatch):
    client, _, _ = api
    client.application.config["GOOGLE_CLIENT_ID"] = "example-client"
    verify = Mock(return_value=GoogleIdentity("subject-1", "first@example.com"))
    monkeypatch.setattr(
        "app.adapters.google_adapter.GoogleAdapter.verify_id_token", verify
    )
    url = "/api/auth/google"
    credential = {"id_token": "google-test-credential"}
    assert client.post(url, json=credential).status_code == 409
    assert client.post(url, json=credential | {"password": "wrong"}).status_code == 401
    linked = client.post(url, json=credential | {"password": "example-password"})
    assert linked.status_code == 200
    assert (
        client.post(url, json=credential).json["user"]["id"]
        == linked.json["user"]["id"]
    )
    verify.return_value = GoogleIdentity("subject-2", "new@example.com")
    assert client.post(url, json=credential).json["user"]["email"] == "new@example.com"


def test_google_verification_failure(api, monkeypatch):
    client, _, _ = api
    client.application.config["GOOGLE_CLIENT_ID"] = "example-client"
    verify = Mock(side_effect=TransportError("network"))
    monkeypatch.setattr("google.oauth2.id_token.verify_oauth2_token", verify)
    url = "/api/auth/google"
    assert client.post(url, json={"id_token": "test"}).status_code == 503
    verify.side_effect = ValueError("Token expired, 100 < 200")
    assert client.post(url, json={"id_token": "test"}).status_code == 401
    assert verify.call_args.kwargs == {
        "audience": "example-client",
        "clock_skew_in_seconds": 60,
    }


def test_password_recovery(api, monkeypatch):
    client, _, second = api
    app = client.application
    app.config.update(SMTP_HOST="mail.example.com", SMTP_FROM="noreply@example.com")
    mail = Mock()
    monkeypatch.setattr("app.services.password_reset.send_email", mail)
    url = "/api/auth/forgot-password"
    unknown = client.post(url, json={"email": "absent@example.com"})
    assert not mail.called
    known = client.post(url, json={"email": "first@example.com"})
    assert (
        known.status_code == unknown.status_code == 200 and known.json == unknown.json
    )
    client.post(url, json={"email": "FIRST@example.com"})
    mail.assert_called_once()
    token = mail.call_args.args[1]
    reset = "/api/auth/reset-password"
    data = {"password": "my-new-long-password", "token": token}
    assert client.post(reset, json=data | {"password": "short"}).status_code == 422
    assert client.post(reset, json=data).status_code == 200
    assert client.post(reset, json=data).status_code == 400
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers=second).status_code == 200
    login = {"email": "first@example.com", "password": "example-password"}
    assert client.post("/api/auth/login", json=login).status_code == 401
    assert (
        client.post(
            "/api/auth/login", json=login | {"password": data["password"]}
        ).status_code
        == 200
    )
    client.post(url, json={"email": login["email"]})
    with app.app_context():
        db.session.query(PasswordReset).one().issued_at = datetime.now(UTC) - timedelta(
            minutes=16
        )
        db.session.commit()
    assert (
        client.post(reset, json=data | {"token": mail.call_args.args[1]}).status_code
        == 400
    )


def test_google_signed_credential_with_slight_clock_drift(api, monkeypatch):
    import jwt
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    client, _, _ = api
    client.application.config["GOOGLE_CLIENT_ID"] = "test-web-client"
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    monkeypatch.setattr(
        "google.oauth2.id_token._fetch_certs", lambda *_: {"test-key": public}
    )
    now = int(datetime.now(UTC).timestamp())
    claims = {
        "sub": "verified-test-account",
        "email": "signed@example.com",
        "email_verified": True,
        "iss": "https://accounts.google.com",
        "aud": "test-web-client",
        "iat": now + 10,
        "exp": now + 3600,
    }

    def login(**overrides):
        signed = jwt.encode(
            claims | overrides, key, algorithm="RS256", headers={"kid": "test-key"}
        )
        return client.post("/api/auth/google", json={"id_token": signed})

    assert login().status_code == 200
    assert login(aud="another-client").status_code == 401
    assert login(email_verified=False).status_code == 401
