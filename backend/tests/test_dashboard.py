from datetime import UTC, datetime, timedelta


def test_dashboard_updates_and_is_scoped_to_owner(api):
    client, _, other = api
    path = "/api/dashboard"
    empty = client.get(path)
    assert empty.cache_control.no_store
    assert empty.json["applications_by_status"] == {}

    future = (datetime.now(UTC) + timedelta(days=2)).isoformat()
    created = client.post(
        "/api/applications",
        data={
            "position": "Developer",
            "company": "Example",
            "follow_up_at": future,
        },
    ).json
    application = "/api/applications/" + str(created["id"])
    for status in ("scheduled", "cancelled"):
        assert (
            client.post(
                application + "/interviews",
                json={
                    "title": status,
                    "status": status,
                    "start_at": future,
                },
            ).status_code
            == 201
        )
    assert (
        client.post(
            "/api/profile/skills", json={"name": "Python", "proficiency": 4}
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/api/profile/experiences",
            json={
                "job_title": "Intern",
                "organization_name": "Example",
                "is_current": True,
            },
        ).status_code
        == 201
    )
    data = client.get(path).json
    assert sum(data["applications_by_status"].values()) == 1
    assert data["recent_applications"][0]["id"] == created["id"]
    assert data["upcoming_count"] == 1
    assert [i["title"] for i in data["upcoming_interviews"]] == ["scheduled"]
    assert data["follow_ups"][0]["id"] == created["id"]
    assert data["skill_count"] == data["experience_count"] == 1
    assert data["skills"] == ["Python"]
    assert data["experiences"][0]["job_title"] == "Intern"
    assert client.get(path, headers=other).json == empty.json
    assert client.patch(application, json={"status": "closed"}).status_code == 200
    assert client.get(path).json["follow_ups"] == []
