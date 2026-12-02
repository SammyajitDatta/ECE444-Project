import json
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from app.models import Job, Project, User
from app.schemas.ai import (
    JobPosting,
    ProfileBasics,
    ProfileChanges,
    ResumeSelection,
    TemplateBudget,
)
from app.schemas.profile import ProjectFields
from app.services import ai_workflows as workflows
from werkzeug.exceptions import Conflict, UnprocessableEntity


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
def import_target(session):
    user = User(id=7, email="login@example.org", headline="Existing headline", country="Canada",
                headshot_key="old-photo", projects=[Project(id=9, name="Old project")])
    session.scalar.return_value = user
    return user


def import_response(**basics):
    return {"basics": dict.fromkeys(ProfileBasics.model_fields) | basics, "changes": []}


@pytest.mark.parametrize("replace", [True, False], ids=["replace", "merge"])
def test_import_saves_stated_header_fields_and_sections(app, import_target, session, replace):
    header = {
        "first_name": "Sam", "last_name": "Ng", "headline": "Embedded Systems Engineer",
        "summary": "I build embedded tools for small teams.", "city": "Toronto", "region": "ON",
        "phone": "416-555-0100", "linkedin_url": "https://www.linkedin.com/in/sam-ng",
        "github_url": "https://github.com/sam-ng", "portfolio_url": "https://sam.example/work",
        "website_url": "https://sam.example",
    }
    output = import_response(**header)
    output["changes"].append({"section": "projects", "existing_id": None, "values":
                              dict.fromkeys(ProjectFields.model_fields) | {"name": "Capstone"}})
    generate = Mock(return_value=json.dumps(output))
    app.extensions["ai_repository"] = SimpleNamespace(generate=generate)
    session.query.return_value.filter_by.return_value.all.return_value = []
    document = {"type": "input_text", "text": "\n".join([*header.values(), "Projects", "Capstone"])}
    with app.app_context():
        result = workflows.import_profile(import_target, document, replace=replace)
    expected = header if replace else header | {"headline": "Existing headline"}
    assert {key: result["profile"][key] for key in header} == expected
    assert result["profile"]["email"] == "login@example.org"
    assert result["profile"]["headshot_key"] == "old-photo"
    assert result["profile"]["country"] == "Canada"
    assert bool(import_target.projects) == (not replace)
    assert [change["section"] for change in result["changes"]] == ["basics", "projects"]
    project = session.add.call_args.args[0]
    assert isinstance(project, Project) and project.name == "Capstone" and project.user_id == 7
    session.commit.assert_called_once()


def test_header_only_master_can_fill_an_empty_profile(import_target, session, monkeypatch):
    import_target.projects.clear()
    plan = ProfileChanges.model_validate(import_response(city="Montréal", region="QC"))
    monkeypatch.setattr(workflows, "generate", Mock(return_value=plan))
    result = workflows.import_profile(import_target, {}, replace=True)
    assert result["profile"]["city"] == "Montréal"
    assert result["profile"]["region"] == "QC"
    assert result["profile"]["headline"] == "Existing headline"
    session.commit.assert_called_once()


@pytest.mark.parametrize("state", ["changed", "empty", "header_only", "foreign_reference"])
def test_unsafe_replace_stops_before_clearing_sections(import_target, session, monkeypatch, state):
    plan = ProfileChanges.model_validate(import_response(headline="New" if state == "header_only" else None))
    if state == "foreign_reference":
        plan.changes.append(SimpleNamespace(section="skills", existing_id=98))
    monkeypatch.setattr(workflows, "generate", Mock(return_value=plan))
    if state == "changed":
        monkeypatch.setattr(workflows, "snapshot", Mock(side_effect=[{"headline": "before"}, {"headline": "after"}]))
    with pytest.raises(Conflict if state == "changed" else UnprocessableEntity):
        workflows.import_profile(import_target, {}, replace=True)
    assert import_target.headline == "Existing headline"
    assert [item.name for item in import_target.projects] == ["Old project"]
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
    assert draft.title == "Engineer - LabCo"
    assert [s.kind for s in draft.sections] == ["summary", "projects"]
    item = draft.sections[1].entries[0]
    assert (item.title, item.body, item.location) == ("Lab", "", "")
    assert item.lines[0].text == "Cut latency by 10%"
    assert ranks[item.id]["bullets"][item.lines[0].id]["compact"] is None
    context = generate.call_args.args[1]
    assert "email" not in context["profile"] and "location" not in context["profile"]["projects"][0]
    assert context["job"]["title"] == "Engineer"


@pytest.mark.parametrize("app_id,model_echo", [(None, True), (3, True), (None, False), (3, False)])
def test_saved_professional_summary_survives_general_and_targeted_generation(evidence, session, monkeypatch, app_id, model_echo):
    evidence["summary"] = "I develop and test embedded firmware."
    selection = ResumeSelection(summary=evidence["summary"] if model_echo else None, entries=[{
        "section": "projects", "source_id": 8, "importance": 3, "course_ids": [], "bullets": [],
    }])
    generate = Mock(return_value=selection)
    monkeypatch.setattr(workflows, "generate", generate)
    draft, _ = workflows.build_resume(object(), app_id)
    summary = draft.sections[0]
    assert (summary.kind, summary.entries[0].body) == ("summary", evidence["summary"])
    assert generate.call_args.args[1]["professional_summary"] == evidence["summary"]
    generate.assert_called_once()


