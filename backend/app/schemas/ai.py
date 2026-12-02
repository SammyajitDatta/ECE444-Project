from typing import Literal

from app.routes.profile_routes import SECTIONS
from app.schemas.job_extras import SalaryCurrency, SalaryPeriod
from pydantic import BaseModel, ConfigDict, Field


class Output(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class JobPosting(Output):
    company: str | None
    position: str | None
    location: str | None
    source_url: str | None
    description: str | None
    employment_type: str | None
    salary_min: float | None
    salary_max: float | None
    salary_currency: SalaryCurrency | None
    salary_period: SalaryPeriod | None
    responsibilities: str | None
    requirements_text: str | None
    preferred_qualifications: str | None
    benefits: str | None


class EntryCost(Output):
    header: float
    body: float
    bullets: list[float]
    education_details: float = 0


class TemplateBudget(Output):
    main: float
    sidebar: float
    main_width: float
    heading: float
    entries: dict[str, EntryCost]


class GenerateResumeRequest(Output):
    application_id: int | None = None
    style: Literal["academic", "engineering", "portrait"] = "academic"
    budget: TemplateBudget | None = None


class RankedBullet(Output):
    line_id: int
    importance: int = Field(ge=1, le=5)
    compact: str | None
    covers: list[str] = Field(default_factory=list)


class SelectedEntry(Output):
    section: Literal[tuple(SECTIONS)]
    skill_group: str | None = Field(default=None, max_length=64)
    source_id: int
    include_description: bool = True
    bullets: list[RankedBullet]
    course_ids: list[int]
    importance: int = Field(ge=1, le=5)
    covers: list[str] = Field(default_factory=list)


class ResumeSelection(Output):
    summary: str | None
    entries: list[SelectedEntry]
