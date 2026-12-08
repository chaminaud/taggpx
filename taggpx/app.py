"""Serveur web local de taggpx."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import exif, geocode, library, thumbs
from .gpx import Track, photo_time_utc

STATIC = Path(__file__).parent / "static"

@asynccontextmanager
async def lifespan(_app: FastAPI):
    yield
    exif.ET.close()


app = FastAPI(title="taggpx", lifespan=lifespan)
TRACK = Track()


# ---------------------------------------------------------------- sécurité locale

@app.middleware("http")
async def local_only(request: Request, call_next):
    """Refuse les requêtes d'autres sites (DNS rebinding, formulaires cross-site)."""
    host = (request.headers.get("host") or "").rsplit(":", 1)[0].strip("[]")
    if host not in ("127.0.0.1", "localhost", "::1"):
        return JSONResponse({"detail": "Hôte refusé"}, status_code=403)
    origin = request.headers.get("origin")
    if origin and request.method not in ("GET", "HEAD"):
        o = urlsplit(origin)
        if o.hostname not in ("127.0.0.1", "localhost", "::1"):
            return JSONResponse({"detail": "Origine refusée"}, status_code=403)
    return await call_next(request)


@app.exception_handler(exif.ExifError)
async def exif_error(_request: Request, exc: exif.ExifError):
    return JSONResponse({"detail": str(exc)}, status_code=500)


@app.exception_handler(geocode.GeocodeError)
async def geocode_error(_request: Request, exc: geocode.GeocodeError):
    return JSONResponse({"detail": str(exc)}, status_code=502)


def _photo(path: str) -> str:
    p = Path(path).expanduser()
    if not p.is_file():
        raise HTTPException(404, f"Fichier introuvable : {path}")
    if not library.is_supported(p):
        raise HTTPException(400, f"Format non pris en charge : {p.suffix}")
    return str(p.resolve())


def _photos(paths: list[str]) -> list[str]:
    if not paths:
        raise HTTPException(400, "Aucune photo sélectionnée")
    return [_photo(p) for p in paths]


def _results(results: list[exif.WriteResult]) -> dict:
    """Résultats d'écriture + infos d'affichage relues, pour rafraîchir l'interface."""
    return {"results": [r.as_dict() for r in results],
            "photos": library.entries([r.path for r in results])}


def _use_sidecar(path: str, sidecar: bool) -> bool:
    return sidecar and library.is_raw(path)


# ---------------------------------------------------------------- pages

@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")


# ---------------------------------------------------------------- bibliothèque

@app.get("/api/status")
def status():
    ok = exif.exiftool_available()
    version = None
    if ok:
        try:
            _, version, _ = exif.ET.run("-ver")
            version = version.strip()
        except exif.ExifError:
            ok = False
    return {"exiftool": ok, "exiftool_version": version, "default_dir": library.default_dir()}


@app.get("/api/browse")
def browse(dir: str = Query(default="")):
    try:
        return library.browse(dir or library.default_dir())
    except (FileNotFoundError, NotADirectoryError) as e:
        raise HTTPException(404, str(e))
    except PermissionError as e:
        raise HTTPException(403, str(e))


@app.get("/api/thumb")
def thumb(path: str, size: int = 320):
    data, mime = thumbs.thumbnail(_photo(path), size)
    return Response(data, media_type=mime, headers={"Cache-Control": "max-age=3600"})


@app.get("/api/meta")
def meta(path: str):
    p = _photo(path)
    result = {"path": p, "groups": exif.read_all(p)}
    sc = exif.sidecar_path(p)
    if sc.exists():
        result["sidecar"] = {"path": str(sc), "groups": exif.read_all(str(sc))}
    return result


class TagsIn(BaseModel):
    paths: list[str]
    tags: dict[str, str | list[str] | None]
    backup: bool = True
    sidecar: bool = False


@app.post("/api/meta")
def write_meta(body: TagsIn):
    results = []
    for p in _photos(body.paths):
        results += exif.write_tags([p], body.tags, body.backup, _use_sidecar(p, body.sidecar))
    return _results(results)


class ShiftIn(BaseModel):
    paths: list[str]
    seconds: int
    backup: bool = True
    sidecar: bool = False


@app.post("/api/shift-dates")
def shift_dates(body: ShiftIn):
    results = [exif.shift_dates(p, body.seconds, body.backup, _use_sidecar(p, body.sidecar))
               for p in _photos(body.paths)]
    return _results(results)


# ---------------------------------------------------------------- GPX

@app.get("/api/gpx")
def gpx_info(offset: float = 0):
    return TRACK.info(offset)


