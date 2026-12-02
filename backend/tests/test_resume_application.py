from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from flask import g
from werkzeug.exceptions import BadRequest, Conflict

from app.models import Job, JobApplication
from app.models.resume import Resume
from app.routes import application_routes as applications
from app.routes import resume_routes, tracking_routes
from app.schemas.job_extras import apply_job_extras


@pytest.fixture
def draft():
    return {"title": "My resume", "style": "academic", "bars": True, "photo": "",
            "name": "Sam", "headline": "", "contact": {}, "sections": []}


@pytest.mark.parametrize("status,document,allowed", [
    ("pending", None, True), ("applied", None, False), ("pending", "uploaded", False),
    ("pending", "own", True), ("pending", "different", False),
])
def test_only_pending_attachment_with_matching_source_can_be_replaced(status, document, allowed):
    doc = None if document is None else SimpleNamespace(
        export_record=None if document == "uploaded" else SimpleNamespace(resume_id=document))
    row = SimpleNamespace(status=status, resume_document=doc)
    assert resume_routes.can_attach(row, SimpleNamespace(id="own")) is allowed


@pytest.mark.parametrize("revision,title,expected", [(2, "Edited", 3), (1, "My resume", 2), (1, "Edited", None)])
def test_resume_save_handles_edit_retry_and_conflict(app, session, draft, revision, title, expected):
    key = uuid4()
    row = Resume(id=str(key), user_id=7, revision=2, draft=draft, title=draft["title"])
    session.query.return_value.filter_by.return_value.first.return_value = row
    with app.test_request_context(method="PUT", json={"revision": revision, "draft": draft | {"title": title}}):
        g.owner = 7
        if expected is None:
            with pytest.raises(Conflict):
                resume_routes.resume_draft(key)
            assert row.draft == draft
        else:
            assert resume_routes.resume_draft(key).json == {"revision": expected}
            assert row.title == title
    session.query.return_value.filter_by.assert_called_once_with(id=str(key), user_id=7)


def test_reexport_of_same_revision_reuses_existing_pdf(app, session, monkeypatch):
    row = Resume(id=str(uuid4()), revision=3, exported_revision=3, document_id=8)
    session.query.return_value.filter_by.return_value.with_for_update.return_value.first_or_404.return_value = row
    monkeypatch.setattr(resume_routes, "storage_transaction", lambda: nullcontext((Mock(), [])))
    monkeypatch.setattr(resume_routes, "pdf_upload", Mock(return_value=("sample.pdf", b"sample")))
    save = Mock()
    monkeypatch.setattr(resume_routes, "save_document", save)
    with app.test_request_context(method="POST", data={"revision": "3"}):
        g.owner = 7
        assert resume_routes.export_resume(row.id).json == {"document_id": 8}
    save.assert_not_called()


def test_salary_update_checks_existing_bound_before_mutation():
    job = Job(salary_min=20, salary_max=40, notes="original job notes")
    with pytest.raises(BadRequest):
        apply_job_extras(job, {"salary_min": 50})
    assert job.salary_min == 20
    apply_job_extras(job, {"salary_max": None, "salary_min": 50, "notes": "application only"})
    assert job.salary_min == 50 and job.salary_max is None
    assert job.notes == "original job notes"


@pytest.mark.parametrize("expected_id,delete_builder", [(8, False), (8, True), (9, True)])
def test_clear_resume_checks_current_attachment_before_removing_builder(
    app, session, monkeypatch, expected_id, delete_builder
):
    link = SimpleNamespace(document_id=8, document=SimpleNamespace(
        document_type="resume", export_record=SimpleNamespace(resume_id="builder")
    ))
    row = SimpleNamespace(id=4, resume_document_id=8, job=SimpleNamespace(documents=[link]))
    context = SimpleNamespace(resume_id="builder")
    session.get.return_value = context
    monkeypatch.setattr(applications, "owned", lambda *_: row)
    monkeypatch.setattr(applications, "storage_transaction", nullcontext)
    monkeypatch.setattr(applications, "detail", lambda item: {"resume_id": item.resume_document_id})
    remove = Mock()
    monkeypatch.setattr(applications, "remove_builder", remove)
    expected = {"document_id": expected_id, "builder_id": "builder", "delete_builder": delete_builder}
    with app.test_request_context(method="DELETE", json=expected):
        if expected_id != 8:
            with pytest.raises(Conflict):
                applications.clear_attachment(4, "resume")
            session.delete.assert_not_called()
            remove.assert_not_called()
            assert row.resume_document_id == 8
        else:
            assert applications.clear_attachment(4, "resume").json == {"resume_id": None}
            assert [call.args[0] for call in session.delete.call_args_list] == [link, context]
            if delete_builder:
                remove.assert_called_once_with("builder")
            else:
                remove.assert_not_called()


@pytest.mark.parametrize("status,expected_date", [("pending", None), ("applied", datetime(2026, 2, 3, tzinfo=UTC))])
def test_create_application_sets_applied_date_only_when_submitted(app, session, monkeypatch, status, expected_date):
    monkeypatch.setattr(tracking_routes, "resolve_company", lambda name: SimpleNamespace(id=2, name=name))
    monkeypatch.setattr(tracking_routes, "storage_transaction", lambda: nullcontext((None, [])))
    monkeypatch.setattr(tracking_routes, "application_json", lambda row: {"status": row.status})
    fields = {"company": "Lab", "position": "Engineer", "applied_date": "2026-02-03"}
    if status != "pending":
        fields["status"] = status
    with app.test_request_context(method="POST", data=fields):
        g.owner = 7
        response, code = tracking_routes.create_application()
    row = session.add.call_args.args[0]
    assert (code, response.json["status"], row.applied_at, row.user_id) == (201, status, expected_date, 7)


def test_unexported_draft_blocks_application_submission(app, session, monkeypatch):
    row = JobApplication(id=2, status="pending", job=Job(title="Engineer", company_name_raw="Lab"))
    monkeypatch.setattr(applications, "owned", lambda *_: row)
    monkeypatch.setattr(applications, "storage_transaction", lambda: nullcontext((None, [])))
    session.get.return_value = SimpleNamespace(resume_id="draft")
    with app.test_request_context(method="PATCH", json={"status": "applied"}), pytest.raises(Conflict, match="attach a PDF"):
        applications.application_detail(2)


def test_search_pages_are_scoped_filtered_and_paginated(app, monkeypatch):
    page = Mock(return_value=SimpleNamespace(items=[], page=2, pages=3, total=19))
    monkeypatch.setattr(applications.db, "paginate", page)
    with app.test_request_context("/?q=Lab&status=applied&from=2026-05-01&to=2026-05-31&page=2"):
        g.owner = 7
        assert applications.application_page().json == {"items": [], "page": 2, "pages": 3, "total": 19}
    statement = page.call_args.args[0].compile()
    args = statement.params.values()
    for value in (7, "Lab", "applied", datetime(2026, 5, 1, tzinfo=UTC), datetime(2026, 6, 1, tzinfo=UTC)):
        assert value in args
    assert page.call_args.kwargs["per_page"] == 9
