from datetime import UTC
from unittest.mock import Mock

import pytest
from werkzeug.exceptions import BadRequest

from app.models import Interview, JobApplication
from app.routes import application_routes as routes


@pytest.fixture
def parent(monkeypatch):
    row = JobApplication(id=3)
    monkeypatch.setattr(routes, "owned", Mock(return_value=row))
    monkeypatch.setattr(routes, "detail", lambda row: {"id": row.id})
    return row


@pytest.mark.parametrize("start,expected", [(None, "pending"), ("2026-05-03T11:00:00-04:00", "scheduled")])
def test_interview_creation_normalizes_schedule_and_questions(app, session, parent, start, expected):
    fields = {"title": "Screen", "start_at": start, "location": " online ", "questions": [" Why here?? ", "?", ""]}
    with app.test_request_context(json=fields):
        _, status = routes.save_interview(parent.id)
    assert status == 201
    item = session.add.call_args.args[0]
    assert (item.application_id, item.status, item.location, item.questions) == (parent.id, expected, "Online", ["Why here"])
    if start:
        assert item.start_at.tzinfo == UTC and item.start_at.hour == 15


@pytest.mark.parametrize("extra", [{"end_at": "2026-04-30T12:00:00Z"}, {"meeting_url": "file:///meeting"},
                                   {"round_number": 0}, {"start_at": "2026-05-01T12:00:00"}])
def test_invalid_schedule_rejected_before_writing(app, session, parent, extra):
    with app.test_request_context(json={"title": "Screen", "start_at": "2026-05-01T12:00:00Z"} | extra), pytest.raises(BadRequest):
        routes.save_interview(parent.id)
    session.commit.assert_not_called()


@pytest.mark.parametrize("patch,expected", [({}, ["Why"]), ({"questions": []}, [])])
def test_edit_keeps_or_explicitly_clears_questions(app, session, parent, patch, expected):
    item = Interview(id=1, questions=["Why"])
    session.query.return_value.filter_by.return_value.first.return_value = item
    with app.test_request_context(json={"title": "Updated"} | patch):
        routes.save_interview(parent.id, 1)
    assert item.questions == expected
    session.query.return_value.filter_by.assert_called_once_with(id=1, application_id=parent.id)
