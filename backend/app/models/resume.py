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
