"""Miniatures (JPEG/PNG/HEIC/WebP via Pillow, RAW via l'aperçu intégré)."""

from __future__ import annotations

import hashlib
import io
import os
from pathlib import Path

from PIL import Image, ImageOps

from .exif import ET, ExifError
from .system import cache_dir

try:
    import pillow_heif

    pillow_heif.register_heif_opener()
except Exception:  # pragma: no cover - HEIC facultatif
    pass

THUMB_DIR = cache_dir() / "thumbs"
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
        _, out, _ = ET.run("-n", "-s3", "-Orientation", path)
        orientation = int(out.strip() or 1)
    except (ExifError, ValueError):
        pass
    for tag in ("-JpgFromRaw", "-PreviewImage", "-OtherImage", "-ThumbnailImage"):
        try:
            _, data, _ = ET.run_bytes("-b", tag, path)
        except ExifError:
            return None, orientation
        if data:
            try:
                img = Image.open(io.BytesIO(data))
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
            # « with » : le fichier est fermé tout de suite (sous Windows, un fichier
            # resté ouvert empêcherait exiftool de le réécrire)
            with Image.open(path) as src:
                src.draft("RGB", (size, size))  # décodage JPEG réduit, rapide
                src.load()
                img = ImageOps.exif_transpose(src)
                if img is src:
                    img = src.copy()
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
