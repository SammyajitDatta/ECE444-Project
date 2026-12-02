from app.extensions import db
from app.models.common import TimestampMixin


class Award(TimestampMixin, db.Model):
    "Awards exist independently, and may optionally link to education/competitions."

    __tablename__ = "awards"
    id = db.Column(db.BigInteger, primary_key=True)
    user_id = db.Column(
        db.BigInteger,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = db.Column(db.String(220))
    award_type = db.Column(db.String(80))
    issuer = db.Column(db.String(220))
    date_received = db.Column(db.Date)
    description = db.Column(db.Text)
    url = db.Column(db.Text)
    user = db.relationship("User", back_populates="awards")
    education_links = db.relationship(
        "EducationAward", back_populates="award", cascade="all, delete-orphan"
    )
    competition_links = db.relationship(
        "CompetitionAward", back_populates="award", cascade="all, delete-orphan"
    )

    @property
    def education_ids(self):
        return [link.education_id for link in self.education_links]

    @property
    def competition_ids(self):
        return [link.competition_id for link in self.competition_links]
