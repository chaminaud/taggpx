# taggpx — photo EXIF editor and geotagger
# Copyright (C) 2026 Hervé Chaminaud
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Operations used by the interface (reading, writing, geotagging…).

Each write function returns ``{"results": [...], "photos": [...]}``: the
per-file results and the refreshed display entries of the files touched.
These functions block (ExifTool, network): call them from a worker thread.
"""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from . import exif, geocode, library
from .gpx import Track, photo_time_utc
from .i18n import _


class ActionError(RuntimeError):
    pass


def check_photo(path: str) -> str:
    p = Path(path).expanduser()
    if not p.is_file():
        raise ActionError(_("File not found: {path}", path=path))
    if not library.is_supported(p):
        raise ActionError(_("Unsupported format: {ext}", ext=p.suffix))
    # absolute but not resolved: paths must match those listed by library.browse
    return os.path.abspath(p)


def check_photos(paths: list[str]) -> list[str]:
    if not paths:
        raise ActionError(_("No photo selected"))
    return [check_photo(p) for p in paths]


def _use_sidecar(path: str, sidecar: bool) -> bool:
    return sidecar and library.is_raw(path)


def _results(results: list[exif.WriteResult]) -> dict:
    return {"results": [r.as_dict() for r in results],
            "photos": library.entries([r.path for r in results])}


def status() -> dict:
    ok = exif.exiftool_available()
    version = None
    if ok:
        try:
            _status, version, _err = exif.ET.run("-ver")
            version = version.strip()
        except exif.ExifError:
            ok = False
    return {"exiftool": ok, "exiftool_version": version}


def read_meta(path: str) -> dict:
    p = check_photo(path)
    result = {"path": p, "groups": exif.read_all(p)}
    sc = exif.sidecar_path(p)
    if sc.exists():
        result["sidecar"] = {"path": str(sc), "groups": exif.read_all(str(sc))}
    return result


def write_meta(paths: list[str], tags: dict, backup: bool, sidecar: bool) -> dict:
    results = []
    for p in check_photos(paths):
        results += exif.write_tags([p], tags, backup, _use_sidecar(p, sidecar))
    return _results(results)


def shift_dates(paths: list[str], seconds: int, backup: bool, sidecar: bool) -> dict:
    return _results([exif.shift_dates(p, seconds, backup, _use_sidecar(p, sidecar))
                     for p in check_photos(paths)])


def clear_gps(paths: list[str], backup: bool, sidecar: bool) -> dict:
    return _results([exif.clear_gps(p, backup, _use_sidecar(p, sidecar)) for p in check_photos(paths)])


def geotag(items: list[dict], do_geocode: bool, lang: str, backup: bool, sidecar: bool) -> dict:
    """items: {path, lat, lon, alt?, time_utc?, direction?, location?}"""
    results = []
    for it in items:
        p = check_photo(it["path"])
        lat, lon = float(it["lat"]), float(it["lon"])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ActionError(_("Invalid coordinates"))
        location = it.get("location")
        note = ""
        if location is None and do_geocode:
            try:
                location = geocode.reverse(lat, lon, lang)
            except geocode.GeocodeError as e:
                note = _("(location not found: {err})", err=e)
        if location:
            location = {k: v for k, v in location.items() if k in exif.LOCATION_TAGS and v}
        t = it.get("time_utc")
        if isinstance(t, str):
            t = datetime.fromisoformat(t)
        r = exif.write_gps(p, lat, lon, it.get("alt"), t, it.get("direction"), location,
                           backup, _use_sidecar(p, sidecar))
        d = r.as_dict()
        d["location"] = location
        if note:
            d["message"] = f"{d['message']} {note}".strip()
        results.append(d)
    return {"results": results, "photos": library.entries([r["path"] for r in results])}


def source_photo(path: str) -> dict:
    """Position and location of a reference photo."""
    p = check_photo(path)
    info = exif.read_gps_and_location(p)
    if info["lat"] is None or info["lon"] is None:
        raise ActionError(_("This photo has no GPS coordinates"))
    return {"path": p, **info}


def load_gpx(track: Track, files: list[str]) -> list[str]:
    """Adds GPX files to the track; returns the error messages."""
    errors = []
    for f in files:
        name = Path(f).name
        try:
            n = track.add(name, Path(f).read_bytes())
            if n == 0:
                errors.append(_("{name}: no timestamped point", name=name))
        except Exception as e:  # gpxpy raises various exceptions
            errors.append(f"{name}: {e}")
    return errors


def gpx_match(track: Track, paths: list[str], tz: str, use_photo_offset: bool, camera_offset: float,
              tolerance: float, max_gap: float, gpx_offset: float) -> list[dict]:
    if not track.points:
        raise ActionError(_("No GPX track loaded"))
    paths = check_photos(paths)
    summaries = exif.read_summaries(paths)
    out = []
    for p in paths:
        s = summaries.get(p, {})
        try:
            t = photo_time_utc(s.get("datetime"), s.get("offset"), tz, use_photo_offset, camera_offset)
        except Exception as e:
            out.append({"path": p, "error": _("Invalid time zone: {err}", err=e)})
            continue
        if t is None:
            out.append({"path": p, "error": _("No capture date")})
            continue
        m = track.locate(t, tolerance, max_gap, gpx_offset)
        if m is None:
            out.append({"path": p, "time_utc": t.isoformat(), "error": _("Outside the track")})
            continue
        out.append({"path": p, "time_utc": t.isoformat(), "lat": m.lat, "lon": m.lon,
                    "alt": m.ele, "method": m.method, "delta_s": m.delta_s})
    return out
