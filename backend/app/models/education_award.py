from app.extensions import db


class EducationAward(db.Model):
    __tablename__ = "education_awards"
    education_id = db.Column(
        db.BigInteger,
        db.ForeignKey("education.id", ondelete="CASCADE"),
        primary_key=True,
    )
    award_id = db.Column(
        db.BigInteger, db.ForeignKey("awards.id", ondelete="CASCADE"), primary_key=True
    )
    education = db.relationship("Education", back_populates="award_links")
    award = db.relationship("Award", back_populates="education_links")
