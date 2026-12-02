from sqlalchemy import CheckConstraint

from app.extensions import db
from app.models.common import TimestampMixin


class Certification(TimestampMixin, db.Model):
    __tablename__ = "certifications"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = db.Column(db.String(220))
    credential_type = db.Column(db.String(50))
    issuing_organization = db.Column(db.String(220))
    credential_id = db.Column(db.String(220))
    credential_url = db.Column(db.Text)
    issue_date = db.Column(db.Date)
    expiry_date = db.Column(db.Date)
    never_expires = db.Column(db.Boolean)
    description = db.Column(db.Text)
    user = db.relationship("User", back_populates="certifications")
    __table_args__ = (
        CheckConstraint(
            "issue_date IS NULL OR expiry_date IS NULL OR expiry_date >= issue_date",
            name="ck_cert_dates",
        ),
    )
