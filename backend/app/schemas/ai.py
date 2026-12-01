from functools import reduce
from operator import or_
from typing import Literal

from app.routes.profile_routes import SECTIONS
from app.schemas.profile import UserFields
from pydantic import BaseModel, ConfigDict, create_model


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
    responsibilities: str | None
    requirements_text: str | None
    preferred_qualifications: str | None
    benefits: str | None


def change_type(section, contract):
    fields = {}
    for key, field in contract.model_fields.items():
        if key in {"email", "position"}:
            continue
        annotation = field.rebuild_annotation()
        if section == "custom_sections" and key == "content":
            annotation = str
        fields[key] = (annotation | None, ...)
    values = create_model(contract.__name__ + "Import", __base__=Output, **fields)
    return create_model(
        section.title() + "Change",
        __base__=Output,
        section=(Literal[section], ...),
        existing_id=(int | None, ...),
        values=(values, ...),
    )


variants = [change_type("basics", UserFields)]
variants.extend(
    change_type(section, fields) for section, (_, fields, _) in SECTIONS.items()
)


ProfileChange = reduce(or_, variants)


class ProfileChanges(Output):
    changes: list[ProfileChange]


class GenerateResumeRequest(Output):
    application_id: int | None = None
    style: Literal["academic", "engineering", "portrait"] = "academic"


class SelectedEntry(Output):
    section: Literal[tuple(SECTIONS)]
    source_id: int
    include_description: bool = True
    line_ids: list[int]
    course_ids: list[int]


class ResumeSelection(Output):
    include_summary: bool
    entries: list[SelectedEntry]
