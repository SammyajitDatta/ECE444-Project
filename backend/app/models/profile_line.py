from sqlalchemy import CheckConstraint

from app.extensions import db
from app.models.common import TimestampMixin


class ProfileLine(TimestampMixin, db.Model):
    'A single ordered Markdown bullet belonging to ONE profile item.\n\nExample content: "Developed **REST APIs** using Flask."\nMarkdown is stored as text, not HTML. Sanitize/render securely in the frontend.\nNo Resume model is involved; consumers can select individual lines later.\n'

    __tablename__ = "profile_lines"
    id = db.Column(db.BigInteger, primary_key=True)
    position = db.Column(db.Integer, nullable=False, default=0)
    content = db.Column(db.Text, nullable=False)
    experience_id = db.Column(
        db.BigInteger, db.ForeignKey("experiences.id", ondelete="CASCADE"), index=True
    )
    project_id = db.Column(
        db.BigInteger, db.ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    extracurricular_id = db.Column(
        db.BigInteger,
        db.ForeignKey("extracurriculars.id", ondelete="CASCADE"),
        index=True,
    )
    experience = db.relationship(
        "Experience", back_populates="lines", foreign_keys=[experience_id]
    )
    project = db.relationship(
        "Project", back_populates="lines", foreign_keys=[project_id]
    )
    extracurricular = db.relationship(
        "Extracurricular", back_populates="lines", foreign_keys=[extracurricular_id]
    )
    __table_args__ = (
        CheckConstraint("position >= 0", name="ck_profile_line_position"),
        CheckConstraint(
            "(CASE WHEN experience_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN project_id IS NOT NULL THEN 1 ELSE 0 END + CASE WHEN extracurricular_id IS NOT NULL THEN 1 ELSE 0 END) = 1",
            name="ck_profile_line_exactly_one_parent",
        ),
    )
