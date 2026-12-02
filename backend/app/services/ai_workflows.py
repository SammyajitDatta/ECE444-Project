import re

from app.routes.application_routes import ApplicationFields
from app.schemas.ai import JobPosting
from app.services.ai_gateway import generate
from app.services.public_posting import hiring_target_range
from flask import abort
from pydantic import ValidationError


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
