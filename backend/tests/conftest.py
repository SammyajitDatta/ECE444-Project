"""Unit-test boundaries are active before pytest imports any test modules."""
import getpass
import os
import sys
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock

import pytest


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    # On Windows a sandbox may inherit USERNAME from the launching account.
    # Use the process account for both pytest's temporary files and its cache.
    account = os.getlogin() if os.name == "nt" else getpass.getuser()
    # Inherit only the operating-system settings needed by Python and temporary files.
    keep = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG",
            "LC_ALL", "TZ", "VIRTUAL_ENV", "PYTHONPATH", "PYTEST_CURRENT_TEST"}
    for name in list(os.environ):
        if name.upper() not in keep:
            del os.environ[name]
    os.environ.update(USER=account, PYTHON_DOTENV_DISABLED="1", AWS_EC2_METADATA_DISABLED="true",
                      AWS_CONFIG_FILE=os.devnull, AWS_SHARED_CREDENTIALS_FILE=os.devnull)

    def offline(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto",
                     "socket.sendmsg", "sqlite3.connect"}:
            raise AssertionError(f"Unexpected I/O during a unit test: {event}")
        if event == "open" and isinstance(args[0], (str, bytes)):
            name = Path(os.fsdecode(args[0])).name.lower()
            if name == ".env" or name.startswith(".env."):
                raise AssertionError("Unit tests cannot read dotenv files")

    sys.addaudithook(offline)


@pytest.fixture
def app():
    from flask import Flask
    return Flask("unit-tests", static_folder=None)


@pytest.fixture
def session(monkeypatch):
    from app.extensions import db
    fake = MagicMock(name="database_session")
    monkeypatch.setattr(db, "session", fake)
    # Route both Model.query and db.session.query through the same test double.
    monkeypatch.setattr(db.Model, "query_class", lambda model, **kwargs: fake.query(model))
    return fake


@pytest.fixture
def pdf_bytes():
    from pypdf import PdfWriter
    output = BytesIO()
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    writer.write(output)
    return output.getvalue()
