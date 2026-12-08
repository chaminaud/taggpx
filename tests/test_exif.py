"""Écriture / relecture réelle avec ExifTool sur plusieurs formats."""

from datetime import datetime, timezone

import pytest
from PIL import Image

from taggpx import exif

pytestmark = pytest.mark.skipif(not exif.exiftool_available(), reason="ExifTool non installé")

FORMATS = ["jpg", "png", "tif", "webp", "heic"]


def make_image(tmp_path, ext):
    p = tmp_path / f"photo.{ext}"
    img = Image.new("RGB", (64, 48), (120, 160, 200))
    if ext == "heic":
        pytest.importorskip("pillow_heif").register_heif_opener()
    img.save(p)
    return str(p)


@pytest.mark.parametrize("ext", FORMATS)
def test_write_and_read_gps(tmp_path, ext):
    path = make_image(tmp_path, ext)
    loc = {"city": "Chamonix-Mont-Blanc", "state": "Auvergne-Rhône-Alpes", "country": "France", "country_code": "FR"}
    r = exif.write_gps(path, 45.923697, 6.869433, 1035.5,
                       datetime(2024, 7, 14, 8, 5, tzinfo=timezone.utc), location=loc)
    assert r.ok, r.message
    info = exif.read_gps_and_location(path)
    assert info["lat"] == pytest.approx(45.923697, abs=1e-6)
    assert info["lon"] == pytest.approx(6.869433, abs=1e-6)
    assert info["alt"] == pytest.approx(1035.5, abs=0.01)
    assert info["location"]["city"] == "Chamonix-Mont-Blanc"
    assert info["location"]["state"] == "Auvergne-Rhône-Alpes"
    s = exif.read_summaries([path])[path]
    assert s["has_gps"] and s["lat"] == pytest.approx(45.923697, abs=1e-6)


def test_southern_western_hemisphere_and_below_sea_level(tmp_path):
    path = make_image(tmp_path, "jpg")
    assert exif.write_gps(path, -33.8688, -70.6693, -12.0).ok
    info = exif.read_gps_and_location(path)
    assert info["lat"] == pytest.approx(-33.8688, abs=1e-6)
    assert info["lon"] == pytest.approx(-70.6693, abs=1e-6)
    assert info["alt"] == pytest.approx(-12.0)


def test_backup_and_overwrite(tmp_path):
    path = make_image(tmp_path, "jpg")
    exif.write_gps(path, 1, 2, backup=True)
    assert (tmp_path / "photo.jpg_original").exists()
    path2 = make_image(tmp_path, "png")
    exif.write_gps(path2, 1, 2, backup=False)
    assert not (tmp_path / "photo.png_original").exists()


def test_clear_gps(tmp_path):
    path = make_image(tmp_path, "jpg")
    exif.write_gps(path, 10, 20, 30, backup=False)
    assert exif.clear_gps(path, backup=False).ok
    assert exif.read_gps_and_location(path)["lat"] is None


def test_sidecar(tmp_path):
    path = make_image(tmp_path, "jpg")
    r = exif.write_gps(path, 48.8584, 2.2945, 35, location={"city": "Paris"}, sidecar=True)
    assert r.ok, r.message
    assert (tmp_path / "photo.xmp").exists()
    assert not (tmp_path / "photo.xmp_original").exists()
    # la photo n'est pas modifiée, mais la position est lue depuis le sidecar
    assert exif.read_summaries([path])[path]["has_gps"] is False
    info = exif.read_gps_and_location(path)
    assert info["lat"] == pytest.approx(48.8584, abs=1e-6)
    assert info["location"]["city"] == "Paris"


def test_write_tags_and_shift_dates(tmp_path):
    path = make_image(tmp_path, "jpg")
    r = exif.write_tags([path], {
        "EXIF:Artist": "Hervé",
        "XMP-dc:Subject": ["montagne", "été"],
        "IPTC:Keywords": ["montagne", "été"],
        "DateTimeOriginal": "2024:07:14 10:05:00",
        "CreateDate": "2024:07:14 10:05:00",
    }, backup=False)[0]
    assert r.ok, r.message
    g = exif.read_all(path)
    assert g["IFD0"]["Artist"] == "Hervé"
    assert g["XMP-dc"]["Subject"] == ["montagne", "été"]
    assert g["IPTC"]["Keywords"] == ["montagne", "été"]
    assert exif.shift_dates(path, -3600 - 30, backup=False).ok
    assert exif.read_all(path)["ExifIFD"]["DateTimeOriginal"] == "2024:07:14 09:04:30"


def test_multiline_value(tmp_path):
    path = make_image(tmp_path, "jpg")
    text = "Ligne 1\nLigne 2 avec \\ antislash"
    assert exif.write_tags([path], {"XMP-dc:Description": text}, backup=False)[0].ok
    assert exif.read_all(path)["XMP-dc"]["Description"] == text


def test_exiftool_restarts_after_crash(tmp_path):
    path = make_image(tmp_path, "jpg")
    exif.ET.run("-ver")
    exif.ET._proc.kill()          # processus tué (ex. signal)
    exif.ET._proc.wait()
    # pas de blocage : relance automatique
    assert exif.write_gps(path, 1, 2, backup=False).ok


def test_status_and_errors():
    status, out, err = exif.ET.run("/nonexistent/file.jpg")
    assert status != 0 and "not found" in err.lower()


def test_binary_preview_roundtrip(tmp_path):
    """Sortie binaire (-b) via le processus persistant : utilisée pour les aperçus RAW."""
    path = make_image(tmp_path, "jpg")
    thumb = tmp_path / "t.jpg"
    Image.new("RGB", (32, 24), (255, 0, 0)).save(thumb)
    status, _, err = exif.ET.run("-overwrite_original", f"-ThumbnailImage<={thumb}", path)
    assert status == 0, err
    _, data, _ = exif.ET.run_bytes("-b", "-ThumbnailImage", path)
    assert data == thumb.read_bytes()


def test_thumbnail_and_browse(tmp_path):
    from taggpx import library, thumbs

    (tmp_path / "sous dossier").mkdir()
    path = make_image(tmp_path, "jpg")
    data, mime = thumbs.thumbnail(path, 320)
    assert mime == "image/jpeg" and data[:2] == b"\xff\xd8"
    # le fichier n'est pas resté ouvert : on peut le réécrire
    assert exif.write_gps(path, 1, 2, backup=False).ok
    d = library.browse(str(tmp_path))
    assert d["subdirs"] == [{"name": "sous dossier", "path": str(tmp_path / "sous dossier")}]
    assert d["roots"]
    assert d["photos"][0]["has_gps"] and d["photos"][0]["mtime"]
