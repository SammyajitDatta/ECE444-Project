from sqlalchemy import Index

from app.extensions import db
from app.models.common import TimestampMixin


class CompanyAlias(TimestampMixin, db.Model):
    __tablename__ = "company_aliases"
    id = db.Column(db.BigInteger, primary_key=True)
    company_id = db.Column(
        db.BigInteger,
        db.ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    alias = db.Column(db.String(220), nullable=False)
    normalized_alias = db.Column(db.String(220), nullable=False, unique=True)
    source = db.Column(db.String(60))
    company = db.relationship("Company", back_populates="aliases")
    __table_args__ = (
        Index(
            "ix_company_aliases_fuzzy",
            "normalized_alias",
            postgresql_using="gin",
            postgresql_ops={"normalized_alias": "gin_trgm_ops"},
        ),
    )
