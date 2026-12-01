from io import BytesIO
from pathlib import Path
import os
import shutil
import subprocess
from tempfile import TemporaryDirectory

from flask import abort
from PIL import Image, ImageDraw, ImageOps


MAX_UPLOAD = 20 * 1024 * 1024


def square_png(source):
    with Image.open(source, formats=("JPEG", "PNG")) as image:
        if image.width * image.height > 60_000_000:
            abort(422, "Choose a headshot under 60 megapixels.")
        upright = ImageOps.exif_transpose(image)
        photo = ImageOps.fit(upright.convert("RGBA"), (512, 512), Image.Resampling.LANCZOS)
        mask = Image.new("L", photo.size)
        ImageDraw.Draw(mask).ellipse((0, 0, 511, 511), fill=255)
        photo.putalpha(mask)
        photo.info.clear()
        buffer = BytesIO()
        photo.save(buffer, "PNG")
        return buffer.getvalue()


def headshot_png(upload):
    if not upload or not upload.filename:
        abort(400, "Choose a headshot to upload.")
    data = upload.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        abort(413, "Choose a headshot smaller than 20 MiB.")
    try:
        if data[4:8] != b"ftyp":
            return square_png(BytesIO(data))
        brands = data[8:12] + data[16:min(int.from_bytes(data[:4], "big"), 256)]
        if not any(brands[i:i+4] in (b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1")
                   for i in range(0, len(brands), 4)):
            abort(422, "Choose a PNG, JPEG, HEIC or HEIF image.")
        decoder = shutil.which(os.environ.get("HEIF_CONVERTER") or "heif-convert") or shutil.which("heif-dec")
        if not decoder:
            abort(503, "HEIF decoding is unavailable. Configure libheif or upload a JPEG or PNG.")
        with TemporaryDirectory() as directory:
            source = Path(directory) / "input.heic"
            target = Path(directory) / "photo.png"
            source.write_bytes(data)
            subprocess.run([decoder, str(source), str(target)], check=True, timeout=30,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            # Image collections may produce numbered files.
            output = target if target.exists() else next(iter(sorted(target.parent.glob("photo-*.png"))), target)
            return square_png(output)
    except (OSError, ValueError, Image.DecompressionBombError, subprocess.SubprocessError):
        abort(422, "Choose a readable PNG, JPEG, HEIC or HEIF image.")
