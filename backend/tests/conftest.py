import pytest
from app.app import create_app
from app.extensions import db
from sqlalchemy import BigInteger
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles


@compiles(BigInteger, "sqlite")
def sqlite_integer(*args, **kwargs):
    return "INTEGER"


@compiles(JSONB, "sqlite")
def sqlite_json(*args, **kwargs):
    return "JSON"


@pytest.fixture
def api(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_URL", "sqlite://")
    monkeypatch.setenv("MODE", "local")
    monkeypatch.setenv("DATA_PATH", str(tmp_path))
    monkeypatch.setenv("JWT_SECRET_KEY", "test-only-key-which-is-over-32-bytes")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    app = create_app()
    app.testing = True
    with app.app_context():
        db.create_all()
    client = app.test_client()
    tokens = []
    for name in ["first", "second"]:
        response = client.post(
            "/api/auth/register",
            json={"email": f"{name}@example.com", "password": "example-password"},
        )
        assert response.status_code == 201
        tokens.append("Bearer " + response.json["access_token"])
    client.environ_base["HTTP_AUTHORIZATION"] = tokens[0]
    return client, app.extensions["ai_repository"], {"Authorization": tokens[1]}
