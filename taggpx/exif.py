"""Lecture / écriture des métadonnées via ExifTool (processus persistant)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .i18n import _
from .system import exiftool_command, popen_kwargs

XMP_SIDECAR_TEMPLATE = (
    "<?xpacket begin='﻿' id='W5M0MpCehiHzreSzNTczkc9d'?>\n"
    "<x:xmpmeta xmlns:x='adobe:ns:meta/'>\n"
    "<rdf:RDF xmlns:rdf='http://www.w3.org/1999/02/22-rdf-syntax-ns#'>\n"
    "</rdf:RDF>\n"
    "</x:xmpmeta>\n"
    "<?xpacket end='w'?>\n"
)

# Champs de localisation : clé logique -> tags écrits
LOCATION_TAGS = {
    "city": ["XMP-photoshop:City", "IPTC:City"],
    "state": ["XMP-photoshop:State", "IPTC:Province-State"],
    "country": ["XMP-photoshop:Country", "IPTC:Country-PrimaryLocationName"],
    "country_code": ["XMP-iptcCore:CountryCode", "IPTC:Country-PrimaryLocationCode"],
    "sublocation": ["XMP-iptcCore:Location", "IPTC:Sub-location"],
}

# Tags lus pour retrouver la localisation (ordre de préférence)
LOCATION_READ = {
    "city": ["XMP-photoshop:City", "IPTC:City"],
    "state": ["XMP-photoshop:State", "IPTC:Province-State"],
    "country": ["XMP-photoshop:Country", "IPTC:Country-PrimaryLocationName"],
    "country_code": ["XMP-iptcCore:CountryCode", "IPTC:Country-PrimaryLocationCode"],
    "sublocation": ["XMP-iptcCore:Location", "IPTC:Sub-location"],
}


class ExifError(RuntimeError):
    pass


@dataclass
class WriteResult:
    path: str
    ok: bool
    message: str = ""

    def as_dict(self) -> dict:
        return {"path": self.path, "ok": self.ok, "message": self.message}


def exiftool_available() -> bool:
    return exiftool_command() is not None


class _Pipe(threading.Thread):
    """Lit en continu un flux du processus (fonctionne aussi sous Windows,
    où select() n'accepte pas les tubes)."""

    def __init__(self, stream) -> None:
        super().__init__(daemon=True)
        self.stream = stream
        self.buf = bytearray()
        self.eof = False
        self.cond = threading.Condition()

    def run(self) -> None:
        fd = self.stream.fileno()
        while True:
            try:
                chunk = os.read(fd, 65536)
            except OSError:
                chunk = b""
            with self.cond:
                if chunk:
                    self.buf += chunk
                else:
                    self.eof = True
                self.cond.notify_all()
            if not chunk:
                return

    def take_until(self, pattern: re.Pattern, proc: subprocess.Popen) -> tuple[bytes, re.Match]:
        """Attend que le tampon contienne pattern ; renvoie ce qui précède et la correspondance."""
        with self.cond:
            while True:
                m = pattern.search(bytes(self.buf))  # copie : le tampon est tronqué juste après
                if m:
                    data = m.string[: m.start()]
                    del self.buf[: m.end()]
                    return data, m
                if self.eof:  # le processus s'est arrêté (ses flux se ferment)
                    raise ExifError(_("unexpected end of stream (code {code})", code=proc.poll()))
                self.cond.wait(1.0)


class ExifTool:
    """Processus exiftool -stay_open partagé, thread-safe.

    - isolé du Ctrl+C du terminal : il n'est pas tué au milieu d'une commande
      (l'appli s'arrête proprement puis le ferme) ;
    - si le processus meurt quand même, l'appel échoue (ExifError) au lieu de
      bloquer, et il est relancé à l'appel suivant.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: subprocess.Popen | None = None
        self._out: _Pipe | None = None
        self._err: _Pipe | None = None
        self._seq = 0

    def _ensure(self) -> subprocess.Popen:
        if self._proc is None or self._proc.poll() is not None:
            cmd = exiftool_command()
            if not cmd:
                raise ExifError(_(
                    "ExifTool not found. Install it (Linux: 'sudo dnf install perl-Image-ExifTool' "
                    "or 'sudo apt install libimage-exiftool-perl'; Windows: 'winget install OliverBetz.ExifTool') "
                    "or set its path in the TAGGPX_EXIFTOOL variable."
                ))
            self._proc = subprocess.Popen(
                [*cmd, "-stay_open", "True", "-@", "-",
                 "-common_args", "-charset", "filename=utf8"],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                **popen_kwargs(),
            )
            self._out = _Pipe(self._proc.stdout)
            self._err = _Pipe(self._proc.stderr)
            self._out.start()
            self._err.start()
        return self._proc

    def run(self, *args: str) -> tuple[int, str, str]:
        """Exécute une commande ; renvoie (statut, stdout, stderr)."""
        status, out, err = self.run_bytes(*args)
        return status, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")

    def run_bytes(self, *args: str) -> tuple[int, bytes, bytes]:
        """Comme run(), sans décoder la sortie (ex. aperçu binaire avec -b)."""
        args = list(args)
        if any("\n" in a or "\r" in a for a in args):
            # un argument par ligne : on passe les retours à la ligne en échappement C (-ec)
            # (seules les valeurs de tags "-TAG=valeur" sont concernées, pas les noms de fichiers)
            args = ["-ec"] + [
                a.replace("\\", "\\\\").replace("\r", "").replace("\n", "\\n")
                if a.startswith("-") and "=" in a else a
                for a in args
            ]
        with self._lock:
            proc = self._ensure()
            self._seq += 1
            n = self._seq
            cmd = "\n".join([*args, "-echo4", f"{{status=${{status}}}}{{post{n}}}", f"-execute{n}"]) + "\n"
            try:
                proc.stdin.write(cmd.encode("utf-8"))
                proc.stdin.flush()
                out, _ = self._out.take_until(re.compile(rb"\{ready%d\}\r?\n?" % n), proc)
                err, m = self._err.take_until(re.compile(rb"\{status=(-?\d*)\}\{post%d\}\r?\n?" % n), proc)
            except (OSError, ValueError, ExifError) as e:
                self._kill()
                raise ExifError(_("ExifTool stopped: {err}", err=e)) from e
        try:
            status = int(m.group(1) or 0)
        except ValueError:
            status = 0
        return status, out, err

    def json(self, *args: str) -> list[dict]:
        status, out, err = self.run("-j", *args)
        if not out.strip():
            if status != 0:
                raise ExifError(err.strip() or _("ExifTool error"))
            return []
        return json.loads(out)

    def _kill(self) -> None:
        if self._proc is not None:
            try:
                self._proc.kill()
                self._proc.wait(2)
            except Exception:
                pass
        self._proc = None

    def close(self) -> None:
        with self._lock:
            proc, self._proc = self._proc, None
            if proc is None or proc.poll() is not None:
                return
            try:
                proc.stdin.write(b"-stay_open\nFalse\n")
                proc.stdin.flush()
                proc.wait(3)
            except Exception:
                proc.kill()


ET = ExifTool()


# ---------------------------------------------------------------- lecture

LIST_TAGS = [
    "-FileType",
    "-DateTimeOriginal",
    "-CreateDate",
    "-OffsetTimeOriginal",
    "-Composite:GPSLatitude",
    "-Composite:GPSLongitude",
    "-Composite:GPSAltitude",
    "-XMP-exif:GPSLatitude",
    "-XMP-exif:GPSLongitude",
    "-XMP-exif:GPSAltitude",
    "-Orientation",
    "-XMP-photoshop:City",
    "-XMP-photoshop:Country",
    "-IPTC:City",
    "-IPTC:Country-PrimaryLocationName",
]


def _num(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _summary(d: dict) -> dict:
    lat = _num(d.get("Composite:GPSLatitude", d.get("XMP-exif:GPSLatitude")))
    lon = _num(d.get("Composite:GPSLongitude", d.get("XMP-exif:GPSLongitude")))
    alt = _num(d.get("Composite:GPSAltitude", d.get("XMP-exif:GPSAltitude")))
    dt = d.get("DateTimeOriginal") or d.get("CreateDate")
    return {
        "file_type": d.get("FileType"),
        "datetime": str(dt) if dt else None,
        "offset": d.get("OffsetTimeOriginal"),
        "lat": lat,
        "lon": lon,
        "alt": alt,
        "has_gps": lat is not None and lon is not None,
        "city": d.get("XMP-photoshop:City") or d.get("IPTC:City"),
        "country": d.get("XMP-photoshop:Country") or d.get("IPTC:Country-PrimaryLocationName"),
    }


def read_summaries(paths: list[str]) -> dict[str, dict]:
    """Infos utiles à la liste (date, GPS…) pour plusieurs fichiers en un appel."""
    if not paths:
        return {}
    data = ET.json("-n", "-G1", "-a", "-fast2", "-api", "LargeFileSupport=1", *LIST_TAGS, *paths)
    out: dict[str, dict] = {}
    for d in data:
        # -G1 préfixe certains tags (FileType -> File:FileType...) : on normalise
        flat = {}
        for k, v in d.items():
            if k == "SourceFile":
                continue
            group, _, name = k.rpartition(":")
            if group in ("Composite", "XMP-exif", "XMP-photoshop", "IPTC"):
                flat[k] = v
            flat.setdefault(name, v)
        out[os.path.abspath(d["SourceFile"])] = _summary(flat)
    return out


def read_all(path: str) -> dict[str, dict]:
    """Toutes les métadonnées, groupées par famille (-G1)."""
    data = ET.json("-G1", "-a", "-s", "-api", "LargeFileSupport=1", path)
    if not data:
        raise ExifError(_("No metadata read"))
    groups: dict[str, dict] = {}
    for k, v in data[0].items():
        if k == "SourceFile":
            continue
        group, _, name = k.rpartition(":")
        groups.setdefault(group or "Other", {})[name] = v
    return groups


def read_gps_and_location(path: str) -> dict:
    """Position GPS (décimale signée) et localisation d'une photo de référence."""
    tags = ["-Composite:GPSLatitude", "-Composite:GPSLongitude", "-Composite:GPSAltitude",
            "-XMP-exif:GPSLatitude", "-XMP-exif:GPSLongitude", "-XMP-exif:GPSAltitude",
            "-GPSImgDirection"]
    for names in LOCATION_READ.values():
        tags += [f"-{n}" for n in names]
    files = [path]
    sc = sidecar_path(path)
    if sc.exists():
        files.append(str(sc))
    data = ET.json("-n", "-G1", "-a", *tags, *files)
    position = {"lat": None, "lon": None, "alt": None}
    direction = None
    location = {}
    # Comme dans library.entries, le sidecar complète ou remplace les champs
    # de la photo. Résoudre les tags Composite/XMP séparément pour chaque fichier.
    for d in data:
        summary = _summary(d)
        for key in position:
            if summary[key] is not None:
                position[key] = summary[key]
        for k, v in d.items():
            if k.endswith(":GPSImgDirection") and (value := _num(v)) is not None:
                direction = value
        for key, names in LOCATION_READ.items():
            for n in names:
                if d.get(n):
                    location[key] = str(d[n])
                    break
    return {**position, "direction": direction, "location": location}


# ---------------------------------------------------------------- écriture

def sidecar_path(path: str | Path) -> Path:
    p = Path(path)
    return p.with_suffix(".xmp")


def _target(path: str, sidecar: bool) -> tuple[str, bool]:
    """Fichier réellement écrit (photo ou sidecar .xmp) et s'il vient d'être créé."""
    if not sidecar:
        return path, False
    sc = sidecar_path(path)
    if not sc.exists():
        sc.write_text(XMP_SIDECAR_TEMPLATE, encoding="utf-8")
        return str(sc), True
    return str(sc), False


def _tag_args(tags: dict) -> list[str]:
    args: list[str] = []
    for name, value in tags.items():
        if isinstance(value, (list, tuple)):
            if not value:
                args.append(f"-{name}=")
            for item in value:
                args.append(f"-{name}={item}")
        elif value is None:
            args.append(f"-{name}=")
        else:
            args.append(f"-{name}={value}")
    return args


def _write(path: str, args: list[str], backup: bool, sidecar: bool, lenient: bool = False) -> WriteResult:
    try:
        target, created = _target(path, sidecar)
    except OSError as e:
        return WriteResult(path, False, _("Cannot create sidecar: {err}", err=e))
    full = list(args)
    if not backup or created:
        full.append("-overwrite_original")
    if lenient:
        full.append("-m")
    full.append(target)
    try:
        status, out, err = ET.run(*full)
    except ExifError as e:
        return WriteResult(path, False, str(e))
    msg = " ".join((err.strip() + " " + out.strip()).split())
    updated = "1 image files updated" in out or "1 image files unchanged" in out
    ok = status == 0 and updated
    return WriteResult(path, ok, msg)


def write_tags(paths: list[str], tags: dict, backup: bool = True, sidecar: bool = False) -> list[WriteResult]:
    args = _tag_args(tags)
    if not args:
        return [WriteResult(p, True, _("Nothing to write")) for p in paths]
    if any(k.upper().startswith("IPTC") for k in tags):
        args = ["-IPTC:CodedCharacterSet=UTF8", *args]
    return [_write(p, args, backup, sidecar) for p in paths]


def gps_tags(lat: float, lon: float, alt: float | None = None,
             time_utc: datetime | None = None, direction: float | None = None) -> dict:
    """Tags EXIF + XMP pour une position (latitude/longitude décimales signées)."""
    tags: dict = {
        "GPSLatitude": f"{abs(lat):.8f}",
        "GPSLatitudeRef": "N" if lat >= 0 else "S",
        "GPSLongitude": f"{abs(lon):.8f}",
        "GPSLongitudeRef": "E" if lon >= 0 else "W",
        "XMP-exif:GPSLatitude": f"{lat:.8f}",
        "XMP-exif:GPSLongitude": f"{lon:.8f}",
        "GPSVersionID": "2.3.0.0",
        "GPSMapDatum": "WGS-84",
    }
    if alt is not None:
        tags.update({
            "GPSAltitude": f"{abs(alt):.2f}",
            "GPSAltitudeRef#": "0" if alt >= 0 else "1",
            "XMP-exif:GPSAltitude": f"{abs(alt):.2f}",
            "XMP-exif:GPSAltitudeRef#": "0" if alt >= 0 else "1",
        })
    if time_utc is not None:
        t = time_utc.astimezone(timezone.utc)
        tags.update({
            "GPSDateStamp": t.strftime("%Y:%m:%d"),
            "GPSTimeStamp": t.strftime("%H:%M:%S"),
            "XMP-exif:GPSDateTime": t.strftime("%Y:%m:%d %H:%M:%SZ"),
        })
    if direction is not None:
        tags.update({
            "GPSImgDirection": f"{direction:.2f}",
            "GPSImgDirectionRef": "T",
            "XMP-exif:GPSImgDirection": f"{direction:.2f}",
            "XMP-exif:GPSImgDirectionRef": "T",
        })
    return tags


def location_tags(location: dict) -> dict:
    tags: dict = {}
    for key, names in LOCATION_TAGS.items():
        value = location.get(key)
        if value is None:
            continue
        for n in names:
            # limites IPTC (City 32, Country 64, Code 3, Sub-location 32...)
            tags[n] = value
    if any(n.startswith("IPTC:") for n in tags):
        tags = {"IPTC:CodedCharacterSet": "UTF8", **tags}
    return tags


def write_gps(path: str, lat: float, lon: float, alt: float | None = None,
              time_utc: datetime | None = None, direction: float | None = None,
              location: dict | None = None, backup: bool = True, sidecar: bool = False) -> WriteResult:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return WriteResult(path, False, _("Invalid coordinates"))
    tags = gps_tags(lat, lon, alt, time_utc, direction)
    if location:
        tags.update(location_tags(location))
    # -m : certains formats n'acceptent pas tous les groupes (ex. pas d'IPTC dans un PNG/XMP)
    return _write(path, _tag_args(tags), backup, sidecar, lenient=True)


def clear_gps(path: str, backup: bool = True, sidecar: bool = False) -> WriteResult:
    return _write(path, ["-GPS*=", "-XMP-exif:GPS*="], backup, sidecar, lenient=True)


def shift_dates(path: str, seconds: int, backup: bool = True, sidecar: bool = False) -> WriteResult:
    if seconds == 0:
        return WriteResult(path, True, _("No shift"))
    sign = "+" if seconds > 0 else "-"
    s = abs(int(seconds))
    days, rem = divmod(s, 86400)
    h, rem = divmod(rem, 3600)
    m, sec = divmod(rem, 60)
    amount = f"0:0:{days} {h}:{m}:{sec}"
    args = [f"-AllDates{sign}={amount}", f"-XMP:DateCreated{sign}={amount}"]
    return _write(path, args, backup, sidecar, lenient=True)
