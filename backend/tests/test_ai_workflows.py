import io
import json
from unittest.mock import Mock

import pytest
from app.adapters.openai_adapter import strict_schema
from app.app import create_app
from app.extensions import db
from app.schemas.ai import JobPosting, ProfileChanges
from pypdf import PdfWriter
from sqlalchemy import BigInteger
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles


@compiles(BigInteger, "sqlite")
def sqlite_integer(*args, **kwargs):
    return "INTEGER"


@compiles(JSONB, "sqlite")
def sqlite_json(*args, **kwargs):
    return "JSON"


@pytest.fixture
def api(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("MODE", "local")
    monkeypatch.setenv("DATA_PATH", str(tmp_path))
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-key-which-is-over-32-bytes")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    app = create_app()
    app.testing = True
    with app.app_context():
        db.create_all()
    client = app.test_client()
    tokens = []
    for name in ["first", "second"]:
        response = client.post(
            "/api/auth/register",
            json={"email": f"{name}@example.com", "password": "example-password"},
        )
        assert response.status_code == 201
        tokens.append("Bearer " + response.json["access_token"])
    client.environ_base["HTTP_AUTHORIZATION"] = tokens[0]
    return client, app.extensions["ai_repository"], {"Authorization": tokens[1]}


def upload(client, path, filename="resume.txt", data=b"Sample details"):
    return client.post(path, data={"file": (io.BytesIO(data), filename)})


def change(section, existing_id=None, **values):
    definitions = strict_schema(ProfileChanges)["$defs"]
    ref = definitions[section.title() + "Change"]["properties"]["values"]["$ref"].split(
        "/"
    )[-1]
    return {
        "section": section,
        "existing_id": existing_id,
        "values": dict.fromkeys(definitions[ref]["properties"]) | values,
    }


def posting(**fields):
    return (
        dict.fromkeys(JobPosting.model_fields)
        | {"required_skills": [], "preferred_skills": [], "perks": []}
        | fields
    )


def pdf():
    stream = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(stream)
    return stream.getvalue()


def test_complete_workflows(api, monkeypatch):
    client, adapter, _ = api

    def extract(instructions, context, contract, document):
        assert "Build APIs" in document["text"]
        return json.dumps(
            posting(company="Example", position="Engineer", required_skills=["Python"])
        )

    monkeypatch.setattr(adapter, "generate", extract)
    parsed = upload(client, "/api/ai/job", "job.html", b"<p>Build APIs</p>")
    assert parsed.status_code == 200
    assert parsed.json["status"] == "pending"
    job = client.post(
        "/api/applications",
        data={k: v for k, v in parsed.json.items() if v is not None},
    )
    assert job.status_code == 201
    changes = [
        change("skills", name="Python"),
        change(
            "experiences",
            job_title="Developer",
            organization_name="Example",
            lines=[{"id": None, "content": "Built APIs"}],
        ),
    ]
    monkeypatch.setattr(
        adapter, "generate", lambda *args: json.dumps({"changes": changes})
    )
    imported = upload(client, "/api/profile/import")
    assert imported.status_code == 200
    experience = imported.json["profile"]["experiences"][0]

    def select(instructions, context, contract, document):
        assert context["job"]["title"] == "Engineer"
        return json.dumps(
            {
                "include_summary": False,
                "entries": [
                    {
                        "section": "experiences",
                        "source_id": experience["id"],
                        "line_ids": [experience["lines"][0]["id"]],
                        "course_ids": [],
                        "include_description": True,
                    }
                ],
            }
        )

    monkeypatch.setattr(adapter, "generate", select)
    preview = client.post(
        "/api/ai/resume", json={"application_id": job.json["id"], "style": "portrait"}
    )
    assert preview.status_code == 200
    assert client.get("/api/resumes").json == []
    saved = client.post(f"/api/applications/{job.json['id']}/generate-resume")
    assert saved.status_code == 201
    path = "/api/resumes/" + saved.json["id"]
    draft = client.get(path).json
    assert (
        draft["draft"]["sections"][0]["entries"][0]["lines"][0]["text"] == "Built APIs"
    )
    draft["draft"]["title"] = "Application resume"
    revision = client.put(path, json=draft).json["revision"]
    exported = client.post(
        path + "/export",
        data={"revision": str(revision), "file": (io.BytesIO(pdf()), "resume.pdf")},
    )
    assert exported.status_code == 200
    downloaded = client.get(f"/api/documents/{exported.json['document_id']}/download")
    assert downloaded.data.startswith(b"%PDF-")


def test_import_enriches_existing_education(api, monkeypatch):
    client, adapter, _ = api
    education = client.post(
        "/api/profile/educations",
        json={
            "institution": "University of Toronto",
            "degree": "BASc",
            "courses": [{"name": "Software Engineering", "code": "ECE444"}],
        },
    ).json
    addition = change(
        "educations",
        education["id"],
        degree="Different degree",
        grade="A",
        courses=[{"code": "ECE444", "name": "Software Engineering", "grade": "A+"}],
    )
    monkeypatch.setattr(
        adapter, "generate", lambda *args: json.dumps({"changes": [addition]})
    )
    result = upload(client, "/api/profile/import")
    assert result.status_code == 200
    (updated,) = result.json["profile"]["educations"]
    (course,) = updated["courses"]
    assert (updated["degree"], updated["grade"]) == ("BASc", "A")
    assert (course["id"], course["grade"]) == (education["courses"][0]["id"], "A+")
    assert upload(client, "/api/profile/import").json["changes"] == []


def test_profile_failure_is_atomic(api, monkeypatch):
    client, adapter, other = api
    foreign = client.post(
        "/api/profile/projects", json={"name": "Private"}, headers=other
    ).json
    changes = [
        change("skills", name="Python"),
        change("projects", foreign["id"], role="Lead"),
    ]
    monkeypatch.setattr(
        adapter, "generate", lambda *args: json.dumps({"changes": changes})
    )
    assert upload(client, "/api/profile/import").status_code == 422
    assert client.get("/api/profile").json["skills"] == []


def test_pending_application_and_resume_ownership(api):
    client, _, other = api
    created = client.post(
        "/api/applications", data={"company": "Example", "position": "Engineer"}
    )
    path = f"/api/applications/{created.json['id']}"
    assert client.get(path).json["applied_at"] is None
    assert client.get("/api/applications/page?status=pending").json["total"] == 1
    assert (
        client.post(
            "/api/ai/resume", json={"application_id": created.json["id"]}, headers=other
        ).status_code
        == 404
    )
    assert client.patch(path, json={"status": "applied"}).json["applied_at"]


def test_public_job_link(api, monkeypatch):
    from app.services import public_posting
    from urllib3.response import HTTPResponse

    client, adapter, _ = api
    calls = []
    monkeypatch.setattr(
        public_posting.socket,
        "getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))],
    )

    def open_page(pool, method, path, **kwargs):
        calls.append((pool.host, kwargs["headers"]["Host"], path))
        if path == "/start":
            return HTTPResponse(
                status=302,
                headers={"Location": "https://jobs.example.com/listing"},
                body=io.BytesIO(),
            )
        return HTTPResponse(
            status=200,
            headers={"Content-Type": "text/html"},
            body=io.BytesIO(b"<p>Public posting</p>"),
            preload_content=False,
        )

    monkeypatch.setattr(
        public_posting.urllib3.HTTPSConnectionPool, "urlopen", open_page
    )

    def extract(instructions, context, contract, document):
        assert document["text"] == "Public posting"
        return json.dumps(posting(position="Engineer"))

    monkeypatch.setattr(adapter, "generate", extract)
    result = client.post("/api/ai/job", json={"url": "https://example.com/start"})
    assert result.json["source_url"] == "https://jobs.example.com/listing"
    assert calls == [
        ("93.184.216.34", "example.com", "/start"),
        ("93.184.216.34", "jobs.example.com", "/listing"),
    ]


def test_adapter_and_inputs(api, monkeypatch):
    client, _, _ = api
    response = Mock(status_code=200)
    response.json.return_value = {
        "status": "completed",
        "output": [
            {"content": [{"type": "output_text", "text": json.dumps(posting())}]}
        ],
    }
    post = Mock(return_value=response)
    monkeypatch.setattr("app.adapters.openai_adapter.requests.post", post)
    assert upload(client, "/api/ai/job", "x.pdf", pdf()).status_code == 200
    payload = post.call_args.kwargs["json"]
    assert payload["store"] is False
    assert payload["text"]["format"]["strict"] is True
    assert payload["input"][0]["content"][1]["file_data"].startswith(
        "data:application/pdf;base64,"
    )
    assert upload(client, "/api/ai/job", "x.exe").status_code == 415
    assert upload(client, "/api/ai/job", "x.pdf", b"%PDF-invalid").status_code == 422
    assert post.call_count == 1
