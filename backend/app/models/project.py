from sqlalchemy import CheckConstraint

from app.extensions import db
from app.models.common import TimestampMixin
from app.models.profile_line import ProfileLine


class Project(TimestampMixin, db.Model):
    __tablename__ = "projects"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = db.Column(db.String(220))
    role = db.Column(db.String(160))
    description = db.Column(db.Text)
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    project_url = db.Column(db.Text)
    repository_url = db.Column(db.Text)
    user = db.relationship("User", back_populates="projects")
    lines = db.relationship(
        "ProfileLine",
        back_populates="project",
        cascade="all, delete-orphan",
        foreign_keys="ProfileLine.project_id",
        order_by=lambda: (ProfileLine.position, ProfileLine.id),
    )
    __table_args__ = (
        CheckConstraint(
            "start_date IS NULL OR end_date IS NULL OR end_date >= start_date",
            name="ck_project_dates",
        ),
    )
