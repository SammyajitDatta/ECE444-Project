import re
from collections import Counter
from datetime import date
from uuid import uuid4

from app.extensions import db
from app.models import User
from app.models.resume import ApplicationResume, Resume
from app.routes.application_routes import ApplicationFields, owned
from app.routes.profile_routes import SECTIONS, apply_fields
from app.schemas.ai import (
    JobPosting,
    ProfileChanges,
    RankedBullet,
    ResumeSelection,
    SelectedEntry,
)
from app.schemas.profile import ProfileResponse
from app.schemas.resume import ResumeDraft
from app.services.ai_gateway import generate
from app.services.public_posting import hiring_target_range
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
        description: a short factual summary of the role, team and product.
        Look for the posting's base pay in the header and footer, Hiring Target Min/Max, salary tables,
        compensation metadata and JobPosting.baseSalary (value, minValue, maxValue, unitText, currency).
        Prefer the employer's labeled hiring target for this requisition when sources disagree. An all-zero
        structured salary is a placeholder unless the posting explicitly says the role is unpaid. If no
        actual pay is given, return null for both amounts, currency and period.
        Fill salary_min and salary_max with the stated numbers. For one fixed rate set both to that rate.
        For "from" or "up to" fill only the stated bound. Record salary_period as hour for /Hr., hourly or
        per hour, or year for /Yr., annual or per annum. Preserve the original rate without annualizing.
        Record salary_currency as USD, CAD or EUR only when supported by the posting (including US$, C$ or €).
        A bare $ is ambiguous. Leave an unknown or unsupported currency or period null. Do not substitute
        contract duration, market estimates, equity, bonuses, or pay for another location or opening.
        Never combine bounds from different pay bands. Preserve alternative bands in description when needed.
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
    if document.get("type") == "input_text":
        pay_text = document["text"].replace("**", "")
        posting.update(hiring_target_range(pay_text))
        complete_rate_units(posting, pay_text)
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


_MONEY_RATE = re.compile(
    r"(?<![\w$])(?:(USD|CAD|EUR)\s*[$€]?|(US\$|CA?\$|\$|€))\s*"
    r"(\d+(?:,\d{3})*(?:\.\d{1,2})?)\s*(?:/|per\s+)\s*(hour|hr|year|yr)\b", re.IGNORECASE,
)


def complete_rate_units(posting, text):
    """Recover explicit units attached to an amount the model identified as salary."""
    bounds = {float(posting[k]) for k in ("salary_min", "salary_max") if posting[k] is not None}
    periods, currencies = set(), set()
    symbols = {"US$": "USD", "C$": "CAD", "CA$": "CAD", "€": "EUR"}
    for code, symbol, amount, unit in _MONEY_RATE.findall(text):
        if float(amount.replace(",", "")) in bounds:
            periods.add("hour" if unit.lower().startswith("h") else "year")
            currency = code.upper() or symbols.get(symbol.upper())
            if currency:
                currencies.add(currency)
    if len(periods) == 1 and len(currencies) <= 1:
        period = periods.pop()
        currency = next(iter(currencies), None)
        if posting["salary_period"] in (None, period) and (
            not currency or posting["salary_currency"] in (None, currency)
        ):
            posting["salary_period"] = period
            posting["salary_currency"] = posting["salary_currency"] or currency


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


