from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, Field, JsonValue


class ProfileFields(BaseModel):
    model_config = ConfigDict(
        extra="forbid", from_attributes=True, str_strip_whitespace=True
    )


class ErrorResponse(BaseModel):
    error: str


class UserFields(ProfileFields):
    email: EmailStr
    first_name: Annotated[str, Field(max_length=100)] | None = None
    last_name: Annotated[str, Field(max_length=100)] | None = None
    headline: Annotated[str, Field(max_length=250)] | None = None
    summary: str | None = None
    phone: Annotated[str, Field(max_length=40)] | None = None
    city: Annotated[str, Field(max_length=120)] | None = None
    region: Annotated[str, Field(max_length=120)] | None = None
    country: Annotated[str, Field(max_length=120)] | None = None
    linkedin_url: str | None = None
    github_url: str | None = None
    portfolio_url: str | None = None
    website_url: str | None = None


class UserSkillFields(ProfileFields):
    name: Annotated[str, Field(min_length=1, max_length=160)]
    proficiency: Annotated[int, Field(ge=1, le=5, strict=True)] | None = None
    years_experience: (
        Annotated[Decimal, Field(ge=0, max_digits=4, decimal_places=1)] | None
    ) = None
    notes: str | None = None


class UserSkillResponse(UserSkillFields):
    id: int


class LineFields(ProfileFields):
    id: Annotated[int, Field(gt=0)] | None = None
    content: Annotated[str, Field(min_length=1)]


class CourseFields(ProfileFields):
    id: Annotated[int, Field(gt=0)] | None = None
    name: Annotated[str, Field(max_length=220)] | None = None
    code: Annotated[str, Field(max_length=60)] | None = None
    description: str | None = None
    credits: Annotated[Decimal, Field(ge=0, max_digits=6, decimal_places=2)] | None = (
        None
    )
    grade: Annotated[str, Field(max_length=40)] | None = None
    term: Annotated[str, Field(max_length=80)] | None = None
    year: int | None = None
    start_date: date | None = None
    end_date: date | None = None
    course_url: str | None = None
    is_relevant: bool | None = None


class ExperienceFields(ProfileFields):
    lines: list[LineFields] = Field(default_factory=list)
    experience_type: Annotated[str, Field(max_length=60)] | None = None
    organization_name: Annotated[str, Field(max_length=220)] | None = None
    job_title: Annotated[str, Field(max_length=220)] | None = None
    employment_type: Annotated[str, Field(max_length=60)] | None = None
    location: Annotated[str, Field(max_length=220)] | None = None
    work_arrangement: Annotated[str, Field(max_length=40)] | None = None
    start_date: date | None = None
    end_date: date | None = None
    is_current: bool | None = None
    description: str | None = None


class ExperienceResponse(ExperienceFields):
    id: int


class EducationFields(ProfileFields):
    courses: list[CourseFields] = Field(default_factory=list)
    program_name: Annotated[str, Field(max_length=220)] | None = None
    qualification_type: Annotated[str, Field(max_length=80)] | None = None
    institution: Annotated[str, Field(max_length=220)] | None = None
    degree: Annotated[str, Field(max_length=160)] | None = None
    field_of_study: Annotated[str, Field(max_length=160)] | None = None
    start_date: date | None = None
    end_date: date | None = None
    expected_graduation_date: date | None = None
    grade: Annotated[str, Field(max_length=60)] | None = None
    location: Annotated[str, Field(max_length=220)] | None = None
    description: str | None = None
    activities: str | None = None


class EducationResponse(EducationFields):
    id: int


class CertificationFields(ProfileFields):
    credential_type: Annotated[str, Field(max_length=50)] | None = None
    name: Annotated[str, Field(max_length=220)] | None = None
    issuing_organization: Annotated[str, Field(max_length=220)] | None = None
    credential_id: Annotated[str, Field(max_length=220)] | None = None
    credential_url: str | None = None
    issue_date: date | None = None
    expiry_date: date | None = None
    never_expires: bool | None = None
    description: str | None = None


class CertificationResponse(CertificationFields):
    id: int


