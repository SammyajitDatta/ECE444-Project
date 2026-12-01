import os
from datetime import date, timedelta
from random import Random

import click
from sqlalchemy.dialects.postgresql import insert

from app.adapters.password_adapter import PasswordAdapter
from app.extensions import db
from app.models import (
    ApplicationStatusHistory,
    AuthIdentity,
    Award,
    Certification,
    Course,
    Education,
    EducationAward,
    Experience,
    Interview,
    Job,
    JobApplication,
    Language,
    ProfileLine,
    Project,
    Skill,
    User,
    UserLink,
    UserSkill,
)
from app.models.common import normalize_name, utcnow
from app.schemas.auth import SAMPLE_EMAIL


def bullets(*lines):
    return [ProfileLine(position=i, content=text) for i, text in enumerate(lines)]


def seed_profile(user):
    degree = Education(
        user=user,
        institution="Harbour Technical University",
        degree="Bachelor of Engineering",
        field_of_study="Software Engineering",
        qualification_type="degree",
        location="Toronto, ON",
        start_date=date(2019, 9, 1),
        end_date=date(2023, 5, 1),
        grade="3.8 / 4.0",
        courses=[
            Course(code=code, name=name, is_relevant=True)
            for code, name in [
                ["SE210", "Data Structures"],
                ["SE340", "Distributed Systems"],
                ["SE355", "Database Design"],
                ["SE420", "Software Testing"],
            ]
        ],
    )
    db.session.add_all(
        [
            degree,
            Education(
                user=user,
                institution="Lakeshore Polytechnic",
                degree="Graduate Certificate",
                field_of_study="Cloud Computing",
                qualification_type="certificate",
                location="Toronto, ON",
                start_date=date(2024, 9, 1),
                end_date=date(2025, 5, 1),
            ),
            Award(
                user=user,
                title="Systems Design Scholarship",
                issuer=degree.institution,
                date_received=date(2022, 10, 15),
                education_links=[EducationAward(education=degree)],
            ),
            Certification(
                user=user,
                name="Cloud Foundations",
                issuing_organization="Lakeshore Polytechnic",
                issue_date=date(2025, 4, 25),
                never_expires=True,
            ),
            Language(user=user, name="English", proficiency="Native"),
            Language(user=user, name="French", proficiency="Conversational"),
            UserLink(
                user=user,
                title="Technical blog",
                url="https://example.com/sampleuser/blog",
            ),
        ]
    )
    work = [
        (
            "Cedarline Analytics",
            "Software Engineer",
            date(2025, 6, 1),
            None,
            "full_time",
            [
                "Built **Flask APIs** for an analytics product serving 15,000 weekly users.",
                "Reduced dashboard load time by 32% with query plans and targeted caching.",
                "Set up request tracing and alerting for the on-call team.",
                "Partnered with designers to ship a React dashboard.",
                "Mentored two co-op students through their first production releases.",
            ],
        ),
        (
            "North Harbour Systems",
            "Platform Developer",
            date(2023, 6, 1),
            date(2025, 5, 31),
            "full_time",
            [
                "Moved batch workers to Docker and simplified local setup.",
                "Wrote rollback runbooks for service releases.",
                "Built CI checks for database migrations.",
                "Replaced a manual deployment checklist with automated smoke tests.",
            ],
        ),
        (
            "Maple Junction Labs",
            "Software Engineering Intern",
            date(2022, 5, 1),
            date(2022, 8, 31),
            "internship",
            [
                "Created accessible TypeScript form components.",
                "Added keyboard navigation to data tables.",
                "Instrumented API retries and timeout metrics.",
                "Documented component examples for new contributors.",
            ],
        ),
        (
            "Harbour Technical University",
            "Research Assistant",
            date(2021, 5, 1),
            date(2021, 8, 31),
            "research",
            [
                "Benchmarked routing algorithms on synthetic network traces.",
                "Built Python notebooks to reproduce performance results.",
                "Presented findings to the networking research group.",
                "Published a reusable test dataset for the next cohort.",
            ],
        ),
    ]
    for company, title, start, end, kind, lines in work:
        db.session.add(
            Experience(
                user=user,
                organization_name=company,
                job_title=title,
                experience_type=kind,
                location="Toronto, ON",
                start_date=start,
                end_date=end,
                is_current=end is None,
                lines=bullets(*lines),
            )
        )
    for name, description, lines in [
        [
            "Transit Reliability Dashboard",
            "A dashboard for exploring route delays.",
            [
                "Parsed public transit arrival data with Python.",
                "Designed a PostgreSQL schema for stops and routes.",
                "Built a React UI with user-selectable time windows.",
                "Added tests for missing arrival times.",
            ],
        ],
        [
            "Release Notes Assistant",
            "An open-source tool for writing release summaries.",
            [
                "Collected changes from commit metadata.",
                "Added Markdown export.",
                "Designed a CLI with structured output.",
                "Packaged the app using Docker.",
            ],
        ],
        [
            "Community Tool Library",
            "A lending tracker for a community workshop.",
            [
                "Built inventory and loan workflows in Flask.",
                "Added overdue reminders.",
                "Designed a mobile-friendly search interface.",
                "Documented deployment and backup steps.",
            ],
        ],
    ]:
        db.session.add(
            Project(
                user=user,
                name=name,
                role="Developer",
                description=description,
                project_url="https://example.com/sampleuser",
                lines=bullets(*lines),
            )
        )
    for category, names in [
        ["Programming", "Python,TypeScript,JavaScript,SQL,Go,Java,C++,Bash"],
        ["Frameworks", "React,Flask,FastAPI,Node.js,Express,pytest,Vitest"],
        [
            "Infrastructure",
            "PostgreSQL,Redis,Docker,Git,GitHub Actions,AWS,Terraform,Linux,OpenTelemetry",
        ],
    ]:
        for index, name in enumerate(names.split(",")):
            normalized = normalize_name(name)
            statement = insert(Skill).values(
                name=name, normalized_name=normalized, category=category
            )
            db.session.execute(
                statement.on_conflict_do_nothing(index_elements=[Skill.normalized_name])
            )
            skill = Skill.query.filter_by(normalized_name=normalized).one()
            db.session.add(
                UserSkill(
                    user=user,
                    skill=skill,
                    proficiency=5 - index % 5,
                    years_experience=1 + index % 5,
                )
            )