PROFILE_BASIC_INSTRUCTIONS = """
Read the candidate's header, contact block (including sidebars and icons), introductory text,
and all subsequent pages. Return every stated personal profile field in basics, regardless of
whether it already appears in the current profile. Use null for each field the resume does not supply.
Read first_name, last_name and phone from the candidate's own contact details.
headline is the candidate's stated professional title or tagline, often the unlabeled line under
their name. summary is the actual introductory paragraph or bullets, including under Profile,
About Me, Objective or Professional Summary. Preserve the candidate's wording and join wrapped lines.
Do not construct a summary or headline from employment history.
Split the candidate's contact location into city, region (state/province) and country.
For example, "Toronto, ON" gives city "Toronto", region "ON", and country null. Accept a
location next to the phone/email or in a sidebar even without a Location label. Do not use
an employer's or school's location, or infer a missing component.
Use visible URLs and the destinations behind clickable labels/icons such as LinkedIn, GitHub,
Portfolio and Website. Match link destinations to their surrounding resume content. Put the
candidate's own profiles in linkedin_url and github_url, their portfolio in portfolio_url,
and their other personal site in website_url. Preserve the full path and add https:// to a
clearly printed web address if the scheme is omitted. Never guess a URL from a name or icon.
Keep project repositories and project sites on their respective project entries. Use the links
section for other personal links, without duplicating URLs already assigned to basics.
"""


def import_profile(user, document, *, replace=False):
    owner = user.id
    before = snapshot(user)
    db.session.remove()
    if replace:
        instructions = (
            "Extract the complete contents of every supported profile section from this master resume. "
            "Include all distinct entries, achievement lines, "
            "courses, additional links and custom sections. Supply identifying fields for each entry. "
            "Set existing_id to null and leave award link IDs empty. Use null for unknown details. "
            "Do not infer precise dates or ratings."
        )
        context = {}
    else:
        instructions = (
            "For section changes, compare the resume with each current section and return only missing facts. "
            "Match existing entries by identity, including equivalent wording. Set existing_id to the "
            "supplied id for a match, or null for a new entry. Supply identifying fields for new entries. "
            "Other unknown or unchanged section fields are null. Add distinct achievement lines and courses. "
            "Use only existing owned IDs for award links. Do not infer precise dates or ratings. "
            "Return an empty changes list when no section entries need updating."
        )
        context = {"profile": {key: value for key, value in before.items() if key != "headshot_key"}}
    plan = generate(PROFILE_BASIC_INSTRUCTIONS + instructions, context, ProfileChanges, document)
    user = db.session.scalar(db.select(User).where(User.id == owner).with_for_update())
    if user is None or before != snapshot(user):
        abort(
            409,
            "Your profile changed during import. Import again against the updated profile.",
        )
    basics = {key: value for key, value in plan.basics.model_dump(exclude_none=True).items() if value}
    if replace:
        if not plan.changes:
            if not basics:
                abort(422, "No profile entries were found in this resume. Your profile was kept.")
            if any(before[section] for section in SECTIONS):
                abort(422, "Only basic information was found. Turn off 'Replace all profile sections' and import again to fill missing details.")
        for change in plan.changes:
            if change.existing_id is not None or (
                change.section == "awards" and (change.values.education_ids or change.values.competition_ids)
            ):
                abort(422, "The imported data contains an unexpected profile reference.")
        for section in SECTIONS:
            getattr(user, section).clear()
        db.session.flush()
    applied = []
    basic_updates = {
        key: value for key, value in basics.items()
        if before[key] != value and (replace or not before[key])
    }
    if basic_updates:
        apply_fields(user, basic_updates)
        applied.append({"section": "basics", "id": user.id, "operation": "update", "values": basic_updates})
    for change in plan.changes:
        section = change.section
        incoming = change.values.model_dump(mode="json", exclude_none=True)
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
                    if all(norm(getattr(row, k)) == norm(incoming.get(k)) for k in keys)
                ),
                None,
            )
        current = response.model_validate(item).model_dump(mode="json") if item else {}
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


