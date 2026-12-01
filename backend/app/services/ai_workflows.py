import re
from datetime import date
from uuid import uuid4

from app.extensions import db
from app.models import User
from app.models.resume import ApplicationResume, Resume
from app.routes.application_routes import ApplicationFields, owned
from app.routes.profile_routes import SECTIONS, apply_fields
from app.schemas.ai import JobPosting, ProfileChanges, ResumeSelection
from app.schemas.profile import ProfileResponse, UserFields
from app.schemas.resume import ResumeDraft
from app.services.ai_gateway import generate
from flask import abort
from pydantic import ValidationError

IDENTITY = {
    "skills": ("name",),
    "languages": ("name",),
    "projects": ("name",),
    "educations": ("institution", "degree", "program_name"),
    "experiences": ("organization_name", "job_title", "start_date"),
    "certifications": ("name", "issuing_organization"),
    "awards": ("title", "issuer"),
    "competitions": ("name", "organizer"),
    "extracurriculars": ("name", "organization"),
    "publications": ("title",),
    "links": ("url",),
    "custom_sections": ("title",),
}


def parse_job(document):
    posting = generate(
        """Extract the job details and categorize the employer's posting into five editable text sections.
        Read the entire supplied posting, including prose, bullets, tables and structured job data. Headings
        vary: use both the wording and the surrounding heading to decide where each passage belongs.
        description: a short factual summary of the role, team and product. Retain stated salary period/currency.
        responsibilities: work the hire will perform, deliverables, and everyday duties.
        requirements_text: mandatory qualifications, credentials, experience, eligibility, and stated prerequisites.
        Academic credentials belong here unless explicitly preferred. Preserve AND/OR alternatives and thresholds.
        preferred_qualifications: explicitly preferred or desirable experience, nice-to-haves, or bonus qualifications.
        benefits: concrete employer-provided benefits or perks actually described anywhere in the supplied posting.
        A bare benefits link or generic invitation to learn more is insufficient; use null if no benefit is specified.
        Rewrite for a candidate scanning an application tracker. Remove recruiting slogans, company origin stories,
        generic introductions, repeated headings and calls to apply. Use concise plain text, with one distinct
        duty or qualification per line. No Markdown headings, bold markers or section titles. Preserve concrete
        responsibilities, technical details, pay, eligibility, numbers, exceptions and required vs preferred wording.
        Place each passage once. Keep ambiguous uncategorized role details in description. Skip navigation,
        duplicate structured data, and boilerplate. Return null for absent fields. Never invent details.""",
        {},
        JobPosting,
        document,
    ).model_dump()
    for field in ("description", "responsibilities", "requirements_text", "preferred_qualifications", "benefits"):
        if posting.get(field):
            value = re.sub(r"(?m)^ {0,3}#{1,6}[ \t]+", "", posting[field])
            posting[field] = re.sub(r"\*\*(.+?)\*\*", r"\1", value).strip() or None
    try:
        checked = ApplicationFields.model_validate(
            {k: v for k, v in posting.items() if v is not None}
        )
    except ValidationError:
        abort(422, "The posting contains invalid job fields.")
    if (
        checked.salary_min is not None
        and checked.salary_max is not None
        and checked.salary_min > checked.salary_max
    ):
        abort(422, "The posting contains an invalid salary range.")
    return checked.model_dump(mode="json") | {"status": "pending"}


def norm(value):
    return " ".join(str(value or "").casefold().split())


def merge_fields(current, incoming):
    changes = {}
    for key, value in incoming.items():
        if value is None or value == "" or value == []:
            continue
        old = current.get(key)
        if key in {"courses", "lines"}:
            rows = [dict(row) for row in old or []]
            identity = ("code", "name") if key == "courses" else ("content",)
            for addition in value:
                addition = {
                    k: v for k, v in addition.items() if v is not None and k != "id"
                }
                if not any(norm(addition.get(k)) for k in identity):
                    abort(422, "A course or bullet is missing its identifying text.")
                match = next(
                    (
                        row
                        for row in rows
                        if any(
                            norm(addition.get(k))
                            and norm(addition[k]) == norm(row.get(k))
                            for k in identity
                        )
                    ),
                    None,
                )
                if match is None:
                    rows.append(addition)
                else:
                    match.update(merge_fields(match, addition))
            if rows != (old or []):
                changes[key] = rows
        elif isinstance(value, list):
            merged = list(old or [])
            for entry in value:
                if entry not in merged:
                    merged.append(entry)
            if merged != (old or []):
                changes[key] = merged
        elif old is None or old == "":
            changes[key] = value
    return changes


