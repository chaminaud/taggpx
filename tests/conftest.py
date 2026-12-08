import pytest

from taggpx import exif


@pytest.fixture(autouse=True, scope="session")
def _close_exiftool():
    yield
    exif.ET.close()
