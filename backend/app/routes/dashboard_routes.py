from flask import g, jsonify
from sqlalchemy import func

from app.extensions import db
from app.models import Experience, Interview, Job, JobApplication, Skill, UserSkill
from app.models.common import utcnow
from app.routes.tracking_routes import tracking
from app.schemas.dashboard import Dashboard


@tracking.get("/dashboard")
def dashboard():
    owned = JobApplication.user_id == g.owner
    applications = (
        db.select(
            JobApplication.id,
            JobApplication.status,
            Job.title.label("position"),
            Job.company_name_raw.label("company"),
        )
        .join(JobApplication.job)
        .where(owned)
    )
    counts = db.session.execute(
        db.select(JobApplication.status, func.count())
        .where(owned)
        .group_by(JobApplication.status)
    ).all()
    recent = applications.order_by(
        JobApplication.created_at.desc(), JobApplication.id.desc()
    ).limit(5)
    follow_ups = (
        applications.add_columns(JobApplication.follow_up_at)
        .where(
            JobApplication.follow_up_at.is_not(None),
            JobApplication.status.not_in(
                ["accepted", "rejected", "withdrawn", "closed"]
            ),
        )
        .order_by(JobApplication.follow_up_at, JobApplication.id)
        .limit(3)
    )

    upcoming = (
        db.select(
            Interview.id,
            Interview.application_id,
            Interview.title,
            Interview.start_at,
            Job.company_name_raw.label("company"),
            Job.title.label("position"),
        )
        .join(Interview.application)
        .join(JobApplication.job)
        .where(
            owned,
            Interview.start_at >= utcnow(),
            Interview.status.in_(["scheduled", "rescheduled"]),
        )
    )
    skills = (
        db.select(Skill.name)
        .join(UserSkill.skill)
        .where(UserSkill.user_id == g.owner)
        .order_by(
            UserSkill.proficiency.desc().nulls_last(),
            Skill.name,
            UserSkill.id,
        )
        .limit(6)
    )
    experiences = (
        db.select(
            Experience.job_title, Experience.organization_name, Experience.is_current
        )
        .where(
            Experience.user_id == g.owner,
        )
        .order_by(
            Experience.is_current.is_(True).desc(),
            Experience.start_date.desc().nulls_last(),
            Experience.id.desc(),
        )
        .limit(3)
    )
    result = Dashboard(
        applications_by_status=dict(counts),
        recent_applications=db.session.execute(recent).mappings().all(),
        upcoming_count=db.session.scalar(
            db.select(func.count()).select_from(upcoming.subquery())
        ),
        upcoming_interviews=db.session.execute(
            upcoming.order_by(Interview.start_at, Interview.id).limit(3)
        )
        .mappings()
        .all(),
        follow_ups=db.session.execute(follow_ups).mappings().all(),
        skill_count=UserSkill.query.filter_by(user_id=g.owner).count(),
        skills=db.session.scalars(skills).all(),
        experience_count=Experience.query.filter_by(user_id=g.owner).count(),
        experiences=db.session.execute(experiences).mappings().all(),
    )
    response = jsonify(result.model_dump(mode="json"))
    response.cache_control.no_store = True
    return response