def snapshot(user):
    return ProfileResponse.model_validate(user).model_dump(mode="json")


def import_profile(user, document):
    owner = user.id
    before = snapshot(user)
    db.session.remove()
    plan = generate(
        "Compare the resume against every current profile section. Return only missing facts. Match existing entries by identity, including equivalent wording. Set existing_id to their supplied id, or null for basics and genuinely new entries. Supply identifying fields for new entries. Other unknown or unchanged fields are null. Add distinct achievement lines and courses. Use only existing owned IDs for award links. Do not infer precise dates or ratings. Return an empty list when nothing is missing.",
        {"profile": before},
        ProfileChanges,
        document,
    )
    user = db.session.scalar(db.select(User).where(User.id == owner).with_for_update())
    if user is None or before != snapshot(user):
        abort(
            409,
            "Your profile changed during import. Import again against the updated profile.",
        )
    applied = []
    for change in plan.changes:
        section = change.section
        incoming = change.values.model_dump(mode="json", exclude_none=True)
        if section == "basics":
            item, contract = user, UserFields
            if change.existing_id is not None:
                abort(422, "Invalid profile reference.")
            current = {k: getattr(user, k) for k in contract.model_fields}
        else:
            model, contract, response = SECTIONS[section]
            rows = model.query.filter_by(user_id=user.id).all()
            if change.existing_id is not None:
                item = next((row for row in rows if row.id == change.existing_id), None)
                if item is None:
                    abort(422, "The import refers to an unavailable profile entry.")
            else:
                keys = IDENTITY[section]
                if not norm(incoming.get(keys[0])):
                    abort(422, "A new profile entry lacks identifying information.")
                item = next(
                    (
                        row
                        for row in rows
                        if all(
                            norm(getattr(row, k)) == norm(incoming.get(k)) for k in keys
                        )
                    ),
                    None,
                )
            current = (
                response.model_validate(item).model_dump(mode="json") if item else {}
            )
            if item is None:
                item = model(user_id=user.id)
        patch = merge_fields(current, incoming)
        if not patch:
            continue
        baseline = {k: v for k, v in current.items() if k in contract.model_fields}
        try:
            fields = contract.model_validate(baseline | patch).model_dump(
                include=set(patch)
            )
        except ValidationError:
            abort(422, "The imported details failed profile validation.")
        apply_fields(item, fields)
        db.session.add(item)
        db.session.flush()
        applied.append(
            {
                "section": section,
                "id": item.id,
                "operation": "update" if current else "add",
                "values": patch,
            }
        )
    db.session.commit()
    return {"changes": applied, "profile": snapshot(user)}


def join(*values):
    return " · ".join(str(v) for v in values if v)


def selected_rows(rows, ids):
    by_id = {row["id"]: row for row in rows}
    if len(ids) != len(set(ids)) or any(key not in by_id for key in ids):
        abort(422, "The generated resume references an unavailable or repeated detail.")
    return [by_id[key] for key in ids]


def draft_entry(kind, row, lines=()):
    def first(*keys):
        return next((row[k] for k in keys if row.get(k)), "")

    subtitles = {
        "educations": join(row.get("degree"), first("program_name", "field_of_study")),
        "publications": join(
            ", ".join(row.get("authors", [])), first("publisher", "journal_or_venue")
        ),
        "competitions": join(row.get("placement"), row.get("organizer"), row.get("team_name"), row.get("role")),
        "extracurriculars": join(row.get("role"), row.get("organization")),
    }
    dates = [
        first("start_date", "issue_date", "date_received", "published_at"),
        "Present"
        if row.get("is_current")
        else first("end_date", "expected_graduation_date", "expiry_date"),
    ]
    subtitle = (
        first(
            "organization_name", "issuing_organization", "issuer", "role", "proficiency"
        )
        if kind != "skills"
        else ""
    )
    return {
        "id": str(uuid4()),
        "sourceId": row.get("id"),
        "title": first("job_title", "institution", "name", "title"),
        "subtitle": subtitles.get(kind, subtitle),
        "dates": " – ".join(
            date.fromisoformat(v).strftime("%b %Y") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v) else v
            for v in dates if v
        ),
        "location": first("location"),
        "gpa": first("grade") if kind == "educations" else None,
        "url": first("project_url", "url", "credential_url"),
        "repositoryUrl": first("repository_url") if kind == "projects" else "",
        "body": str(first("description", "summary", "abstract", "notes", "content")),
        "rating": (row.get("proficiency") or "") if kind == "skills" else "",
        "lines": [
            {"id": str(uuid4()), "text": text, "enabled": True} for text in lines
        ],
    }