@app.get("/api/gpx/download")
def gpx_download(offset: float = 0):
    """Trace(s) chargée(s), heures décalées de `offset` secondes, en un seul GPX."""
    if not TRACK.points:
        raise HTTPException(400, "Aucune trace GPX chargée")
    sign = "+" if offset >= 0 else "-"
    s = int(abs(offset))
    name = f"trace_decalee_{sign}{s // 3600:02d}h{s % 3600 // 60:02d}m{s % 60:02d}s.gpx"
    return Response(TRACK.to_xml(offset), media_type="application/gpx+xml",
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.post("/api/gpx")
async def gpx_upload(files: list[UploadFile] = File(...)):
    errors = []
    for f in files:
        data = await f.read()
        try:
            n = TRACK.add(f.filename or "trace.gpx", data)
            if n == 0:
                errors.append(f"{f.filename} : aucun point horodaté")
        except Exception as e:  # gpxpy lève des exceptions variées
            errors.append(f"{f.filename} : {e}")
    return {**TRACK.info(), "errors": errors}


@app.delete("/api/gpx")
def gpx_clear():
    TRACK.clear()
    return TRACK.info()


class MatchIn(BaseModel):
    paths: list[str]
    tz: str = "UTC"
    use_photo_offset: bool = True
    camera_offset: float = 0  # secondes ajoutées à l'heure de l'appareil
    tolerance: float = 300
    max_gap: float = 1800
    gpx_offset: float = 0  # secondes ajoutées aux heures du GPX


@app.post("/api/gpx/match")
def gpx_match(body: MatchIn):
    if not TRACK.points:
        raise HTTPException(400, "Aucune trace GPX chargée")
    paths = _photos(body.paths)
    summaries = exif.read_summaries(paths)
    out = []
    for p in paths:
        s = summaries.get(p, {})
        try:
            t = photo_time_utc(s.get("datetime"), s.get("offset"), body.tz,
                               body.use_photo_offset, body.camera_offset)
        except Exception as e:
            out.append({"path": p, "error": f"Fuseau invalide : {e}"})
            continue
        if t is None:
            out.append({"path": p, "error": "Pas de date de prise de vue"})
            continue
        m = TRACK.locate(t, body.tolerance, body.max_gap, body.gpx_offset)
        if m is None:
            out.append({"path": p, "time_utc": t.isoformat(), "error": "Hors de la trace"})
            continue
        out.append({"path": p, "time_utc": t.isoformat(), "lat": m.lat, "lon": m.lon,
                    "alt": m.ele, "method": m.method, "delta_s": m.delta_s})
    return {"matches": out}


# ---------------------------------------------------------------- géotag

class GeoItem(BaseModel):
    path: str
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    alt: float | None = None
    time_utc: datetime | None = None
    direction: float | None = None
    location: dict[str, str] | None = None


class GeotagIn(BaseModel):
    items: list[GeoItem]
    geocode: bool = True
    lang: str = "fr"
    backup: bool = True
    sidecar: bool = False


@app.post("/api/geotag")
def geotag(body: GeotagIn):
    results = []
    for it in body.items:
        p = _photo(it.path)
        location = it.location
        note = ""
        if location is None and body.geocode:
            try:
                location = geocode.reverse(it.lat, it.lon, body.lang)
            except geocode.GeocodeError as e:
                note = f"(localisation non trouvée : {e})"
        if location:
            location = {k: v for k, v in location.items() if k in exif.LOCATION_TAGS and v}
        r = exif.write_gps(p, it.lat, it.lon, it.alt, it.time_utc, it.direction, location,
                           body.backup, _use_sidecar(p, body.sidecar))
        d = r.as_dict()
        d["location"] = location
        if note:
            d["message"] = f"{d['message']} {note}".strip()
        results.append(d)
    return {"results": results, "photos": library.entries([r["path"] for r in results])}


class PathsIn(BaseModel):
    paths: list[str]
    backup: bool = True
    sidecar: bool = False


@app.post("/api/clear-gps")
def clear_gps(body: PathsIn):
    results = [exif.clear_gps(p, body.backup, _use_sidecar(p, body.sidecar)) for p in _photos(body.paths)]
    return _results(results)


@app.get("/api/source")
def source_photo(path: str):
    """Position et localisation d'une photo de référence."""
    info = exif.read_gps_and_location(_photo(path))
    if info["lat"] is None or info["lon"] is None:
        raise HTTPException(400, "Cette photo n'a pas de coordonnées GPS")
    return info


# ---------------------------------------------------------------- services en ligne

@app.get("/api/geocode/reverse")
def reverse(lat: float, lon: float, lang: str = "fr"):
    return geocode.reverse(lat, lon, lang)


@app.get("/api/geocode/search")
def search(q: str, lang: str = "fr"):
    return geocode.search(q, lang)


@app.get("/api/elevation")
def elevation(lat: float, lon: float):
    return {"elevation": geocode.elevation(lat, lon)}
