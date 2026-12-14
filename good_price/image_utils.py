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
    an uploaded image file. WebP keeps transparency while staying much smaller
    than PNG; JPEG/PNG remain fallbacks for Pillow builds without WebP support.
    """
    original_name = Path(getattr(image_file, 'name', 'image.jpg')).name
    try:
        image_file.seek(0)
        image = Image.open(io.BytesIO(image_file.read()))
        image = ImageOps.exif_transpose(image)
        image.thumbnail((max_side, max_side), Image.LANCZOS)

        has_alpha = (
            image.mode in ('RGBA', 'LA')
            or (image.mode == 'P' and 'transparency' in image.info)
        )

        output = io.BytesIO()
        ext = '.webp'
        try:
            webp_image = image if image.mode in ('RGB', 'RGBA') else image.convert('RGBA' if has_alpha else 'RGB')
            webp_image.save(output, format='WEBP', quality=80)
        except (KeyError, OSError, ValueError):
            output = io.BytesIO()
            if has_alpha:
                image.save(output, format='PNG', optimize=True)
                ext = '.png'
            else:
                image.convert('RGB').save(output, format='JPEG', quality=80, optimize=True, progressive=True)
                ext = '.jpg'
        output.seek(0)
        return ContentFile(
            output.read(),
            name=_replace_extension(Path(original_name).stem + '_thumb', ext),
        )
    except Exception as exc:
        logger.warning("Thumbnail generation failed for %s: %s", original_name, exc)
        return None


_BG_MODEL_URLS = {
    'u2netp': 'https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2netp.onnx',
    'u2net': 'https://github.com/danielgatis/rembg/releases/download/v0.0.0/u2net.onnx',
}
_BG_MODEL_MIN_SIZE = {'u2netp': 1_000_000, 'u2net': 100_000_000}
_U2NET_INPUT_SIZE = 320

_bg_session = None


def _bg_model_name():
    """Production runs full u2net (~170 MB, better cuts); local dev and
    tests default to lightweight u2netp (~4.7 MB). BG_REMOVAL_MODEL
    overrides either."""
    from django.conf import settings

    name = getattr(settings, 'BG_REMOVAL_MODEL', 'u2net')
    return name if name in _BG_MODEL_URLS else 'u2net'


def _ensure_bg_model():
    """Download the configured ONNX model on first use."""
    import urllib.request

    name = _bg_model_name()
    model_dir = Path.home() / '.u2net'
    model_path = model_dir / f'{name}.onnx'
    if model_path.exists() and model_path.stat().st_size > _BG_MODEL_MIN_SIZE[name]:
        return model_path

    model_dir.mkdir(parents=True, exist_ok=True)
    tmp_path = model_dir / f'{name}.part'
    urllib.request.urlretrieve(_BG_MODEL_URLS[name], tmp_path)
    tmp_path.replace(model_path)
    return model_path


def _get_bg_session():
    """Lazily create the ONNX session so the model only loads when the
    admin actually clicks Remove BG."""
    global _bg_session
    if _bg_session is None:
        import onnxruntime as ort

        _bg_session = ort.InferenceSession(
            str(_ensure_bg_model()),
            providers=['CPUExecutionProvider'],
        )
    return _bg_session


def fetch_remote_image(url, max_bytes=15 * 1024 * 1024, timeout=15):
    """
    Download a remote image URL (used by CSV-imported product images that
    live in the `image` URL field rather than `image_file`). Returns a
    ContentFile, or None on failure.
    """
    if not url or not url.lower().startswith(('http://', 'https://')):
        return None
    try:
        from urllib.request import Request, urlopen

        request = Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urlopen(request, timeout=timeout) as response:
            data = response.read(max_bytes + 1)
        if not data or len(data) > max_bytes:
            return None
        name = Path(url.split('?')[0]).name or 'image.jpg'
        return ContentFile(data, name=name)
    except Exception as exc:
        logger.warning("Could not fetch remote image %s: %s", url, exc)
        return None


def remove_background(image_file):
    """
    Remove the background from an image by running the u2netp saliency
    model (the same lightweight model rembg uses). Returns a transparent
    PNG ContentFile, or None on failure (e.g. onnxruntime not installed or
    the model could not be downloaded).
    """
    original_name = Path(getattr(image_file, 'name', 'image.jpg')).name
    try:
        import numpy as np

        image_file.seek(0)
        content = image_file.read()
        if not content:
            return None

        image = Image.open(io.BytesIO(content))
        image = ImageOps.exif_transpose(image).convert('RGB')
        original_size = image.size

        # u2net preprocessing: 320x320, ImageNet normalization, NCHW float32
        resized = image.resize((_U2NET_INPUT_SIZE, _U2NET_INPUT_SIZE), Image.LANCZOS)
        tensor = np.asarray(resized, dtype=np.float32) / 255.0
        tensor = (tensor - np.array([0.485, 0.456, 0.406], dtype=np.float32)) \
            / np.array([0.229, 0.224, 0.225], dtype=np.float32)
        tensor = tensor.transpose(2, 0, 1)[np.newaxis, :, :, :]

        session = _get_bg_session()
        input_name = session.get_inputs()[0].name
        saliency = session.run(None, {input_name: tensor})[0][0, 0]

        span = float(saliency.max() - saliency.min())
        saliency = (saliency - saliency.min()) / span if span > 1e-8 else saliency
        mask = Image.fromarray((saliency * 255).astype(np.uint8))
        mask = mask.resize(original_size, Image.LANCZOS)

        rgba = image.convert('RGBA')
        rgba.putalpha(mask)

        output = io.BytesIO()
        rgba.save(output, format='PNG', optimize=True)
        output.seek(0)
        return ContentFile(
            output.read(),
            name=_replace_extension(Path(original_name).stem + '_nobg', '.png'),
        )
    except Exception as exc:
        logger.warning("Background removal failed for %s: %s", original_name, exc)
        return None


def _replace_extension(filename, new_ext):
    if not new_ext.startswith('.'):
        new_ext = f'.{new_ext}'
    return Path(filename).stem + new_ext
