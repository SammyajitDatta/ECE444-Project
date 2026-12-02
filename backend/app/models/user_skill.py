from sqlalchemy import CheckConstraint, UniqueConstraint

from app.extensions import db
from app.models.common import TimestampMixin


class UserSkill(TimestampMixin, db.Model):
    __tablename__ = "user_skills"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    skill_id = db.Column(
        db.BigInteger,
        db.ForeignKey("skills.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    proficiency = db.Column(db.SmallInteger)
    years_experience = db.Column(db.Numeric(4, 1))
    notes = db.Column(db.Text)
    user = db.relationship("User", back_populates="skills")
    skill = db.relationship("Skill", back_populates="users")
    __table_args__ = (
        CheckConstraint("proficiency BETWEEN 1 AND 5", name="ck_skill_proficiency"),
        UniqueConstraint("user_id", "skill_id", name="uq_user_skill"),
        CheckConstraint(
            "years_experience IS NULL OR years_experience >= 0",
            name="ck_user_skill_years",
        ),
    )

    @property
    def name(self):
        return self.skill.name
