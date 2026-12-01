from time import time
from uuid import uuid4

from flask import abort, current_app

from app.extensions import db

TOPICS = {
    "company": "Summarize the company's business, products or services, and customers using official sources.",
    "questions": "Find common interview questions for this employer and role. Distinguish questions reported "
    "by candidates from suggested practice questions. Never invent a candidate report.",
    "culture": "Summarize workplace culture and employee sentiment, including recurring positives and "
    "criticisms. Distinguish employer claims from independent reviews. Qualify team differences, "
    "recency and small samples. Only describe consensus supported by multiple accounts.",
}


def invalidate(row):
    row.research = {
        topic: {"result": entry["result"], "outdated": True}
        for topic, entry in (row.research or {}).items()
        if entry.get("result")
    }


def public_entry(entry):
    return {
        "result": entry.get("result"),
        "outdated": entry.get("outdated", False),
        "pending": entry.get("expires", 0) > time(),
    }


def store_entry(row, topic, entry):
    row.research = {**(row.research or {}), topic: entry}
    db.session.commit()


def generate_topic(load_locked, topic, company, position):
    if topic not in TOPICS:
        abort(404, "Unknown research topic.")
    row = load_locked()
    if not all(
        (value or "").strip() for value in (row.job.company_name_raw, row.job.title)
    ):
        abort(400, "Save a company and position before researching.")
    if (company, position) != (row.job.company_name_raw, row.job.title):
        abort(409, "The application changed. Reload it before researching.")
    entry = (row.research or {}).get(topic, {})
    if entry.get("result") and not entry.get("outdated"):
        abort(409, "Research is already saved for this company and position.")
    if public_entry(entry)["pending"]:
        abort(409, "Research is already in progress.")
    token = uuid4().hex
    # Commit before the network call so other topics and application edits can proceed.
    store_entry(row, topic, {**entry, "token": token, "expires": time() + 180})
    try:
        result = current_app.extensions["ai_repository"].research(
            TOPICS[topic], company, position
        )
    except Exception:
        row = load_locked()
        if (row.research or {}).get(topic, {}).get("token") == token:
            store_entry(
                row,
                topic,
                {
                    "result": entry.get("result"),
                    "outdated": entry.get("outdated", False),
                },
            )
        raise
    row = load_locked()
    if (row.research or {}).get(topic, {}).get("token") != token:
        abort(409, "The application changed during research. Reload the research tab.")
    entry = {"result": {**result, "company": company, "position": position}}
    store_entry(row, topic, entry)
    return public_entry(entry)
