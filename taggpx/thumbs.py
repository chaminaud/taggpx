"""Miniatures (JPEG/PNG/HEIC/WebP via Pillow, RAW via l'aperçu intégré)."""

from __future__ import annotations

import hashlib
import io
import os
import subprocess
from pathlib import Path

from PIL import Image, ImageOps

from .exif import EXIFTOOL_BIN
from .geocode import CACHE_DIR

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except Exception:  # pragma: no cover - HEIC facultatif
    pass

THUMB_DIR = CACHE_DIR / "thumbs"
SIZES = (320, 1280)

PLACEHOLDER = (
    b'<svg xmlns="http://www.w3.org/2000/svg" width="160" height="120" viewBox="0 0 160 120">'
    b'<rect width="160" height="120" fill="#2a2f36"/>'
    b'<text x="80" y="66" font-family="sans-serif" font-size="14" fill="#8b949e" '
    b'text-anchor="middle">aper\xc3\xa7u indisponible</text></svg>'
)

_ROTATE = {3: Image.Transpose.ROTATE_180, 6: Image.Transpose.ROTATE_270, 8: Image.Transpose.ROTATE_90}


def _key(path: str, size: int) -> Path:
    st = os.stat(path)
    h = hashlib.sha1(f"{path}|{st.st_mtime_ns}|{st.st_size}|{size}".encode()).hexdigest()
    return THUMB_DIR / f"{h}.jpg"


def _embedded_preview(path: str) -> tuple[Image.Image | None, int]:
    """Aperçu JPEG intégré (RAW, vidéos…) + orientation du fichier."""
    orientation = 1
    try:
        r = subprocess.run([EXIFTOOL_BIN, "-n", "-s3", "-Orientation", path],
                           capture_output=True, timeout=20)
        orientation = int(r.stdout.strip() or 1)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    for tag in ("-JpgFromRaw", "-PreviewImage", "-OtherImage", "-ThumbnailImage"):
        try:
            r = subprocess.run([EXIFTOOL_BIN, "-b", tag, path], capture_output=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return None, orientation
        if r.stdout:
            try:
                img = Image.open(io.BytesIO(r.stdout))
                img.load()
                return img, orientation
            except Exception:
                continue
    return None, orientation


def thumbnail(path: str, size: int = 320) -> tuple[bytes, str]:
    """Renvoie (contenu, type MIME)."""
    size = min(SIZES, key=lambda s: abs(s - size))
    try:
        cache = _key(path, size)
    except OSError:
        return PLACEHOLDER, "image/svg+xml"
    if cache.exists():
        return cache.read_bytes(), "image/jpeg"

    img = None
    from .library import is_raw

    if not is_raw(path):
        try:
            img = Image.open(path)
            img.draft("RGB", (size, size))  # décodage JPEG réduit, rapide
            img = ImageOps.exif_transpose(img)
        except Exception:
            img = None
    if img is None:
        img, orientation = _embedded_preview(path)
        if img is not None:
            if img.getexif().get(0x0112, 1) == 1 and orientation in _ROTATE:
                img = img.transpose(_ROTATE[orientation])
            else:
                img = ImageOps.exif_transpose(img)
    if img is None:
        return PLACEHOLDER, "image/svg+xml"

    img.thumbnail((size, size))
    if img.mode not in ("RGB", "L"):
        bg = Image.new("RGB", img.size, (42, 47, 54))
        rgba = img.convert("RGBA")
        bg.paste(rgba, mask=rgba.getchannel("A"))
        img = bg
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    data = buf.getvalue()
    try:
        THUMB_DIR.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(data)
    except OSError:
        pass
    return data, "image/jpeg"
