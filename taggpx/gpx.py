"""Lecture de traces GPX et calcul de la position d'une photo par son horodatage."""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import gpxpy
import gpxpy.gpx


@dataclass(frozen=True)
class TrackPoint:
    time: datetime  # UTC, aware
    lat: float
    lon: float
    ele: float | None


@dataclass
class Match:
    lat: float
    lon: float
    ele: float | None
    time_utc: datetime
    method: str  # "exact" | "interpolated" | "nearest"
    delta_s: float  # écart au point GPX le plus proche


def parse_gpx(data: bytes | str) -> tuple[list[TrackPoint], list[list[tuple[float, float]]]]:
    """Points horodatés (triés) et segments pour l'affichage."""
    return _extract(_load(data))


def _load(data: bytes | str) -> gpxpy.gpx.GPX:
    if isinstance(data, bytes):
        data = data.decode("utf-8", errors="replace")
    return gpxpy.parse(data)


def _extract(g: gpxpy.gpx.GPX) -> tuple[list[TrackPoint], list[list[tuple[float, float]]]]:
    points: list[TrackPoint] = []
    segments: list[list[tuple[float, float]]] = []

    def add(p):
        if p.time is None:
            return
        t = p.time if p.time.tzinfo else p.time.replace(tzinfo=timezone.utc)
        points.append(TrackPoint(t.astimezone(timezone.utc), p.latitude, p.longitude, p.elevation))

    for trk in g.tracks:
        for seg in trk.segments:
            segments.append([(p.latitude, p.longitude) for p in seg.points])
            for p in seg.points:
                add(p)
    for rte in g.routes:
        segments.append([(p.latitude, p.longitude) for p in rte.points])
        for p in rte.points:
            add(p)
    for w in g.waypoints:
        add(w)
    points.sort(key=lambda p: p.time)
    return points, segments


class Track:
    """Ensemble de points GPX (plusieurs fichiers fusionnés)."""

    def __init__(self) -> None:
        self.points: list[TrackPoint] = []
        self.segments: list[list[tuple[float, float]]] = []
        self.files: list[str] = []
        self.gpx: list[gpxpy.gpx.GPX] = []
        self._times: list[datetime] = []

    def add(self, name: str, data: bytes | str) -> int:
        g = _load(data)
        pts, segs = _extract(g)
        self.gpx.append(g)
        self.points = sorted(self.points + pts, key=lambda p: p.time)
        self._times = [p.time for p in self.points]
        self.segments += segs
        self.files.append(name)
        return len(pts)

    def clear(self) -> None:
        self.__init__()

    def info(self, offset_s: float = 0) -> dict:
        """offset_s : décalage appliqué aux heures du GPX (secondes)."""
        shift = timedelta(seconds=offset_s)
        return {
            "files": self.files,
            "count": len(self.points),
            "offset": offset_s,
            "start": (self.points[0].time + shift).isoformat() if self.points else None,
            "end": (self.points[-1].time + shift).isoformat() if self.points else None,
            "segments": [_simplify(s) for s in self.segments],
        }

    def to_xml(self, offset_s: float = 0) -> str:
        """Toutes les traces chargées, fusionnées, heures décalées de offset_s secondes."""
        out = gpxpy.gpx.GPX()
        out.creator = "taggpx"
        for g in self.gpx:
            c = g.clone()
            if offset_s:
                c.adjust_time(timedelta(seconds=offset_s), all=True)
            out.tracks += c.tracks
            out.routes += c.routes
            out.waypoints += c.waypoints
        return out.to_xml(version="1.1")

    def locate(self, t: datetime, tolerance_s: float = 300, max_gap_s: float = 1800,
               offset_s: float = 0) -> Match | None:
        """Position à l'instant t (UTC).

        - offset_s : décalage à appliquer aux heures du GPX (ex. +3600 si la trace
          a été enregistrée avec une heure en retard d'une heure) ;
        - entre deux points espacés d'au plus max_gap_s : interpolation linéaire ;
        - sinon point le plus proche, s'il est à moins de tolerance_s.
        """
        if not self.points:
            return None
        photo_t = t.astimezone(timezone.utc)
        t = photo_t - timedelta(seconds=offset_s)
        i = bisect.bisect_left(self._times, t)
        if i < len(self.points) and self.points[i].time == t:
            p = self.points[i]
            return Match(p.lat, p.lon, p.ele, photo_t, "exact", 0.0)
        before = self.points[i - 1] if i > 0 else None
        after = self.points[i] if i < len(self.points) else None
        if before and after:
            gap = (after.time - before.time).total_seconds()
            d0 = (t - before.time).total_seconds()
            d1 = (after.time - t).total_seconds()
            if gap <= max_gap_s:
                f = d0 / gap
                lat = before.lat + (after.lat - before.lat) * f
                lon = _lerp_lon(before.lon, after.lon, f)
                ele = _lerp_opt(before.ele, after.ele, f)
                return Match(lat, lon, ele, photo_t, "interpolated", min(d0, d1))
            near, d = (before, d0) if d0 <= d1 else (after, d1)
        elif before:
            near, d = before, (t - before.time).total_seconds()
        else:
            near, d = after, (after.time - t).total_seconds()
        if d <= tolerance_s:
            return Match(near.lat, near.lon, near.ele, photo_t, "nearest", d)
        return None


