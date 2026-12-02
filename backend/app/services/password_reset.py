import hashlib
import secrets
import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

from flask import current_app
from google.auth.exceptions import GoogleAuthError
from requests.exceptions import RequestException
from sqlalchemy import delete, select, update

from app.adapters.gmail_adapter import send_gmail
from app.adapters.password_adapter import PasswordAdapter
from app.extensions import db
from app.models import AuthIdentity, AuthSession, User
from app.models.password_reset import PasswordReset
from app.services.auth_service import AuthError


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def send_email(email, token):
    config = current_app.config
    gmail = config["PASSWORD_RESET_EMAIL_PROVIDER"] == "gmail"
    message = EmailMessage()
    message["From"] = config["GMAIL_FROM"] if gmail else config["SMTP_FROM"]
    message["To"] = email
    message["Subject"] = "Reset your ApplyPilot password"
    link = f"{config['FRONTEND_URL']}/reset-password#token={token}"
    message.set_content(
        f"Choose a new ApplyPilot password within 15 minutes:\n\n{link}\n\n"
        "If you did not request this email, you can ignore it."
    )
    if gmail:
        send_gmail(
            message,
            client_id=config["GMAIL_OAUTH_CLIENT_ID"],
            client_secret=config["GMAIL_OAUTH_CLIENT_SECRET"],
            refresh_token=config["GMAIL_OAUTH_REFRESH_TOKEN"],
        )
        return
    with smtplib.SMTP(config["SMTP_HOST"], config["SMTP_PORT"], timeout=10) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if config["SMTP_USERNAME"]:
            smtp.login(config["SMTP_USERNAME"], config["SMTP_PASSWORD"])
        smtp.send_message(message)


def request_reset(email):
    config = current_app.config
    required_settings = {
        "smtp": ("SMTP_HOST", "SMTP_FROM"),
        "gmail": (
            "GMAIL_FROM",
            "GMAIL_OAUTH_CLIENT_ID",
            "GMAIL_OAUTH_CLIENT_SECRET",
            "GMAIL_OAUTH_REFRESH_TOKEN",
        ),
    }.get(config["PASSWORD_RESET_EMAIL_PROVIDER"])
    if not required_settings or not all(config[key] for key in required_settings):
        raise AuthError("Password reset email is not configured.", 503)
    user = db.session.scalar(
        select(User)
        .join(AuthIdentity)
        .where(
            db.func.lower(User.email) == email.casefold(),
            User.is_active.is_(True),
            AuthIdentity.provider == "password",
        )
        .with_for_update(of=User)
    )
    if not user:
        return
    now = datetime.now(UTC)
    reset = db.session.get(PasswordReset, user.id)
    if reset and (
        reset.issued_at
        if reset.issued_at.tzinfo
        else reset.issued_at.replace(tzinfo=UTC)
    ) > now - timedelta(minutes=1):
        return
    token = secrets.token_urlsafe(32)
    if not reset:
        reset = PasswordReset(user_id=user.id)
        db.session.add(reset)
    reset.email, reset.digest, reset.issued_at = user.email, digest(token), now
    recipient = user.email
    db.session.commit()
    try:
        send_email(recipient, token)
    except (OSError, smtplib.SMTPException, GoogleAuthError, RequestException) as exc:
        current_app.logger.error(
            "Password reset email delivery failed (%s)", type(exc).__name__
        )
        db.session.execute(
            delete(PasswordReset).where(PasswordReset.digest == digest(token))
        )
        db.session.commit()


def reset_password(token, password):
    # Claim the link atomically. Concurrent submissions can only change the password once.
    reset = db.session.execute(
        delete(PasswordReset)
        .where(
            PasswordReset.digest == digest(token),
            PasswordReset.issued_at > datetime.now(UTC) - timedelta(minutes=15),
        )
        .returning(PasswordReset.user_id, PasswordReset.email)
    ).first()
    if not reset:
        raise AuthError(
            "This reset link is invalid or expired. Request a new link.", 400
        )
    identity = db.session.scalar(
        select(AuthIdentity)
        .join(User)
        .where(
            User.id == reset.user_id,
            User.email == reset.email,
            User.is_active.is_(True),
            AuthIdentity.provider == "password",
        )
        .with_for_update(of=AuthIdentity)
    )
    if not identity:
        raise AuthError(
            "This reset link is invalid or expired. Request a new link.", 400
        )
    identity.password_hash = PasswordAdapter().hash(password)
    db.session.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == reset.user_id,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )
    db.session.commit()
