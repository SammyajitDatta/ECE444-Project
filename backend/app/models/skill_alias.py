from sqlalchemy import Index

from app.extensions import db
from app.models.common import TimestampMixin


class SkillAlias(TimestampMixin, db.Model):
    __tablename__ = "skill_aliases"
    id = db.Column(db.BigInteger, primary_key=True)
    skill_id = db.Column(
        db.BigInteger,
        db.ForeignKey("skills.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    alias = db.Column(db.String(160), nullable=False)
    normalized_alias = db.Column(db.String(160), nullable=False, unique=True)
    source = db.Column(db.String(60))
    skill = db.relationship("Skill", back_populates="aliases")
    __table_args__ = (
        Index(
            "ix_skill_aliases_fuzzy",
            "normalized_alias",
            postgresql_using="gin",
            postgresql_ops={"normalized_alias": "gin_trgm_ops"},
        ),
    )
