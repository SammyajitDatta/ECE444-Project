from io import BytesIO
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError
from flask import g
from pydantic import ValidationError
from werkzeug.datastructures import FileStorage, MultiDict
from werkzeug.exceptions import BadRequest, UnprocessableEntity

from app.models import Document, ProfileLine
from app.repos.s3_storage_repository import S3StorageRepository
from app.repos.storage_repository import LocalStorageRepository, validate_storage_key
from app.routes import profile_routes
from app.routes import tracking_routes as tracking
from app.schemas.profile import UserSkillFields


@pytest.mark.parametrize("key", ["../file", "/absolute", "resume//1", "resume/CON.txt", "C:\\private", "file."])
def test_storage_rejects_unsafe_paths(key):
    with pytest.raises(ValueError):
        validate_storage_key(key)


def test_local_storage_replacement_and_idempotent_cleanup(tmp_path):
    storage = LocalStorageRepository(tmp_path)
    key = "resume/1"
    assert storage.save(key, b"old") == key
    storage.save(key, b"new")
    assert storage.read(key) == b"new"
    storage.delete(key)
    storage.delete(key)
    assert not storage.exists(key)
    with pytest.raises(FileNotFoundError):
        storage.read(key)


def test_hosted_storage_closes_body_and_distinguishes_missing_from_denied(monkeypatch):
    client = Mock()
    monkeypatch.setattr("app.repos.s3_storage_repository.boto3.client", Mock(return_value=client))
    storage = S3StorageRepository("unit-bucket")
    body = BytesIO(b"sample")
    client.get_object.return_value = {"Body": body}
    assert storage.read("resume/1") == b"sample" and body.closed
    client.get_object.assert_called_once_with(Bucket="unit-bucket", Key="resume/1")
    client.head_object.side_effect = ClientError({"Error": {"Code": "404"}}, "HeadObject")
    assert not storage.exists("resume/1")
    client.head_object.side_effect = ClientError({"Error": {"Code": "AccessDenied"}}, "HeadObject")
    with pytest.raises(ClientError):
        storage.exists("resume/1")


@pytest.mark.parametrize("filename,valid", [("C:\\fakepath\\cv.PDF", True), ("cv.txt", False), ("cv.pdf", False)])
def test_pdf_upload_checks_name_and_content(monkeypatch, pdf_bytes, filename, valid):
    data = b"not a PDF" if filename == "cv.pdf" else pdf_bytes
    upload = FileStorage(BytesIO(data), filename=filename)
    monkeypatch.setattr(tracking, "request", Mock(files=MultiDict([("file", upload)])))
    if valid:
        assert tracking.pdf_upload("file") == ("cv.PDF", pdf_bytes)
    else:
        with pytest.raises(BadRequest):
            tracking.pdf_upload("file")


def test_failed_document_commit_removes_all_staged_uploads(app, session, monkeypatch):
    storage = Mock()
    monkeypatch.setattr(tracking, "get_storage_repository", lambda: storage)
    session.commit.side_effect = RuntimeError("commit failed")
    with app.app_context(), pytest.raises(RuntimeError):
        g.owner = 7
        with tracking.storage_transaction() as (_, keys):
            keys.extend(["resume/1", "transcript/2"])
    session.rollback.assert_called_once()
    assert [c.args for c in storage.delete.call_args_list] == [("resume/1",), ("transcript/2",)]


def test_unique_document_title_remains_within_database_limit(app, session):
    base = "x" * 220
    session.scalars.return_value = [base, base[:218] + "_1"]
    with app.app_context():
        g.owner = 7
        assert tracking.unique_title(base) == base[:218] + "_2"


@pytest.mark.parametrize("commit_fails", [True, False])
def test_deleting_document_restores_bytes_if_commit_fails(app, session, monkeypatch, commit_fails):
    document = Document(id=12, user_id=7, file_url="/resume/12")
    query = session.query.return_value.filter_by
    query.return_value.first_or_404.return_value = document
    storage = Mock()
    storage.read.return_value = b"original bytes"
    monkeypatch.setattr(tracking, "get_storage_repository", lambda: storage)

    with app.app_context():
        g.owner = 7
        if commit_fails:
            session.commit.side_effect = RuntimeError("commit failed")
            with pytest.raises(RuntimeError, match="commit failed"):
                tracking.delete_document(12)
            session.rollback.assert_called_once()
            storage.save.assert_called_once_with("resume/12", b"original bytes")
        else:
            assert tracking.delete_document(12) == ("", 204)
            storage.save.assert_not_called()
    query.assert_any_call(id=12, user_id=7)
    storage.delete.assert_called_once_with("resume/12")


def test_profile_lines_retain_ids_and_follow_new_order():
    keep = ProfileLine(id=1, content="old")
    children = [keep, ProfileLine(id=2, content="removed")]
    profile_routes.sync_children(children, [{"content": "new"}, {"id": 1, "content": "revised"}], ProfileLine)
    assert [(line.content, line.position) for line in children] == [("new", 0), ("revised", 1)]
    assert children[1] is keep


@pytest.mark.parametrize("ids", [[1, 1], [99]])
def test_profile_cannot_adopt_duplicate_or_foreign_child(ids):
    with pytest.raises(UnprocessableEntity):
        profile_routes.sync_children([ProfileLine(id=1)], [{"id": i, "content": "x"} for i in ids], ProfileLine)


@pytest.mark.parametrize("invalid", [0, 6, "3", True])
def test_proficiency_is_integer_one_through_five(invalid):
    with pytest.raises(ValidationError):
        UserSkillFields(name="Python", proficiency=invalid)
