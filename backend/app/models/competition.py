from sqlalchemy import CheckConstraint

from app.extensions import db
from app.models.common import TimestampMixin


class Competition(TimestampMixin, db.Model):
    __tablename__ = "competitions"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = db.Column(db.String(220))
    competition_type = db.Column(db.String(80))
    organizer = db.Column(db.String(220))
    team_name = db.Column(db.String(180))
    role = db.Column(db.String(160))
    placement = db.Column(db.String(100))
    start_date = db.Column(db.Date)
    end_date = db.Column(db.Date)
    location = db.Column(db.String(220))
    description = db.Column(db.Text)
    url = db.Column(db.Text)
    user = db.relationship("User", back_populates="competitions")
    award_links = db.relationship(
        "CompetitionAward", back_populates="competition", cascade="all, delete-orphan"
    )
    __table_args__ = (
        CheckConstraint(
            "start_date IS NULL OR end_date IS NULL OR end_date >= start_date",
            name="ck_competition_dates",
        ),
    )
