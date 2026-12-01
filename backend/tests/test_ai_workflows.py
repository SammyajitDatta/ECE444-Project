import io
import json
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest
from app.adapters.openai_adapter import strict_schema
from app.schemas.ai import JobPosting, ProfileChanges
from pypdf import PdfWriter


def upload(client, path, filename="resume.txt", data=b"Sample details", **form):
    return client.post(path, data={"file": (io.BytesIO(data), filename), **form})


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


def test_import_and_edit_salary(api, monkeypatch):
    client, adapter, _ = api
    monkeypatch.setattr(adapter, "generate", lambda *args: json.dumps(posting(company="AMD", position="Engineer")))
    parsed = upload(client, "/api/ai/job", "job.html", (
        b"<p><strong>Hiring Target Min:</strong> CAD $89,600.00/Yr.</p>"
        b"<p><strong>Hiring Target Max:</strong> CAD $134,400.00/Yr.</p>"
    )).json
    saved = client.post("/api/applications", data={k: v for k, v in parsed.items() if v is not None})
    assert saved.status_code == 201
    path = f"/api/applications/{saved.json['id']}"
    job = client.get(path).json
    assert (job["salary_min"], job["salary_max"], job["salary_currency"], job["salary_period"]) == (
        "89600.00", "134400.00", "CAD", "year"
    )
    for key, value in [("salary_currency", "AUD"), ("salary_period", "month")]:
        assert client.patch(path, json={key: value}).status_code == 400
    hourly = {"salary_min": "20.00", "salary_max": "20.00", "salary_currency": "EUR", "salary_period": "hour"}
    assert client.patch(path, json=hourly).status_code == 200
    edited = client.get(path).json
    assert {key: edited[key] for key in hourly} == hourly
    assert client.patch(path, json={"salary_currency": None}).json["salary_currency"] is None


def test_amd_feed_matches_requisition(monkeypatch):
    from app.services import public_posting

    link = "https://careers.amd.com/careers-home/jobs/97922"
    feed = {"job": {"data": {"req_id": "2026-97922", "custom_fields": {"hourly_pay": "USD $20/Hr."}}}}

    def page(url, accept, types):
        if url == link:
            return "<p>Software Engineer</p>", link
        assert url == "https://careers.amd.com/api/jobs/97922?lang=en-us"
        return json.dumps(feed), url

    monkeypatch.setattr(public_posting, "fetch_page", page)
    assert "USD $20/Hr." in public_posting.fetch_posting(link)[0]["text"]
    feed["job"]["data"]["req_id"] = "97923"
    assert public_posting.fetch_posting(link)[0]["text"] == "Software Engineer"


@pytest.mark.parametrize("source", ["embedded", "feed", "saved"])
def test_import_amd_hiring_target_over_zero_schema(api, monkeypatch, source):
    from app.services import public_posting

    client, adapter, _ = api
    url = "https://careers.amd.com/careers-home/jobs/97922"
    record = {"req_id": "97922", "tags2": ["CAD $78,400.00/Yr."], "tags3": ["CAD $112,000.00/Yr."],
              "tags5": ["CAD $89,600.00/Yr."], "tags6": ["CAD $134,400.00/Yr."]}
    schema = {"@type": "JobPosting", "title": "Engineer", "salaryCurrency": "USD",
              "baseSalary": {"currency": "USD", "value": {"value": 0, "minValue": 0, "maxValue": 0, "unitText": "YEAR"}}}
    html = '<script type="application/ld+json">' + json.dumps(schema) + '</script>'
    if source == "embedded":
        html += "<script> window.jobDescriptionConfig = " + json.dumps({"job": record}) + ";</script>"
    elif source == "saved":
        html += ('<li data-label="Hiring Target Min:"><span>CAD $89,600.00/Yr.</span></li>'
                 '<li data-label="Hiring Target Max:"><span>CAD $134,400.00/Yr.</span></li>')

    def page(link, accept, types):
        if link == url:
            return html, url
        assert source == "feed"
        return json.dumps({"job": {"data": record}}), link

    def extract(instructions, context, contract, document):
        assert "Engineer" in document["text"]
        assert "baseSalary" not in document["text"]
        assert "USD" not in document["text"]
        assert "$89,600.00/Yr." in document["text"]
        # Even a model that returns the old defaults cannot displace the labeled pay.
        return json.dumps(posting(salary_min=0, salary_max=0, salary_currency="USD", salary_period="year"))

    monkeypatch.setattr(public_posting, "fetch_page", page)
    monkeypatch.setattr(adapter, "generate", extract)
    response = (upload(client, "/api/ai/job", "job.html", html.encode()) if source == "saved"
                else client.post("/api/ai/job", json={"url": url}))
    assert response.status_code == 200
    result = response.json
    assert float(result["salary_min"]) == 89600
    assert float(result["salary_max"]) == 134400
    assert (result["salary_currency"], result["salary_period"]) == ("CAD", "year")


