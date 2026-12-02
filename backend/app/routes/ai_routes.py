from app.extensions import db
from app.models import User
from app.routes.application_routes import owned, payload
from app.routes.profile_routes import profile_bp
from app.routes.tracking_routes import tracking
from app.schemas.ai import (
    DraftEdit,
    GenerateResumeRequest,
    OutreachRequest,
    RecipientChange,
)
from app.services.ai_gateway import read_document
from app.services.ai_workflows import (
    build_resume,
    generate_resume,
    import_profile,
    parse_job,
)
from app.services.outreach import (
    edit_outreach,
    generate_outreach,
    refresh_recipient,
    template_outreach,
)
from app.services.public_posting import fetch_posting
from flask import abort, g, jsonify, request
from pydantic import ValidationError


def uploaded_document(*, include_pdf_links=False):
    request.max_content_length = 11 * 1024 * 1024
    return read_document(request.files.get("file"), include_pdf_links=include_pdf_links)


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
    document = uploaded_document(include_pdf_links=True)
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


@tracking.post("/applications/<int:app_id>/outreach/<kind>")
def application_outreach(app_id, kind):
    application = owned(app_id, lock=True)
    return jsonify(generate_outreach(application, kind, payload(OutreachRequest))), 201


@tracking.patch("/applications/<int:app_id>/outreach/<kind>")
def edit_application_outreach(app_id, kind):
    return jsonify(edit_outreach(owned(app_id, lock=True), kind, payload(DraftEdit)))


@tracking.post("/applications/<int:app_id>/outreach/<kind>/template")
def application_outreach_template(app_id, kind):
    return jsonify(template_outreach(owned(app_id, lock=True), kind, payload(OutreachRequest))), 201


@tracking.patch("/applications/<int:app_id>/outreach/<kind>/recipient")
def change_outreach_recipient(app_id, kind):
    return jsonify(refresh_recipient(owned(app_id, lock=True), kind, payload(RecipientChange)))
