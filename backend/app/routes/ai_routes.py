from app.routes.tracking_routes import tracking
from app.services.ai_gateway import read_document
from app.services.ai_workflows import parse_job
from app.services.public_posting import fetch_posting
from flask import abort, jsonify, request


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
