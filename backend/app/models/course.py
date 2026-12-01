from sqlalchemy import CheckConstraint

from app.extensions import db
from app.models.common import TimestampMixin


class Course(TimestampMixin, db.Model):
    "A course taken during a specific user's education entry."

    __tablename__ = "courses"
    id = db.Column(db.BigInteger, primary_key=True)
    education_id = db.Column(
        db.BigInteger,
        db.ForeignKey("education.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = db.Column(db.String(220))
    code = db.Column(db.String(60))
    description = db.Column(db.Text)
    credits = db.Column(db.Numeric(6, 2))
    grade = db.Column(db.String(40))
    term = db.Column(db.String(80))
    year = db.Column(db.Integer)
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    course_url = db.Column(db.Text)
    is_relevant = db.Column(db.Boolean)
    education = db.relationship("Education", back_populates="courses")
    __table_args__ = (
        CheckConstraint("credits IS NULL OR credits >= 0", name="ck_course_credits"),
        CheckConstraint(
            "start_date IS NULL OR end_date IS NULL OR end_date >= start_date",
            name="ck_course_dates",
        ),
    )
