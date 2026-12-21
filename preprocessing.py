"""Safe image decoding and the OpenCV preprocessing pipeline."""
import io

import cv2
import numpy as np
from PIL import Image, ImageFile

from .enhancement import enhance

MIN_SIDE = 64
MAX_PIXELS = 40_000_000
WORK_MAX_SIDE = 640
Image.MAX_IMAGE_PIXELS = MAX_PIXELS
ImageFile.LOAD_TRUNCATED_IMAGES = False

_FORMAT_FOR_EXT = {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG"}


class InvalidImageError(ValueError):
    """Raised when an uploaded file is not a safe, readable JPG/PNG image."""


def decode_image_bytes(data: bytes, ext: str):
    """Validate raw bytes and return a BGR uint8 array.

    Checks: non-empty, real format matches the extension (not just the name),
    file is not truncated/corrupt, dimensions are sane.
    """
    ext = (ext or "").lower().lstrip(".")
    if ext not in _FORMAT_FOR_EXT:
        raise InvalidImageError("Only JPG, JPEG and PNG files are allowed.")
    if not data:
        raise InvalidImageError("The uploaded file is empty.")
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt, size = probe.format, probe.size
            probe.verify()
        if fmt != _FORMAT_FOR_EXT[ext]:
            raise InvalidImageError("File content does not match its extension.")
        w, h = size
        if min(w, h) < MIN_SIDE:
            raise InvalidImageError(f"Image is too small (minimum {MIN_SIDE}px per side).")
        if w * h > MAX_PIXELS:
            raise InvalidImageError("Image resolution is too large.")
        with Image.open(io.BytesIO(data)) as full:
            full.load()  # raises on truncated data
    except InvalidImageError:
        raise
    except Exception as exc:  # PIL raises many different types
        raise InvalidImageError("The file is not a valid or readable image.") from exc
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise InvalidImageError("The image could not be decoded.")
    return img


def resize_max_side(img, max_side=WORK_MAX_SIDE):
    h, w = img.shape[:2]
    scale = max_side / max(h, w)
    if scale >= 1:
        return img.copy()
    return cv2.resize(img, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)


def to_gray(img):
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img.copy()


def reduce_noise(gray):
    return cv2.fastNlMeansDenoising(gray, None, h=8, templateWindowSize=7, searchWindowSize=21)


def detect_edges(gray):
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    med = float(np.median(blurred))
    lo, hi = int(max(0, 0.66 * med)), int(min(255, 1.33 * med))
    return cv2.Canny(blurred, lo, max(hi, lo + 1))


def threshold_otsu(gray):
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    _, binary = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return binary


def run_pipeline(bgr):
    """Return every preprocessing stage as a dict of uint8 images."""
    original = resize_max_side(bgr)
    gray = to_gray(original)
    denoised = reduce_noise(gray)
    enhanced = enhance(denoised)
    return {
        "original": original,
        "gray": gray,
        "denoised": denoised,
        "enhanced": enhanced,
        "edges": detect_edges(enhanced),
        "threshold": threshold_otsu(enhanced),
        "difference": cv2.normalize(cv2.absdiff(gray, enhanced), None, 0, 255, cv2.NORM_MINMAX),
    }
