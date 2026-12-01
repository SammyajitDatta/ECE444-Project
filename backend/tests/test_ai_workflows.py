import io
import json
from unittest.mock import Mock
from uuid import uuid4

from app.adapters.openai_adapter import strict_schema
from app.schemas.ai import JobPosting, ProfileChanges
from pypdf import PdfWriter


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
    return dict.fromkeys(JobPosting.model_fields) | fields


def pdf():
    stream = io.BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(stream)
    return stream.getvalue()


def test_complete_workflows(api, monkeypatch):
    client, adapter, _ = api

    def extract(instructions, context, contract, document):
        assert "## Key responsibilities" in document["text"]
        assert "- Build APIs" in document["text"]
        return json.dumps(
            posting(
                company="Example",
                position="Engineer",
                description="## API team\nBuild **C#** services.",
                responsibilities="- Build APIs\n- Review designs",
                requirements_text="- Experience using Python.",
                preferred_qualifications="Experience with Linux is a plus.",
            )
        )

    monkeypatch.setattr(adapter, "generate", extract)
    parsed = upload(
        client,
        "/api/ai/job",
        "job.html",
        b"<h2>Key responsibilities</h2><ul><li>Build APIs</li><li>Review designs</li></ul>",
    )
    assert parsed.status_code == 200
    assert parsed.json["description"] == "API team\nBuild C# services."
    assert parsed.json["status"] == "pending"
    job = client.post(
        "/api/applications",
        data={k: v for k, v in parsed.json.items() if v is not None},
    )
    assert job.status_code == 201
    path = f"/api/applications/{job.json['id']}"
    detail = client.get(path).json
    for key in (
        "description",
        "responsibilities",
        "requirements_text",
        "preferred_qualifications",
        "benefits",
    ):
        assert detail[key] == parsed.json[key]
    assert detail["benefits"] is None
    edited = client.patch(
        path,
        json={
            "responsibilities": "- Design APIs\n- Test them",
            "preferred_qualifications": None,
        },
    )
    assert edited.json["requirements_text"] == detail["requirements_text"]
    assert edited.json["preferred_qualifications"] is None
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
        assert context["job"]["responsibilities"] == "- Design APIs\n- Test them"
        assert "required_skills" not in context["job"]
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


def test_resume_keeps_individual_course_selections_after_save(api, monkeypatch):
    client, adapter, _ = api
    school = client.post("/api/profile/educations", json={
        "institution": "Toronto", "courses": [{"name": "Algorithms"}, {"name": "Computer Networks"}],
    }).json
    course = next(c for c in school["courses"] if c["name"] == "Computer Networks")
    selection = {"include_summary": False, "entries": [{
        "section": "educations", "source_id": school["id"], "line_ids": [],
        "course_ids": [course["id"]], "include_description": False,
    }]}
    monkeypatch.setattr(adapter, "generate", lambda *args: json.dumps(selection))
    draft = client.post("/api/ai/resume", json={"style": "academic"}).json["draft"]
    education = draft["sections"][0]["entries"][0]
    assert education["courses"] == ["Computer Networks"]
    assert education["lines"] == []
    education["courses"].append("Digital Systems")
    draft["layoutVersion"] = 2
    path = f"/api/resumes/{uuid4()}"
    assert client.put(path, json={"revision": 0, "draft": draft}).status_code == 200
    assert client.get(path).json["draft"] == draft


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
