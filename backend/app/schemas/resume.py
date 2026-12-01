from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field


class ResumeFields(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Bullet(ResumeFields):
    id: str
    text: str
    enabled: bool


class Entry(ResumeFields):
    id: str
    sourceId: int | None = None
    title: str
    subtitle: str
    dates: str
    location: str
    url: str
    repositoryUrl: str = ""
    body: str
    rating: Annotated[int, Field(ge=1, le=5)] | Literal[""]
    lines: list[Bullet]
    courses: list[str] = Field(default_factory=list)
    gpa: str | None = None


class SkillGroup(ResumeFields):
    id: str
    name: str
    skills: list[Entry]


class Section(ResumeFields):
    groups: list[SkillGroup] | None = None
    id: str
    kind: Literal[
        "summary",
        "skills",
        "experiences",
        "educations",
        "projects",
        "certifications",
        "awards",
        "publications",
        "extracurriculars",
        "competitions",
        "languages",
        "links",
        "custom_sections",
    ]
    label: str
    enabled: bool
    entries: list[Entry]


class ResumeDraft(ResumeFields):
    layoutVersion: Literal[2, 3, 4, 5] | None = None
    generatedFor: Literal["academic", "engineering", "portrait", "unverified"] | None = None
    showLocation: bool = False
    includeHeadshot: bool = True
    headshotKey: str | None = None
    title: Annotated[str, Field(min_length=1, max_length=180)]
    style: Literal["academic", "portrait", "engineering"]
    bars: bool
    contactLabels: bool = True
    showContact: bool = True
    photo: Annotated[
        str, Field(pattern="^(?:$|data:image/png;base64,[a-zA-Z0-9+/]+=*$)")
    ]
    name: str
    headline: str
    contact: dict[str, str]
    sections: list[Section]


class SaveResume(ResumeFields):
    revision: Annotated[int, Field(ge=0)]
    draft: ResumeDraft
    application_id: Annotated[int, Field(gt=0)] | None = None
