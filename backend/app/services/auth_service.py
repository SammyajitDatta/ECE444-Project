from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime

from app.adapters.google_adapter import (
    GoogleAdapter,
    GoogleTokenError,
    GoogleUnavailableError,
)
from app.adapters.password_adapter import PasswordAdapter
from app.extensions import db, jwt
from app.models import AuthIdentity, AuthSession, User
from app.repos.auth_repository import AuthRepository
from app.repos.user_repository import UserRepository
from flask_jwt_extended import create_access_token, create_refresh_token, decode_token
from sqlalchemy.exc import IntegrityError


class AuthError(Exception):
    def __init__(self, message, status_code=401):
        super().__init__(message)
        self.status_code = status_code


def _utcnow():
    return datetime.now(UTC)


def _as_utc(value):
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _jti_digest(jti):
    return hashlib.sha256(jti.encode("utf-8")).hexdigest()


class AuthService:
    def __init__(
        self,
        user_repo: UserRepository,
        auth_repo: AuthRepository,
        passwords: PasswordAdapter,
        google: GoogleAdapter | None,
    ):
        self.users = user_repo
        self.auth = auth_repo
        self.passwords = passwords
        self.google = google

    @staticmethod
    def _email(value):
        return value.strip().casefold()

    @staticmethod
    def public_user(user):
        return {
            "id": user.id,
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "email_verified": user.email_verified_at is not None,
        }

    def register(
        self,
        email,
        password,
        first_name=None,
        last_name=None,
        *,
        user_agent=None,
        ip_address=None,
    ):
        email = self._email(email)
        if self.users.get_by_email(email):
            raise AuthError("Email already registered", 409)
        user = self.users.add(
            User(email=email, first_name=first_name, last_name=last_name)
        )
        try:
            db.session.flush()
            self.auth.add_identity(
                AuthIdentity(
                    user_id=user.id,
                    provider="password",
                    password_hash=self.passwords.hash(password),
                )
            )
            result = self._new_login(
                user, user_agent=user_agent, ip_address=ip_address, commit=False
            )
            db.session.commit()
            return result
        except IntegrityError as exc:
            db.session.rollback()
            raise AuthError("Email already registered", 409) from exc
        except Exception:
            db.session.rollback()
            raise

    def login(self, email, password, *, user_agent=None, ip_address=None):
        user = self.users.get_by_email(self._email(email))
        identity = self.auth.get_password_identity(user.id) if user else None
        if (
            not user
            or not user.is_active
            or not identity
            or not self.passwords.verify(identity.password_hash, password)
        ):
            raise AuthError("Invalid email or password")
        return self._new_login(user, user_agent=user_agent, ip_address=ip_address)

    def login_google(
        self, id_token, *, password=None, user_agent=None, ip_address=None
    ):
        if self.google is None:
            raise AuthError("Google sign-in is not configured", 503)
        try:
            google = self.google.verify_id_token(id_token)
        except GoogleUnavailableError as exc:
            raise AuthError(str(exc), 503) from exc
        except GoogleTokenError as exc:
            raise AuthError(str(exc)) from exc
        context = {"user_agent": user_agent, "ip_address": ip_address}
        identity = self.auth.get_identity("google", google.subject)
        if identity:
            if not identity.user.is_active:
                raise AuthError("Account is disabled", 403)
            return self._new_login(identity.user, **context)
        email = self._email(google.email)
        user = self.users.get_by_email(email)
        if user:
            if not user.is_active:
                raise AuthError("Account is disabled", 403)
            existing = self.auth.get_password_identity(user.id)
            if not existing:
                raise AuthError("Use the original Google account for this email.", 403)
            if password is None:
                raise AuthError(
                    "Enter your ApplyPilot password to link this Google account.", 409
                )
            if not self.passwords.verify(existing.password_hash, password):
                raise AuthError("Incorrect ApplyPilot password.")
            user.email_verified_at = _utcnow()
        else:
            user = self.users.add(
                User(
                    email=email,
                    first_name=google.first_name,
                    last_name=google.last_name,
                    email_verified_at=_utcnow(),
                )
            )
        try:
            db.session.flush()
            self.auth.add_identity(
                AuthIdentity(
                    user_id=user.id, provider="google", provider_subject=google.subject
                )
            )
            db.session.flush()
            result = self._new_login(user, **context, commit=False)
            db.session.commit()
            return result
        except IntegrityError as exc:
            db.session.rollback()
            identity = self.auth.get_identity("google", google.subject)
            if not identity:
                raise AuthError("Account already exists; try signing in", 409) from exc
            if not identity.user.is_active:
                raise AuthError("Account is disabled", 403) from exc
            return self._new_login(identity.user, **context)
        except Exception:
            db.session.rollback()
            raise

    @staticmethod
    def _issue_tokens(session):
        claims = {
            "identity": str(session.user_id),
            "additional_claims": {"sid": session.id},
        }
        access, refresh = create_access_token(**claims), create_refresh_token(**claims)
        decoded = decode_token(refresh)
        session.refresh_token_jti_hash = _jti_digest(decoded["jti"])
        session.expires_at = datetime.fromtimestamp(decoded["exp"], UTC)
        return access, refresh

    def _new_login(self, user, *, user_agent, ip_address, commit=True):
        session = AuthSession(
            user_id=user.id,
            token_family_id=str(uuid.uuid4()),
            refresh_token_jti_hash=_jti_digest(secrets.token_hex(32)),
            expires_at=_utcnow(),
            user_agent=user_agent[:1000] if user_agent else None,
            ip_address=ip_address,
        )
        try:
            self.auth.add_session(session)
            db.session.flush()
            access, refresh = self._issue_tokens(session)
            if commit:
                db.session.commit()
            return self.public_user(user), access, refresh
        except Exception:
            if commit:
                db.session.rollback()
            raise

    def refresh(self, user_id, session_id, jti):
        session = self.auth.get_session(session_id, lock=True)
        now = _utcnow()
        if not session or session.user_id != user_id or session.revoked_at is not None:
            raise AuthError("Session invalid or revoked")
        if _as_utc(session.expires_at) <= now:
            raise AuthError("Session expired")
        if not secrets.compare_digest(session.refresh_token_jti_hash, _jti_digest(jti)):
            session.revoked_at = now
            db.session.commit()
            raise AuthError("Session revoked; please sign in again")
        user = self.users.get_by_id(user_id)
        if not user or not user.is_active:
            session.revoked_at = now
            db.session.commit()
            raise AuthError("Account unavailable", 403)
        try:
            tokens = self._issue_tokens(session)
            session.last_used_at = now
            db.session.commit()
            return tokens
        except Exception:
            db.session.rollback()
            raise

    def logout(self, user_id, session_id):
        session = self.auth.get_session(session_id, lock=True)
        if session and session.user_id == user_id and session.revoked_at is None:
            session.revoked_at = _utcnow()
            db.session.commit()

    def me(self, user_id, session_id):
        user = self.users.get_by_id(user_id)
        session = self.auth.get_session(session_id)
        if (
            not user
            or not user.is_active
            or not session
            or session.user_id != user_id
            or session.revoked_at
        ):
            raise AuthError("Unauthorized")
        return self.public_user(user)


@jwt.token_in_blocklist_loader
def is_jwt_revoked(_jwt_header, payload):
    sid, subject = payload.get("sid"), payload.get("sub")
    if not isinstance(sid, int) or not subject:
        return True
    session = AuthRepository().get_session(sid)
    return (
        session is None
        or session.revoked_at is not None
        or str(session.user_id) != str(subject)
        or _as_utc(session.expires_at) <= _utcnow()
    )
