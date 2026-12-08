from datetime import datetime, timezone
from pathlib import Path

import pytest

from taggpx.gpx import Track, parse_exif_datetime, photo_time_utc

GPX = (Path(__file__).parent / "fixtures" / "track.gpx").read_bytes()
UTC = timezone.utc


@pytest.fixture
def track():
    t = Track()
    assert t.add("track.gpx", GPX) == 4
    return t


def test_exact_point(track):
    m = track.locate(datetime(2024, 7, 14, 8, 10, tzinfo=UTC))
    assert m.method == "exact"
    assert (m.lat, m.lon, m.ele) == (45.01, 6.01, 1100)


def test_interpolation_with_altitude(track):
    m = track.locate(datetime(2024, 7, 14, 8, 5, tzinfo=UTC))
    assert m.method == "interpolated"
    assert m.lat == pytest.approx(45.005)
    assert m.lon == pytest.approx(6.005)
    assert m.ele == pytest.approx(1050)


def test_outside_tolerance(track):
    assert track.locate(datetime(2024, 7, 14, 7, 0, tzinfo=UTC), tolerance_s=300) is None
    m = track.locate(datetime(2024, 7, 14, 7, 57, tzinfo=UTC), tolerance_s=300)
    assert m.method == "nearest" and m.lat == 45.0


def test_gap_too_large_uses_nearest_or_nothing(track):
    # 08:20 -> 12:00 : trou de 3h40 > max_gap
    m = track.locate(datetime(2024, 7, 14, 8, 23, tzinfo=UTC), tolerance_s=300, max_gap_s=1800)
    assert m.method == "nearest" and m.lat == 45.02
    assert track.locate(datetime(2024, 7, 14, 10, 0, tzinfo=UTC), tolerance_s=300, max_gap_s=1800) is None


def test_photo_time_with_zone_and_dst():
    # 10:05 à Paris en juillet (UTC+2) -> 08:05 UTC
    t = photo_time_utc("2024:07:14 10:05:00", None, "Europe/Paris")
    assert t == datetime(2024, 7, 14, 8, 5, tzinfo=UTC)
    # en hiver UTC+1
    t = photo_time_utc("2024:01:14 10:05:00", None, "Europe/Paris")
    assert t == datetime(2024, 1, 14, 9, 5, tzinfo=UTC)


def test_photo_offset_and_camera_correction():
    t = photo_time_utc("2024:07:14 10:05:00", "+02:00", "UTC")
    assert t == datetime(2024, 7, 14, 8, 5, tzinfo=UTC)
    # offset ignoré si demandé
    t = photo_time_utc("2024:07:14 10:05:00", "+02:00", "UTC", use_photo_offset=False)
    assert t == datetime(2024, 7, 14, 10, 5, tzinfo=UTC)
    # appareil en avance de 90 s
    t = photo_time_utc("2024:07:14 10:05:00", "+02:00", "UTC", camera_offset_s=-90)
    assert t == datetime(2024, 7, 14, 8, 3, 30, tzinfo=UTC)


def test_parse_exif_datetime():
    assert parse_exif_datetime("0000:00:00 00:00:00") is None
    assert parse_exif_datetime("2024:07:14 10:05:00.25+02:00").utcoffset().total_seconds() == 7200
    assert parse_exif_datetime("nonsense") is None


def test_gpx_offset(track):
    # GPX en retard d'une heure : la photo de 09:05 UTC correspond au point de 08:05 + 1 h
    m = track.locate(datetime(2024, 7, 14, 9, 5, tzinfo=UTC), offset_s=3600)
    assert m.method == "interpolated" and m.lat == pytest.approx(45.005)
    assert m.time_utc == datetime(2024, 7, 14, 9, 5, tzinfo=UTC)  # heure de la photo conservée
    assert track.locate(datetime(2024, 7, 14, 9, 5, tzinfo=UTC), offset_s=-3600) is None
    info = track.info(-1800)
    assert info["start"] == "2024-07-14T07:30:00+00:00"


def test_gpx_download_shifted(track):
    t2 = Track()
    t2.add("shifted.gpx", track.to_xml(offset_s=-600))
    assert t2.points[0].time == datetime(2024, 7, 14, 7, 50, tzinfo=UTC)
    assert len(t2.points) == len(track.points)
    assert t2.points[1].ele == 1100
