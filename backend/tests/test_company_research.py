from app.extensions import db
from app.models import JobApplication


def test_research_lifecycle(api, monkeypatch):
    client, repository, other = api
    created = client.post(
        "/api/applications", data={"company": "Example", "position": "Developer"}
    )
    path = "/api/applications/" + str(created.json["id"])
    topic = path + "/research/company"
    target = {"company": "Example", "position": "Developer"}
    calls = []

    def respond(payload):
        calls.append(payload)
        assert payload["tools"][0]["type"] == "web_search"
        assert payload["tool_choice"] == "required"
        assert client.post(topic, json=target).status_code == 409
        return {
            "status": "completed",
            "output": [
                {"type": "web_search_call", "status": "completed"},
                {
                    "type": "message",
                    "content": [
                        {
                            "type": "output_text",
                            "text": "Makes tools [1]",
                            "annotations": [
                                {
                                    "type": "url_citation",
                                    "url": "https://example.com",
                                    "title": "About",
                                    "start_index": 12,
                                    "end_index": 15,
                                }
                            ],
                        }
                    ],
                },
            ],
        }

    monkeypatch.setattr(repository, "_respond", respond)
    assert client.post(topic, headers=other, json=target).status_code == 404
    assert client.post(topic, json={**target, "position": " "}).status_code == 400
    assert (
        client.post(topic, json=target).json["result"]["citations"][0]["title"]
        == "About"
    )
    assert (
        client.patch(path, json={"notes": "follow up"}).json["research"]["company"][
            "outdated"
        ]
        is False
    )
    assert client.post(topic, json=target).status_code == 409
    assert len(calls) == 1
    assert client.post(path + "/research/role", json=target).status_code == 404
    assert client.post(path + "/research/culture", json=target).status_code == 200
    for field, value in [("position", "Designer"), ("company", "Other")]:
        updated = client.patch(path, json={field: value}).json["research"]
        assert updated["company"]["outdated"] and updated["culture"]["outdated"]
        assert client.post(topic, json=target).status_code == 409
        target[field] = value
        assert client.post(topic, json=target).status_code == 200

    with client.application.app_context():
        app = db.session.get(JobApplication, created.json["id"])
        app.job.title = "  "
        db.session.commit()
    assert client.post(path + "/research/culture", json=target).status_code == 400


def test_uncited_and_superseded_research(api, monkeypatch):
    client, repository, _ = api
    target = {"company": "Example", "position": "Analyst"}
    created = client.post("/api/applications", data=target)
    path = "/api/applications/" + str(created.json["id"])
    topic = path + "/research/questions"
    monkeypatch.setattr(
        repository, "_respond", lambda _: {"status": "completed", "output": []}
    )
    assert client.post(topic, json=target).status_code == 502
    assert not client.get(path).json["research"]["questions"]["pending"]

    def change_role(*args):
        assert client.patch(path, json={"position": "Lead"}).status_code == 200
        return {"text": "Old answer", "citations": []}

    monkeypatch.setattr(repository, "research", change_role)
    assert client.post(topic, json=target).status_code == 409
    assert not client.get(path).json["research"]
