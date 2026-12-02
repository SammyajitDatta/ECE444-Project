import re

from app.extensions import db
from app.models.job_application import OutreachDraft
from app.schemas.ai import OutreachEmail
from app.services.ai_gateway import generate
from app.services.ai_workflows import snapshot
from app.services.company_research import public_entry
from flask import abort

PROMPTS = {
    "coffee_chat": (
        "Write a conversational 50-75 word coffee chat invitation. Introduce the applicant in one "
        "short line. Pick one specific aspect of the team's work from the posting that they would "
        "like to learn about. Ask for 15 minutes to talk about that topic. Omit resume references, "
        "referral requests and interview pitches."
    ),
    "job_outreach": (
        "Mention the role by name and use a concise subject that identifies the opening. "
        "For a pending or draft application, express interest. For a submitted application, write a brief follow-up. "
        "Only say the applicant submitted an application if the supplied status or date supports it. "
        "Use one concrete experience, project or achievement if it directly fits a requirement. "
        "If none fits, express interest in the work without claiming relevant experience. "
        "The applicant will attach their resume before sending. Mention it once in natural first-person "
        "language, such as 'I've attached my resume for context.' Never offer or ask permission to send it. "
        "Close with one low-pressure invitation to discuss the role, unless the status calls for a simple "
        "thank-you. Aim for 60-100 words."
    ),
}


def current_draft(application, kind, revision):
    if kind not in PROMPTS:
        abort(404, "Unknown outreach type.")
    draft = db.session.get(OutreachDraft, (application.id, kind))
    if draft is None:
        abort(404, "No saved draft.")
    if revision != draft.as_dict()["revision"]:
        abort(409, "This draft changed. Reload the page to see the saved version.")
    return draft


def recipient_name(application, kind, options):
    if options.recipient:
        return options.recipient
    entry = public_entry((application.research or {}).get("contacts", {}), "contacts")
    if entry["outdated"] or not entry["result"]:
        abort(409, "Find contacts for the current company and position first.")
    groups = ["hiring"] if kind == "job_outreach" else ["hiring", "general"]
    contact = next(
        (
            person
            for group in groups
            for person in entry["result"][group]
            if person["id"] == options.contact_id
        ),
        None,
    )
    if not contact:
        abort(400, "Select an eligible contact from this application's latest search.")
    return contact["name"]


def generate_outreach(application, kind, options):
    if kind not in PROMPTS:
        abort(404, "Unknown outreach type.")
    # The route holds the application row lock until the draft is committed.
    if db.session.scalar(db.select(OutreachDraft.kind).where(
        OutreachDraft.application_id == application.id
    ).limit(1)):
        abort(409, "This application already has a generated draft.")
    recipient = recipient_name(application, kind, options)
    profile = snapshot(application.user)
    job = application.job
    posting = {
        key: getattr(job, key)
        for key in (
            "title",
            "company_name_raw",
            "description",
            "responsibilities",
            "requirements_text",
            "preferred_qualifications",
            "location",
            "employment_type",
        )
    }
    email = generate(
        "Write an outreach email in the applicant's voice. The recipient can change later. "
        "Keep their name, title and personal details out of the subject and body. "
        "Compare the profile with the posting. Use only clearly supported matches. With sparse data, "
        "keep it general. Never invent recipient details, a referral, prior contact, or qualifications. "
        "Skip stock openings, flattery and long skill lists. Use a specific subject under 50 characters and 3-4 short sentences "
        "in plain text. Return the body without greeting or signature; the app adds them. "
        + PROMPTS[kind],
        {
            "profile": profile,
            "job": posting,
            "status": application.status,
            "applied_at": application.applied_at.isoformat()
            if application.applied_at
            else None,
        },
        OutreachEmail,
    )
    return save_draft(application, kind, recipient, email.subject, email.body)


def template_outreach(application, kind, options):
    if kind not in PROMPTS:
        abort(404, "Unknown outreach type.")
    if db.session.get(OutreachDraft, (application.id, kind)):
        abort(409, "A draft is already saved for this message type.")
    other = "coffee_chat" if kind == "job_outreach" else "job_outreach"
    if db.session.get(OutreachDraft, (application.id, other)) is None:
        abort(409, "Choose the message type for your first draft.")
    recipient = recipient_name(application, kind, options)
    role = application.job.title
    company = application.job.company_name_raw
    if kind == "job_outreach":
        subject = f"{role} opening"
        body = (f"I'm reaching out about the {role} opening at {company}. "
                "I've attached my resume for context. I'd welcome a chance to discuss the role.")
    else:
        subject = f"Coffee chat about {company}"
        body = (f"I'm interested in the {role} role at {company} and would love to hear "
                "what the work looks like day to day. Would you have 15 minutes for a coffee chat?")
    if len(subject) > 49 or len(subject.splitlines()) != 1:
        subject = "Interest in the role" if kind == "job_outreach" else "Quick coffee chat?"
    return save_draft(application, kind, recipient, subject, body)


def save_draft(application, kind, recipient, subject, body):
    name = " ".join(filter(None, (application.user.first_name, application.user.last_name)))
    closing = "\n\nBest,\n" + name if name else "\n\nThank you!"
    draft = OutreachDraft(application_id=application.id, kind=kind)
    db.session.add(draft)
    draft.recipient = recipient
    draft.subject = subject
    draft.body = f"Hi {recipient},\n\n{body}{closing}"
    result = draft.as_dict()
    db.session.commit()
    return result


def refresh_recipient(application, kind, changes):
    draft = current_draft(application, kind, changes.revision)
    recipient = recipient_name(application, kind, changes)
    if recipient != draft.recipient:
        # Match the opening greeting only, preserving inline prose and the sender's signature.
        names = [draft.recipient, *draft.recipient.split(), "there"]
        previous_name = "|".join(re.escape(name) for name in names)
        greeting = re.match(
            rf"^(Hi|Hello|Hey|Dear|Good morning|Good afternoon|Good evening)\b"
            rf"(?:[ \t]+(?:(?:Dr|Ms|Mr|Mrs)\.?[ \t]+)?(?:{previous_name}))?"
            rf"(?=[,!.:\r\n]|$)",
            draft.body, re.IGNORECASE,
        )
        if greeting:
            draft.body = f"{greeting[1]} {recipient}" + draft.body[greeting.end():]
        else:
            draft.body = f"Hi {recipient},\n\n{draft.body}"
        draft.recipient = recipient
    result = draft.as_dict()
    db.session.commit()
    return result


def edit_outreach(application, kind, changes):
    draft = current_draft(application, kind, changes.revision)
    draft.subject = changes.subject
    draft.body = changes.body
    result = draft.as_dict()
    db.session.commit()
    return result
