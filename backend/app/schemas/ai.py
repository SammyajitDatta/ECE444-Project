from app.schemas.job_extras import SalaryCurrency, SalaryPeriod
from pydantic import BaseModel, ConfigDict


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
