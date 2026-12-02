from sqlalchemy import CheckConstraint

from app.extensions import db
from app.models.common import TimestampMixin
from app.models.profile_line import ProfileLine


class Extracurricular(TimestampMixin, db.Model):
    __tablename__ = "extracurriculars"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = db.Column(db.String(220))
    activity_type = db.Column(db.String(80))
    organization = db.Column(db.String(220))
    role = db.Column(db.String(160))
    location = db.Column(db.String(220))
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    is_current = db.Column(db.Boolean)
    description = db.Column(db.Text)
    url = db.Column(db.Text)
    user = db.relationship("User", back_populates="extracurriculars")
    lines = db.relationship(
        "ProfileLine",
        back_populates="extracurricular",
        cascade="all, delete-orphan",
        foreign_keys="ProfileLine.extracurricular_id",
        order_by=lambda: (ProfileLine.position, ProfileLine.id),
    )
    __table_args__ = (
        CheckConstraint(
            "start_date IS NULL OR end_date IS NULL OR end_date >= start_date",
            name="ck_extracurricular_dates",
        ),
    )
