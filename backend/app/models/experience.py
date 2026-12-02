from sqlalchemy import CheckConstraint

from app.extensions import db
from app.models.common import TimestampMixin
from app.models.profile_line import ProfileLine


class Experience(TimestampMixin, db.Model):
    __tablename__ = "experiences"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    organization_name = db.Column(db.String(220))
    job_title = db.Column(db.String(220))
    experience_type = db.Column(db.String(60))
    employment_type = db.Column(db.String(60))
    location = db.Column(db.String(220))
    work_arrangement = db.Column(db.String(40))
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    is_current = db.Column(db.Boolean)
    description = db.Column(db.Text)
    user = db.relationship("User", back_populates="experiences")
    lines = db.relationship(
        "ProfileLine",
        back_populates="experience",
        cascade="all, delete-orphan",
        foreign_keys="ProfileLine.experience_id",
        order_by=lambda: (ProfileLine.position, ProfileLine.id),
    )
    __table_args__ = (
        CheckConstraint(
            "start_date IS NULL OR end_date IS NULL OR end_date >= start_date",
            name="ck_experience_dates",
        ),
    )
