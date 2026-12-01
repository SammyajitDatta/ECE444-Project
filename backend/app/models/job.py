from sqlalchemy import CheckConstraint, UniqueConstraint

from app.extensions import db
from app.models.common import TimestampMixin, utcnow


class Job(TimestampMixin, db.Model):
    __tablename__ = "jobs"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    company_id = db.Column(
        db.BigInteger, db.ForeignKey("companies.id", ondelete="SET NULL"), index=True
    )
    company_name_raw = db.Column(db.String(220))
    title = db.Column(db.String(220))
    location = db.Column(db.String(220))
    work_arrangement = db.Column(db.String(40))
    employment_type = db.Column(db.String(60))
    seniority_level = db.Column(db.String(80))
    required_skills = db.Column(
        db.JSON, nullable=False, default=list, server_default="[]"
    )
    preferred_skills = db.Column(
        db.JSON, nullable=False, default=list, server_default="[]"
    )
    perks = db.Column(db.JSON, nullable=False, default=list, server_default="[]")
    description = db.Column(db.Text)
    requirements_text = db.Column(db.Text)
    source = db.Column(db.String(100))
    source_url = db.Column(db.Text)
    external_job_id = db.Column(db.String(220))
    salary_min = db.Column(db.Numeric(12, 2))
    salary_max = db.Column(db.Numeric(12, 2))
    salary_currency = db.Column(db.String(3))
    salary_period = db.Column(db.String(30))
    posted_at = db.Column(db.DateTime(timezone=True))
    closing_at = db.Column(db.DateTime(timezone=True))
    saved_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    notes = db.Column(db.Text)
    user = db.relationship("User", back_populates="jobs")
    company = db.relationship("Company", back_populates="jobs")
    applications = db.relationship(
        "JobApplication",
        back_populates="job",
        cascade="all, delete-orphan",
        foreign_keys="JobApplication.job_id",
    )
    documents = db.relationship(
        "JobDocument", back_populates="job", cascade="all, delete-orphan"
    )
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_job_id_user"),
        CheckConstraint(
            "salary_min IS NULL OR salary_min >= 0", name="ck_job_salary_min"
        ),
        CheckConstraint(
            "salary_max IS NULL OR salary_max >= 0", name="ck_job_salary_max"
        ),
        CheckConstraint(
            "salary_min IS NULL OR salary_max IS NULL OR salary_max >= salary_min",
            name="ck_job_salary_range",
        ),
    )
