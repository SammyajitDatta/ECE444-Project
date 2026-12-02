from datetime import UTC, datetime

from pydantic import BaseModel, field_validator


class ApplicationItem(BaseModel):
    id: int
    position: str | None
    company: str | None
    status: str


class FollowUpItem(ApplicationItem):
    follow_up_at: datetime

    @field_validator("follow_up_at")
    @classmethod
    def utc_if_naive(cls, value):
        return value if value.tzinfo else value.replace(tzinfo=UTC)


class InterviewItem(BaseModel):
    id: int
    application_id: int
    title: str | None
    company: str | None
    position: str | None
    start_at: datetime

    @field_validator("start_at")
    @classmethod
    def utc_if_naive(cls, value):
        return value if value.tzinfo else value.replace(tzinfo=UTC)


class ExperienceItem(BaseModel):
    job_title: str | None
    organization_name: str | None
    is_current: bool | None


class Dashboard(BaseModel):
    applications_by_status: dict[str, int]
    recent_applications: list[ApplicationItem]
    upcoming_count: int
    upcoming_interviews: list[InterviewItem]
    follow_ups: list[FollowUpItem]
    skill_count: int
    skills: list[str]
    experience_count: int
    experiences: list[ExperienceItem]