def resume_candidate_pool(evidence, picks, posting):
    """Supplement the model's ranked picks with lower-priority profile evidence for the fitter."""
    def words(text):
        return " " + " ".join(re.findall(r"[\w+#]+", (text or "").casefold())) + " "

    anchors = set()
    if posting:
        target = words(" ".join(posting.get(key) or "" for key in
                                ("title", "requirements_text", "responsibilities", "preferred_qualifications", "description")))
        terms = [row["name"] for row in evidence.get("skills", []) if row.get("name")]
        if posting.get("title"):
            terms.append(posting["title"])
        terms.extend(label for pick in picks for label in pick.covers)
        terms.extend(label for pick in picks for bullet in pick.bullets for label in bullet.covers)
        generic = {"the", "and", "for", "with", "senior", "junior", "lead", "intern", "manager", "engineer", "developer"}
        terms.extend(term for term in words(posting.get("title")).split() if len(term) > 2 and term not in generic)
        anchors = {phrase for term in terms if (phrase := words(term)).strip() and phrase in target}

    def matches(text):
        normalized = words(text)
        return sum(phrase in normalized for phrase in anchors)

    def ranked_lines(row):
        return sorted(((matches(line["content"]), line) for line in row.get("lines", []) if line.get("content")),
                      key=lambda pair: pair[0], reverse=True)

    candidates = []
    for pick in picks:
        if pick.section in {"experiences", "projects"} and len(pick.bullets) < 3:
            (row,) = selected_rows(evidence.get(pick.section, []), [pick.source_id])
            bullets = list(pick.bullets)
            chosen = selected_rows(row.get("lines", []), [bullet.line_id for bullet in bullets])
            used_text = {norm(line["content"]) for line in chosen}
            if pick.include_description:
                used_text.add(norm(row.get("description")))
            for strength, line in ranked_lines(row):
                text = norm(line["content"])
                if text and text not in used_text and (strength or not posting):
                    bullets.append(RankedBullet(line_id=line["id"], importance=1, compact=None))
                    used_text.add(text)
                    if len(bullets) == 3:
                        break
            pick = pick.model_copy(update={"bullets": bullets})
        candidates.append(pick)

    fields = {"experiences": ("job_title",), "projects": ("name", "role"),
              "educations": ("degree", "program_name", "field_of_study", "institution"), "skills": ("name",)}
    counts = Counter(pick.section for pick in picks)
    selected = {(pick.section, pick.source_id) for pick in picks}
    # Keep the pool small even when a saved profile has dozens of entries.
    for kind, minimum in (("experiences", 2), ("projects", 1), ("educations", 1), ("skills", 6)):
        needed = minimum - counts[kind]
        if needed <= 0 or (kind == "skills" and counts[kind]):
            continue
        options = []
        for row in evidence.get(kind, []):
            if (kind, row["id"]) in selected:
                continue
            heading = " ".join(row.get(key) or "" for key in fields[kind]).strip()
            body = row.get("description") or ""
            lines = ranked_lines(row)
            courses = [c for c in row.get("courses", []) if matches(c.get("name") or c.get("code"))]
            strength = matches(heading) + matches(body) + sum(score for score, _ in lines[:2]) + len(courses)
            if (posting and not strength) or not (heading or body or lines or courses):
                continue
            selected_lines = [line for score, line in lines if score or not posting][:2]
            pick = SelectedEntry(
                section=kind, source_id=row["id"], importance=2, course_ids=[c["id"] for c in courses[:2]],
                include_description=bool(body and (matches(body) or not selected_lines)),
                bullets=[{"line_id": line["id"], "importance": 2, "compact": None} for line in selected_lines],
            )
            recency = "9999" if row.get("is_current") else row.get("end_date") or row.get("start_date") or ""
            options.append((strength, recency, pick))
        options.sort(key=lambda option: option[:2], reverse=True)
        candidates.extend(pick for _, _, pick in options[:needed])
    return candidates


def generated_skill_labels(picks, group_names):
    canonical = {}
    names = {}
    for index, name in enumerate(group_names):
        names[index] = canonical.setdefault(norm(name), " ".join(name.split()))
    labels = {pick.source_id: names.get(pick.skill_group_index, "") for pick in picks if pick.section == "skills"}
    counts = Counter(labels.values())
    if "" in counts and len(counts) > 1:
        additional = canonical.get("additional skills", "Additional skills")
        if len(counts) > 3 and additional not in counts:
            # Make room for unmapped skills without assigning them to a false specialty.
            smallest = min((name for name in reversed(counts) if name), key=counts.get)
            labels = {key: additional if name == smallest else name for key, name in labels.items()}
        labels = {key: name or additional for key, name in labels.items()}
    return labels


