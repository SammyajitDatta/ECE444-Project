from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from werkzeug.exceptions import Conflict, UnprocessableEntity

from app.models import Job, Project
from app.schemas.ai import JobPosting, ResumeSelection
from app.services import ai_workflows as workflows


@pytest.mark.parametrize("text,currency,period", [
    ("US$20.00/hr", "USD", "hour"), ("€20 per hour", "EUR", "hour"),
    ("$20/hour", None, "hour"), ("CAD $30/Hr.", None, None),
    ("USD $20/Hr. or CAD $20/Yr.", None, None),
])
def test_recover_only_unambiguous_units_for_matching_rate(text, currency, period):
    fields = {"salary_min": 20, "salary_max": 20, "salary_currency": None, "salary_period": None}
    workflows.complete_rate_units(fields, text)
    assert (fields["salary_currency"], fields["salary_period"]) == (currency, period)


def test_parse_job_prefers_employer_pay_band_and_cleans_prose(monkeypatch):
    model = JobPosting.model_validate(dict.fromkeys(JobPosting.model_fields) | {
        "salary_min": 0, "salary_max": 0, "description": "## Role\nBuild **firmware**.",
    })
    monkeypatch.setattr(workflows, "generate", Mock(return_value=model))
    parsed = workflows.parse_job({"type": "input_text", "text":
        "**Hiring Target Min:** CAD $89,600.00/Yr.\nHiring Target Max: CAD $134,400.00/Yr."})
    assert [float(parsed[k]) for k in ("salary_min", "salary_max")] == [89600, 134400]
    assert (parsed["salary_currency"], parsed["salary_period"]) == ("CAD", "year")
    assert parsed["description"] == "Role\nBuild firmware."
    assert parsed["status"] == "pending"


def test_profile_merge_enriches_courses_and_never_overwrites_existing_facts():
    current = {"degree": "BASc", "courses": [{"id": 1, "code": "ECE444", "name": "Software"}],
               "lines": [{"id": 2, "content": "Built tools"}], "education_ids": [1]}
    incoming = {"degree": "BSc", "courses": [{"id": 99, "code": " ece444 ", "grade": "A"}],
                "lines": [{"content": "built  tools"}, {"id": 9, "content": "Led reviews"}],
                "education_ids": [1, 2], "location": None}
    old = deepcopy(current)
    changes = workflows.merge_fields(current, incoming)
    assert changes == {"courses": [dict(current["courses"][0], grade="A")],
                       "lines": [current["lines"][0], {"content": "Led reviews"}],
                       "education_ids": [1, 2]}
    assert current == old
    assert workflows.merge_fields(current | changes, incoming) == {}


@pytest.fixture
def import_target(session, monkeypatch):
    user = SimpleNamespace(id=7, headline="Keep", headshot_key="old-photo",
                           **{key: ["old"] for key in workflows.SECTIONS})
    session.scalar.return_value = user
    monkeypatch.setattr(workflows, "snapshot", lambda user: {"headline": user.headline, "headshot_key": user.headshot_key})
    return user


def test_master_replacement_rebuilds_sections_preserving_header(import_target, session, monkeypatch):
    row = SimpleNamespace(section="projects", existing_id=None,
                          values=Mock(model_dump=Mock(return_value={"name": "Capstone"})))
    basics = SimpleNamespace(section="basics")
    generate = Mock(return_value=SimpleNamespace(changes=[basics, row]))
    monkeypatch.setattr(workflows, "generate", generate)
    session.query.return_value.filter_by.return_value.all.return_value = []
    result = workflows.import_profile(import_target, {}, replace=True)
    assert generate.call_args.args[1] == {}
    assert all(getattr(import_target, key) == [] for key in workflows.SECTIONS)
    project = session.add.call_args.args[0]
    assert isinstance(project, Project) and project.name == "Capstone" and project.user_id == 7
    assert result["profile"] == {"headline": "Keep", "headshot_key": "old-photo"}
    session.commit.assert_called_once()


@pytest.mark.parametrize("state", ["changed", "empty", "foreign_reference"])
def test_unsafe_replace_stops_before_clearing_sections(import_target, session, monkeypatch, state):
    plan = [] if state != "foreign_reference" else [SimpleNamespace(section="skills", existing_id=98)]
    monkeypatch.setattr(workflows, "generate", Mock(return_value=SimpleNamespace(changes=plan)))
    if state == "changed":
        monkeypatch.setattr(workflows, "snapshot", Mock(side_effect=[{"headline": "before"}, {"headline": "after"}]))
    with pytest.raises(Conflict if state == "changed" else UnprocessableEntity):
        workflows.import_profile(import_target, {}, replace=True)
    assert all(getattr(import_target, key) == ["old"] for key in workflows.SECTIONS)
    session.commit.assert_not_called()


@pytest.fixture
def evidence(monkeypatch):
    profile = dict.fromkeys(("email", "phone", "linkedin_url", "github_url", "portfolio_url", "website_url",
                             "last_name", "headline", "summary"), "")
    profile.update(first_name="Sam", projects=[{"id": 8, "name": "Lab", "location": "Private",
                   "description": "Prototype", "lines": [{"id": 4, "content": "Cut latency by 10%"}]}])
    monkeypatch.setattr(workflows, "snapshot", lambda user: profile)
    monkeypatch.setattr(workflows, "owned", lambda key: SimpleNamespace(job=Job(title="Engineer", company_name_raw="LabCo")))
    return profile


def test_tailored_resume_uses_only_selected_evidence(evidence, session, monkeypatch):
    selection = ResumeSelection(summary="Firmware developer", entries=[{
        "section": "projects", "source_id": 8, "include_description": False, "importance": 4,
        "course_ids": [], "bullets": [{"line_id": 4, "importance": 5, "compact": "Cut latency by 90%"}]}])
    generate = Mock(return_value=selection)
    monkeypatch.setattr(workflows, "generate", generate)
    draft, ranks = workflows.build_resume(object(), 3, style="portrait")
    assert [s.kind for s in draft.sections] == ["summary", "projects"]
    item = draft.sections[1].entries[0]
    assert (item.title, item.body, item.location) == ("Lab", "", "")
    assert item.lines[0].text == "Cut latency by 10%"
    assert ranks[item.id]["bullets"][item.lines[0].id]["compact"] is None
    context = generate.call_args.args[1]
    assert "email" not in context["profile"] and "location" not in context["profile"]["projects"][0]
    assert context["job"]["title"] == "Engineer"


@pytest.mark.parametrize("ids", [[5], [4, 4]])
def test_generated_references_must_be_owned_and_unique(ids):
    with pytest.raises(UnprocessableEntity):
        workflows.selected_rows([{"id": 4}], ids)


def test_existing_application_resume_is_reused_without_generation(monkeypatch, session):
    monkeypatch.setattr(workflows, "owned", lambda *args: SimpleNamespace(status="pending", resume_document_id=None))
    session.get.side_effect = [SimpleNamespace(resume_id="resume"), SimpleNamespace(id="resume", revision=3, draft={"title": "Mine"})]
    generate = Mock()
    monkeypatch.setattr(workflows, "build_resume", generate)
    assert workflows.generate_resume(SimpleNamespace(id=1), 9) == {"id": "resume", "revision": 3, "draft": {"title": "Mine"}}
    generate.assert_not_called()
