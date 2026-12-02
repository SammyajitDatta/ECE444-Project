from time import time
from uuid import uuid4

from app.extensions import db
from app.services.outreach_contacts import (
    SEARCH_SECONDS,
    contact_groups,
    search_contacts,
)
from flask import abort, current_app

TOPICS = {
    "company": "Summarize the company's business, products or services, and customers using official sources.",
    "questions": "Find common interview questions for this employer and role. Distinguish questions reported "
    "by candidates from suggested practice questions. Never invent a candidate report.",
    "culture": "Summarize workplace culture and employee sentiment, including recurring positives and "
    "criticisms. Distinguish employer claims from independent reviews. Qualify team differences, "
    "recency and small samples. Only describe consensus supported by multiple accounts.",
}

RESEARCH_VERSION = 2


def research_context(job):
    context = {"company": job.company_name_raw, "position": job.title}
    for key in ("source_url", "location", "description", "responsibilities", "requirements_text"):
        value = getattr(job, key)
        if value:
            context[key] = value[:8192]
    return context


def invalidate(row):
    row.research = {
        topic: {"result": entry["result"], "outdated": True}
        for topic, entry in (row.research or {}).items()
        if entry.get("result")
    }


def public_entry(entry, topic=None):
    result = entry.get("result")
    return {
        "result": contact_groups(result) if topic == "contacts" and result else result,
        "outdated": bool(entry.get("result")) and (
            entry.get("outdated", False) or entry.get("version") != RESEARCH_VERSION
        ),
        "pending": entry.get("expires", 0) > time(),
    }


def store_entry(row, topic, entry):
    row.research = {**(row.research or {}), topic: entry}
    db.session.commit()


def generate_topic(load_locked, topic, company, position):
    if topic not in TOPICS and topic != "contacts":
        abort(404, "Unknown research topic.")
    row = load_locked()
    if not all(
        (value or "").strip() for value in (row.job.company_name_raw, row.job.title)
    ):
        abort(400, "Save a company and position before researching.")
    if (company, position) != (row.job.company_name_raw, row.job.title):
        abort(409, "The application changed. Reload it before researching.")
    entry = (row.research or {}).get(topic, {})
    if topic == "contacts" and entry.get("result"):
        return public_entry(entry, topic)
    if topic != "contacts" and entry.get("result") and not public_entry(entry)["outdated"]:
        abort(409, "Research is already saved for this company and position.")
    if public_entry(entry)["pending"]:
        abort(409, "Research is already in progress.")
    token = uuid4().hex
    context = research_context(row.job)
    if topic == "contacts":
        # Reserve the single lookup before calling the provider, even if a worker later exits.
        entry = {"version": RESEARCH_VERSION, "result": {
            "company": company, "position": position, "hiring": [], "general": [],
            "status": {"hiring": "error", "general": "error"},
        }}
    # Commit before the network call so other topics and application edits can proceed.
    lease_seconds = SEARCH_SECONDS + 5 if topic == "contacts" else 180
    store_entry(row, topic, {**entry, "token": token, "expires": time() + lease_seconds})
    try:
        repository = current_app.extensions["ai_repository"]
        if topic == "contacts":
            result = search_contacts(repository, context)
        else:
            result = repository.research(TOPICS[topic], context)
    except Exception:
        row = load_locked()
        if (row.research or {}).get(topic, {}).get("token") == token:
            store_entry(
                row,
                topic,
                {k: v for k, v in entry.items() if k not in {"expires", "token"}},
            )
        raise
    row = load_locked()
    if (row.research or {}).get(topic, {}).get("token") != token:
        abort(409, "The application changed during research. Reload the research tab.")
    entry = {"result": {**result, "company": company, "position": position}, "version": RESEARCH_VERSION}
    store_entry(row, topic, entry)
    return public_entry(entry, topic)