def build_resume(user, app_id=None, style="academic", budget=None):
    profile = snapshot(user)
    # The header is managed by the builder. Send only evidence for the resume body.
    evidence = {
        kind: [{key: value for key, value in row.items()
                if value and key not in {"location", "created_at", "updated_at", "user_id"}}
               for row in profile[kind]]
        for kind in SECTIONS if kind != "links" and profile.get(kind)
    }
    context = {"profile": evidence, "template": style,
               "body_font_pt": 12 if style == "engineering" else 11,
               "professional_summary": profile.get("summary") or None, "headline": profile.get("headline") or None}
    if budget:
        context["layout_points"] = budget.model_dump()
    title = "My resume"
    if app_id is not None:
        job = owned(app_id).job
        title = f"{job.title} - {job.company_name_raw}"[:180]
        posting = {}
        for column in job.__table__.columns:
            if column.name not in {"id", "user_id", "company_id"}:
                value = getattr(job, column.name)
                posting[column.name] = (
                    value if isinstance(value, (str, list, type(None))) else str(value)
                )
        context["job"] = posting
    if not evidence:
        abort(422, "Add profile experience, education, projects or skills before generating.")
    db.session.remove()
    selection = generate(
        """Build a substantial, grounded one-page resume. Use source profile facts for everything you write.
1. Identify the job's most important requirements. Without a job, target the career direction supported by the profile.
2. Read across the whole work history, projects, education and skills before selecting. When supported, represent
   2-3 distinct relevant roles. Give the strongest role 2-4 specific bullets and the next role 1-3, prioritizing
   another role's strongest evidence over a fifth similar bullet from the same role. Include transferable experience,
   worthwhile projects, relevant courses and credentials. For early-career candidates, draw on project and education
   detail when paid experience is thin. Avoid duplicate evidence and unrelated filler. A single role is fine when
   it is the only relevant one. A short profile can yield a short resume.
3. Score importance from 1 (useful extra) to 5 (indispensable evidence of a major requirement), across ALL sections.
   Score each bullet separately. In covers, use short, consistent labels for the specific job requirements
   evidenced by that item. Reuse the same label across items; use [] if none. On entries, tag only evidence
   visible in the title, credential or skill itself. Put bullet-specific requirements on their bullets.
   For example, a project titled "Lab monitor" might cover nothing by title; its FreeRTOS scheduling bullet
   could score 5 and cover ["RTOS"] for a firmware job. Prefer demonstrated results over keyword lists.
   Select relevant skills individually. Include descriptions only when they add distinct evidence.
   Choose up to three broad labels once in skill_groups, then give every skill the zero-based skill_group_index of
   its group. Combine related specialties, e.g. "Programming Languages" includes scripting, and "Hardware & Networking"
   can include several related tools. Use fewer groups or [] for a short list. When skill_groups is empty, use
   null indices. Use null for non-skills. Typically 8-15 relevant skills suffice when the profile supports them.
4. Budget in PDF points when layout_points is supplied. main and sidebar are available vertical space after the header.
   Entry keys are section:id. Header costs are shared by bullets of that entry, heading costs shared by a section.
   Bullet costs correspond to source lines in order. Courses and single-column skills can share a wrapped line.
   Portrait puts skills and languages in a separate sidebar. Academic and Engineering use one column.
   With layout_points, return a ranked pool of about one and a half pages when enough useful evidence exists.
   The fitter needs alternate roles, projects and bullets to fill space after it measures the actual text.
   Without layout_points, select the final one-page body directly and leave out overflow candidates.
5. Use only IDs from the indicated source entry. Return entries in intended display order; within work and education
   put current and recent entries first. List strongest bullets and most relevant courses first.
6. compact is optional: use null for a good original bullet. Otherwise lightly shorten it or use **bold** on one
   meaningful term. Preserve attribution, action, scope, technologies and outcome. Never invent numbers or borrow
   facts from the posting. The original remains available to the fitter.
7. Include a professional summary for both general and targeted resumes when the profile supports one. Write
   1-2 concise sentences (roughly 25-45 words) connecting the candidate's background and specific strengths.
   Use or lightly tailor professional_summary when supplied; a good existing summary can be returned verbatim.
   Otherwise synthesize it from their actual roles, projects, education and skills. Use null only if there is too
   little evidence for a meaningful summary. Do not assume titles, years of experience, outcomes or credentials.
   Do not describe the employer's desired qualifications as the candidate's or write generic objectives.""",
        context,
        ResumeSelection,
    )
    sections = {}

    def add(kind, entry):
        if kind not in sections:
            sections[kind] = {
                "id": str(uuid4()),
                "kind": kind,
                "label": {"summary": "Professional Summary", "educations": "Education", "experiences": "Experience"}.get(
                    kind, kind.replace("_", " ").title()
                ),
                "enabled": True,
                "entries": [],
            }
        sections[kind]["entries"].append(entry)

    priorities = {}
    summary = selection.summary or (profile.get("summary") or "").strip()
    if summary:
        add("summary", draft_entry("summary", {"summary": summary}))
    seen = set()
    picks = selection.entries
    if budget or not picks:
        picks = resume_candidate_pool(evidence, picks, context.get("job"))
    skill_labels = generated_skill_labels(picks, selection.skill_groups)
    for pick in picks:
        source = (pick.section, pick.source_id)
        if source in seen:
            abort(422, "The generated resume repeated an entry.")
        seen.add(source)
        (row,) = selected_rows(evidence.get(pick.section, []), [pick.source_id])
        lines = [
            r["content"] for r in selected_rows(row.get("lines", []), [b.line_id for b in pick.bullets])
        ]
        selected = draft_entry(pick.section, row, lines)
        if pick.section == "skills":
            selected["subtitle"] = skill_labels[pick.source_id]
        selected["location"] = ""
        ranking = {"importance": pick.importance, "covers": pick.covers, "bullets": {}}
        for line, choice in zip(selected["lines"], pick.bullets):
            compact = choice.compact
            # Quantified claims cannot acquire new numbers during compression.
            if compact and set(re.findall(r"\d+(?:[.,]\d+)*%?", compact)) - set(re.findall(r"\d+(?:[.,]\d+)*%?", line["text"])):
                compact = None
            ranking["bullets"][line["id"]] = {
                "importance": choice.importance, "compact": compact, "source_id": choice.line_id,
                "covers": choice.covers,
            }
        priorities[selected["id"]] = ranking
        courses = selected_rows(row.get("courses", []), pick.course_ids)
        if pick.section == "educations":
            selected["courses"] = [
                name for course in courses if (name := course.get("name") or course.get("code"))
            ]
        if not pick.include_description:
            selected["body"] = ""
        add(pick.section, selected)
    reserve_kinds = {pick.section for pick in picks[len(selection.entries):]}
    for kind in {"experiences", "educations"} & reserve_kinds:
        recency = {row["id"]: (bool(row.get("is_current")), row.get("start_date") or
                               row.get("end_date") or row.get("expected_graduation_date") or "") for row in evidence[kind]}
        sections[kind]["entries"].sort(key=lambda entry: recency[entry["sourceId"]], reverse=True)
    if not seen:
        abort(422, "No relevant profile evidence was selected. Add details and try again.")
    contact = {
        "email": profile["email"],
        "phone": profile["phone"] or "",
        "location": "",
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
    ), priorities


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
    draft, _ = build_resume(user, app_id)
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
