from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from werkzeug.exceptions import Conflict

from app.models import Job
from app.services import company_research as research


@pytest.fixture
def row():
    return SimpleNamespace(job=Job(title="Engineer", company_name_raw="Lab", description="A" * 9000), research={})


def test_research_lease_and_cached_result(row, app, session):
    provider = Mock()
    def answer(task, context):
        assert len(context["description"]) == 8192
        assert research.public_entry(row.research["company"])["pending"]
        return {"text": "Makes devices", "citations": [{"url": "https://example.test"}]}
    provider.research.side_effect = answer
    app.extensions["ai_repository"] = provider
    with app.app_context():
        result = research.generate_topic(lambda: row, "company", "Lab", "Engineer")
        assert result["result"]["company"] == "Lab" and result["result"]["text"] == "Makes devices"
        assert not result["pending"] and not result["outdated"]
        with pytest.raises(Conflict):
            research.generate_topic(lambda: row, "company", "Lab", "Engineer")
    assert provider.research.call_count == 1
    research.invalidate(row)
    assert research.public_entry(row.research["company"])["outdated"]


@pytest.mark.parametrize("superseded", [False, True])
def test_failed_or_superseded_research_releases_only_its_own_lease(superseded, row, app, session):
    def answer(*args):
        if superseded:
            row.research = {"culture": {"token": "new-owner"}}
            return {"text": "Stale answer"}
        raise TimeoutError
    app.extensions["ai_repository"] = Mock(research=Mock(side_effect=answer))
    with app.app_context(), pytest.raises(Conflict if superseded else TimeoutError):
        research.generate_topic(lambda: row, "culture", "Lab", "Engineer")
    assert row.research["culture"] == ({"token": "new-owner"} if superseded else {})


def test_completed_contact_lookup_is_reused_even_when_empty(row, session):
    result = {"hiring": [], "general": []}
    row.research["contacts"] = {"version": research.RESEARCH_VERSION, "result": result}
    assert research.generate_topic(lambda: row, "contacts", "Lab", "Engineer")["result"] == result
    session.commit.assert_not_called()
