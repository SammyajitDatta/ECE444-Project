from app.extensions import db
from app.models.common import TimestampMixin


class User(TimestampMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.BigInteger, primary_key=True)

    # Account information
    email = db.Column(db.String(320), nullable=False, unique=True, index=True)
    email_verified_at = db.Column(db.DateTime(timezone=True))
    is_active = db.Column(db.Boolean, nullable=False, default=True)

    # Personal information
    first_name = db.Column(db.String(100))
    last_name = db.Column(db.String(100))
    headline = db.Column(db.String(250))
    summary = db.Column(db.Text)
    phone = db.Column(db.String(40))

    # Location
    city = db.Column(db.String(120))
    region = db.Column(db.String(120))
    country = db.Column(db.String(120))

    # Professional links
    linkedin_url = db.Column(db.Text)
    github_url = db.Column(db.Text)
    portfolio_url = db.Column(db.Text)
    website_url = db.Column(db.Text)

    # Authentication
    auth_identities = db.relationship(
        "AuthIdentity",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    auth_sessions = db.relationship(
        "AuthSession",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    # Job tracking
    jobs = db.relationship(
        "Job",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    applications = db.relationship(
        "JobApplication",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    documents = db.relationship(
        "Document",
        back_populates="user",
        cascade="all, delete-orphan",
    )