class AwardFields(ProfileFields):
    education_ids: list[int] = Field(default_factory=list)
    competition_ids: list[int] = Field(default_factory=list)
    award_type: Annotated[str, Field(max_length=80)] | None = None
    title: Annotated[str, Field(max_length=220)] | None = None
    issuer: Annotated[str, Field(max_length=220)] | None = None
    date_received: date | None = None
    description: str | None = None
    url: str | None = None


class AwardResponse(AwardFields):
    id: int


class ProjectFields(ProfileFields):
    lines: list[LineFields] = Field(default_factory=list)
    name: Annotated[str, Field(max_length=220)] | None = None
    role: Annotated[str, Field(max_length=160)] | None = None
    description: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    project_url: str | None = None
    repository_url: str | None = None


class ProjectResponse(ProjectFields):
    id: int


class PublicationFields(ProfileFields):
    authors: list[str] = Field(default_factory=list)
    publication_type: Annotated[str, Field(max_length=80)] | None = None
    title: Annotated[str, Field(max_length=350)] | None = None
    publisher: Annotated[str, Field(max_length=220)] | None = None
    journal_or_venue: Annotated[str, Field(max_length=220)] | None = None
    published_at: date | None = None
    doi: Annotated[str, Field(max_length=180)] | None = None
    url: str | None = None
    abstract: str | None = None
    description: str | None = None


class PublicationResponse(PublicationFields):
    id: int


class ExtracurricularFields(ProfileFields):
    lines: list[LineFields] = Field(default_factory=list)
    activity_type: Annotated[str, Field(max_length=80)] | None = None
    name: Annotated[str, Field(max_length=220)] | None = None
    organization: Annotated[str, Field(max_length=220)] | None = None
    role: Annotated[str, Field(max_length=160)] | None = None
    location: Annotated[str, Field(max_length=220)] | None = None
    start_date: date | None = None
    end_date: date | None = None
    is_current: bool | None = None
    description: str | None = None
    url: str | None = None


class ExtracurricularResponse(ExtracurricularFields):
    id: int


class CompetitionFields(ProfileFields):
    competition_type: Annotated[str, Field(max_length=80)] | None = None
    name: Annotated[str, Field(max_length=220)] | None = None
    organizer: Annotated[str, Field(max_length=220)] | None = None
    team_name: Annotated[str, Field(max_length=180)] | None = None
    role: Annotated[str, Field(max_length=160)] | None = None
    placement: Annotated[str, Field(max_length=100)] | None = None
    start_date: date | None = None
    end_date: date | None = None
    location: Annotated[str, Field(max_length=220)] | None = None
    description: str | None = None
    url: str | None = None


class CompetitionResponse(CompetitionFields):
    id: int


class LanguageFields(ProfileFields):
    name: Annotated[str, Field(max_length=120)]
    proficiency: Annotated[str, Field(max_length=60)] | None = None
    notes: str | None = None


class LanguageResponse(LanguageFields):
    id: int


class UserLinkFields(ProfileFields):
    link_type: Annotated[str, Field(max_length=60)] | None = None
    title: Annotated[str, Field(max_length=180)] | None = None
    url: str
    position: int = 0


class UserLinkResponse(UserLinkFields):
    id: int


class CustomSectionFields(ProfileFields):
    content: JsonValue | None = None
    title: Annotated[str, Field(max_length=220)] | None = None
    position: int = 0


class CustomSectionResponse(CustomSectionFields):
    id: int


class ProfileResponse(UserFields):
    headshot_key: str | None = None
    id: int
    email: str
    skills: list[UserSkillResponse]
    experiences: list[ExperienceResponse]
    educations: list[EducationResponse]
    certifications: list[CertificationResponse]
    awards: list[AwardResponse]
    projects: list[ProjectResponse]
    publications: list[PublicationResponse]
    extracurriculars: list[ExtracurricularResponse]
    competitions: list[CompetitionResponse]
    languages: list[LanguageResponse]
    links: list[UserLinkResponse]
    custom_sections: list[CustomSectionResponse]
