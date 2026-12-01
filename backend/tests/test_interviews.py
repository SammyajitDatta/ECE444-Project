def test_interviews_across_applications(api):
    client, _, other = api

    def application(company, position, status):
        result = client.post(
            "/api/applications",
            data=dict(company=company, position=position, status=status),
        )
        assert result.status_code == 201
        return "/api/applications/" + str(result.json["id"])

    first = application("First", "Developer", "pending")
    second = application("Second", "Designer", "closed")
    path = first + "/interviews"
    planned = client.post(
        path, json={"title": "Planning call", "preparation_notes": "Bring portfolio"}
    )
    assert planned.status_code == 201
    pending = planned.json["interviews"][0]
    assert pending["status"] == "pending"
    assert planned.json["status"] == "pending"
    early = {
        "title": "Technical interview",
        "start_at": "2026-12-01T09:00:00-05:00",
        "end_at": "2026-12-01T10:00:00-05:00",
        "location": "Toronto",
        "meeting_url": "https://example.com/meet",
        "preparation_notes": "Review project",
        "feedback": "Good examples",
    }
    assert client.post(second + "/interviews", json=early).status_code == 201
    assert (
        client.post(
            path,
            json={
                **early,
                "title": "Second round",
                "start_at": "2026-12-02T15:00:00Z",
                "end_at": None,
            },
        ).status_code
        == 201
    )
    items = client.get("/api/interviews").json
    assert [item["title"] for item in items] == [
        "Technical interview",
        "Second round",
        "Planning call",
    ]
    assert items[0]["company"] == "Second" and items[0]["position"] == "Designer"
    assert items[0]["application_id"] == int(second.split("/")[-1])
    target = client.get(second).json["interviews"][0]
    assert (
        target["preparation_notes"] == early["preparation_notes"]
        and target["feedback"] == early["feedback"]
    )
    assert target["start_at"].startswith("2026-12-01T14:00") and target[
        "end_at"
    ].startswith("2026-12-01T15:00")
    assert client.get("/api/interviews", headers=other).json == []
    assert client.post(path, json=early, headers=other).status_code == 404
    assert (
        client.put(second + "/interviews/" + str(pending["id"]), json=early).status_code
        == 404
    )
    changed = client.put(path + "/" + str(pending["id"]), json=early)
    assert changed.status_code == 200
    assert (
        next(i for i in changed.json["interviews"] if i["id"] == pending["id"])[
            "status"
        ]
        == "scheduled"
    )


def test_question_lines_and_online_location(api):
    client, _, _ = api
    application = client.post(
        "/api/applications", data={"company": "Example", "position": "Engineer"}
    ).json
    path = f"/api/applications/{application['id']}/interviews"
    payload = {
        "title": "Screen",
        "location": "  ONLINE ",
        "meeting_url": "https://example.org/meeting",
        "questions": [" Why this team?? ", "How? Give an example?", " ? "],
    }
    created = client.post(path, json=payload)
    assert created.status_code == 201
    item = created.json["interviews"][0]
    assert item["questions"] == ["Why this team", "How? Give an example"]
    assert item["location"] == "Online" and "interview_type" not in item
    edit = path + "/" + str(item["id"])
    assert (
        client.put(edit, json={"title": "Updated"}).json["interviews"][0]["questions"]
        == item["questions"]
    )
    assert (
        client.put(edit, json={"title": "Updated", "questions": []}).json["interviews"][
            0
        ]["questions"]
        == []
    )
