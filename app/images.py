from pathlib import Path
from uuid import uuid4

from flask import current_app
from PIL import Image, ImageOps, UnidentifiedImageError


ALLOWED_EXTENSIONS = ("jpg", "jpeg", "png", "webp")
MAX_FILE_SIZE = 5 * 1024 * 1024

FORMAT_EXTENSIONS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}


class ImageUploadError(ValueError):
    pass


def upload_dir(subfolder: str) -> Path:
    path = Path(current_app.config["UPLOAD_FOLDER"]) / subfolder
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_image(file, subfolder: str, max_size=(800, 800), square=False):
    if file is None or not getattr(file, "filename", ""):
        return None

    extension = Path(file.filename).suffix.lower().lstrip(".")
    if extension not in ALLOWED_EXTENSIONS:
        raise ImageUploadError("Дозволені лише зображення JPG, PNG або WEBP.")

    try:
        with Image.open(file.stream) as probe:
            probe.verify()

        file.stream.seek(0)
        image = Image.open(file.stream)
        image_format = image.format

        if image_format not in FORMAT_EXTENSIONS:
            raise ImageUploadError("Дозволені лише зображення JPG, PNG або WEBP.")

        image = ImageOps.exif_transpose(image)
        if square:
            image = ImageOps.fit(image, max_size)
        else:
            image.thumbnail(max_size)
    except ImageUploadError:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise ImageUploadError("Файл пошкоджений або не є зображенням.")

    if image_format == "JPEG" and image.mode not in ("RGB", "L"):
        image = image.convert("RGB")

    filename = f"{uuid4().hex}.{FORMAT_EXTENSIONS[image_format]}"
    image.save(upload_dir(subfolder) / filename, format=image_format, optimize=True, quality=85)

    return filename


def delete_image(filename, subfolder: str) -> None:
    if not filename:
        return

    path = upload_dir(subfolder) / Path(filename).name
    if path.is_file():
        path.unlink()