@pytest.fixture
def page_budget():
    return TemplateBudget(main=600, sidebar=0, main_width=480, heading=18, entries={})


def test_sparse_selection_offers_distinct_grounded_reserves_only_to_fitter(evidence, session, monkeypatch, page_budget):
    evidence["experiences"] = [
        {"id": 1, "job_title": "Firmware Developer", "start_date": "2023-02-01"},
        {"id": 2, "job_title": "Lab Assistant", "start_date": "2024-01-01", "lines": [
            {"id": 20, "content": "Ordered supplies"}, {"id": 21, "content": "Tested firmware on an FPGA board"}]},
        {"id": 3, "job_title": "Cashier", "description": "Reconciled tills"},
    ]
    evidence["projects"][0]["description"] = "Validated FPGA firmware."
    evidence["skills"] = [{"id": 40, "name": "FPGA"}, {"id": 41, "name": "Knitting"}]
    evidence["educations"] = [{"id": 9, "institution": "University", "courses": [
        {"id": 1, "name": "FPGA Design"}, {"id": 2, "name": "Poetry"}]}]
    job = Job(title="Firmware Engineer", requirements_text="FPGA prototyping", company_name_raw="LabCo")
    monkeypatch.setattr(workflows, "owned", lambda key: SimpleNamespace(job=job))
    selection = ResumeSelection(summary=None, entries=[{
        "section": "experiences", "source_id": 1, "importance": 5, "course_ids": [], "bullets": [],
    }])
    generate = Mock(return_value=selection)
    monkeypatch.setattr(workflows, "generate", generate)
    draft, ranks = workflows.build_resume(object(), 3, budget=page_budget)
    sections = {section.kind: section.entries for section in draft.sections}
    assert [role.sourceId for role in sections["experiences"]] == [2, 1]
    alternate = sections["experiences"][0]
    assert [line.text for line in alternate.lines] == ["Tested firmware on an FPGA board"]
    assert ranks[alternate.id]["bullets"][alternate.lines[0].id]["source_id"] == 21
    assert [s.title for s in sections["skills"]] == ["FPGA"]
    assert sections["educations"][0].courses == ["FPGA Design"]
    assert [e.sourceId for e in sections["projects"]] == [8]
    direct, _ = workflows.build_resume(object(), 3)
    assert [e.sourceId for section in direct.sections for e in section.entries] == [1]


def test_general_resume_recovers_empty_model_selection_from_project_evidence(evidence, session, monkeypatch, page_budget):
    generate = Mock(return_value=ResumeSelection(summary=None, entries=[]))
    monkeypatch.setattr(workflows, "generate", generate)
    draft, _ = workflows.build_resume(object(), budget=page_budget)
    assert [(s.kind, s.entries[0].sourceId) for s in draft.sections] == [("projects", 8)]
    assert draft.sections[0].entries[0].lines[0].text == "Cut latency by 10%"
    generate.assert_called_once()


@pytest.mark.parametrize("section,title_field", [("experiences", "job_title"), ("projects", "name")])
def test_sparse_entry_offers_distinct_relevant_bullets_from_its_own_profile_row(
    evidence, session, monkeypatch, page_budget, section, title_field
):
    evidence[section] = [{"id": 1, title_field: "Firmware validation", "lines": [
        {"id": 1, "content": "Built a firmware test rig."},
        {"id": 2, "content": "Built a firmware test rig."},
        {"id": 3, "content": "Maintained the stockroom."},
        {"id": 4, "content": "Instrumented firmware for latency measurements."},
        {"id": 5, "content": "Automated firmware release checks."},
    ]}]
    monkeypatch.setattr(workflows, "owned", lambda _: SimpleNamespace(job=Job(title="Firmware Engineer", company_name_raw="LabCo")))
    selection = ResumeSelection(summary=None, entries=[{
        "section": section, "source_id": 1, "importance": 5, "course_ids": [],
        "bullets": [{"line_id": 1, "importance": 4, "compact": None}],
    }])
    generate = Mock(return_value=selection)
    monkeypatch.setattr(workflows, "generate", generate)
    draft, ranks = workflows.build_resume(object(), 3, budget=page_budget)
    item = next(s.entries[0] for s in draft.sections if s.kind == section)
    bullets = [ranks[item.id]["bullets"][line.id] for line in item.lines]
    assert [(b["source_id"], b["importance"]) for b in bullets] == [(1, 4), (4, 1), (5, 1)]
    assert [b.line_id for b in selection.entries[0].bullets] == [1]
    generate.assert_called_once()


def test_generated_skills_use_shared_labels_and_keep_unmapped_entries(evidence, session, monkeypatch):
    names = ["C", "SQL", "C++", "MySQL", "Linux", "SNMP", "SPI", "Git"]
    indices = [0, 1, 0, 1, 2, 2, None, None]
    evidence["skills"] = [{"id": i, "name": name} for i, name in enumerate(names, 1)]
    selection = ResumeSelection(summary=None, skill_groups=["Languages", "Databases", "Platforms"], entries=[
        {"section": "skills", "source_id": i, "importance": 3, "course_ids": [], "bullets": [], "skill_group_index": group}
        for i, group in enumerate(indices, 1)
    ])
    monkeypatch.setattr(workflows, "generate", Mock(return_value=selection))
    draft, _ = workflows.build_resume(object())
    skills = draft.sections[0].entries
    assert [s.title for s in skills] == names
    assert [s.subtitle for s in skills] == ["Languages", "Databases"] * 2 + ["Additional skills"] * 4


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
