from app.extensions import db
from app.models.common import TimestampMixin


class Language(TimestampMixin, db.Model):
    __tablename__ = "languages"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = db.Column(db.String(120), nullable=False)
    proficiency = db.Column(db.String(60))
    notes = db.Column(db.Text)
    user = db.relationship("User", back_populates="languages")
