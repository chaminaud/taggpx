"""Service layer used by the interface."""

import pytest

from taggpx import actions, exif, library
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


def test_copy_position_uses_the_displayed_sidecar_values(tmp_path):
    p = make_image(tmp_path, "jpg")
    assert exif.write_gps(p, 51.5, -0.12, 18, direction=30, location={"city": "London"}).ok
    assert exif.write_gps(p, -33.86, 151.21, -9.5, direction=0, location={"city": "Sydney"},
                          sidecar=True).ok

    displayed = library.entries([p])[0]
    ref = actions.source_photo(p)
    assert (displayed["lat"], displayed["lon"], displayed["alt"]) == pytest.approx((-33.86, 151.21, -9.5))
    for key in ("lat", "lon", "alt"):
        assert ref[key] == pytest.approx(displayed[key])
    assert ref["location"]["city"] == displayed["city"] == "Sydney"
    assert ref["direction"] == 0


def test_partial_sidecar_keeps_missing_reference_fields(tmp_path):
    p = make_image(tmp_path, "jpg")
    assert exif.write_gps(p, 45, 6, 120, direction=75, location={"city": "Old", "country": "France"}).ok
    assert exif.write_tags([p], {"XMP-photoshop:City": "New"}, sidecar=True)[0].ok

    ref = actions.source_photo(p)
    assert (ref["lat"], ref["lon"], ref["alt"], ref["direction"]) == pytest.approx((45, 6, 120, 75))
    assert ref["location"]["city"] == "New"
    assert ref["location"]["country"] == "France"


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
