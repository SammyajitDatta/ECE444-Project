from contextlib import contextmanager
from datetime import UTC, date, datetime, time
from io import BytesIO
from pathlib import PureWindowsPath

from flask import Blueprint, current_app, g, jsonify, request, send_file
from flask_jwt_extended import get_jwt_identity, jwt_required
from pydantic import AwareDatetime, TypeAdapter, ValidationError
from pypdf import PdfReader
from sqlalchemy.dialects.postgresql import insert
from werkzeug.exceptions import HTTPException, abort

from app.extensions import db
from app.models import (
    Company,
    Document,
    Interview,
    Job,
    JobApplication,
    JobDocument,
    User,
)
from app.models.common import normalize_name, utcnow
from app.models.resume import ApplicationResume, Resume, ResumeExport
from app.repos.storage_repository import get_storage_repository
from app.schemas.job_extras import JobExtras, Status, apply_job_extras

tracking = Blueprint("tracking", __name__, url_prefix="/api")
TYPES = ("resume", "cover_letter", "transcript")
MAX_PDF_BYTES = 20 * 1024 * 1024


@tracking.before_request
@jwt_required(locations=["headers"])
def authenticate():
    user = db.session.get(User, int(get_jwt_identity()))
    if not user or not user.is_active:
        abort(403, "Account unavailable")
    g.owner = user.id
    request.max_content_length = 3 * MAX_PDF_BYTES + 1024 * 1024


@tracking.errorhandler(HTTPException)
def http_error(error):
    return jsonify(error=error.description), error.code


def required_text(field):
    value = request.form.get(field, "").strip()
    if not value or len(value) > 220 or "\0" in value:
        abort(400, f"{field} must contain 1 to 220 characters")
    return value


def pdf_upload(field):
    files = request.files.getlist(field)
    if len(files) != 1:
        abort(400, f"Expected one PDF for {field}")
    upload = files[0]
    name = PureWindowsPath(upload.filename or "").name
    if not name.lower().endswith(".pdf") or len(name) > 255 or "\0" in name:
        abort(400, f"{field} requires a PDF filename of at most 255 characters")
    data = upload.read(MAX_PDF_BYTES + 1)
    if len(data) > MAX_PDF_BYTES:
        abort(413, f"{field} exceeds 20 MiB")
    if not data.startswith(b"%PDF-"):
        abort(400, f"{field} must contain a valid PDF")
    try:
        reader = PdfReader(BytesIO(data), strict=True)
        reader.trailer["/Root"]
    except Exception:  # noqa: BLE001 - malformed PDFs can fail in several parser backends
        abort(400, f"{field} must contain a readable PDF")
    return name, data


@contextmanager
def storage_transaction():
    storage = get_storage_repository()
    keys = []
    try:
        db.session.execute(
            db.select(User.id).where(User.id == g.owner).with_for_update()
        ).scalar_one()
        yield storage, keys
        db.session.commit()
    except Exception:
        db.session.rollback()
        for key in keys:
            try:
                storage.delete(key)
            except Exception:
                current_app.logger.exception(
                    "Could not remove uncommitted upload %s", key
                )
        raise


def save_document(kind, title, upload, storage, keys):
    filename, data = upload
    doc = Document(
        user_id=g.owner,
        document_type=kind,
        title=title,
        original_filename=filename,
        mime_type="application/pdf",
        file_size_bytes=len(data),
    )
    db.session.add(doc)
    db.session.flush()
    key = f"{kind}/{doc.id}"
    doc.file_url = "/" + key
    keys.append(key)
    storage.save(key, data)
    return doc


def document_json(doc):
    return {
        "id": doc.id,
        "title": doc.title,
        "document_type": doc.document_type,
        "original_filename": doc.original_filename,
        "file_url": doc.file_url,
        "source_resume_id": doc.export_record.resume_id if doc.export_record else None,
    }


@tracking.post("/documents")
def create_document():
    title = required_text("title")
    kind = request.form.get("document_type")
    if kind not in TYPES or set(request.files) != {"file"}:
        abort(400, "Provide document_type (resume, cover_letter, transcript) and file")
    upload = pdf_upload("file")
    with storage_transaction() as (storage, keys):
        doc = save_document(kind, title, upload, storage, keys)
    return jsonify(document_json(doc)), 201


@tracking.get("/documents")
def documents():
    docs = Document.query.filter_by(user_id=g.owner).order_by(Document.id.desc())
    if kind := request.args.get("type"):
        docs = docs.filter_by(document_type=kind)
    return jsonify([document_json(doc) for doc in docs])


@tracking.get("/documents/<int:document_id>/download")
def download(document_id):
    doc = Document.query.filter_by(id=document_id, user_id=g.owner).first()
    if not doc or not doc.file_url:
        abort(404, "Document unavailable")
    try:
        data = get_storage_repository().read(doc.file_url.lstrip("/"))
    except FileNotFoundError:
        abort(404, "Document unavailable")
    return send_file(
        BytesIO(data),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=doc.original_filename or f"{doc.id}.pdf",
    )


