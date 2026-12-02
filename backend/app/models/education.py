from sqlalchemy import CheckConstraint

from app.extensions import db
from app.models.common import TimestampMixin


class Education(TimestampMixin, db.Model):
    __tablename__ = "education"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    institution = db.Column(db.String(220))
    qualification_type = db.Column(db.String(80))
    degree = db.Column(db.String(160))
    program_name = db.Column(db.String(220))
    field_of_study = db.Column(db.String(160))
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    expected_graduation_date = db.Column(db.Date)
    grade = db.Column(db.String(60))
    location = db.Column(db.String(220))
    description = db.Column(db.Text)
    activities = db.Column(db.Text)
    user = db.relationship("User", back_populates="educations")
    courses = db.relationship(
        "Course", back_populates="education", cascade="all, delete-orphan"
    )
    award_links = db.relationship(
        "EducationAward", back_populates="education", cascade="all, delete-orphan"
    )
    __table_args__ = (
        CheckConstraint(
            "start_date IS NULL OR end_date IS NULL OR end_date >= start_date",
            name="ck_education_dates",
        ),
    )
