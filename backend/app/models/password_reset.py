from app.extensions import db


class PasswordReset(db.Model):
    __tablename__ = "password_resets"

    user_id = db.Column(
        db.BigInteger, db.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    email = db.Column(db.String(320), nullable=False)
    digest = db.Column(db.String(64), unique=True, nullable=False)
    issued_at = db.Column(db.DateTime(timezone=True), nullable=False)
