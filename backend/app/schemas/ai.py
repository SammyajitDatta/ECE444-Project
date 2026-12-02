from functools import reduce
from operator import or_
from typing import Annotated, Literal

from app.routes.profile_routes import SECTIONS
from app.schemas.job_extras import SalaryCurrency, SalaryPeriod
from app.schemas.profile import UserFields
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    create_model,
    field_validator,
    model_validator,
)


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


def import_values(section, contract):
    fields = {}
    for key, field in contract.model_fields.items():
        if key in {"email", "position"}:
            continue
        annotation = field.rebuild_annotation()
        if section == "custom_sections" and key == "content":
            annotation = str
        fields[key] = (annotation | None, ...)
    return create_model(contract.__name__ + "Import", __base__=Output, **fields)


def change_type(section, contract):
    return create_model(
        section.title() + "Change",
        __base__=Output,
        section=(Literal[section], ...),
        existing_id=(int | None, ...),
        values=(import_values(section, contract), ...),
    )


ProfileBasics = import_values("basics", UserFields)
ProfileChange = reduce(
    or_, (change_type(section, fields) for section, (_, fields, _) in SECTIONS.items())
)


class ProfileChanges(Output):
    basics: ProfileBasics
    changes: list[ProfileChange]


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
    skill_group_index: int | None = Field(default=None, ge=0, le=2)
    source_id: int
    include_description: bool = True
    bullets: list[RankedBullet]
    course_ids: list[int]
    importance: int = Field(ge=1, le=5)
    covers: list[str] = Field(default_factory=list)


class ResumeSelection(Output):
    summary: str | None
    skill_groups: list[Annotated[str, Field(min_length=1, max_length=64)]] = Field(default_factory=list, max_length=3)
    entries: list[SelectedEntry]


class OutreachRequest(Output):
    contact_id: str | None = Field(default=None, min_length=1, max_length=32)
    recipient: str | None = Field(default=None, min_length=1, max_length=120, pattern=r"^[^\x00-\x1f\x7f\u2028\u2029]+$")
    revision: str | None = None

    @model_validator(mode="after")
    def one_recipient(self):
        if bool(self.contact_id) == bool(self.recipient):
            raise ValueError("Choose a saved contact or enter one recipient name.")
        return self


class RecipientChange(OutreachRequest):
    revision: str


class DraftEdit(Output):
    revision: str
    subject: str = Field(min_length=1, max_length=49, pattern=r"^[^\r\n]+$")
    body: str = Field(min_length=1, max_length=12000)


class OutreachEmail(Output):
    subject: str
    body: str

    @field_validator("subject")
    @classmethod
    def short_subject(cls, value):
        if not value or len(value) >= 50 or len(value.splitlines()) != 1:
            raise ValueError("Expected a one-line subject under 50 characters")
        return value

    @field_validator("body")
    @classmethod
    def concise_body(cls, value):
        if not 1 <= len(value.split()) <= 115:
            raise ValueError("Expected a concise email body")
        return value
