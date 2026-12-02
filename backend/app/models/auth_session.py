# app/models/auth_session.py


from app.extensions import db
from app.models.common import TimestampMixin


class AuthSession(TimestampMixin, db.Model):
    __tablename__ = "auth_sessions"

    id = db.Column(db.BigInteger, primary_key=True)

    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    token_family_id = db.Column(
        db.String(36),
        nullable=False,
        unique=True,
    )

    refresh_token_jti_hash = db.Column(
        db.String(64),
        nullable=False,
        unique=True,
    )

    expires_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
    )

    revoked_at = db.Column(
        db.DateTime(timezone=True),
    )

    last_used_at = db.Column(
        db.DateTime(timezone=True),
    )

    user_agent = db.Column(db.Text)
    ip_address = db.Column(db.String(45))

    user = db.relationship(
        "User",
        back_populates="auth_sessions",
    )
