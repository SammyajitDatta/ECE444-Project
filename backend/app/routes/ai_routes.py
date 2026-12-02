from app.extensions import db
from app.models import User
from app.routes.profile_routes import profile_bp
from app.routes.tracking_routes import tracking
from app.schemas.ai import GenerateResumeRequest
from app.services.ai_gateway import read_document
from app.services.ai_workflows import (
    build_resume,
    generate_resume,
    import_profile,
    parse_job,
)
from app.services.public_posting import fetch_posting
from flask import abort, g, jsonify, request
from pydantic import ValidationError


def uploaded_document():
    request.max_content_length = 11 * 1024 * 1024
    return read_document(request.files.get("file"))


@tracking.post("/ai/job")
def parse_job_upload():
    if request.is_json:
        request.max_content_length = 16384
        payload = request.get_json()
        url = payload.get("url") if isinstance(payload, dict) else None
        if not isinstance(url, str) or not 0 < len(url) <= 8192:
            abort(400, "Enter a public job posting URL.")
        document, final_url = fetch_posting(url.strip())
        return jsonify(parse_job(document) | {"source_url": final_url})
    return jsonify(parse_job(uploaded_document()))


@profile_bp.post("/import")
def import_resume_upload():
    document = uploaded_document()
    mode = request.form.get("mode", "merge")
    if mode not in {"merge", "replace"}:
        abort(400, "Choose a valid profile import mode.")
    return jsonify(import_profile(g.user, document, replace=mode == "replace"))


@tracking.post("/ai/resume")
def resume_preview():
    try:
        options = GenerateResumeRequest.model_validate(request.get_json())
    except ValidationError:
        abort(400, "Invalid application or resume template.")
    draft, priorities = build_resume(
        db.session.get(User, g.owner), options.application_id, options.style, options.budget
    )
    return jsonify(draft=draft.model_dump(), priorities=priorities)


@tracking.post("/applications/<int:app_id>/generate-resume")
def tailored_resume(app_id):
    return jsonify(generate_resume(db.session.get(User, g.owner), app_id)), 201