def seed_applications(user):
    random = Random(444)
    now = utcnow()
    statuses = (
        ["rejected"] * 61
        + ["withdrawn"] * 13
        + ["applied"] * 6
        + ["screening"] * 4
        + ["interviewing"] * 5
        + ["assessment"] * 3
        + ["offer"] * 2
        + ["accepted"] * 2
        + ["draft"] * 2
        + ["closed"] * 2
    )
    random.shuffle(statuses)
    locations = [
        "Toronto, ON",
        "Ottawa, ON",
        "Vancouver, BC",
        "Montreal, QC",
        "Remote, Canada",
    ]
    roles = [
        "Backend Developer",
        "Frontend Engineer",
        "Platform Engineer",
        "QA Automation Engineer",
        "Site Reliability Engineer",
        "Full Stack Developer",
        "Data Engineer",
    ]
    companies = [
        f"{prefix} {suffix}"
        for prefix in [
            "Alder",
            "Birch",
            "Cedar",
            "Douglas",
            "Elm",
            "Fir",
            "Hawthorn",
            "Juniper",
            "Larch",
            "Maple",
        ]
        for suffix in [
            "Analytics",
            "Cloud",
            "Digital",
            "Health",
            "Labs",
            "Logistics",
            "Mobility",
            "Robotics",
            "Software",
            "Systems",
        ]
    ]
    for index, (company, status) in enumerate(zip(companies, statuses), 1):
        title, location = random.choice(roles), random.choice(locations)
        source = random.choice(["Company careers", "LinkedIn", "Referral", "Job board"])
        posted = now - timedelta(days=random.randint(19, 180))
        applied = posted + timedelta(days=random.randint(1, 5))
        changed = applied + timedelta(days=random.randint(4, 12))
        salary = random.randrange(70000, 140001, 5000)
        notes = {
            "withdrawn": random.choice(
                [
                    "Declined the offer after accepting another role.",
                    "Withdrew after the recruiter confirmed the relocation requirement.",
                ]
            ),
            "closed": "The opening was closed.",
        }.get(
            status,
            "Review role responsibilities and team structure before following up.",
        )
        job = Job(
            user=user,
            company_name_raw=company,
            title=title,
            location=location,
            source=source,
            source_url=f"https://example.com/jobs/{index}",
            posted_at=posted,
            saved_at=applied,
            work_arrangement="remote"
            if location.startswith("Remote")
            else random.choice(["hybrid", "on_site"]),
            employment_type=random.choice(
                ["Full-time", "Full-time", "Contract", "Internship"]
            ),
            seniority_level=random.choice(["Junior", "Intermediate", "Senior"]),
            salary_min=salary,
            salary_max=salary + random.randint(10, 30) * 1000,
            salary_currency="CAD",
            salary_period="year",
            requirements_text="Experience with "
            + ", ".join(
                random.sample(["Python", "SQL", "React", "TypeScript", "Linux"], 3)
            )
            + ".",
            preferred_qualifications="Familiarity with "
            + " and ".join(random.sample(["AWS", "Docker", "Redis", "Terraform"], 2))
            + ".",
            benefits="\n".join(
                "- " + benefit
                for benefit in random.sample(
                    [
                        "Learning budget",
                        "Flexible hours",
                        "Dental coverage",
                        "Transit subsidy",
                    ],
                    2,
                )
            ),
            description=f"Join the {company} team as a {title}. Own a feature from design through release.",
            responsibilities="Collaborate across teams and write readable, tested code.",
        )
        offer = status in {"offer", "accepted"} or notes.startswith(
            "Declined the offer"
        )
        application = JobApplication(
            user=user,
            job=job,
            status=status,
            source=source,
            notes=notes,
            applied_at=None if status == "draft" else applied,
            last_status_at=applied if status in {"applied", "draft"} else changed,
            follow_up_at=now + timedelta(days=index % 9 + 1)
            if status in {"screening", "offer"}
            else None,
            rejection_reason=random.choice(
                [
                    "Moved forward with another candidate",
                    "Role requirements changed",
                    "Insufficient experience for the level",
                ]
            )
            if status == "rejected"
            else None,
            offer_salary=salary + 5000 if offer else None,
            offer_currency="CAD" if offer else None,
        )
        stages = [status] if status in {"applied", "draft"} else ["applied"]
        if status == "accepted" or notes.startswith("Declined the offer"):
            stages.append("offer")
        if status not in stages:
            stages.append(status)
        previous = None
        for offset, stage in enumerate(stages):
            application.status_history.append(
                ApplicationStatusHistory(
                    old_status=previous,
                    new_status=stage,
                    changed_at=applied
                    + (changed - applied) * offset / max(1, len(stages) - 1),
                )
            )
            previous = stage
        if status == "interviewing":
            for number, start, state, title in [
                (1, changed, "completed", "Recruiter screen"),
                (
                    2,
                    now + timedelta(days=index % 12 + 1),
                    "scheduled",
                    "Technical interview",
                ),
            ]:
                end = start + timedelta(minutes=45)
                application.interviews.append(
                    Interview(
                        round_number=number,
                        title=title,
                        status=state,
                        start_at=start,
                        end_at=end,
                        timezone_name="America/Toronto",
                        preparation_notes="Review the role, prepare a project walkthrough, and practice SQL joins.",
                        questions=[
                            "How did you measure the performance improvement?",
                            "What trade-offs did you consider?",
                        ],
                        feedback="Clear project walkthrough."
                        if state == "completed"
                        else None,
                        completed_at=end if state == "completed" else None,
                    )
                )
        db.session.add(application)


