import json
from datetime import UTC
from typing import Annotated
from urllib.parse import urlsplit

from app.extensions import db
from app.models import ApplicationStatusHistory, Job, JobApplication, JobDocument
from app.models.common import utcnow
from app.models.resume import ApplicationResume, Resume, ResumeExport
from app.routes.tracking_routes import (
    TYPES,
    application_json,
    attach_document,
    attach_selected,
    pdf_upload,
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

    @field_validator("source_url", check_fields=False)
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
    result["research"] = {
        topic: company_research.public_entry(entry, topic)
        for topic, entry in (row.research or {}).items() if topic in company_research.TOPICS
    }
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
    return jsonify(detail(row))


@tracking.delete("/applications/<int:app_id>")
def delete_application(app_id):
    backups = {}
    try:
        with storage_transaction() as (storage, _):
            row = owned(app_id, True)
            job = row.job
            context = db.session.get(ApplicationResume, row.id)
            if context:
                db.session.delete(context)
            db.session.delete(row)
            db.session.flush()
            if not JobApplication.query.filter_by(job_id=job.id).first():
                documents = [link.document for link in job.documents]
                db.session.delete(job)
                db.session.flush()
                for doc in documents:
                    if (JobDocument.query.filter_by(document_id=doc.id).first()
                        or ResumeExport.query.filter_by(document_id=doc.id).first()
                        or Resume.query.filter_by(document_id=doc.id).first()):
                        continue
                    key = doc.file_url.lstrip("/")
                    if storage.exists(key):
                        backups[key] = storage.read(key)
                        storage.delete(key)
                    db.session.delete(doc)
    except Exception:
        for key, data in backups.items():
            storage.save(key, data)
        raise
    return "", 204


@tracking.delete("/applications/<int:app_id>/attachments/resume")
def clear_resume(app_id):
    expected = request.get_json()
    if not isinstance(expected, dict) or not isinstance(expected.get("document_id"), int):
        abort(400, "Identify the resume to clear.")
    with storage_transaction():
        row = owned(app_id, True)
        link = next((item for item in row.job.documents if item.document.document_type == "resume"), None)
        if not link or link.document_id != expected["document_id"]:
            abort(409, "The attachment changed. Reload this application.")
        db.session.delete(link)
        context = db.session.get(ApplicationResume, row.id)
        if context:
            db.session.delete(context)
    return jsonify(detail(row))
