"""Renders taggpx/resources/taggpx.svg to taggpx.png (256 px) and packaging/taggpx.ico."""

import io
import sys
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QBuffer, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "taggpx" / "resources"


def render(size: int) -> Image.Image:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    QSvgRenderer(str(RES / "taggpx.svg")).render(p)
    p.end()
    buf = QBuffer()
    buf.open(QBuffer.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return Image.open(io.BytesIO(bytes(buf.data())))


if __name__ == "__main__":
    app = QGuiApplication(sys.argv[:1])
    big = render(256)
    big.save(RES / "taggpx.png")
    big.save(ROOT / "packaging" / "taggpx.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
    print("icons written")