def _lerp_opt(a: float | None, b: float | None, f: float) -> float | None:
    if a is None:
        return b
    if b is None:
        return a
    return a + (b - a) * f


def _lerp_lon(a: float, b: float, f: float) -> float:
    d = b - a
    if d > 180:
        d -= 360
    elif d < -180:
        d += 360
    r = a + d * f
    if r > 180:
        r -= 360
    elif r < -180:
        r += 360
    return r


def _simplify(seg: list[tuple[float, float]], max_points: int = 2000) -> list[tuple[float, float]]:
    if len(seg) <= max_points:
        return seg
    step = len(seg) / max_points
    out = [seg[int(i * step)] for i in range(max_points)]
    out.append(seg[-1])
    return out


# ---------------------------------------------------------------- horodatage des photos

_OFFSET_RE = re.compile(r"^([+-])(\d{1,2}):?(\d{2})$")


def parse_offset(s: str | None) -> timezone | None:
    if not s:
        return None
    s = s.strip()
    if s in ("Z", "+00:00", "-00:00"):
        return timezone.utc
    m = _OFFSET_RE.match(s)
    if not m:
        return None
    sign = 1 if m.group(1) == "+" else -1
    return timezone(sign * timedelta(hours=int(m.group(2)), minutes=int(m.group(3))))


def parse_exif_datetime(s: str) -> datetime | None:
    """'YYYY:MM:DD HH:MM:SS[.ss][+HH:MM|Z]' -> datetime (naïf ou aware)."""
    if not s:
        return None
    s = s.strip()
    m = re.match(r"^(\d{4})[:-](\d{2})[:-](\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?(?:\.\d+)?(Z|[+-]\d{2}:?\d{2})?$", s)
    if not m:
        return None
    y, mo, d, h, mi, sec, tz = m.groups()
    if int(y) == 0:
        return None
    dt = datetime(int(y), int(mo), int(d), int(h), int(mi), int(sec or 0))
    tzinfo = parse_offset(tz)
    return dt.replace(tzinfo=tzinfo) if tzinfo else dt


def photo_time_utc(datetime_str: str | None, offset_str: str | None, tz_name: str,
                   use_photo_offset: bool = True, camera_offset_s: float = 0) -> datetime | None:
    """Heure UTC d'une prise de vue.

    datetime_str : DateTimeOriginal (heure locale de l'appareil)
    offset_str   : OffsetTimeOriginal, utilisé si présent et use_photo_offset
    tz_name      : fuseau IANA (ex. 'Europe/Paris') sinon, avec heure d'été
    camera_offset_s : correction à ajouter à l'heure de l'appareil (dérive d'horloge)
    """
    dt = parse_exif_datetime(datetime_str or "")
    if dt is None:
        return None
    if dt.tzinfo is None or not use_photo_offset:
        dt = dt.replace(tzinfo=None)
        tz = parse_offset(offset_str) if use_photo_offset else None
        if tz is None:
            tz = parse_offset(tz_name) or ZoneInfo(tz_name)
        dt = dt.replace(tzinfo=tz)
    dt = dt + timedelta(seconds=camera_offset_s)
    return dt.astimezone(timezone.utc)
