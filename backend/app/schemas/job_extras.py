from decimal import Decimal
from typing import Annotated

from flask import abort
from pydantic import BaseModel, ConfigDict, Field

Salary = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
ListEntry = Annotated[str, Field(min_length=1)]


class JobExtras(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    employment_type: Annotated[str, Field(max_length=60)] | None = None
    salary_min: Salary | None = None
    salary_max: Salary | None = None
    required_skills: list[ListEntry] = Field(default_factory=list)
    preferred_skills: list[ListEntry] = Field(default_factory=list)
    perks: list[ListEntry] = Field(default_factory=list)


def apply_job_extras(job, values):
    minimum = values.get("salary_min", job.salary_min)
    maximum = values.get("salary_max", job.salary_max)
    if minimum is not None and maximum is not None and minimum > maximum:
        abort(400, "Maximum salary must be at least the minimum salary")
    for key in JobExtras.model_fields.keys() & values.keys():
        setattr(job, key, values[key])
