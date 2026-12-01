import json
from unittest.mock import Mock

from sqlalchemy import select

from app.extensions import db
from app.models.job_application import OutreachDraft


def test_outreach_drafts(api, monkeypatch):
    client, adapter, other = api
    app = client.post(
        "/api/applications",
        data={
            "company": "Example",
            "position": "Developer",
            "description": "Build tools for designers.",
        },
    ).json
    path = f"/api/applications/{app['id']}"
    coffee = path + "/outreach/coffee_chat"
    job = path + "/outreach/job_outreach"
    model = Mock(
        return_value=json.dumps(
            {"subject": "Developer role", "body": "Could we discuss the work?"}
        )
    )
    monkeypatch.setattr(adapter, "generate", model)
    assert client.post(coffee, json={"recipient": "  "}).status_code == 400
    assert client.post(job, json={"recipient": "Lee"}, headers=other).status_code == 404
    model.assert_not_called()
    first = client.post(coffee, json={"recipient": " Lee "})
    assert first.status_code == 201 and first.json["body"].startswith("Hi Lee,")
    instructions, context, _, document = model.call_args.args
    assert (
        "coffee chat" in instructions
        and context["profile"]["email"] == "first@example.com"
    )
    assert (
        context["job"]["description"] == "Build tools for designers."
        and document is None
    )
    client.patch(path, json={"position": "Lead developer"})
    assert client.post(coffee, json={"recipient": "Another person"}).status_code == 409
    model.assert_called_once()
    model.return_value = '{"subject":"Incomplete","body":""}'
    assert client.post(job, json={"recipient": "Sam"}).status_code == 422
    assert "job_outreach" not in client.get(path).json["outreach"]
    model.return_value = (
        '{"subject":"Lead developer opening","body":"May I send you my resume?"}'
    )
    second = client.post(job, json={"recipient": "Sam"})
    assert second.status_code == 201
    assert client.get(path).json["outreach"] == {
        "coffee_chat": first.json,
        "job_outreach": second.json,
    }
    with client.application.app_context():
        assert len(db.session.scalars(select(OutreachDraft)).all()) == 2