def unique_title(base):
    base = base[:220]
    names = set(
        db.session.scalars(
            db.select(Document.title).where(
                Document.user_id == g.owner,
                Document.title.startswith(base[:200], autoescape=True),
            )
        )
    )
    title = base
    number = 0
    while title in names:
        number += 1
        suffix = f"_{number}"
        title = base[: 220 - len(suffix)] + suffix
    return title


def attach_document(application, doc):
    # Replace the attachment in this slot while preserving every PDF in Documents.
    job = application.job
    for link in list(job.documents):
        if link.document.document_type == doc.document_type:
            if link.document_id == doc.id:
                return
            db.session.delete(link)
    db.session.add(
        JobDocument(
            user_id=g.owner, job_id=job.id, document_id=doc.id, display_name=doc.title
        )
    )
    if doc.document_type == "resume":
        application.resume_document_id = doc.id
    elif doc.document_type == "cover_letter":
        application.cover_letter_document_id = doc.id


def attach_selected(application):
    for kind in TYPES:
        field = kind + "_document_id"
        if field not in request.form:
            continue
        if kind in request.files:
            abort(400, "Choose either a saved document or a file for each slot.")
        doc = Document.query.filter_by(
            id=request.form.get(field, type=int), user_id=g.owner, document_type=kind
        ).first_or_404()
        attach_document(application, doc)


def remove_builder(key):
    resume = (
        Resume.query.filter_by(id=key, user_id=g.owner).with_for_update().first_or_404()
    )
    ApplicationResume.query.filter_by(resume_id=key).delete()
    ResumeExport.query.filter_by(resume_id=key).delete()
    db.session.delete(resume)


@tracking.delete("/documents/<int:document_id>")
def delete_document(document_id):
    backup = key = None
    storage = get_storage_repository()
    try:
        with storage_transaction():
            doc = Document.query.filter_by(
                id=document_id, user_id=g.owner
            ).first_or_404()
            # Clear the document FK only; composite owner keys must stay intact.
            for field in ("resume_document_id", "cover_letter_document_id"):
                JobApplication.query.filter_by(**{field: doc.id}).update({field: None})
            Interview.query.filter_by(transcript_document_id=doc.id).update(
                {"transcript_document_id": None}
            )
            JobDocument.query.filter_by(document_id=doc.id).delete()
            Resume.query.filter_by(document_id=doc.id).update(
                {"document_id": None, "exported_revision": None}
            )
            ResumeExport.query.filter_by(document_id=doc.id).delete()
            key = doc.file_url.lstrip("/") if doc.file_url else None
            Document.query.filter_by(id=doc.id).delete()
            if key:
                try:
                    backup = storage.read(key)
                except FileNotFoundError:
                    pass
                if backup is not None:
                    storage.delete(key)
    except Exception:
        if backup is not None:
            storage.save(key, backup)
        raise
    return "", 204


def application_json(application):
    job = application.job
    context = db.session.get(ApplicationResume, application.id)
    return dict(
        draft_resume_id=context.resume_id
        if context
        and application.status == "pending"
        and not application.resume_document_id
        else None,
        id=application.id,
        job_id=job.id,
        company=job.company_name_raw,
        position=job.title,
        description=job.description,
        **{key: getattr(job, key) for key in JobExtras.model_fields},
        status=application.status,
        documents=[document_json(link.document) for link in job.documents],
    )


@tracking.get("/companies/lookup")
def lookup_company():
    name = normalize_name(request.args.get("name", ""))
    return jsonify(
        name=db.session.scalar(
            db.select(Company.name).where(Company.normalized_name == name)
        )
    )


@tracking.patch("/documents/<int:document_id>")
def rename_document(document_id):
    title = required_text("title")
    with storage_transaction():
        doc = Document.query.filter_by(id=document_id, user_id=g.owner).first()
        if doc is None:
            abort(404, "Document unavailable")
        doc.title = title
        db.session.execute(
            db.update(JobDocument)
            .where(JobDocument.document_id == doc.id, JobDocument.user_id == g.owner)
            .values(display_name=title)
        )
    return jsonify(document_json(doc))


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
    if set(request.files).difference(TYPES):
        abort(400, "Supported file fields are resume, cover_letter and transcript")
    uploads = {kind: pdf_upload(kind) for kind in TYPES if kind in request.files}
    with storage_transaction() as (storage, keys):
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
        attach_selected(application)
        prefix = "_".join(f"{matched.name} {position}".split())
        for kind, upload in uploads.items():
            title = unique_title(f"{prefix[: 219 - len(kind)]}_{kind}")
            doc = save_document(kind, title, upload, storage, keys)
            db.session.add(
                JobDocument(
                    user_id=g.owner,
                    job_id=job.id,
                    document_id=doc.id,
                    display_name=title,
                )
            )
            if kind == "resume":
                application.resume_document_id = doc.id
            elif kind == "cover_letter":
                application.cover_letter_document_id = doc.id
    return jsonify(application_json(application)), 201


@tracking.get("/applications")
def applications():
    rows = JobApplication.query.filter_by(user_id=g.owner).order_by(
        JobApplication.id.desc()
    )
    return jsonify([application_json(row) for row in rows])
