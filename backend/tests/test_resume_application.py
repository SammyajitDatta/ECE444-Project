from io import BytesIO
from uuid import uuid4

from pypdf import PdfWriter


def test_application_resume_lifecycle(api):
    client, _, other = api
    application_id = client.post(
        "/api/applications",
        data={
            "position": "Engineer",
            "company": "Example",
            "source_url": "https://example.org/job",
        },
    ).json["id"]
    application = f"/api/applications/{application_id}"
    key = str(uuid4())
    resume = "/api/resumes/" + key
    draft = {
        "title": "Engineer resume",
        "style": "academic",
        "bars": False,
        "photo": "",
        "name": "A",
        "headline": "",
        "contact": {},
        "sections": [],
    }
    save = {"revision": 0, "draft": draft, "application_id": application_id}
    assert client.put(resume, json=save, headers=other).status_code == 404
    assert client.put(resume, json=save).json["revision"] == 1
    assert client.get(application).json["draft_resume_id"] == key
    assert (
        client.get(resume + "?context=1").json["application"]["source_url"]
        == "https://example.org/job"
    )
    assert client.patch(application, json={"status": "applied"}).status_code == 409

    def export(revision, attach=True):
        file = BytesIO()
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        writer.write(file)
        file.seek(0)
        form = {"revision": revision, "file": (file, "resume.pdf")}
        if attach:
            form["application_id"] = application_id
        return client.post(resume + "/export", data=form)

    attached = export(1).json["document_id"]
    assert export(1).json["document_id"] == attached
    row = client.get(application).json
    assert row["draft_resume_id"] is None
    assert [doc["source_resume_id"] for doc in row["documents"]] == [key]
    save.update(revision=1, draft={**draft, "title": "Revised"})
    assert client.put(resume, json=save).json["revision"] == 2
    attached = export(2).json["document_id"]
    assert [doc["id"] for doc in client.get(application).json["documents"]] == [
        attached
    ]
    assert client.patch(application, json={"status": "applied"}).status_code == 200
    assert export(2).status_code == 409
    save.update(revision=2, draft={**draft, "title": "Later version"})
    assert client.put(resume, json=save).json["revision"] == 3
    assert export(3, attach=False).status_code == 200
    assert client.get(application).json["documents"][0]["id"] == attached
    docs = client.get("/api/documents").json
    assert len(docs) == 3
    assert all(doc["source_resume_id"] == key for doc in docs)

    # One export is also used by a second application.
    shared = client.post("/api/applications", data={
        "company": "Second", "position": "Engineer", "resume_document_id": attached,
    }).json["id"]
    assert client.delete(application, headers=other).status_code == 404
    assert client.delete(application).status_code == 204
    assert client.get(application).status_code == 404
    assert client.get(resume).status_code == 404
    assert client.get(f"/api/applications/{shared}").json["documents"][0]["id"] == attached
    assert [doc["id"] for doc in client.get("/api/documents").json] == [attached]
    assert client.get(f"/api/documents/{attached}/download").status_code == 200


def test_upload_can_replace_pending_draft_when_applying(api):
    client, _, _ = api
    app_id = client.post(
        "/api/applications", data={"position": "Analyst", "company": "Example"}
    ).json["id"]
    path = f"/api/applications/{app_id}"
    resume = "/api/resumes/" + str(uuid4())
    draft = {
        "title": "Draft",
        "style": "academic",
        "bars": True,
        "photo": "",
        "name": "",
        "headline": "",
        "contact": {},
        "sections": [],
    }
    assert (
        client.put(
            resume, json={"revision": 0, "application_id": app_id, "draft": draft}
        ).status_code
        == 200
    )
    form = {"fields": '{"status":"applied"}', "resume": (BytesIO(b"bad"), "bad.pdf")}
    assert client.patch(path, data=form).status_code == 400
    assert client.get(path).json["status"] == "pending"
    file = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(file)
    file.seek(0)
    result = client.patch(
        path, data={"fields": '{"status":"applied"}', "resume": (file, "uploaded.pdf")}
    )
    assert result.status_code == 200
    assert result.json["draft_resume_id"] is None
    assert result.json["documents"][0]["source_resume_id"] is None
    assert client.get(resume + "?context=1").json["can_attach"] is False


