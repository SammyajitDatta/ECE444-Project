from app.extensions import db
from app.models.common import TimestampMixin


class UserLink(TimestampMixin, db.Model):
    __tablename__ = "user_links"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = db.Column(db.String(180))
    url = db.Column(db.Text, nullable=False)
    link_type = db.Column(db.String(60))
    position = db.Column(db.Integer, nullable=False, default=0)
    user = db.relationship("User", back_populates="links")
