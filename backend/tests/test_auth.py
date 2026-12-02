from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.adapters.google_adapter import GoogleAdapter, GoogleIdentity, GoogleTokenError
from app.models import AuthIdentity, User
from app.services import password_reset
from app.services.auth_service import AuthError, AuthService, _jti_digest


@pytest.fixture
def service():
    return AuthService(Mock(), Mock(), Mock(), Mock())


@pytest.fixture
def account(service):
    user = User(id=7, email="sam@example.test", is_active=True)
    service.users.get_by_email.return_value = user
    service.users.get_by_id.return_value = user
    service.auth.get_password_identity.return_value = AuthIdentity(password_hash="encoded")
    return user


def test_registration_hashes_password_and_commits_identity(service, session, monkeypatch):
    service.users.get_by_email.return_value = None
    service.users.add.side_effect = lambda user: user
    issue = Mock(return_value=("public-user", "access", "refresh"))
    monkeypatch.setattr(service, "_new_login", issue)
    service.passwords.hash.return_value = "encoded"
    assert service.register("  SAM@example.test ", "sample password") == issue.return_value
    assert service.users.add.call_args.args[0].email == "sam@example.test"
    identity = service.auth.add_identity.call_args.args[0]
    assert (identity.provider, identity.password_hash) == ("password", "encoded")
    session.commit.assert_called_once()


def test_duplicate_registration_does_not_create_credentials(service, account):
    with pytest.raises(AuthError) as err:
        service.register(account.email, "sample password")
    assert err.value.status_code == 409
    service.passwords.hash.assert_not_called()


@pytest.mark.parametrize("active,valid", [(False, True), (True, False), (True, True)])
def test_login_checks_password_and_active_account(service, account, active, valid, monkeypatch):
    account.is_active = active
    service.passwords.verify.return_value = valid
    issue = Mock()
    monkeypatch.setattr(service, "_new_login", issue)
    if active and valid:
        assert service.login(account.email.upper(), "password") is issue.return_value
    else:
        with pytest.raises(AuthError, match="Invalid email or password"):
            service.login(account.email.upper(), "password")
        issue.assert_not_called()
    service.users.get_by_email.assert_called_once_with(account.email)


@pytest.mark.parametrize("password,valid,status", [(None, False, 409), ("bad", False, 401), ("ok", True, 200)])
def test_google_link_requires_existing_password(service, account, session, monkeypatch, password, valid, status):
    service.google.verify_id_token.return_value = GoogleIdentity("subject", account.email)
    service.auth.get_identity.return_value = None
    service.passwords.verify.return_value = valid
    monkeypatch.setattr(service, "_new_login", Mock(return_value="signed-in"))
    if status == 200:
        assert service.login_google("credential", password=password) == "signed-in"
        assert service.auth.add_identity.call_args.args[0].provider_subject == "subject"
        assert account.email_verified_at is not None
    else:
        with pytest.raises(AuthError) as err:
            service.login_google("credential", password=password)
        assert err.value.status_code == status
        session.commit.assert_not_called()


def test_google_verifier_requires_verified_email(monkeypatch):
    verify = Mock(return_value={"sub": "id", "email": "sam@example.test", "email_verified": False})
    monkeypatch.setattr("app.adapters.google_adapter.id_token.verify_oauth2_token", verify)
    with pytest.raises(GoogleTokenError, match="verified email"):
        GoogleAdapter("unit-client").verify_id_token("synthetic")
    assert verify.call_args.kwargs == {"audience": "unit-client", "clock_skew_in_seconds": 60}


@pytest.mark.parametrize("owner,jti,hours,outcome", [
    (7, "current", 1, "rotate"), (7, "old", 1, "revoke"),
    (8, "current", 1, "reject"), (7, "current", -1, "reject"),
])
def test_refresh_rotation(service, account, session, monkeypatch, owner, jti, hours, outcome):
    record = SimpleNamespace(user_id=owner, revoked_at=None, refresh_token_jti_hash=_jti_digest("current"),
                             expires_at=datetime.now(UTC) + timedelta(hours=hours))
    service.auth.get_session.return_value = record
    issue = Mock(return_value=("new-access", "new-refresh"))
    monkeypatch.setattr(service, "_issue_tokens", issue)
    if outcome == "rotate":
        assert service.refresh(account.id, 2, jti) == issue.return_value
        assert record.last_used_at is not None
    else:
        with pytest.raises(AuthError):
            service.refresh(account.id, 2, jti)
        issue.assert_not_called()
    assert (record.revoked_at is not None) == (outcome == "revoke")
    assert session.commit.call_count == int(outcome != "reject")
    service.auth.get_session.assert_called_once_with(2, lock=True)


def test_logout_cannot_revoke_another_session(service, session):
    record = SimpleNamespace(user_id=5, revoked_at=None)
    service.auth.get_session.return_value = record
    service.logout(6, 1)
    assert record.revoked_at is None
    service.logout(5, 1)
    assert record.revoked_at is not None
    session.commit.assert_called_once()


@pytest.mark.parametrize("state", ["unknown", "throttled", "eligible"])
def test_reset_requests_are_private_and_rate_limited(app, session, monkeypatch, state):
    app.config.update(PASSWORD_RESET_EMAIL_PROVIDER="smtp", SMTP_HOST="unit", SMTP_FROM="test@example.test")
    session.scalar.return_value = None if state == "unknown" else User(id=7, email="sam@example.test")
    session.get.return_value = SimpleNamespace(issued_at=datetime.now(UTC)) if state == "throttled" else None
    mailer = Mock()
    monkeypatch.setattr(password_reset, "send_email", mailer)
    with app.app_context():
        assert password_reset.request_reset("SAM@example.test") is None
    if state == "eligible":
        recipient, token = mailer.call_args.args
        assert recipient == "sam@example.test"
        assert session.add.call_args.args[0].digest == password_reset.digest(token)
        assert token != session.add.call_args.args[0].digest
    else:
        mailer.assert_not_called()


@pytest.mark.parametrize("claimed", [False, True])
def test_reset_claims_once_then_revokes_sessions(session, monkeypatch, claimed):
    session.execute.return_value.first.return_value = SimpleNamespace(user_id=7, email="sam@example.test") if claimed else None
    identity = AuthIdentity(password_hash="old")
    session.scalar.return_value = identity
    monkeypatch.setattr(password_reset.PasswordAdapter, "hash", lambda self, value: "updated")
    if claimed:
        password_reset.reset_password("sample", "a new password")
        assert identity.password_hash == "updated"
        assert session.execute.call_args.args[0].table.name == "auth_sessions"
        session.commit.assert_called_once()
    else:
        with pytest.raises(AuthError, match="invalid or expired"):
            password_reset.reset_password("sample", "a new password")
        session.commit.assert_not_called()
