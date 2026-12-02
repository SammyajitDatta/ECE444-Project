import json
import re
from datetime import UTC
from typing import Annotated, Literal
from urllib.parse import urlsplit

from app.extensions import db
from app.models import (
    ApplicationStatusHistory,
    Document,
    Interview,
    Job,
    JobApplication,
    JobDocument,
)
from app.models.common import utcnow
from app.models.job_application import OutreachDraft
from app.models.resume import ApplicationResume, Resume, ResumeExport
from app.routes.tracking_routes import (
    TYPES,
    application_json,
    attach_document,
    attach_selected,
    pdf_upload,
    remove_builder,
    resolve_company,
    save_document,
    storage_transaction,
    tracking,
    unique_title,
)
from app.schemas.job_extras import JobExtras, Status, apply_job_extras
from app.services import company_research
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

    questions: list[str] = Field(default_factory=list)

    @field_validator("questions")
    @classmethod
    def normalize_questions(cls, questions):
        return [value for q in questions if (value := re.sub(r"[\s?？]+$", "", q.strip()))]

    @field_validator("location")
    @classmethod
    def normalize_location(cls, location):
        return "Online" if location and location.casefold() == "online" else location

    status: Literal[
        "pending", "scheduled", "completed", "cancelled", "rescheduled", "no_show"
    ] = "scheduled"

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
        interview_json(item, expanded=True) for item in row.interviews
    ]
    result["outreach"] = {
        draft.kind: draft.as_dict() for draft in db.session.scalars(
            db.select(OutreachDraft).where(OutreachDraft.application_id == row.id)
        )
    }
    result["research"] = {
        topic: company_research.public_entry(entry)
        for topic, entry in (row.research or {}).items() if topic in company_research.TOPICS
    }
    result["contacts"] = company_research.public_entry((row.research or {}).get("contacts", {}), "contacts")
    return result


class ResearchTarget(Fields):
    company: Name
    position: Name


@tracking.post("/applications/<int:app_id>/research/<topic>")
def research_topic(app_id, topic):
    target = payload(ResearchTarget)
    return jsonify(company_research.generate_topic(
        lambda: owned(app_id, lock=True), topic, target.company, target.position
    ))


def interview_json(item, expanded=False):
    keys = (
        "id",
        "title",
        "status",
        "start_at",
        "end_at",
        "location",
        "meeting_url",
        "round_number",
    )
    if expanded:
        keys += (
            "preparation_notes",
            "feedback",
            "interviewer_names",
            "interviewer_emails",
            "questions",
            "outcome",
            "meeting_id",
            "follow_up_at",
            "completed_at",
            "transcript_document_id",
        )
    result = {key: getattr(item, key) for key in keys}
    for key in ("start_at", "end_at", "follow_up_at", "completed_at"):
        if value := result.get(key):
            result[key] = (
                value if value.tzinfo else value.replace(tzinfo=UTC)
            ).isoformat()
    if not item.start_at:
        result["status"] = "pending"
    return result


@tracking.get("/interviews")
def all_interviews():
    query = (
        db.select(Interview, JobApplication.id, Job.company_name_raw, Job.title)
        .join(Interview.application)
        .join(JobApplication.job)
        .where(JobApplication.user_id == g.owner)
        .order_by(Interview.start_at.asc().nulls_last(), Interview.id)
    )
    return jsonify(
        [
            interview_json(item)
            | {"application_id": app_id, "company": company, "position": position}
            for item, app_id, company, position in db.session.execute(query)
        ]
    )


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
    if request.method == "GET":
        return jsonify(detail(owned(app_id)))
    if request.is_json:
        values = payload(ApplicationFields).model_dump(exclude_unset=True)
    else:
        try:
            values = ApplicationFields.model_validate(
                json.loads(request.form["fields"])
            ).model_dump(exclude_unset=True)
        except (KeyError, ValueError):
            abort(400, "Invalid application fields")
    if set(request.files).difference(TYPES):
        abort(400, "Unknown attachment type")
    uploads = {kind: pdf_upload(kind) for kind in request.files}
    with storage_transaction() as (storage, keys):
        row = owned(app_id, True)
        status = values.get("status")
        if status in {"draft", "pending"}:
            values["applied_at"] = None
        elif (
            status == "applied"
            and row.status == "pending"
            and "applied_at" not in values
        ):
            values["applied_at"] = utcnow()
        old_target = company_research.research_context(row.job)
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
        if old_target != company_research.research_context(row.job):
            company_research.invalidate(row)
        attach_selected(row)
        for kind, upload in uploads.items():
            title = unique_title(
                f"{row.job.company_name_raw}_{row.job.title}"[: 219 - len(kind)]
                + "_"
                + kind
            )
            attach_document(row, save_document(kind, title, upload, storage, keys))
        if (
            row.status not in {"pending", "draft"}
            and not row.resume_document_id
            and db.session.get(ApplicationResume, row.id)
        ):
            abort(
                409,
                "Complete the resume in the builder or attach a PDF before changing status.",
            )
    return jsonify(detail(row))


