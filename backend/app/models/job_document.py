from sqlalchemy import ForeignKeyConstraint, Index, UniqueConstraint

from app.extensions import db
from app.models.common import TimestampMixin


class JobDocument(TimestampMixin, db.Model):
    "A document can be linked to several jobs (or none)."

    __tablename__ = "job_documents"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(db.BigInteger, nullable=False)
    job_id = db.Column(db.BigInteger, nullable=False)
    document_id = db.Column(db.BigInteger, nullable=False)
    display_name = db.Column(db.String(220))
    description = db.Column(db.Text)
    notes = db.Column(db.Text)
    job = db.relationship("Job", back_populates="documents")
    document = db.relationship(
        "Document", back_populates="jobs", foreign_keys=[document_id]
    )
    __table_args__ = (
        ForeignKeyConstraint(
            ["job_id", "user_id"],
            ["jobs.id", "jobs.user_id"],
            ondelete="CASCADE",
            name="fk_job_doc_owned_job",
        ),
        ForeignKeyConstraint(
            ["document_id", "user_id"],
            ["documents.id", "documents.user_id"],
            ondelete="CASCADE",
            name="fk_job_doc_owned_document",
        ),
        UniqueConstraint("job_id", "document_id", name="uq_job_document"),
        Index("ix_job_documents_document", "document_id"),
    )
