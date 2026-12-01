import json
from copy import deepcopy
from threading import Event
from time import monotonic
from unittest.mock import Mock

import pytest

from app.extensions import db
from app.models.job_application import OutreachDraft
from app.services import outreach_contacts


def person(name, title):
    website = "https://example.com/team/" + name.lower()
    return dict(
        name=name,
        title=title,
        relevance="Listed on the team page.",
        source_url=website,
        website=website,
        email=None,
        email_source_url=None,
        linkedin=None,
    )


@pytest.mark.parametrize("kind", ["coffee_chat", "job_outreach"])
def test_contact_lookup_and_drafting(api, monkeypatch, kind):
    client, adapter, other = api
    target = {"company": "Example", "position": "Developer"}
    app = client.post(
        "/api/applications",
        data={**target, "description": "Build tools for designers."},
    ).json
    path = f"/api/applications/{app['id']}"
    lookup = path + "/research/contacts"
    coffee, job = path + "/outreach/coffee_chat", path + "/outreach/job_outreach"
    lead = person("Lee", "Engineering lead")
    lead.update(
        email="lee@example.com",
        email_source_url=lead["website"],
        linkedin="https://linkedin.com/in/lee",
    )
    peer = person("Pat", "Engineer")
    hiring = [lead] + [person(name, "Recruiter") for name in ("Ava", "Sky", "Taylor")]
    general = [
        dict(lead, title="Lead"),
        person("Uncited", "Engineer"),
        dict(
            peer, email="pat@example.com", email_source_url="https://invented.example"
        ),
        dict(person("Broken", "Engineer"), website="javascript:alert(1)"),
    ]
    consulted = [p["source_url"] for p in hiring + [peer, general[-1]]] + [
        lead["linkedin"]
    ]
    response = {
        "status": "completed",
        "output": [
            {
                "type": "web_search_call",
                "status": "completed",
                "action": {
                    "type": "search",
                    "sources": [{"url": url} for url in consulted],
                },
            },
            {
                "content": [
                    {
                        "type": "output_text",
                    }
                ]
            },
        ],
    }
    def respond(payload, timeout):
        assert timeout.total == 30
        people = hiring if "Look for recruiters" in payload["instructions"] else general
        reply = deepcopy(response)
        reply["output"][1]["content"][0]["text"] = json.dumps(
            dict(employer_verified=True, contacts=people)
        )
        return reply

    search = Mock(side_effect=respond)
    write = Mock(
        return_value=json.dumps(
            {"subject": "Developer role", "body": "Could we discuss the work?"}
        )
    )
    monkeypatch.setattr(adapter, "_respond", search)
    monkeypatch.setattr(adapter, "generate", write)
    assert client.post(lookup, json=target, headers=other).status_code == 404
    assert client.post(job, json={"recipient": " "}).status_code == 400
    entry = client.post(lookup, json=target).json
    assert entry == client.get(path).json["contacts"]
    assert json.loads(search.call_args.args[0]["input"]) == {
        **target,
        "description": "Build tools for designers.",
    }
    result = entry["result"]
    assert [p["name"] for p in result["hiring"]] == ["Lee", "Ava", "Sky"]
    assert [p["name"] for p in result["general"]] == ["Pat"]
    lead, peer = result["hiring"][0], result["general"][0]
    assert lead["email"] == "lee@example.com" and lead["linkedin"]
    assert peer["email"] is None
    assert client.post(job, json={"contact_id": peer["id"]}).status_code == 400
    assert (
        client.post(job, json={"contact_id": lead["id"]}, headers=other).status_code
        == 404
    )
    write.assert_not_called()
    chosen = path + "/outreach/" + kind
    original = peer if kind == "coffee_chat" else result["hiring"][1]
    first = client.post(chosen, json={"contact_id": original["id"]}).json
    assert first["body"].startswith(f"Hi {original['name']},")
    instructions, context, _, document = write.call_args.args
    assert ("coffee chat" if kind == "coffee_chat" else "follow-up") in instructions
    assert "recipient" not in context
    assert context["profile"]["email"] == "first@example.com" and document is None
    edits = {
        "subject": "Available next week?",
        "body": f"Hello {original['name']},\n\nWould Tuesday work?\n\nBest,\n{original['name']}",
        "revision": first["revision"],
    }
    edited = client.patch(chosen, json=edits).json
    assert edited["body"] == edits["body"] and edited["revision"] != first["revision"]
    assert client.patch(chosen, json=edits).status_code == 409
    change = {"contact_id": lead["id"], "revision": edited["revision"]}
    for endpoint in [coffee, job]:
        assert client.post(endpoint, json=change).status_code == 409
        assert client.post(endpoint, json={"contact_id": lead["id"]}).status_code == 409
    refresh = chosen + "/recipient"
    assert client.patch(refresh, json=change, headers=other).status_code == 404
    if kind == "job_outreach":
        assert client.patch(refresh, json={**change, "contact_id": peer["id"]}).status_code == 400
    updated = client.patch(refresh, json=change).json
    assert updated["recipient"] == "Lee" and updated["subject"] == edited["subject"]
    assert updated["body"] == edits["body"].replace(original["name"], "Lee", 1)
    assert client.patch(refresh, json=change).status_code == 409
    assert client.get(path).json["outreach"] == {kind: updated}
    alternate = job if kind == "coffee_chat" else coffee
    if alternate == job:
        assert client.post(alternate + "/template", json={"contact_id": peer["id"]}).status_code == 400
    template = client.post(alternate + "/template", json={"recipient": "Morgan"}).json
    assert template["body"].startswith("Hi Morgan,")
    assert ("attached my resume" if alternate == job else "coffee chat") in template["body"]
    assert client.post(alternate + "/template", json={"recipient": "Sam"}).status_code == 409
    assert client.get(path).json["outreach"][kind] == updated
    assert client.patch(alternate, json={**edits, "revision": template["revision"]}).status_code == 200
    assert client.patch(path, json={"position": "Designer"}).json["contacts"][
        "outdated"
    ]
    assert client.post(lookup, json={**target, "position": "Designer"}).json["outdated"]
    assert (
        client.patch(
            refresh, json={"contact_id": original["id"], "revision": updated["revision"]}
        ).status_code
        == 409
    )
    write.assert_called_once()
    assert search.call_count == 2


