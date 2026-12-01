from flask import abort
from sqlalchemy.dialects.postgresql import insert

from app.extensions import db
from app.models.job_application import OutreachDraft
from app.schemas.ai import OutreachEmail
from app.services.ai_gateway import generate
from app.services.ai_workflows import snapshot


PROMPTS = {
    "coffee_chat": (
        "Ask for a 15-minute coffee chat or call to learn about the role. Focus on one "
        "interesting aspect of the work. Keep the introduction light and conversational. "
        "Omit the resume pitch. Aim for 50–75 words."
    ),
    "job_outreach": (
        "If the application is pending or draft, write a first approach about the opening "
        "and offer to share a resume. Otherwise, write a brief application follow-up. "
        "Only say the applicant submitted an application if the supplied status or date supports it. "
        "Use one concrete experience, project or achievement if it directly fits a requirement. "
        "If none fits, express interest in the work without claiming relevant experience. "
        "End with one appropriate next step. Aim for 60–100 words."
    ),
}


def generate_outreach(application, kind, recipient):
    if kind not in PROMPTS:
        abort(404, "Unknown outreach type.")
    # The unique key reserves only this type. Failed requests roll back the reservation.
    claim = (
        insert(OutreachDraft)
        .values(
            application_id=application.id,
            kind=kind,
            recipient=recipient,
            subject="",
            body="",
        )
        .on_conflict_do_nothing()
        .returning(OutreachDraft)
    )
    draft = db.session.scalar(claim)
    if draft is None:
        abort(409, "This outreach draft has already been generated.")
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
        "Write an outreach email in the applicant's voice addressed to the supplied recipient. "
        "Compare the profile with the posting. Use only clearly supported matches. With sparse data, "
        "keep it general. Never invent recipient details, a referral, prior contact, an attachment, "
        "or qualifications. Use a specific subject under 50 characters and 3–4 short sentences "
        "in plain text. Return the body without greeting or signature; the app adds them. "
        + PROMPTS[kind],
        {
            "recipient": recipient,
            "profile": profile,
            "job": posting,
            "status": application.status,
            "applied_at": application.applied_at.isoformat()
            if application.applied_at
            else None,
        },
        OutreachEmail,
    )
    name = " ".join(filter(None, (profile.get("first_name"), profile.get("last_name"))))
    closing = "\n\nBest,\n" + name if name else "\n\nThank you!"
    draft.subject = email.subject
    draft.body = f"Hi {recipient},\n\n{email.body}{closing}"
    result = draft.as_dict()
    db.session.commit()
    return result