def test_create_at_each_application_status(api):
    client, _, _ = api
    for status in (
        "pending",
        "applied",
        "screening",
        "interviewing",
        "assessment",
        "offer",
        "accepted",
        "rejected",
        "withdrawn",
        "closed",
    ):
        result = client.post(
            "/api/applications",
            data={
                "position": "Developer",
                "company": "Example",
                "status": status,
                "applied_at": "2026-06-01T14:00:00Z",
                "follow_up_at": "2026-06-12T14:00:00Z",
                "notes": "Follow up by email",
                "salary_min": "90000",
                "salary_max": "110000",
            },
        )
        assert result.status_code == 201
        row = client.get(f"/api/applications/{result.json['id']}").json
        assert row["status"] == status
        assert bool(row["applied_at"]) == (status != "pending")
        assert row["follow_up_at"].startswith("2026-06-12T14:00")
        assert row["notes"] == "Follow up by email"
    assert (
        client.post("/api/applications", data={"status": "unknown"}).status_code == 400
    )


def test_reuse_clear_and_delete_attachments(api):
    client, _, other = api
    base = {"company": "Example", "position": "Engineer"}
    first = client.post("/api/applications", data=base).json["id"]
    path = f"/api/applications/{first}"
    draft = {
        "title": "Draft",
        "style": "academic",
        "bars": False,
        "photo": "",
        "name": "Test",
        "headline": "",
        "contact": {},
        "sections": [],
    }
    key = str(uuid4())
    resume = "/api/resumes/" + key
    assert (
        client.put(
            resume, json={"revision": 0, "draft": draft, "application_id": first}
        ).status_code
        == 200
    )
    file = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=612, height=792)
    writer.write(file)
    file.seek(0)
    doc_id = client.post(
        resume + "/export",
        data={"file": (file, "test.pdf"), "revision": "1", "application_id": first},
    ).json["document_id"]
    doc = f"/api/documents/{doc_id}"
    assert client.get("/api/documents?type=cover_letter").json == []
    assert client.get("/api/documents?type=resume").json[0]["id"] == doc_id
    assert client.delete(doc, headers=other).status_code == 404
    assert client.delete(resume, headers=other).status_code == 404
    assert (
        client.post(
            "/api/applications",
            data={**base, "resume_document_id": doc_id},
            headers=other,
        ).status_code
        == 404
    )
    assert (
        client.patch(
            path, data={"fields": "{}", "transcript_document_id": doc_id}
        ).status_code
        == 404
    )
    second = client.post(
        "/api/applications", data={**base, "resume_document_id": doc_id}
    ).json
    assert second["documents"][0]["id"] == doc_id
    clear = path + "/attachments/resume"
    assert (
        client.delete(clear, json={"document_id": None, "builder_id": key}).status_code
        == 409
    )
    result = client.delete(clear, json={"document_id": doc_id, "builder_id": key})
    assert result.json["documents"] == [] and result.json["draft_resume_id"] is None
    assert client.get(resume + "?context=1").json["application"] is None
    fresh = str(uuid4())
    assert (
        client.put(
            "/api/resumes/" + fresh,
            json={"revision": 0, "draft": draft, "application_id": first},
        ).status_code
        == 200
    )
    assert (
        client.delete(
            clear,
            json={"document_id": None, "builder_id": fresh, "delete_builder": True},
        ).status_code
        == 200
    )
    assert client.get("/api/resumes/" + fresh).status_code == 404
    assert (
        client.patch(path, data={"fields": "{}", "resume_document_id": doc_id}).json[
            "documents"
        ][0]["id"]
        == doc_id
    )
    assert client.delete(resume).status_code == 204
    assert client.get(path).json["documents"][0]["source_resume_id"] is None
    assert client.get(doc + "/download").status_code == 200
    assert client.delete(doc).status_code == 204
    assert client.get(doc + "/download").status_code == 404
    assert client.get(path).json["documents"] == []
    assert client.get(f"/api/applications/{second['id']}").json["documents"] == []
