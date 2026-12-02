from uuid import UUID

from flask import abort, g, jsonify, request
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError

from app.extensions import db
from app.models import Document
from app.models.resume import ApplicationResume, Resume, ResumeExport
from app.routes.application_routes import owned
from app.routes.tracking_routes import (
    attach_document,
    pdf_upload,
    remove_builder,
    save_document,
    storage_transaction,
    tracking,
)
from app.schemas.resume import SaveResume


def can_attach(application, resume):
    if not application or application.status != "pending":
        return False
    doc = application.resume_document
    return not doc or bool(
        doc.export_record and doc.export_record.resume_id == resume.id
    )


@tracking.delete("/resumes/<uuid:key>")
def delete_resume(key):
    with storage_transaction():
        remove_builder(str(key))
    return "", 204


@tracking.get("/resumes")
def list_resumes():
    rows = Resume.query.filter_by(user_id=g.owner).order_by(Resume.updated_at.desc())
    return jsonify(
        [{"id": row.id, "title": row.title, "revision": row.revision} for row in rows]
    )


@tracking.route("/resumes/<uuid:key>", methods=["GET", "PUT"])
def resume_draft(key: UUID):
    row = Resume.query.filter_by(id=str(key), user_id=g.owner).first()
    if request.method == "GET":
        if not row:
            abort(404)
        if request.args.get("context") != "1":
            return jsonify(draft=row.draft, revision=row.revision)
        context = ApplicationResume.query.filter_by(resume_id=row.id).first()
        job = context.application if context else None
        return jsonify(
            draft=row.draft,
            revision=row.revision,
            application=(
                {
                    "id": job.id,
                    "position": job.job.title,
                    "company": job.job.company_name_raw,
                    "source_url": job.job.source_url,
                    "status": job.status,
                    "resume_document_id": job.resume_document_id,
                }
                if job
                else None
            ),
            document_id=row.document_id,
            can_attach=can_attach(job, row),
        )
    request.max_content_length = 4 * 1024 * 1024
    try:
        payload = SaveResume.model_validate(request.get_json())
    except ValidationError:
        abort(400, "Invalid resume content")
    if payload.application_id:
        application = owned(payload.application_id, True)
        context = db.session.get(ApplicationResume, application.id)
        if not context:
            if application.status != "pending" or row or application.resume_document_id:
                abort(409, "Open the current resume from the application.")
        elif context.resume_id != str(key):
            abort(
                409,
                "This application already has a resume. Reopen it from the application.",
            )
    draft = payload.draft.model_dump(exclude_unset=True)
    title = payload.draft.title.strip()
    if not title:
        abort(400, "Enter a resume name")
    if payload.revision != (row.revision if row else 0):
        if row and row.draft == draft:
            return jsonify(revision=row.revision)
        abort(409, "This resume changed in another editor. Reopen it before saving.")
    if not row:
        row = Resume(id=str(key), user_id=g.owner, revision=0)
        db.session.add(row)
    if row.draft != draft:
        row.title, row.draft = title, draft
        row.revision += 1
    try:
        db.session.flush()
        if payload.application_id and not context:
            db.session.add(
                ApplicationResume(application_id=application.id, resume_id=str(key))
            )
        db.session.commit()
    except (IntegrityError, StaleDataError):
        db.session.rollback()
        abort(409, "This draft has a newer revision.")
    return jsonify(revision=row.revision)


@tracking.post("/resumes/<uuid:key>/export")
def export_resume(key):
    upload = pdf_upload("file")
    with storage_transaction() as (storage, keys):
        application = None
        if "application_id" in request.form:
            application_id = request.form.get("application_id", type=int)
            if not application_id:
                abort(400, "Invalid application.")
            application = owned(application_id, True)
        row = (
            Resume.query.filter_by(id=str(key), user_id=g.owner)
            .with_for_update()
            .first_or_404()
        )
        if row.revision != request.form.get("revision", type=int):
            abort(409, "Save the current revision before exporting.")
        if application:
            context = db.session.get(ApplicationResume, application.id)
            if (
                not context
                or context.resume_id != row.id
                or not can_attach(application, row)
            ):
                abort(
                    409, "The application attachment changed. Reopen the application."
                )
        if row.exported_revision != row.revision or not row.document_id:
            doc = save_document("resume", row.title, upload, storage, keys)
            db.session.add(ResumeExport(document_id=doc.id, resume_id=row.id))
            row.document_id, row.exported_revision = doc.id, row.revision
        if application:
            attach_document(application, db.session.get(Document, row.document_id))
    return jsonify(document_id=row.document_id)
