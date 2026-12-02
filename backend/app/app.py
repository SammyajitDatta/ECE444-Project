import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, jsonify
from flask_cors import CORS
from sqlalchemy import text

from app.extensions import db, jwt
from app.repos.ai_repository import create_ai_repository
from app.repos.storage_repository import create_storage_repository
from app.schemas.auth import HealthResponse


def create_app() -> Flask:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    load_dotenv(env_path)
    app = Flask(__name__, static_folder=None)
    app.config.update(
        SQLALCHEMY_DATABASE_URI=os.environ["DATABASE_URL"],
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        JWT_SECRET_KEY=os.environ["JWT_SECRET_KEY"],
        JWT_ACCESS_TOKEN_EXPIRES=timedelta(minutes=15),
        JWT_REFRESH_TOKEN_EXPIRES=timedelta(days=7),
        JWT_TOKEN_LOCATION=["headers", "cookies"],
        JWT_COOKIE_SECURE=not app.debug,
        JWT_COOKIE_HTTPONLY=True,
        JWT_COOKIE_SAMESITE="Lax",
        JWT_COOKIE_CSRF_PROTECT=True,
        JWT_REFRESH_COOKIE_PATH="/api/auth",
        GOOGLE_CLIENT_ID=os.getenv("GOOGLE_CLIENT_ID", "").strip(),
        FRONTEND_URL=os.getenv("FRONTEND_URL", "http://localhost:5173").rstrip("/"),
        PASSWORD_RESET_EMAIL_PROVIDER=os.getenv(
            "PASSWORD_RESET_EMAIL_PROVIDER", "smtp"
        ),
        GMAIL_OAUTH_CLIENT_ID=os.getenv("GMAIL_OAUTH_CLIENT_ID"),
        GMAIL_OAUTH_CLIENT_SECRET=os.getenv("GMAIL_OAUTH_CLIENT_SECRET"),
        GMAIL_OAUTH_REFRESH_TOKEN=os.getenv("GMAIL_OAUTH_REFRESH_TOKEN"),
        GMAIL_FROM=os.getenv("GMAIL_FROM"),
        SMTP_HOST=os.getenv("SMTP_HOST"),
        SMTP_PORT=int(os.getenv("SMTP_PORT") or 587),
        SMTP_USERNAME=os.getenv("SMTP_USERNAME"),
        SMTP_PASSWORD=os.getenv("SMTP_PASSWORD"),
        SMTP_FROM=os.getenv("SMTP_FROM") or os.getenv("SMTP_USERNAME"),
    )
    frontend_origin = os.getenv("FRONTEND_URL", "http://localhost:5173")
    CORS(
        app,
        resources={"/api/*": {"origins": [frontend_origin]}},
        supports_credentials=True,
    )
    db.init_app(app)
    jwt.init_app(app)
    app.extensions["ai_repository"] = create_ai_repository()
    app.extensions["storage_repository"] = create_storage_repository(env_path.parent)

    from app.seed_sample import seed_sample_user

    app.cli.add_command(seed_sample_user)

    @app.cli.command("init-db")
    def init_db():
        postgres = db.engine.dialect.name == "postgresql"
        if postgres:
            with db.engine.begin() as connection:
                connection.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        db.create_all()
        if postgres:
            with db.engine.begin() as connection:
                connection.exec_driver_sql(
                    r"""
                    DO $$ BEGIN
                      IF EXISTS (SELECT FROM information_schema.columns
                          WHERE table_schema = current_schema() AND table_name = 'user_skills'
                          AND column_name = 'proficiency' AND data_type = 'character varying') THEN
                        UPDATE user_skills SET notes = concat_ws(E'\n', nullif(notes, ''),
                            'Previous proficiency: ' || proficiency)
                          WHERE proficiency IS NOT NULL AND trim(proficiency) !~ '^[1-5]$';
                        ALTER TABLE user_skills ALTER COLUMN proficiency TYPE smallint USING
                          CASE WHEN trim(proficiency) ~ '^[1-5]$' THEN trim(proficiency)::smallint END;
                        ALTER TABLE user_skills ADD CONSTRAINT ck_skill_proficiency CHECK (proficiency BETWEEN 1 AND 5);
                      END IF;
                    END $$;
                """
                )
                connection.exec_driver_sql(
                    "INSERT INTO resume_exports (document_id, resume_id) "
                    "SELECT document_id, id FROM resumes WHERE document_id IS NOT NULL "
                    "ON CONFLICT (document_id) DO NOTHING"
                )
                for filename in ("20261201_job_posting_sections.sql", "20261201_interview_pending.sql", "20261201_interview_questions.sql", "20261201_application_research.sql", "20261201_outreach_drafts.sql", "20261201_profile_headshot.sql"):
                    migration = env_path.parent / "migrations" / filename
                    connection.execute(text(migration.read_text(encoding="utf-8")))


    from app.routes import ai_routes, dashboard_routes, resume_routes  # noqa: F401 - attach routes to the blueprints
    from app.routes.application_routes import tracking
    from app.routes.auth_routes import auth_bp
    from app.routes.profile_routes import profile_bp

    app.register_blueprint(tracking)
    app.register_blueprint(auth_bp)
    app.register_blueprint(profile_bp)

    @app.get("/api/health")
    def health():
        return jsonify(
            HealthResponse(status="ok", service="ApplyPilot API").model_dump()
        ), 200

    return app
