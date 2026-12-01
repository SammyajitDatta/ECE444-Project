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

    headshot_key = db.Column(db.Text)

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

    # Skills and experience
    skills = db.relationship(
        "UserSkill",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    experiences = db.relationship(
        "Experience",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    # Education and qualifications
    educations = db.relationship(
        "Education",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    certifications = db.relationship(
        "Certification",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    awards = db.relationship(
        "Award",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    # Projects and publications
    projects = db.relationship(
        "Project",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    publications = db.relationship(
        "Publication",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    # Extracurricular activities
    extracurriculars = db.relationship(
        "Extracurricular",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    competitions = db.relationship(
        "Competition",
        back_populates="user",
        cascade="all, delete-orphan",
    )

    # Additional profile information
    languages = db.relationship(
        "Language",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    links = db.relationship(
        "UserLink",
        back_populates="user",
        cascade="all, delete-orphan",
    )
    custom_sections = db.relationship(
        "CustomSection",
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

    # Uploaded documents
    documents = db.relationship(
        "Document",
        back_populates="user",
        cascade="all, delete-orphan",
    )
