from sqlalchemy import Index

from app.extensions import db
from app.models.common import TimestampMixin


class Skill(TimestampMixin, db.Model):
    __tablename__ = "skills"
    id = db.Column(db.BigInteger, primary_key=True)
    name = db.Column(db.String(160), nullable=False)
    normalized_name = db.Column(db.String(160), nullable=False, unique=True)
    category = db.Column(db.String(120))
    description = db.Column(db.Text)
    is_verified = db.Column(db.Boolean, nullable=False, default=False)
    aliases = db.relationship(
        "SkillAlias", back_populates="skill", cascade="all, delete-orphan"
    )
    users = db.relationship("UserSkill", back_populates="skill")
    __table_args__ = (
        Index(
            "ix_skills_fuzzy",
            "normalized_name",
            postgresql_using="gin",
            postgresql_ops={"normalized_name": "gin_trgm_ops"},
        ),
    )
