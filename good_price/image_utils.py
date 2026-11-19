import io
import logging
from pathlib import Path

from django.core.files.base import ContentFile
from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

logger = logging.getLogger(__name__)

# Register HEIC/HEIF support with Pillow so Django's ImageField accepts them.
register_heif_opener()

HEIF_EXTENSIONS = {'.heic', '.heif', '.heics', '.heifs'}


def process_uploaded_image(image_file, max_side=2400):
    """
    Process an uploaded image:
    - Images larger than `max_side` px on the longest edge are downscaled.
    - HEIC/HEIF files are converted to JPEG for web compatibility.
    - JPEG files are re-saved with compression (quality 85).
    - PNG files without transparency are converted to JPEG — PNG is the
      wrong format for photos and produces multi-MB files.
    - PNG files with transparency keep their format.

    Returns a ContentFile that can be assigned back to an ImageField.
    If processing fails, the original file is returned unchanged.
    """
    original_name = Path(getattr(image_file, 'name', 'image.jpg')).name
    ext = Path(original_name).suffix.lower()

    try:
        image_file.seek(0)
        content = image_file.read()
        if not content:
            return image_file

        image = Image.open(io.BytesIO(content))
        image = ImageOps.exif_transpose(image)

        if max(image.size) > max_side:
            image.thumbnail((max_side, max_side), Image.LANCZOS)

        output = io.BytesIO()

        has_alpha = (
            image.mode in ('RGBA', 'LA')
            or (image.mode == 'P' and 'transparency' in image.info)
        )

        if ext == '.png' and has_alpha:
            new_name = original_name
            image.save(output, format='PNG', optimize=True, compress_level=9)
        elif ext == '.png':
            new_name = _replace_extension(original_name, '.jpg')
            image.convert('RGB').save(output, format='JPEG', quality=85, optimize=True, progressive=True)
        elif ext in HEIF_EXTENSIONS:
            rgb_image = image.convert('RGB')
            new_name = _replace_extension(original_name, '.jpg')
            rgb_image.save(output, format='JPEG', quality=85, optimize=True, progressive=True)
        elif ext in ('.jpg', '.jpeg'):
            new_name = original_name
            rgb_image = image.convert('RGB')
            rgb_image.save(output, format='JPEG', quality=85, optimize=True, progressive=True)
        else:
            rgb_image = image.convert('RGB')
            new_name = _replace_extension(original_name, '.jpg')
            rgb_image.save(output, format='JPEG', quality=85, optimize=True, progressive=True)

        output.seek(0)
        return ContentFile(output.read(), name=new_name)

    except Exception as exc:
        logger.warning("Image processing failed for %s: %s", original_name, exc)
        image_file.seek(0)
        return image_file


def make_thumbnail(image_file, max_side=800):
    """
    Create a web-sized thumbnail (max `max_side` px on the longest edge) from
    an uploaded image file. Returns a JPEG ContentFile, or None on failure.
    """
    original_name = Path(getattr(image_file, 'name', 'image.jpg')).name
    try:
        image_file.seek(0)
        image = Image.open(io.BytesIO(image_file.read()))
        image = ImageOps.exif_transpose(image)
        image.thumbnail((max_side, max_side), Image.LANCZOS)

        output = io.BytesIO()
        image.convert('RGB').save(output, format='JPEG', quality=80, optimize=True, progressive=True)
        output.seek(0)
        return ContentFile(
            output.read(),
            name=_replace_extension(Path(original_name).stem + '_thumb', '.jpg'),
        )
    except Exception as exc:
        logger.warning("Thumbnail generation failed for %s: %s", original_name, exc)
        return None


def _replace_extension(filename, new_ext):
    if not new_ext.startswith('.'):
        new_ext = f'.{new_ext}'
    return Path(filename).stem + new_ext
