from unittest.mock import Mock

from flask import g

from app.routes import dashboard_routes


def test_dashboard_summarizes_owner_queries_and_serializes_utc(app, session, monkeypatch):
    recent = {"id": 4, "status": "applied", "position": "Engineer", "company": "Lab"}
    from datetime import datetime
    upcoming = {"id": 2, "application_id": 4, "title": "Panel", "start_at": datetime(2026, 5, 1),
                "position": "Engineer", "company": "Lab"}
    results = []
    for rows in [[("applied", 3)], [recent], [upcoming], [], []]:
        result = Mock()
        result.all.return_value = rows
        result.mappings.return_value.all.return_value = rows
        results.append(result)
    session.execute.side_effect = results
    session.scalar.return_value = 7
    session.scalars.return_value.all.return_value = ["Python"]
    # The model query descriptor uses the application's configured session.
    session.query.return_value.filter_by.return_value.count.side_effect = [6, 0]
    with app.test_request_context():
        g.owner = 42
        response = dashboard_routes.dashboard()
    data = response.get_json()
    assert data["applications_by_status"] == {"applied": 3}
    assert data["recent_applications"] == [recent]
    assert data["upcoming_count"] == 7
    assert data["upcoming_interviews"][0]["start_at"].endswith("Z")
    assert (data["skills"], data["skill_count"], data["experience_count"]) == (["Python"], 6, 0)
    assert response.cache_control.no_store
    for call in session.execute.call_args_list:
        assert 42 in call.args[0].compile().params.values()
