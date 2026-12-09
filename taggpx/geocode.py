"""Géocodage (Nominatim / OpenStreetMap) et altitude (OpenTopoData), avec cache disque."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import httpx

from .i18n import _
from .system import cache_dir

USER_AGENT = "taggpx/0.2 (desktop photo geotagging tool)"
NOMINATIM = os.environ.get("TAGGPX_NOMINATIM", "https://nominatim.openstreetmap.org")
OPENTOPODATA = os.environ.get("TAGGPX_OPENTOPODATA", "https://api.opentopodata.org/v1/mapzen")

CACHE_DIR = cache_dir()


class _Cache:
    def __init__(self, name: str) -> None:
        self.path = CACHE_DIR / f"{name}.json"
        self.lock = threading.Lock()
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}

    def get(self, key: str):
        with self.lock:
            return self.data.get(key)

    def put(self, key: str, value) -> None:
        with self.lock:
            self.data[key] = value
            try:
                CACHE_DIR.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
                tmp.replace(self.path)
            except OSError:
                pass


class _RateLimiter:
    """Nominatim impose au plus 1 requête par seconde."""

    def __init__(self, interval: float) -> None:
        self.interval = interval
        self.lock = threading.Lock()
        self.last = 0.0

    def wait(self) -> None:
        with self.lock:
            delta = time.monotonic() - self.last
            if delta < self.interval:
                time.sleep(self.interval - delta)
            self.last = time.monotonic()


_reverse_cache = _Cache("reverse")
_elev_cache = _Cache("elevation")
_nominatim_rate = _RateLimiter(1.1)
_client = httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=15.0, follow_redirects=True)


class GeocodeError(RuntimeError):
    pass


def _get(url: str, params: dict) -> dict | list:
    try:
        r = _client.get(url, params=params)
        r.raise_for_status()
        return r.json()
    except (httpx.HTTPError, ValueError) as e:
        raise GeocodeError(_("Service unavailable: {err}", err=e)) from e


def _first(addr: dict, *keys: str) -> str | None:
    for k in keys:
        if addr.get(k):
            return addr[k]
    return None


def reverse(lat: float, lon: float, lang: str = "fr") -> dict:
    """Localisation (ville, région, pays…) d'un point."""
    key = f"{lat:.4f},{lon:.4f},{lang}"
    cached = _reverse_cache.get(key)
    if cached is not None:
        return cached
    _nominatim_rate.wait()
    data = _get(f"{NOMINATIM}/reverse", {
        "format": "jsonv2", "lat": f"{lat:.6f}", "lon": f"{lon:.6f}",
        "zoom": 18, "addressdetails": 1, "accept-language": lang,
    })
    if not isinstance(data, dict) or "error" in data:
        result = {}
    else:
        a = data.get("address", {})
        result = {
            "city": _first(a, "city", "town", "village", "municipality", "hamlet"),
            "state": _first(a, "state", "region", "province", "county"),
            "country": a.get("country"),
            "country_code": (a.get("country_code") or "").upper() or None,
            "sublocation": _first(a, "suburb", "neighbourhood", "quarter", "hamlet", "road"),
            "display_name": data.get("display_name"),
        }
        result = {k: v for k, v in result.items() if v}
    _reverse_cache.put(key, result)
    return result


def search(q: str, lang: str = "fr", limit: int = 6) -> list[dict]:
    _nominatim_rate.wait()
    data = _get(f"{NOMINATIM}/search", {"format": "jsonv2", "q": q, "limit": limit, "accept-language": lang})
    if not isinstance(data, list):
        return []
    return [{"name": d.get("display_name"), "lat": float(d["lat"]), "lon": float(d["lon"])} for d in data]


def elevation(lat: float, lon: float) -> float | None:
    key = f"{lat:.5f},{lon:.5f}"
    cached = _elev_cache.get(key)
    if cached is not None:
        return cached
    data = _get(OPENTOPODATA, {"locations": f"{lat:.6f},{lon:.6f}"})
    try:
        ele = data["results"][0]["elevation"]
    except (KeyError, IndexError, TypeError):
        ele = None
    if ele is not None:
        ele = round(float(ele), 1)
        _elev_cache.put(key, ele)
    return ele
