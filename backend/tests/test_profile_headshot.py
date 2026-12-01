from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pytest
from flask import g
from PIL import Image
from werkzeug.datastructures import FileStorage
from werkzeug.exceptions import HTTPException

from app.models import User
from app.routes import profile_routes
from app.services import headshot


@pytest.mark.parametrize("fmt", ["JPEG", "PNG"])
def test_headshot_normalized_to_transparent_square(fmt):
    source = BytesIO()
    Image.new("RGB", (40, 20), "red").save(source, fmt)
    source.seek(0)
    result = headshot.headshot_png(FileStorage(source, "portrait"))
    with Image.open(BytesIO(result)) as image:
        assert (image.format, image.size, image.mode) == ("PNG", (512, 512), "RGBA")
        assert image.getpixel((0, 0))[3] == 0
        assert image.getpixel((256, 256))[3] == 255


@pytest.mark.parametrize("configured", [True, False])
def test_heic_decoder_boundary(configured, monkeypatch):
    data = (Path(__file__).parent / "fixtures" / "headshot.heic").read_bytes()
    monkeypatch.setattr(headshot.shutil, "which", lambda _: "unit-decoder" if configured else None)
    def convert(command, **options):
        assert Path(command[1]).read_bytes() == data and options["timeout"] == 30
        Image.new("RGB", (16, 16)).save(command[2], "PNG")
    run = Mock(side_effect=convert)
    monkeypatch.setattr(headshot.subprocess, "run", run)
    upload = FileStorage(BytesIO(data), "phone.heic")
    if configured:
        assert headshot.headshot_png(upload).startswith(b"\x89PNG")
        run.assert_called_once()
    else:
        with pytest.raises(HTTPException) as error:
            headshot.headshot_png(upload)
        assert error.value.code == 503
        run.assert_not_called()


@pytest.mark.parametrize("fail", [False, True])
def test_replacing_photo_cleans_up_correct_object(app, session, monkeypatch, fail):
    storage = Mock()
    user = User(id=7, headshot_key="headshots/7/original.png")
    monkeypatch.setattr(profile_routes, "get_storage_repository", lambda: storage)
    monkeypatch.setattr(profile_routes, "headshot_png", lambda _: b"converted")
    if fail:
        session.commit.side_effect = RuntimeError("write conflict")
    with app.test_request_context(method="POST"):
        g.user = user
        if fail:
            with pytest.raises(RuntimeError):
                profile_routes.profile_headshot()
            session.rollback.assert_called_once()
        else:
            assert profile_routes.profile_headshot().json["headshot_key"] == user.headshot_key
    new_key, data = storage.save.call_args.args
    assert new_key.startswith("headshots/7/") and data == b"converted"
    storage.delete.assert_called_once_with(new_key if fail else "headshots/7/original.png")
