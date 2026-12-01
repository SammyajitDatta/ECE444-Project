from uuid import UUID

from app.extensions import db
from app.models.resume import Resume
from app.routes.tracking_routes import (
    pdf_upload,
    save_document,
    storage_transaction,
    tracking,
)
from app.schemas.resume import SaveResume
from flask import abort, g, jsonify, request
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError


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
        return jsonify(draft=row.draft, revision=row.revision)
    request.max_content_length = 4 * 1024 * 1024
    try:
        payload = SaveResume.model_validate(request.get_json())
    except ValidationError:
        abort(400, "Invalid resume content")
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
        db.session.commit()
    except (IntegrityError, StaleDataError):
        db.session.rollback()
        abort(409, "This draft has a newer revision.")
    return jsonify(revision=row.revision)


@tracking.post("/resumes/<uuid:key>/export")
def export_resume(key):
    upload = pdf_upload("file")
    with storage_transaction() as (storage, keys):
        row = (
            Resume.query.filter_by(id=str(key), user_id=g.owner)
            .with_for_update()
            .first_or_404()
        )
        if row.revision != request.form.get("revision", type=int):
            abort(409, "Save the current revision before exporting.")
        if row.exported_revision != row.revision or not row.document_id:
            doc = save_document("resume", row.title, upload, storage, keys)
            row.document_id, row.exported_revision = doc.id, row.revision
    return jsonify(document_id=row.document_id)