def test_empty_contacts_and_existing_draft(api, monkeypatch):
    client, adapter, _ = api
    target = {"company": "Example", "position": "Designer"}
    app = client.post("/api/applications", data=target).json
    path = f"/api/applications/{app['id']}"
    with client.application.app_context():
        db.session.add(
            OutreachDraft(
                application_id=app["id"],
                kind="coffee_chat",
                recipient="Legacy",
                subject="Coffee",
                body="Hi Legacy, can we chat?",
            )
        )
        db.session.commit()
    draft = client.get(path).json["outreach"]["coffee_chat"]
    assert (
        client.patch(
            path + "/outreach/coffee_chat",
            json={
                "subject": "Coffee?",
                "body": draft["body"],
                "revision": draft["revision"],
            },
        ).status_code
        == 200
    )
    search = Mock(
        return_value=(
            json.dumps(dict(employer_verified=True, contacts=[])),
            [],
        )
    )
    monkeypatch.setattr(adapter, "search_contacts", search)
    lookup = path + "/research/contacts"
    empty = client.post(lookup, json=target).json
    assert empty["result"]["hiring"] == empty["result"]["general"] == []
    assert client.post(lookup, json=target).json == empty
    assert search.call_count == 2  # One request per contact group, both from the first lookup.


@pytest.mark.parametrize("kind", ["job_outreach", "coffee_chat"])
def test_manual_recipient_without_search(api, monkeypatch, kind):
    client, adapter, _ = api
    app = client.post("/api/applications", data={"company": "Example", "position": "Designer"}).json
    path = f"/api/applications/{app['id']}/outreach/{kind}"
    write = Mock(return_value='{"subject":"Designer role","body":"Could we discuss the role?"}')
    monkeypatch.setattr(adapter, "generate", write)
    for invalid in [{}, {"recipient": " "}, {"recipient": "A\nB"}, {"recipient": "X" * 121},
                    {"contact_id": "abc", "recipient": "Sam"}]:
        assert client.post(path, json=invalid).status_code == 400
    draft = client.post(path, json={"recipient": "  Jo Lee  "}).json
    assert draft["body"].startswith("Hi Jo Lee,")
    updated = client.patch(path + "/recipient", json={"recipient": "Alex Li", "revision": draft["revision"]}).json
    assert updated["body"] == draft["body"].replace("Hi Jo Lee,", "Hi Alex Li,")
    assert client.post(path, json={"recipient": "Sam"}).status_code == 409
    write.assert_called_once()
    if kind == "job_outreach":
        assert "I've attached my resume" in write.call_args.args[0]


def test_slow_group_deadline_preserves_other_matches(api, monkeypatch):
    client, adapter, _ = api
    target = {"company": "Niche", "position": "Engineer"}
    app = client.post("/api/applications", data=target).json
    path = f"/api/applications/{app['id']}"
    release = Event()
    match = person("Sam", "Engineer")

    def lookup(task, context, schema, seconds):
        if "Look for recruiters" in task:
            release.wait(4)
        return json.dumps({"employer_verified": True, "contacts": [match]}), [match["website"]]

    monkeypatch.setattr(outreach_contacts, "SEARCH_SECONDS", 0.15)
    monkeypatch.setattr(adapter, "search_contacts", lookup)
    try:
        start = monotonic()
        entry = client.post(path + "/research/contacts", json=target).json
        assert monotonic() - start < 2
        assert entry["result"]["status"] == {"hiring": "timed_out", "general": "found"}
        assert entry["result"]["hiring"] == [] and entry["result"]["general"][0]["name"] == "Sam"
    finally:
        release.set()
    assert client.get(path).json["contacts"] == entry