def document_in_use(key):
    references = (
        JobDocument.query.filter_by(document_id=key),
        JobApplication.query.filter(or_(JobApplication.resume_document_id == key,
                                       JobApplication.cover_letter_document_id == key)),
        Interview.query.filter_by(transcript_document_id=key),
        Resume.query.filter_by(document_id=key),
        ResumeExport.query.filter_by(document_id=key),
    )
    return any(db.session.query(query.exists()).scalar() for query in references)


@tracking.delete("/applications/<int:app_id>")
def delete_application(app_id):
    backups = {}
    try:
        with storage_transaction() as (storage, _):
            row = owned(app_id, True)
            job = row.job
            ids = {row.resume_document_id, row.cover_letter_document_id}
            ids.update(item.transcript_document_id for item in row.interviews)
            context = db.session.get(ApplicationResume, row.id)
            if context:
                ids.update(key for (key,) in db.session.query(ResumeExport.document_id)
                           .filter_by(resume_id=context.resume_id))
                remove_builder(context.resume_id)
            OutreachDraft.query.filter_by(application_id=row.id).delete()
            db.session.delete(row)
            db.session.flush()
            if not JobApplication.query.filter_by(job_id=job.id).first():
                ids.update(link.document_id for link in job.documents)
                db.session.delete(job)
                db.session.flush()
            for doc in Document.query.filter(Document.id.in_(ids), Document.user_id == g.owner):
                if document_in_use(doc.id):
                    continue
                if doc.file_url:
                    key = doc.file_url.lstrip("/")
                    try:
                        backups[key] = storage.read(key)
                    except FileNotFoundError:
                        pass
                    else:
                        storage.delete(key)
                db.session.delete(doc)
    except Exception:
        for key, data in backups.items():
            storage.save(key, data)
        raise
    return "", 204


@tracking.delete("/applications/<int:app_id>/attachments/<kind>")
def clear_attachment(app_id, kind):
    if kind not in TYPES:
        abort(404)
    expected = request.get_json()
    if (
        not isinstance(expected, dict)
        or "document_id" not in expected
        or "builder_id" not in expected
    ):
        abort(400, "Identify the attachment to clear.")
    with storage_transaction():
        row = owned(app_id, True)
        link = next(
            (item for item in row.job.documents if item.document.document_type == kind),
            None,
        )
        context = (
            db.session.get(ApplicationResume, row.id) if kind == "resume" else None
        )
        builder = None
        if link and link.document.export_record:
            builder = link.document.export_record.resume_id
        elif context and not link:
            builder = context.resume_id
        if (
            expected["document_id"] != (link.document_id if link else None)
            or expected["builder_id"] != builder
        ):
            abort(409, "The attachment changed. Reload this application.")
        if link:
            db.session.delete(link)
        if kind in {"resume", "cover_letter"}:
            setattr(row, kind + "_document_id", None)
        if context:
            db.session.delete(context)
            db.session.flush()
        if builder and expected.get("delete_builder") is True:
            remove_builder(builder)
    return jsonify(detail(row))


@tracking.post("/applications/<int:app_id>/interviews")
@tracking.put("/applications/<int:app_id>/interviews/<int:interview_id>")
def save_interview(app_id, interview_id=None):
    row = owned(app_id, True)
    data = payload(InterviewFields)
    if not data.start_at:
        data.status = "pending"
    if data.start_at and data.end_at and data.end_at < data.start_at:
        abort(400, "End time must follow start time")
    if interview_id is None:
        item = Interview(application_id=row.id)
        db.session.add(item)
    else:
        item = Interview.query.filter_by(
            id=interview_id, application_id=row.id
        ).first() or abort(404, "Interview unavailable")
    values = data.model_dump()
    if interview_id is not None and "questions" not in data.model_fields_set:
        values.pop("questions")
    for key, value in values.items():
        if value and key in {"start_at", "end_at"}:
            value = value.astimezone(UTC)
        setattr(item, key, value)
    db.session.commit()
    return jsonify(detail(row)), 201 if interview_id is None else 200
