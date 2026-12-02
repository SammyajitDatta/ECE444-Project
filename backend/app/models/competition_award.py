from app.extensions import db


class CompetitionAward(db.Model):
    __tablename__ = "competition_awards"
    competition_id = db.Column(
        db.BigInteger,
        db.ForeignKey("competitions.id", ondelete="CASCADE"),
        primary_key=True,
    )
    award_id = db.Column(
        db.BigInteger, db.ForeignKey("awards.id", ondelete="CASCADE"), primary_key=True
    )
    competition = db.relationship("Competition", back_populates="award_links")
    award = db.relationship("Award", back_populates="competition_links")
