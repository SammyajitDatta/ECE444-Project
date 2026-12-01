import hashlib
import json

from sqlalchemy import (
    CheckConstraint,
    ForeignKeyConstraint,
    Index,
    String,
    TypeDecorator,
)

from app.extensions import db
from app.models.common import TimestampMixin, utcnow


class ApplicationStatus(TypeDecorator):
    "Expose pre-application drafts as pending using the existing database constraint."

    impl = String(40)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return "draft" if value == "pending" else value

    def process_result_value(self, value, dialect):
        return "pending" if value == "draft" else value


class JobApplication(TimestampMixin, db.Model):
    __tablename__ = "job_applications"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(db.BigInteger, nullable=False)
    job_id = db.Column(db.BigInteger, nullable=False)
    resume_document_id = db.Column(db.BigInteger)
    cover_letter_document_id = db.Column(db.BigInteger)
    status = db.Column(ApplicationStatus(), nullable=False, default="pending")
    source = db.Column(db.String(100))
    external_application_id = db.Column(db.String(220))
    applied_at = db.Column(db.DateTime(timezone=True))
    last_status_at = db.Column(
        db.DateTime(timezone=True), nullable=False, default=utcnow
    )
    next_action_at = db.Column(db.DateTime(timezone=True))
    follow_up_at = db.Column(db.DateTime(timezone=True))
    research = db.Column(db.JSON)
    notes = db.Column(db.Text)
    rejection_reason = db.Column(db.Text)
    offer_salary = db.Column(db.Numeric(12, 2))
    offer_currency = db.Column(db.String(3))
    __table_args__ = (
        ForeignKeyConstraint(
            ["job_id", "user_id"],
            ["jobs.id", "jobs.user_id"],
            ondelete="CASCADE",
            name="fk_application_owned_job",
        ),
        ForeignKeyConstraint(
            ["user_id"], ["users.id"], ondelete="CASCADE", name="fk_application_user"
        ),
        ForeignKeyConstraint(
            ["resume_document_id", "user_id"],
            ["documents.id", "documents.user_id"],
            name="fk_app_owned_resume",
        ),
        ForeignKeyConstraint(
            ["cover_letter_document_id", "user_id"],
            ["documents.id", "documents.user_id"],
            name="fk_app_owned_cover_letter",
        ),
        Index("ix_applications_user_status", "user_id", "status"),
        Index("ix_applications_job", "job_id"),
        CheckConstraint(
            "status IN ('draft','applied','screening','interviewing','assessment','offer','accepted','rejected','withdrawn','closed')",
            name="ck_application_status",
        ),
    )
    user = db.relationship(
        "User", back_populates="applications", foreign_keys=[user_id]
    )
    job = db.relationship("Job", back_populates="applications", foreign_keys=[job_id])
    resume_document = db.relationship(
        "Document",
        back_populates="applications_as_resume",
        foreign_keys=[resume_document_id],
    )
    cover_letter_document = db.relationship(
        "Document",
        back_populates="applications_as_cover_letter",
        foreign_keys=[cover_letter_document_id],
    )
    interviews = db.relationship(
        "Interview",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="Interview.start_at",
    )
    status_history = db.relationship(
        "ApplicationStatusHistory",
        back_populates="application",
        cascade="all, delete-orphan",
        order_by="ApplicationStatusHistory.changed_at",
    )


class OutreachDraft(db.Model):
    __tablename__ = "outreach_drafts"
    application_id = db.Column(
        db.BigInteger,
        db.ForeignKey("job_applications.id", ondelete="CASCADE"),
        primary_key=True,
    )
    kind = db.Column(db.String(20), primary_key=True)
    recipient = db.Column(db.String(120), nullable=False)
    subject = db.Column(db.String(49), nullable=False)
    body = db.Column(db.Text, nullable=False)

    def as_dict(self):
        fields = {"recipient": self.recipient, "subject": self.subject, "body": self.body}
        return {**fields, "revision": hashlib.sha256(json.dumps(fields).encode()).hexdigest()}
