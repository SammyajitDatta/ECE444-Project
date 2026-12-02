import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask
from flask_cors import CORS

from app.extensions import db, jwt
from app.repos.ai_repository import create_ai_repository
from app.repos.storage_repository import create_storage_repository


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

    @app.cli.command("init-db")
    def init_db():
        postgres = db.engine.dialect.name == "postgresql"
        if postgres:
            with db.engine.begin() as connection:
                connection.exec_driver_sql("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        db.create_all()
        if postgres:
            migration = env_path.parent / "migrations" / "20261201_application_research.sql"
            with db.engine.begin() as connection:
                connection.exec_driver_sql(migration.read_text(encoding="utf-8"))
                headshot = env_path.parent / "migrations" / "20261201_profile_headshot.sql"
                connection.exec_driver_sql(headshot.read_text(encoding="utf-8"))

    from app.routes import ai_routes, resume_routes  # noqa: F401 - attach routes to tracking
    from app.routes.application_routes import tracking
    from app.routes.auth_routes import auth_bp
    from app.routes.profile_routes import profile_bp

    app.register_blueprint(profile_bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(tracking)
    return app
