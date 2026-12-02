from io import BytesIO
from uuid import uuid4

from app import models
from app.extensions import db
from app.schemas import profile as schema
from app.repos.storage_repository import get_storage_repository
from app.services.headshot import MAX_UPLOAD, headshot_png
from flask import Blueprint, current_app, g, jsonify, request, send_file
from flask_jwt_extended import get_jwt_identity, jwt_required
from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import DataError, IntegrityError
from werkzeug.exceptions import HTTPException, abort

profile_bp = Blueprint("profile", __name__, url_prefix="/api/profile")
SECTIONS = {
    "skills": (models.UserSkill, schema.UserSkillFields, schema.UserSkillResponse),
    "experiences": (
        models.Experience,
        schema.ExperienceFields,
        schema.ExperienceResponse,
    ),
    "educations": (models.Education, schema.EducationFields, schema.EducationResponse),
    "certifications": (
        models.Certification,
        schema.CertificationFields,
        schema.CertificationResponse,
    ),
    "awards": (models.Award, schema.AwardFields, schema.AwardResponse),
    "projects": (models.Project, schema.ProjectFields, schema.ProjectResponse),
    "publications": (
        models.Publication,
        schema.PublicationFields,
        schema.PublicationResponse,
    ),
    "extracurriculars": (
        models.Extracurricular,
        schema.ExtracurricularFields,
        schema.ExtracurricularResponse,
    ),
    "competitions": (
        models.Competition,
        schema.CompetitionFields,
        schema.CompetitionResponse,
    ),
    "languages": (models.Language, schema.LanguageFields, schema.LanguageResponse),
    "links": (models.UserLink, schema.UserLinkFields, schema.UserLinkResponse),
    "custom_sections": (
        models.CustomSection,
        schema.CustomSectionFields,
        schema.CustomSectionResponse,
    ),
}


@profile_bp.before_request
@jwt_required(locations=["headers"])
def load_user():
    lock = (
        request.method in {"POST", "PATCH", "DELETE"}
        and request.endpoint != "profile.import_resume_upload"
    )
    g.user = db.session.get(models.User, int(get_jwt_identity()), with_for_update=lock)
    if not g.user or not g.user.is_active:
        abort(403, "Account unavailable")


@profile_bp.errorhandler(HTTPException)
def http_error(error):
    return jsonify(
        schema.ErrorResponse(error=error.description).model_dump()
    ), error.code


@profile_bp.errorhandler(IntegrityError)
@profile_bp.errorhandler(DataError)
def database_error(error):
    db.session.rollback()
    if getattr(error.orig, "sqlstate", None) == "23505":
        message = (
            "Email already in use"
            if request.endpoint == "profile.profile"
            else "This entry already exists"
        )
        return jsonify(error=message), 409
    return jsonify(error="Invalid field value or related record"), 422


def changes(contract, existing=None):
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        abort(400, "Expected a JSON object")
    current = (
        {key: getattr(existing, key) for key in contract.model_fields}
        if existing is not None
        else {}
    )
    try:
        validated = contract.model_validate(current | body)
    except ValidationError as exc:
        issue = exc.errors(include_input=False)[0]
        abort(422, ".".join(map(str, issue["loc"])) + ": " + issue["msg"])
    return validated.model_dump(include=set(body))


def section_types(section):
    if section not in SECTIONS:
        abort(404, "Unknown profile section")
    return SECTIONS[section]


def sync_children(children, rows, model):
    remaining = {child.id: child for child in children}
    selected = []
    for position, fields in enumerate(rows):
        child_id = fields.pop("id", None)
        child = model() if child_id is None else remaining.pop(child_id, None)
        if child is None:
            abort(422, "An entry is duplicated or does not belong to this parent")
        if model is models.ProfileLine:
            child.position = position
        for key, value in fields.items():
            setattr(child, key, value)
        selected.append(child)
    children[:] = selected


