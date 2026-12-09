"""Parcours de dossiers et liste des photos prises en charge."""

from __future__ import annotations

import os
from pathlib import Path

from . import exif
from .i18n import _
from .system import default_pictures_dirs, roots

RAW_EXT = {
    ".dng", ".cr2", ".cr3", ".crw", ".nef", ".nrw", ".arw", ".srf", ".sr2", ".orf", ".rw2",
    ".raf", ".pef", ".srw", ".x3f", ".3fr", ".erf", ".kdc", ".mrw", ".iiq", ".rwl", ".mos", ".mef",
}
IMAGE_EXT = {
    ".jpg", ".jpeg", ".jpe", ".heic", ".heif", ".hif", ".avif", ".png", ".tif", ".tiff",
    ".webp", ".gif", ".jxl", ".jp2", ".psd", ".bmp",
}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".3gp"}
SUPPORTED = RAW_EXT | IMAGE_EXT | VIDEO_EXT


def is_supported(p: Path) -> bool:
    return p.suffix.lower() in SUPPORTED


def is_raw(p: str | Path) -> bool:
    return Path(p).suffix.lower() in RAW_EXT


def default_dir() -> str:
    for cand in default_pictures_dirs():
        if cand.is_dir():
            return str(cand)
    return str(Path.home())


def browse(directory: str) -> dict:
    d = Path(directory).expanduser().resolve()
    if not d.is_dir():
        raise FileNotFoundError(_("Folder not found: {path}", path=d))
    subdirs, files = [], []
    with os.scandir(d) as it:
        for e in it:
            if e.name.startswith("."):
                continue
            try:
                if e.is_dir():
                    subdirs.append(e.name)
                elif e.is_file() and is_supported(Path(e.name)):
                    files.append(e.path)
            except OSError:
                continue
    subdirs.sort(key=lambda s: s.lower())
    files.sort(key=lambda s: os.path.basename(s).lower())

    photos = entries(files)
    return {
        "dir": str(d),
        "parent": str(d.parent) if d.parent != d else None,
        # chemins complets : le séparateur dépend du système (\\ sous Windows)
        "subdirs": [{"name": n, "path": str(d / n)} for n in subdirs],
        "roots": roots(),
        "photos": photos,
    }


def entries(files: list[str]) -> list[dict]:
    """Infos d'affichage (date, GPS, lieu, sidecar…) pour une liste de photos."""
    summaries = exif.read_summaries(files) if files else {}

    # GPS éventuellement stocké dans un sidecar .xmp
    sidecars = {f: str(exif.sidecar_path(f)) for f in files
                if exif.sidecar_path(f) != Path(f) and exif.sidecar_path(f).exists()}
    sc_summ = exif.read_summaries(list(sidecars.values())) if sidecars else {}

    photos = []
    for f in files:
        s = dict(summaries.get(os.path.abspath(f), {}))
        sc = sidecars.get(f)
        if sc:
            ss = sc_summ.get(os.path.abspath(sc), {})
            for k in ("lat", "lon", "alt", "city", "country"):
                if ss.get(k) is not None:
                    s[k] = ss[k]
            s["has_gps"] = s.get("lat") is not None and s.get("lon") is not None
        try:
            mtime = max(os.stat(f).st_mtime_ns, os.stat(sc).st_mtime_ns if sc else 0)
        except OSError:
            mtime = 0
        photos.append({
            "path": f,
            "name": os.path.basename(f),
            "raw": is_raw(f),
            "sidecar": bool(sc),
            "mtime": str(mtime),
            **s,
        })
    return photos
