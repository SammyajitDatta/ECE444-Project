from datetime import UTC, date, datetime, time

from app.extensions import db
from app.models import Company, Job, JobApplication, User
from app.models.common import normalize_name, utcnow
from app.schemas.job_extras import JobExtras, Status, apply_job_extras
from flask import Blueprint, g, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required
from pydantic import AwareDatetime, TypeAdapter, ValidationError
from sqlalchemy.dialects.postgresql import insert
from werkzeug.exceptions import HTTPException, abort

tracking = Blueprint("tracking", __name__, url_prefix="/api")


@tracking.before_request
@jwt_required(locations=["headers"])
def authenticate():
    user = db.session.get(User, int(get_jwt_identity()))
    if not user or not user.is_active:
        abort(403, "Account unavailable")
    g.owner = user.id


@tracking.errorhandler(HTTPException)
def http_error(error):
    return jsonify(error=error.description), error.code


def required_text(field):
    value = request.form.get(field, "").strip()
    if not value or len(value) > 220 or "\0" in value:
        abort(400, f"{field} must contain 1 to 220 characters")
    return value


def application_json(application):
    job = application.job
    return dict(
        id=application.id,
        job_id=job.id,
        company=job.company_name_raw,
        position=job.title,
        description=job.description,
        **{key: getattr(job, key) for key in JobExtras.model_fields},
        status=application.status,
    )


@tracking.get("/companies/lookup")
def lookup_company():
    name = normalize_name(request.args.get("name", ""))
    return jsonify(
        name=db.session.scalar(
            db.select(Company.name).where(Company.normalized_name == name)
        )
    )


def resolve_company(company):
    normalized = normalize_name(company)
    if len(normalized) > 220:
        abort(400, "Company name is too long")
    db.session.execute(
        insert(Company)
        .values(name=company, normalized_name=normalized)
        .on_conflict_do_nothing(index_elements=[Company.normalized_name])
    )
    return Company.query.filter_by(normalized_name=normalized).one()


@tracking.post("/applications")
def create_application():
    status = request.form.get("status", "pending")
    try:
        TypeAdapter(Status).validate_python(status)
        timestamp = TypeAdapter(AwareDatetime)
        follow_up = request.form.get("follow_up_at")
        follow_up_at = timestamp.validate_python(follow_up) if follow_up else None
        applied = request.form.get("applied_at")
        applied_at = timestamp.validate_python(applied) if applied else None
    except ValidationError as error:
        abort(400, str(error))
    company, position = required_text("company"), required_text("position")
    matched = resolve_company(company)
    location = request.form.get("location", "").strip()
    if len(location) > 220:
        abort(400, "Location must be at most 220 characters")
    job = Job(
        user_id=g.owner,
        company_id=matched.id,
        company_name_raw=matched.name,
        title=position,
        location=location or None,
        description=request.form.get("description") or None,
        source_url=request.form.get("source_url") or None,
    )
    raw = {
        key: request.form[key] or None
        for key in JobExtras.model_fields
        if key in request.form
    }
    try:
        extras = JobExtras.model_validate(raw)
        applied = request.form.get("applied_date")
        applied_at = applied_at or (
            datetime.combine(date.fromisoformat(applied), time.min, UTC)
            if applied
            else utcnow()
            if status == "applied"
            else None
        )
    except (ValidationError, ValueError) as error:
        abort(400, str(error))
    apply_job_extras(job, extras.model_dump())
    db.session.add(job)
    db.session.flush()
    application = JobApplication(
        user_id=g.owner,
        job_id=job.id,
        status=status,
        applied_at=applied_at if status not in {"pending", "draft"} else None,
        follow_up_at=follow_up_at,
        notes=request.form.get("notes") or None,
    )
    db.session.add(application)
    db.session.commit()
    return jsonify(application_json(application)), 201


@tracking.get("/applications")
def applications():
    rows = JobApplication.query.filter_by(user_id=g.owner).order_by(
        JobApplication.id.desc()
    )
    return jsonify([application_json(row) for row in rows])