@click.command("seed-sample-user")
def seed_sample_user():
    if os.getenv(
        "MODE", "local"
    ).strip().lower() != "local" or db.engine.url.host not in {
        "localhost",
        "127.0.0.1",
        "::1",
    }:
        raise click.ClickException(
            "Run this command against a local development database."
        )
    if User.query.filter_by(email=SAMPLE_EMAIL).first():
        click.echo("The sample account already exists. No data was changed.")
        return
    user = User(
        email=SAMPLE_EMAIL,
        first_name="Morgan",
        last_name="Chen",
        phone="+1 416-555-0142",
        city="Toronto",
        region="Ontario",
        country="Canada",
        headline="Software Engineer | Backend & Platform",
        summary="Software engineer building reliable APIs and data tools. Experienced in **Python**, React, and PostgreSQL, with a focus on performance and developer tooling.",
        github_url="https://example.com/sampleuser/code",
        portfolio_url="https://example.com/sampleuser",
        linkedin_url="https://example.com/sampleuser/network",
        auth_identities=[
            AuthIdentity(
                provider="password",
                password_hash=PasswordAdapter().hash("SampleUser123"),
            )
        ],
    )
    try:
        db.session.add(user)
        seed_profile(user)
        seed_applications(user)
        db.session.commit()
    except Exception:
        db.session.rollback()
        raise
    click.echo("Created sampleuser with 100 applications and a populated profile.")
