import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.models.job_application import OutreachDraft
from app.schemas.ai import OutreachRequest, RecipientChange
from app.services import outreach
from app.services import outreach_contacts as contacts
from app.services.company_research import RESEARCH_VERSION, generate_topic
from pydantic import ValidationError
from werkzeug.exceptions import BadRequest, Conflict, GatewayTimeout


@pytest.fixture
def application():
    return SimpleNamespace(id=4, user=SimpleNamespace(first_name="Sam", last_name="Li"),
        job=SimpleNamespace(title="Engineer", company_name_raw="Lab"), research={"contacts": {
            "version": RESEARCH_VERSION, "result": {"hiring": [{"id": "1", "name": "Lee"}],
            "general": [{"id": "2", "name": "Jo"}]}}})


def test_search_keeps_only_sourced_channels_and_unique_people():
    source = "https://example.test/team"
    person = {"name": " Jo Lee ", "title": "Engineer", "relevance": "Works on the product",
                  "source_url": source, "website": source, "email": "jo@example.test",
                  "email_source_url": "https://example.test/unvisited", "linkedin": "https://linkedin.com/in/jo"}
    rows = [person, dict(person, name="Jo Lee"), dict(person, name="Pat", source_url="https://unvisited.test")]
    reply = json.dumps({"employer_verified": True, "contacts": rows})
    provider = Mock(search_contacts=Mock(return_value=(reply, [source])))
    matches, status = contacts.search_group(provider, {"company": "Lab"}, "general")
    assert status == "found" and [p["name"] for p in matches] == ["Jo Lee"]
    assert matches[0]["website"] == source
    assert matches[0]["linkedin"] is None and matches[0]["email"] is None
    assert provider.search_contacts.call_args.args[-1] == 30


@pytest.mark.parametrize("timeout", [False, True])
def test_lookup_preserves_other_group_and_deduplicates(monkeypatch, timeout):
    def search(repo, context, group):
        if group == "general" and timeout:
            raise GatewayTimeout()
        return [{"name": "Jo Lee"}], "found"
    monkeypatch.setattr(contacts, "search_group", search)
    result = contacts.search_contacts(None, {})
    assert result["hiring_scope"] == contacts.HIRING_SCOPE
    assert result["hiring"] == [{"name": "Jo Lee"}] and result["general"] == []
    assert result["status"] == {"hiring": "found", "general": "timed_out" if timeout else "not_found"}


@pytest.mark.parametrize("options", [{}, {"recipient": "Sam", "contact_id": "1"}, {"recipient": "Jo\nLee"}])
def test_ambiguous_or_invalid_recipient_rejected(options):
    with pytest.raises(ValidationError):
        OutreachRequest(**options)


def test_contact_eligibility_depends_on_message_type(application):
    peer = OutreachRequest(contact_id="2")
    assert outreach.recipient_name(application, "coffee_chat", peer) == "Jo"
    with pytest.raises(BadRequest):
        outreach.recipient_name(application, "job_outreach", peer)
    application.research = {}
    assert outreach.recipient_name(application, "job_outreach", OutreachRequest(recipient="Mo")) == "Mo"
    with pytest.raises(Conflict):
        outreach.recipient_name(application, "coffee_chat", peer)


def test_cached_reviewers_move_to_coffee_chats_and_keep_their_contact_ids(application):
    lead = {"id": "lead", "name": "Morgan", "title": "Engineering Manager",
            "relevance": "Works with HR to interview candidates."}
    recruiter = {"id": "hr", "name": "Lee", "title": "Senior HR Business Partner"}
    peer = {"id": "peer", "name": "Jo", "title": "Engineer"}
    stored = {"hiring": [lead, recruiter], "general": [peer]}
    application.research["contacts"]["result"] = stored
    result = generate_topic(lambda: application, "contacts", "Lab", "Engineer")["result"]
    assert result["hiring"] == [recruiter] and result["general"] == [peer, lead]
    assert stored["hiring"] == [lead, recruiter]
    recipient = OutreachRequest(contact_id="lead")
    assert outreach.recipient_name(application, "coffee_chat", recipient) == "Morgan"
    with pytest.raises(BadRequest):
        outreach.recipient_name(application, "job_outreach", recipient)
    assert outreach.recipient_name(application, "job_outreach", OutreachRequest(contact_id="hr")) == "Lee"


def test_scoped_lookup_keeps_its_verified_recruiting_contacts(application):
    contact = {"id": "campus", "name": "Stevie", "title": "Campus Programs Lead"}
    application.research["contacts"]["result"] = {
        "hiring": [contact], "general": [], "hiring_scope": contacts.HIRING_SCOPE,
    }
    result = generate_topic(lambda: application, "contacts", "Lab", "Engineer")["result"]
    assert result["hiring"] == [contact] and result["general"] == []
    assert outreach.recipient_name(application, "job_outreach", OutreachRequest(contact_id="campus")) == "Stevie"


@pytest.mark.parametrize("kind", ["job_outreach", "coffee_chat"])
def test_second_message_type_uses_template_without_generation(kind, application, session):
    session.get.side_effect = [None, object()]
    result = outreach.template_outreach(application, kind, OutreachRequest(recipient="Jo"))
    assert result["body"].startswith("Hi Jo,") and result["body"].endswith("Best,\nSam Li")
    assert ("attached my resume" in result["body"]) == (kind == "job_outreach")
    assert ("15 minutes" in result["body"]) == (kind == "coffee_chat")


def test_stale_draft_and_recipient_changes_preserve_authored_text(application, session):
    draft = OutreachDraft(kind="job_outreach", recipient="Pat", subject="Engineer role",
                          body="Dear Pat,\n\nPat and I built this.\n\nBest,\nSam")
    session.get.return_value = draft
    with pytest.raises(Conflict):
        outreach.refresh_recipient(application, draft.kind, RecipientChange(recipient="Lee", revision="old"))
    change = RecipientChange(recipient="Lee", revision=draft.as_dict()["revision"])
    result = outreach.refresh_recipient(application, draft.kind, change)
    assert result["body"] == "Dear Lee,\n\nPat and I built this.\n\nBest,\nSam"
    assert result["revision"] != change.revision


def test_duplicate_ai_outreach_is_rejected_before_generation(application, session):
    session.scalar.return_value = "coffee_chat"
    with pytest.raises(Conflict):
        outreach.generate_outreach(application, "job_outreach", OutreachRequest(recipient="Jo"))
    session.add.assert_not_called()