def test_nonzero_salary_schema_preserved():
    from app.services.ai_gateway import html_document

    job = {"@type": "JobPosting", "baseSalary": {"currency": "CAD", "value": {"minValue": 0, "maxValue": 25}}}
    html = '<script type="application/ld+json">' + json.dumps({"@graph": [job]}) + '</script>'
    assert json.loads(html_document(html)["text"])["@graph"] == [job]


def test_fixed_hourly_rate_recovers_units(api, monkeypatch):
    client, adapter, _ = api
    monkeypatch.setattr(adapter, "generate", lambda *args: json.dumps(posting(salary_min=20, salary_max=20)))
    for rate, currency in [("US$20.00/hr", "USD"), ("€20 per hour", "EUR"), ("$20/hour", None)]:
        parsed = upload(client, "/api/ai/job", "job.txt", f"Base pay: {rate}".encode()).json
        assert (parsed["salary_currency"], parsed["salary_period"]) == (currency, "hour")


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
        assert "email" not in context["profile"] and "summary" not in context["profile"]
        assert context["job"]["title"] == "Engineer"
        assert context["job"]["responsibilities"] == "- Design APIs\n- Test them"
        assert "required_skills" not in context["job"]
        return json.dumps(
            {
                "summary": None,
                "entries": [
                    {
                        "section": "experiences",
                        "source_id": experience["id"],
                        "bullets": [{"line_id": experience["lines"][0]["id"], "importance": 5,
                                     "compact": "Built 40 APIs", "covers": ["API development"]}],
                        "importance": 5,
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
    generated = preview.json["draft"]["sections"][0]["entries"][0]
    option = preview.json["priorities"][generated["id"]]["bullets"][generated["lines"][0]["id"]]
    assert option["compact"] is None and option["covers"] == ["API development"]
    assert preview.json["draft"]["contact"]["location"] == ""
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
    selection = {"summary": None, "entries": [{
        "section": "educations", "source_id": school["id"], "bullets": [], "importance": 4,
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


def test_master_resume_replaces_sections_and_preserves_heading(api, monkeypatch):
    client, adapter, other = api
    client.patch("/api/profile", json={"first_name": "Original", "headline": "Engineer",
                                      "summary": "My summary", "github_url": "https://github.com/example"})
    photo = (Path(__file__).parent / "fixtures/headshot.heic").read_bytes()
    assert upload(client, "/api/profile/headshot", "photo.heic", photo).status_code == 200
    education = client.post("/api/profile/educations", json={
        "institution": "Old school", "courses": [{"name": "Old course"}],
    }).json
    for section, fields in {
        "awards": {"title": "Scholarship", "education_ids": [education["id"]]},
        "skills": {"name": "Python", "notes": "Old notes"},
        "projects": {"name": "Old project", "lines": [{"content": "Old bullet"}]},
        "experiences": {"organization_name": "Old employer"},
        "certifications": {"name": "Old credential"}, "publications": {"title": "Old paper"},
        "competitions": {"name": "Old event"}, "extracurriculars": {"name": "Old club"},
        "languages": {"name": "German"}, "links": {"url": "https://example.com"},
        "custom_sections": {"title": "Old section"},
    }.items():
        assert client.post("/api/profile/" + section, json=fields).status_code == 201
    client.post("/api/profile/skills", json={"name": "Python"}, headers=other)
    before = client.get("/api/profile").json
    changes = [change("basics", first_name="Different"), change("skills", name="Python", proficiency=4)]
    monkeypatch.setattr(adapter, "generate", lambda *args: json.dumps({"changes": changes}))
    result = upload(client, "/api/profile/import", mode="replace")
    assert result.status_code == 200, result.json
    after = client.get("/api/profile").json
    assert after == result.json["profile"]
    for key, value in before.items():
        if key == "skills":
            (skill,) = after[key]
            assert (skill["name"], skill["proficiency"], skill["notes"]) == ("Python", 4, None)
        elif isinstance(value, list):
            assert after[key] == []
        else:
            assert after[key] == value
    assert client.get("/api/profile/headshot").status_code == 200
    assert client.get("/api/profile", headers=other).json["skills"][0]["name"] == "Python"


def test_failed_master_resume_preserves_original_sections(api, monkeypatch):
    client, adapter, _ = api
    client.post("/api/profile/projects", json={"name": "Keep me", "lines": [{"content": "Original"}]})
    before = client.get("/api/profile").json
    for changes in ([], [change("skills", name="Python"), change("projects", role="Missing name")]):
        monkeypatch.setattr(adapter, "generate", lambda *args: json.dumps({"changes": changes}))
        assert upload(client, "/api/profile/import", mode="replace").status_code == 422
        assert client.get("/api/profile").json == before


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