def sync_award_links(links, ids, target, link_type, foreign_key):
    selected = set(ids)
    if selected and target.query.filter(
        target.user_id == g.user.id, target.id.in_(selected)
    ).count() != len(selected):
        abort(422, "A linked profile entry is unavailable")
    existing = {getattr(link, foreign_key): link for link in links}
    links[:] = [
        existing[key] if key in existing else link_type(**{foreign_key: key})
        for key in sorted(selected)
    ]


def apply_fields(item, values):
    if "lines" in values:
        sync_children(item.lines, values.pop("lines"), models.ProfileLine)
    if "courses" in values:
        sync_children(item.courses, values.pop("courses"), models.Course)
    if "education_ids" in values:
        sync_award_links(
            item.education_links,
            values.pop("education_ids"),
            models.Education,
            models.EducationAward,
            "education_id",
        )
    if "competition_ids" in values:
        sync_award_links(
            item.competition_links,
            values.pop("competition_ids"),
            models.Competition,
            models.CompetitionAward,
            "competition_id",
        )
    if isinstance(item, models.UserSkill) and "name" in values:
        name = values.pop("name")
        normalized = " ".join(name.lower().split())
        statement = insert(models.Skill).values(name=name, normalized_name=normalized)
        db.session.execute(
            statement.on_conflict_do_nothing(index_elements=["normalized_name"])
        )
        item.skill = models.Skill.query.filter_by(normalized_name=normalized).one()
    for key, value in values.items():
        setattr(item, key, value)


@profile_bp.route("", methods=["GET", "PATCH"])
def profile():
    if request.method == "PATCH":
        values = changes(schema.UserFields, g.user)
        if "email" in values:
            values["email"] = values["email"].casefold()
            if values["email"] != g.user.email:
                g.user.email_verified_at = None
        apply_fields(g.user, values)
        db.session.commit()
    return jsonify(
        schema.ProfileResponse.model_validate(g.user).model_dump(mode="json")
    )


@profile_bp.route("/headshot", methods=["GET", "POST", "DELETE"])
def profile_headshot():
    storage = get_storage_repository()
    old = g.user.headshot_key
    if request.method in {"GET", "HEAD"}:
        if not old or request.args.get("version", old) != old:
            abort(404, "Headshot unavailable.")
        try:
            data = storage.read(old)
        except FileNotFoundError:
            abort(404, "Headshot unavailable.")
        response = send_file(BytesIO(data), mimetype="image/png")
        response.cache_control.no_store = True
        return response

    key = None
    if request.method == "POST":
        request.max_content_length = MAX_UPLOAD + 64 * 1024
        data = headshot_png(request.files.get("file"))
        key = f"headshots/{g.user.id}/{uuid4().hex}.png"
        storage.save(key, data)
    try:
        g.user.headshot_key = key
        db.session.commit()
    except Exception:
        db.session.rollback()
        if key:
            storage.delete(key)
        raise
    if old:
        try:
            storage.delete(old)
        except Exception:
            current_app.logger.exception("Could not remove superseded headshot %s", old)
    return jsonify(headshot_key=key)


@profile_bp.route("/<section>", methods=["GET", "POST"])
def collection(section):
    model, fields, response = section_types(section)
    if request.method == "GET":
        rows = model.query.filter_by(user_id=g.user.id).order_by(model.id)
        return jsonify(
            [response.model_validate(row).model_dump(mode="json") for row in rows]
        )
    item = model(user_id=g.user.id)
    apply_fields(item, changes(fields))
    db.session.add(item)
    db.session.commit()
    return jsonify(response.model_validate(item).model_dump(mode="json")), 201


@profile_bp.route("/<section>/<int:item_id>", methods=["GET", "PATCH", "DELETE"])
def entry(section, item_id):
    model, fields, response = section_types(section)
    item = model.query.filter_by(id=item_id, user_id=g.user.id).first_or_404()
    if request.method == "DELETE":
        db.session.delete(item)
        db.session.commit()
        return "", 204
    if request.method == "PATCH":
        apply_fields(item, changes(fields, item))
        db.session.commit()
    return jsonify(response.model_validate(item).model_dump(mode="json"))
