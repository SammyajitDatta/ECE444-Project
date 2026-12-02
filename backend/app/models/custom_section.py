from sqlalchemy.dialects.postgresql import JSONB

from app.extensions import db
from app.models.common import TimestampMixin


class CustomSection(TimestampMixin, db.Model):
    __tablename__ = "custom_sections"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = db.Column(db.String(220))
    content = db.Column(JSONB)
    position = db.Column(db.Integer, nullable=False, default=0)
    user = db.relationship("User", back_populates="custom_sections")
