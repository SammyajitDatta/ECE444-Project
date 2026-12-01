from datetime import UTC
from typing import Annotated, Literal
from urllib.parse import urlsplit

from app.extensions import db
from app.models import ApplicationStatusHistory, Interview, Job, JobApplication
from app.models.common import utcnow
from app.routes.tracking_routes import application_json, resolve_company, tracking
from app.schemas.job_extras import JobExtras, apply_job_extras
from flask import abort, g, jsonify, request
from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
)
from sqlalchemy import or_
from sqlalchemy.orm import joinedload

Status = Literal[
    "pending",
    "draft",
    "applied",
    "screening",
    "interviewing",
    "assessment",
    "offer",
    "accepted",
    "rejected",
    "withdrawn",
    "closed",
]
Name = Annotated[str, Field(min_length=1, max_length=220)]


class Fields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("meeting_url", "source_url", check_fields=False)
    @classmethod
    def web_url(cls, value):
        if value and (
            urlsplit(value).scheme not in {"http", "https"}
            or not urlsplit(value).hostname
        ):
            raise ValueError("Enter an HTTP or HTTPS URL")
        return value


class ApplicationFields(Fields, JobExtras):
    company: Name = None

    position: Name = None

    status: Status = None

    location: Annotated[str, Field(max_length=220)] | None = None

    source_url: str | None = None

    description: str | None = None

    notes: str | None = None

    applied_at: AwareDatetime | None = None

    follow_up_at: AwareDatetime | None = None


class InterviewFields(Fields):
    title: Name

    round_number: Annotated[int, Field(ge=1, le=2147483647)] | None = None

    interview_type: Annotated[str, Field(max_length=60)] | None = None

    status: Literal["scheduled", "completed", "cancelled", "rescheduled", "no_show"] = (
        "scheduled"
    )

    start_at: AwareDatetime | None = None

    end_at: AwareDatetime | None = None

    meeting_url: str | None = None

    location: Annotated[str, Field(max_length=250)] | None = None

    preparation_notes: str | None = None

    feedback: str | None = None


def payload(schema):
    try:
        return schema.model_validate(request.get_json())
    except ValidationError as error:
        issue = error.errors()[0]
        abort(400, ".".join(map(str, issue["loc"])) + " " + issue["msg"])


def owned(app_id, lock=False):
    query = db.select(JobApplication).where(
        JobApplication.id == app_id, JobApplication.user_id == g.owner
    )
    return db.session.scalar(query.with_for_update() if lock else query) or abort(
        404, "Application unavailable"
    )


def iso(value):
    return value.isoformat() if value else None


def summary(row):
    return {
        "id": row.id,
        "company": row.job.company_name_raw,
        "position": row.job.title,
        "status": row.status,
        "applied_at": iso(row.applied_at),
    }


def detail(row):
    result = application_json(row) | summary(row)
    result.update(
        location=row.job.location,
        description=row.job.description,
        source_url=row.job.source_url,
        notes=row.notes,
        follow_up_at=iso(row.follow_up_at),
    )
    result["interviews"] = [
        {
            key: iso(getattr(item, key))
            if key in {"start_at", "end_at"}
            else getattr(item, key)
            for key in ("id", *InterviewFields.model_fields)
        }
        for item in row.interviews
    ]
    return result


@tracking.get("/applications/page")
def application_page():
    from datetime import date, datetime, time, timedelta

    query = (
        db.select(JobApplication)
        .join(JobApplication.job)
        .options(joinedload(JobApplication.job))
        .where(JobApplication.user_id == g.owner)
    )
    search = request.args.get("q", "").strip()
    if search:
        query = query.where(
            or_(
                Job.title.icontains(search, autoescape=True),
                Job.company_name_raw.icontains(search, autoescape=True),
            )
        )
    if status := request.args.get("status"):
        query = query.where(JobApplication.status == status)
    for field in ("from", "to"):
        if value := request.args.get(field):
            try:
                day = date.fromisoformat(value)
                if field == "to":
                    day += timedelta(days=1)
            except (ValueError, OverflowError):
                abort(400, "Invalid date filter")
            bound = datetime.combine(day, time.min, UTC)
            query = query.where(
                JobApplication.applied_at >= bound
                if field == "from"
                else JobApplication.applied_at < bound
            )
    page = db.paginate(
        query.order_by(JobApplication.id.desc()),
        page=request.args.get("page", 1, type=int),
        per_page=9,
        max_per_page=9,
        error_out=False,
    )
    return jsonify(
        items=[summary(row) for row in page.items],
        total=page.total,
        pages=page.pages,
        page=page.page,
    )


@tracking.route("/applications/<int:app_id>", methods=["GET", "PATCH"])
def application_detail(app_id):
    row = owned(app_id, request.method == "PATCH")
    if request.method == "PATCH":
        values = payload(ApplicationFields).model_dump(exclude_unset=True)
        status = values.get("status")
        if status in {"draft", "pending"}:
            values["applied_at"] = None
        elif (
            status == "applied"
            and row.status == "pending"
            and "applied_at" not in values
        ):
            values["applied_at"] = utcnow()
        apply_job_extras(row.job, values)
        for key, value in values.items():
            if key in JobExtras.model_fields:
                continue
            if key == "company":
                company = resolve_company(value)
                row.job.company_id, row.job.company_name_raw = company.id, company.name
            elif key == "position":
                row.job.title = value
            elif key in {"location", "source_url", "description"}:
                setattr(row.job, key, value)
            else:
                if key == "status" and row.status != value:
                    db.session.add(
                        ApplicationStatusHistory(
                            application_id=row.id,
                            old_status=row.status,
                            new_status=value,
                        )
                    )
                    row.last_status_at = utcnow()
                setattr(row, key, value)
        db.session.commit()
    return jsonify(detail(row))


@tracking.post("/applications/<int:app_id>/interviews")
@tracking.put("/applications/<int:app_id>/interviews/<int:interview_id>")
def save_interview(app_id, interview_id=None):
    row = owned(app_id, True)
    if row.status != "interviewing":
        abort(409, "Set the application to interviewing to edit interviews")
    data = payload(InterviewFields)
    if data.start_at and data.end_at and data.end_at < data.start_at:
        abort(400, "End time must follow start time")
    if interview_id is None:
        item = Interview(application_id=row.id)
        db.session.add(item)
    else:
        item = Interview.query.filter_by(
            id=interview_id, application_id=row.id
        ).first() or abort(404, "Interview unavailable")
    for key, value in data.model_dump().items():
        setattr(item, key, value)
    db.session.commit()
    return jsonify(detail(row)), 201 if interview_id is None else 200
