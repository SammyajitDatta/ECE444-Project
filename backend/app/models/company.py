from sqlalchemy import Index

from app.extensions import db
from app.models.common import TimestampMixin


class Company(TimestampMixin, db.Model):
    "Global company directory, shared across all users and job postings."

    __tablename__ = "companies"
    id = db.Column(db.BigInteger, primary_key=True)
    name = db.Column(db.String(220), nullable=False)
    normalized_name = db.Column(db.String(220), nullable=False, unique=True)
    website = db.Column(db.Text)
    domain = db.Column(db.String(255))
    linkedin_url = db.Column(db.Text)
    industry = db.Column(db.String(160))
    description = db.Column(db.Text)
    headquarters = db.Column(db.String(220))
    is_verified = db.Column(db.Boolean, nullable=False, default=False)
    aliases = db.relationship(
        "CompanyAlias", back_populates="company", cascade="all, delete-orphan"
    )
    jobs = db.relationship("Job", back_populates="company")
    __table_args__ = (
        Index(
            "ix_companies_fuzzy",
            "normalized_name",
            postgresql_using="gin",
            postgresql_ops={"normalized_name": "gin_trgm_ops"},
        ),
    )
