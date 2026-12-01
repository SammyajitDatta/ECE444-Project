from sqlalchemy import CheckConstraint, UniqueConstraint

from app.extensions import db
from app.models.common import TimestampMixin, utcnow


class Document(TimestampMixin, db.Model):
    "An uploaded file, not a generated resume or document version.\n\nfile_url can be a protected relative path or object-storage key; serve private\nfiles via authenticated endpoints or short-lived signed URLs, not public links.\nUpload logic can derive title from the filename if the user leaves it blank.\n"

    __tablename__ = "documents"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_type = db.Column(db.String(40), nullable=False, default="other")
    title = db.Column(db.String(220))
    description = db.Column(db.Text)
    file_url = db.Column(db.Text)
    original_filename = db.Column(db.String(255))
    mime_type = db.Column(db.String(120))
    file_size_bytes = db.Column(db.BigInteger)
    uploaded_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    is_archived = db.Column(db.Boolean, nullable=False, default=False)
    user = db.relationship("User", back_populates="documents")
    jobs = db.relationship(
        "JobDocument",
        back_populates="document",
        cascade="all, delete-orphan",
        foreign_keys="JobDocument.document_id",
    )
    applications_as_resume = db.relationship(
        "JobApplication",
        back_populates="resume_document",
        foreign_keys="JobApplication.resume_document_id",
    )
    applications_as_cover_letter = db.relationship(
        "JobApplication",
        back_populates="cover_letter_document",
        foreign_keys="JobApplication.cover_letter_document_id",
    )
    interview_transcripts = db.relationship(
        "Interview",
        back_populates="transcript_document",
        foreign_keys="Interview.transcript_document_id",
    )
    __table_args__ = (
        UniqueConstraint("id", "user_id", name="uq_document_id_user"),
        CheckConstraint(
            "document_type IN ('resume','cover_letter','transcript','certificate','portfolio','other')",
            name="ck_document_type",
        ),
        CheckConstraint(
            "file_size_bytes IS NULL OR file_size_bytes >= 0", name="ck_document_size"
        ),
    )
