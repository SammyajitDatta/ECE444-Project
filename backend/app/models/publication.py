from sqlalchemy.dialects.postgresql import JSONB

from app.extensions import db
from app.models.common import TimestampMixin


class Publication(TimestampMixin, db.Model):
    __tablename__ = "publications"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = db.Column(db.String(350))
    publication_type = db.Column(db.String(80))
    publisher = db.Column(db.String(220))
    journal_or_venue = db.Column(db.String(220))
    authors = db.Column(JSONB, nullable=False, default=list)
    published_at = db.Column(db.Date)
    doi = db.Column(db.String(180))
    url = db.Column(db.Text)
    abstract = db.Column(db.Text)
    description = db.Column(db.Text)
    user = db.relationship("User", back_populates="publications")
