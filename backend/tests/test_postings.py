import json
from base64 import b64decode
from io import BytesIO
from unittest.mock import Mock

import pytest
from werkzeug.datastructures import FileStorage
from werkzeug.exceptions import HTTPException

from app.adapters.openai_adapter import OpenAIAdapter, strict_schema
from app.schemas.ai import JobPosting, ProfileChanges
from app.services import ai_gateway, public_posting


def test_read_pdf_encodes_original_bytes(pdf_bytes):
    document = ai_gateway.read_document(FileStorage(BytesIO(pdf_bytes), "resume.PDF"))
    assert document["type"] == "input_file"
    assert b64decode(document["file_data"].split(",", 1)[1]) == pdf_bytes


@pytest.mark.parametrize("name,data,status", [
    ("notes.txt", b"   ", 422), ("notes.txt", b"\xff", 422),
    ("resume.pdf", b"%PDF-broken", 422), ("page.exe", b"plain", 415),
])
def test_unreadable_document_rejected(name, data, status):
    with pytest.raises(HTTPException) as err:
        ai_gateway.read_document(FileStorage(BytesIO(data), name))
    assert err.value.code == status


@pytest.mark.parametrize("maximum,keep", [(0, False), (25, True)])
def test_html_preserves_visible_text_and_removes_only_placeholder_pay(maximum, keep):
    job = {"@type": "JobPosting", "title": "Firmware", "baseSalary": {"value": {"minValue": 0, "maxValue": maximum}}}
    html = '<script type="application/ld+json">' + json.dumps({"@graph": [job]}) + '</script>'
    html += '<style>hidden</style><script>hidden()</script><h2>Requirements</h2><li>Build devices</li>'
    text = ai_gateway.html_document(html)["text"]
    assert ("baseSalary" in text) == keep
    assert "Firmware" in text and "hidden" not in text
    assert "## Requirements" in text and "- Build devices" in text


@pytest.mark.parametrize("source", ["embedded", "feed", "other_job"])
def test_public_posting_supplements_only_matching_requisition(monkeypatch, source):
    url = "https://careers.amd.com/careers-home/jobs/97922"
    record = {"req_id": "2026-97923" if source == "other_job" else "2026-97922",
              "tags5": ["CAD $80,000/Yr."], "tags6": ["CAD $90,000/Yr."]}
    html = "<p>Engineer</p>"
    if source == "embedded":
        html += "<script>window.jobDescriptionConfig = " + json.dumps({"job": record}) + ";</script>"
    pages = Mock(side_effect=[(html, url), (json.dumps({"job": {"data": record}}), "https://careers.amd.com/api/jobs/97922")])
    monkeypatch.setattr(public_posting, "fetch_page", pages)
    document, final = public_posting.fetch_posting(url)
    assert final == url and "Engineer" in document["text"]
    assert ("80,000" in document["text"]) == (source != "other_job")
    assert pages.call_count == (1 if source == "embedded" else 2)


def test_mixed_dns_answers_reject_posting_before_fetch(monkeypatch):
    answers = [(2, 1, 6, "", (ip, 443)) for ip in ["93.184.216.34", "127.0.0.1"]]
    monkeypatch.setattr(public_posting.socket, "getaddrinfo", Mock(return_value=answers))
    with pytest.raises(HTTPException) as error:
        public_posting.public_pool("https://jobs.example.test/opening")
    assert error.value.code == 422


def test_provider_contract_and_document_payload(monkeypatch):
    adapter = OpenAIAdapter(None, "unit-model")
    respond = Mock(return_value={"status": "completed", "output": [{"content": [{"type": "output_text", "text": "{}"}]}]})
    monkeypatch.setattr(adapter, "_respond", respond)
    document = {"type": "input_text", "text": "Engineer"}
    assert adapter.generate("extract", {"job": 1}, JobPosting, document) == "{}"
    payload = respond.call_args.args[0]
    assert payload["store"] is False and payload["text"]["format"]["strict"] is True
    assert payload["input"][0]["content"][-1] == document
    for schema in strict_schema(ProfileChanges)["$defs"].values():
        if schema.get("type") == "object":
            assert schema["additionalProperties"] is False
            assert set(schema["required"]) == set(schema["properties"])


def test_missing_key_and_invalid_ai_output(app):
    with pytest.raises(HTTPException) as missing:
        OpenAIAdapter(None, "unit-model").generate("extract", {}, JobPosting, None)
    assert missing.value.code == 503
    app.extensions["ai_repository"] = Mock(generate=Mock(return_value='{"unexpected": true}'))
    with app.app_context(), pytest.raises(HTTPException) as invalid:
        ai_gateway.generate("extract", {}, JobPosting)
    assert invalid.value.code == 422
