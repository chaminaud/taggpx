"""Service layer used by the interface."""

import pytest

from taggpx import actions, exif
from taggpx.gpx import Track

from .test_exif import make_image

pytestmark = pytest.mark.skipif(not exif.exiftool_available(), reason="ExifTool not installed")

FIXTURE = __import__("pathlib").Path(__file__).parent / "fixtures" / "track.gpx"


def test_geotag_source_and_clear(tmp_path):
    a = make_image(tmp_path, "jpg")
    r = actions.geotag([{"path": a, "lat": 45.5, "lon": 6.25, "alt": 1200.0, "location": {"city": "Ici"}}],
                       do_geocode=False, lang="en", backup=False, sidecar=False)
    assert r["results"][0]["ok"], r
    assert r["photos"][0]["has_gps"] and r["photos"][0]["path"] == a
    src = actions.source_photo(a)
    assert abs(src["lat"] - 45.5) < 1e-6 and src["location"]["city"] == "Ici"
    r = actions.clear_gps([a], backup=False, sidecar=False)
    assert not r["photos"][0]["has_gps"]
    with pytest.raises(actions.ActionError):
        actions.source_photo(a)


def test_gpx_match_and_errors(tmp_path):
    t = Track()
    assert actions.load_gpx(t, [str(FIXTURE)]) == []
    p = make_image(tmp_path, "jpg")
    out = actions.gpx_match(t, [p], "UTC", True, 0, 300, 1800, 0)
    assert len(out) == 1 and ("error" in out[0] or "lat" in out[0])
    with pytest.raises(actions.ActionError):
        actions.check_photo(str(tmp_path / "missing.jpg"))
    with pytest.raises(actions.ActionError):
        actions.gpx_match(Track(), [p], "UTC", True, 0, 300, 1800, 0)
