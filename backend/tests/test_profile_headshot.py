from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image


def upload(client, data, filename):
    return client.post("/api/profile/headshot", data={"file": (BytesIO(data), filename)})


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "HEIC", "HEIF"])
def test_profile_headshot_lifecycle(api, fmt):
    client, _, other = api
    if fmt.startswith("HEI"):
        data = (Path(__file__).parent / "fixtures/headshot.heic").read_bytes()
    else:
        image = BytesIO()
        Image.new("RGB", (80, 64), "blue").save(image, fmt)
        data = image.getvalue()
    result = upload(client, data, "Photo." + fmt.lower())
    assert result.status_code == 200, result.json
    key = result.json["headshot_key"]
    storage = client.application.extensions["storage_repository"]
    assert client.get("/api/profile").json["headshot_key"] == key
    downloaded = client.get("/api/profile/headshot")
    assert downloaded.mimetype == "image/png"
    assert storage.read(key) == downloaded.data
    with Image.open(BytesIO(downloaded.data)) as photo:
        assert photo.size == (512, 512)
    assert client.get("/api/profile/headshot", headers=other).status_code == 404
    assert upload(client, b"bad", "fake.jpg").status_code == 422
    assert client.get("/api/profile").json["headshot_key"] == key
    replaced = upload(client, data, "replacement." + fmt.lower()).json["headshot_key"]
    assert replaced != key and not storage.exists(key)
    assert client.delete("/api/profile/headshot").json["headshot_key"] is None
    assert not storage.exists(replaced)
    assert client.get("/api/profile/headshot").status_code == 404
