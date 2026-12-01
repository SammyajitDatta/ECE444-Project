from sqlalchemy import CheckConstraint, Index
from sqlalchemy.dialects.postgresql import JSONB

from app.extensions import db
from app.models.common import TimestampMixin


class Interview(TimestampMixin, db.Model):
    "Optional per-application interview; supports multiple rounds."

    __tablename__ = "interviews"
    id = db.Column(db.BigInteger, primary_key=True)
    application_id = db.Column(
        db.BigInteger,
        db.ForeignKey("job_applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    round_number = db.Column(db.Integer)
    interview_type = db.Column(db.String(60))
    title = db.Column(db.String(220))
    status = db.Column(db.String(30), nullable=False, default="pending")
    start_at = db.Column(db.DateTime(timezone=True))
    end_at = db.Column(db.DateTime(timezone=True))
    timezone_name = db.Column(db.String(80))
    location = db.Column(db.String(250))
    meeting_url = db.Column(db.Text)
    meeting_id = db.Column(db.String(160))
    interviewer_names = db.Column(JSONB, nullable=False, default=list)
    interviewer_emails = db.Column(JSONB, nullable=False, default=list)
    preparation_notes = db.Column(db.Text)
    questions = db.Column(JSONB, nullable=False, default=list)
    feedback = db.Column(db.Text)
    outcome = db.Column(db.String(80))
    follow_up_at = db.Column(db.DateTime(timezone=True))
    completed_at = db.Column(db.DateTime(timezone=True))
    transcript_document_id = db.Column(
        db.BigInteger, db.ForeignKey("documents.id", ondelete="SET NULL")
    )
    application = db.relationship("JobApplication", back_populates="interviews")
    transcript_document = db.relationship(
        "Document",
        back_populates="interview_transcripts",
        foreign_keys=[transcript_document_id],
    )
    __table_args__ = (
        CheckConstraint(
            "start_at IS NULL OR end_at IS NULL OR end_at >= start_at",
            name="ck_interview_time_order",
        ),
        CheckConstraint(
            "round_number IS NULL OR round_number >= 1", name="ck_interview_round"
        ),
        CheckConstraint(
            "status IN ('pending','scheduled','completed','cancelled','rescheduled','no_show')",
            name="ck_interview_status",
        ),
        Index("ix_interviews_start_at", "start_at"),
    )
