from typing import ClassVar

from app.extensions import db
from app.models.common import TimestampMixin


class Resume(TimestampMixin, db.Model):
    __tablename__ = "resumes"
    id = db.Column(db.String(36), primary_key=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = db.Column(db.String(180), nullable=False)
    draft = db.Column(db.JSON, nullable=False)
    revision = db.Column(db.Integer, nullable=False, default=1)
    exported_revision = db.Column(db.Integer)
    document_id = db.Column(
        db.BigInteger, db.ForeignKey("documents.id", ondelete="SET NULL")
    )
    __mapper_args__: ClassVar[dict] = {
        "version_id_col": revision,
        "version_id_generator": False,
    }


class ApplicationResume(db.Model):
    __tablename__ = "application_resumes"
    application_id = db.Column(
        db.BigInteger,
        db.ForeignKey("job_applications.id", ondelete="CASCADE"),
        primary_key=True,
    )
    resume_id = db.Column(
        db.String(36),
        db.ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    application = db.relationship("JobApplication")


class ResumeExport(db.Model):
    __tablename__ = "resume_exports"
    document_id = db.Column(
        db.BigInteger,
        db.ForeignKey("documents.id", ondelete="CASCADE"),
        primary_key=True,
    )
    resume_id = db.Column(
        db.String(36),
        db.ForeignKey("resumes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document = db.relationship(
        "Document", backref=db.backref("export_record", uselist=False, lazy="joined")
    )