def build_resume(user, app_id=None, style="academic"):
    profile = snapshot(user)
    context = {"profile": profile, "template": style}
    title = "My resume"
    if app_id is not None:
        job = owned(app_id).job
        posting = {}
        for column in job.__table__.columns:
            if column.name not in {"id", "user_id", "company_id"}:
                value = getattr(job, column.name)
                posting[column.name] = (
                    value if isinstance(value, (str, list, type(None))) else str(value)
                )
        context["job"] = posting
        title = f"{job.title} - {job.company_name_raw}"[:180]
    db.session.remove()
    selection = generate(
        "Build a complete one-page resume from this profile in the chosen letter-size template. "
        "If a job is supplied, prioritize evidence for its key qualifications. Otherwise choose "
        "the strongest achievements for the candidate's career direction. Supply the entire "
        "selection in display order. Use the available page for distinct, relevant accomplishments. "
        "When several achievements support a role, include the strongest supporting bullets. "
        "Retain important qualifications and education. Account for headings, dates, and wrapped "
        "lines. Portrait has a narrow sidebar for skills, links and languages; the other formats "
        "have one column. Choose existing line_ids and individual relevant course_ids. Selected "
        "courses share one compact paragraph per school. Include descriptions only when they add "
        "evidence beyond the selected bullets. Omit redundant or unrelated material.",
        context,
        ResumeSelection,
    )
    sections = {}

    def add(kind, entry):
        if kind not in sections:
            sections[kind] = {
                "id": str(uuid4()),
                "kind": kind,
                "label": {"educations": "Education", "experiences": "Experience"}.get(
                    kind, kind.replace("_", " ").title()
                ),
                "enabled": True,
                "entries": [],
            }
        sections[kind]["entries"].append(entry)

    if selection.include_summary and profile.get("summary"):
        add("summary", draft_entry("summary", {"summary": profile["summary"]}))
    seen = set()
    for pick in selection.entries:
        source = (pick.section, pick.source_id)
        if source in seen:
            abort(422, "The generated resume repeated an entry.")
        seen.add(source)
        (row,) = selected_rows(profile[pick.section], [pick.source_id])
        lines = [
            r["content"] for r in selected_rows(row.get("lines", []), pick.line_ids)
        ]
        selected = draft_entry(pick.section, row, lines)
        courses = selected_rows(row.get("courses", []), pick.course_ids)
        if pick.section == "educations":
            selected["courses"] = [
                name for course in courses if (name := course.get("name") or course.get("code"))
            ]
        if not pick.include_description:
            selected["body"] = ""
        add(pick.section, selected)
    if not sections:
        abort(422, "Add profile details before generating a resume.")
    contact = {
        "email": profile["email"],
        "phone": profile["phone"] or "",
        "location": join(profile["city"], profile["region"], profile["country"]),
    }
    for label, key in [
        ("LinkedIn", "linkedin_url"),
        ("GitHub", "github_url"),
        ("portfolio", "portfolio_url"),
        ("website", "website_url"),
    ]:
        contact[label] = profile[key] or ""
    return ResumeDraft(
        title=title,
        style=style,
        bars=True,
        photo="",
        name=" ".join(filter(None, [profile["first_name"], profile["last_name"]])),
        headline=profile["headline"] or "",
        contact=contact,
        sections=list(sections.values()),
    )


def generate_resume(user, app_id):
    owner = user.id

    def current_resume(lock=False):
        application = owned(app_id, lock)
        if application.status != "pending" or application.resume_document_id:
            abort(409, "Open the attached resume from the application.")
        context = db.session.get(ApplicationResume, app_id)
        if context:
            existing = db.session.get(Resume, context.resume_id)
            return {
                "id": existing.id,
                "revision": existing.revision,
                "draft": existing.draft,
            }

    if existing := current_resume():
        return existing
    draft = build_resume(user, app_id)
    if existing := current_resume(lock=True):
        return existing
    row = Resume(
        id=str(uuid4()),
        user_id=owner,
        revision=1,
        title=draft.title,
        draft=draft.model_dump(),
    )
    db.session.add(row)
    db.session.flush()
    db.session.add(ApplicationResume(application_id=app_id, resume_id=row.id))
    db.session.commit()
    return {"id": row.id, "revision": row.revision, "draft": row.draft}
