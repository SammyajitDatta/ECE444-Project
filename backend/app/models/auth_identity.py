# app/models/auth_identity.py

from app.extensions import db
from app.models.common import TimestampMixin


class AuthIdentity(TimestampMixin, db.Model):
    __tablename__ = "auth_identities"

    id = db.Column(db.BigInteger, primary_key=True)

    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    provider = db.Column(db.String(30), nullable=False)
    # "password", "google"

    provider_subject = db.Column(db.String(255))
    # Google's unique user identifier (sub)

    password_hash = db.Column(db.Text)
    # Only populated for password authentication

    user = db.relationship(
        "User",
        back_populates="auth_identities",
    )

    __table_args__ = (
        db.UniqueConstraint(
            "provider",
            "provider_subject",
            name="uq_auth_provider_subject",
        ),
        db.UniqueConstraint(
            "user_id",
            "provider",
            name="uq_user_auth_provider",
        ),
        db.CheckConstraint(
            """
            (provider = 'google'
             AND provider_subject IS NOT NULL
             AND password_hash IS NULL)
            OR
            (provider = 'password'
             AND password_hash IS NOT NULL
             AND provider_subject IS NULL)
            """,
            name="ck_auth_identity_credentials",
        ),
    )
