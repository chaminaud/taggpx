# taggpx — photo EXIF editor and geotagger
# Copyright (C) 2026 Hervé Chaminaud
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Slippy map widget showing OpenStreetMap tiles (no web engine needed).

Draws photo markers, GPX preview markers, GPX tracks and a draggable pin;
accepts photo thumbnails dropped from the library.
"""

from __future__ import annotations

import math
import time
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path

import httpx
from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import QToolButton, QToolTip, QWidget

from ..i18n import _
from .workers import run_async

TILE = 256
MIN_ZOOM, MAX_ZOOM = 1, 19
MAX_LAT = 85.05112878
TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
TILE_MAX_AGE = 7 * 86400  # seconds a cached tile is used without asking the server again
MIME = "application/x-taggpx"

GREEN = QColor("#3fb950")
BLUE = QColor("#3d8bfd")
ORANGE = QColor("#d29922")
RED = QColor("#e5534b")


def project(lat: float, lon: float, z: float) -> tuple[float, float]:
    """WGS84 -> world pixel coordinates at zoom z (Web Mercator)."""
    n = TILE * 2 ** z
    lat = max(-MAX_LAT, min(MAX_LAT, lat))
    s = math.sin(math.radians(lat))
    x = (lon + 180.0) / 360.0 * n
    y = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n
    return x, y


def unproject(x: float, y: float, z: float) -> tuple[float, float]:
    n = TILE * 2 ** z
    lon = x / n * 360.0 - 180.0
    lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / n))))
    lon = (lon + 180.0) % 360.0 - 180.0
    return lat, lon


@dataclass
class Marker:
    lat: float
    lon: float
    key: str = ""          # photo path (photo markers)
    tip: str = ""
    selected: bool = False


class MapWidget(QWidget):
    clicked = Signal(float, float)          # lat, lon
    pinMoved = Signal(float, float)
    markerClicked = Signal(str)             # photo path
    photosDropped = Signal(list, float, float)

    def __init__(self, cache_dir: Path, user_agent: str, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumSize(200, 160)
        self.setMouseTracking(True)
        self.setAcceptDrops(True)
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

        self.zoom = 5
        self._cx, self._cy = project(46.6, 2.4, self.zoom)
        self.photos: list[Marker] = []
        self.pending: list[Marker] = []
        self.tracks: list[list[tuple[float, float]]] = []
        self.pin: tuple[float, float] | None = None

        self._press: QPoint | None = None
        self._press_center = (0.0, 0.0)
        self._dragging_map = False
        self._dragging_pin = False
        self._dragover = False
        self._wheel = 0

        # tiles are downloaded with httpx (Python's bundled TLS, not Qt's), cached on disk
        self._cache_dir = cache_dir
        self._http = httpx.Client(headers={"User-Agent": user_agent}, timeout=20.0, follow_redirects=True)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(4)
        self._tiles: OrderedDict[tuple[int, int, int], QPixmap] = OrderedDict()
        self._inflight: set[tuple[int, int, int]] = set()
        self._failed: dict[tuple[int, int, int], float] = {}

        for i, (text, step) in enumerate((("+", 1), ("−", -1))):
            b = QToolButton(self)
            b.setText(text)
            b.setFixedSize(QSize(28, 28))
            b.move(8, 8 + i * 32)
            b.setToolTip(_("Zoom in") if step > 0 else _("Zoom out"))
            b.clicked.connect(lambda _c=False, s=step: self.zoom_by(s))

    # ------------------------------------------------------------ view
    def _size(self) -> tuple[int, int]:
        w, h = self.width(), self.height()
        return (w, h) if w > 50 and h > 50 else (700, 400)

    def center(self) -> tuple[float, float]:
        return unproject(self._cx, self._cy, self.zoom)

    def set_view(self, lat: float, lon: float, zoom: int | None = None) -> None:
        if zoom is not None:
            self.zoom = max(MIN_ZOOM, min(MAX_ZOOM, int(zoom)))
        self._cx, self._cy = project(lat, lon, self.zoom)
        self._clamp()
        self.update()

    def pan_to(self, lat: float, lon: float) -> None:
        self.set_view(lat, lon)

    def contains(self, lat: float, lon: float, margin: int = 20) -> bool:
        w, h = self._size()
        x, y = self._screen(lat, lon)
        return margin <= x <= w - margin and margin <= y <= h - margin

    def fit_bounds(self, points: list[tuple[float, float]], max_zoom: int = 15, padding: int = 30) -> None:
        if not points:
            return
        lats = [p[0] for p in points]
        lons = [p[1] for p in points]
        w, h = self._size()
        aw, ah = max(w - 2 * padding, 20), max(h - 2 * padding, 20)
        z = max_zoom
        while z > MIN_ZOOM:
            x0, y0 = project(max(lats), min(lons), z)
            x1, y1 = project(min(lats), max(lons), z)
            if x1 - x0 <= aw and y1 - y0 <= ah:
                break
            z -= 1
        self.zoom = z
        x0, y0 = project(max(lats), min(lons), z)
        x1, y1 = project(min(lats), max(lons), z)
        self._cx, self._cy = (x0 + x1) / 2, (y0 + y1) / 2
        self._clamp()
        self.update()

    def zoom_by(self, step: int, anchor: QPointF | None = None) -> None:
        nz = max(MIN_ZOOM, min(MAX_ZOOM, self.zoom + step))
        if nz == self.zoom:
            return
        w, h = self._size()
        if anchor is None:
            anchor = QPointF(w / 2, h / 2)
        # keep the geographic point under the anchor fixed
        ax = self._cx - w / 2 + anchor.x()
        ay = self._cy - h / 2 + anchor.y()
        f = 2 ** (nz - self.zoom)
        self._cx = ax * f - anchor.x() + w / 2
        self._cy = ay * f - anchor.y() + h / 2
        self.zoom = nz
        self._clamp()
        self.update()

    def _clamp(self) -> None:
        n = TILE * 2 ** self.zoom
        self._cx %= n
        h = self._size()[1]
        self._cy = min(max(self._cy, min(h / 2, n / 2)), max(n - h / 2, n / 2))

    def _screen(self, lat: float, lon: float) -> tuple[float, float]:
        """Screen position, using the world copy nearest to the view centre."""
        w, h = self._size()
        x, y = project(lat, lon, self.zoom)
        n = TILE * 2 ** self.zoom
        x += round((self._cx - x) / n) * n
        return x - self._cx + w / 2, y - self._cy + h / 2

    def latlon_at(self, pos: QPointF | QPoint) -> tuple[float, float]:
        w, h = self._size()
        return unproject(self._cx - w / 2 + pos.x(), self._cy - h / 2 + pos.y(), self.zoom)

    # ------------------------------------------------------------ data
    def set_photo_markers(self, markers: list[Marker]) -> None:
        self.photos = markers
        self.update()

    def set_pending_markers(self, markers: list[Marker]) -> None:
        self.pending = markers
        self.update()

    def set_tracks(self, segments: list[list[tuple[float, float]]]) -> None:
        self.tracks = [s for s in segments if len(s) >= 2]
        self.update()

    def set_pin(self, lat: float | None, lon: float | None = None) -> None:
        self.pin = None if lat is None or lon is None else (lat, lon)
        self.update()

    # ------------------------------------------------------------ tiles
    def _tile(self, z: int, x: int, y: int) -> QPixmap | None:
        key = (z, x, y)
        pm = self._tiles.get(key)
        if pm is not None:
            self._tiles.move_to_end(key)
            return pm
        if key not in self._inflight and time.monotonic() - self._failed.get(key, -1e9) > 30:
            self._inflight.add(key)
            run_async(lambda: self._load_tile(key), lambda img: self._tile_done(key, img),
                      lambda _e: self._tile_done(key, None), pool=self._pool)
        return None

    def _load_tile(self, key: tuple[int, int, int]) -> QImage | bool | None:
        """Worker thread: tile from the disk cache, else downloaded. False = skipped."""
        z, x, y = key
        if z != self.zoom:  # zoom changed while queued
            return False
        path = self._cache_dir / str(z) / str(x) / f"{y}.png"
        data = None
        try:
            if time.time() - path.stat().st_mtime < TILE_MAX_AGE:
                data = path.read_bytes()
        except OSError:
            pass
        if data is None:
            try:
                r = self._http.get(TILE_URL.format(z=z, x=x, y=y))
                r.raise_for_status()
                data = r.content
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".tmp")
                tmp.write_bytes(data)
                tmp.replace(path)
            except httpx.HTTPError:
                if path.exists():  # offline: an old tile is better than none
                    data = path.read_bytes()
                else:
                    return None
            except OSError:
                pass
        img = QImage.fromData(data)
        return None if img.isNull() else img

    def _tile_done(self, key, img) -> None:
        self._inflight.discard(key)
        if img is False:
            return
        if img is None:
            self._failed[key] = time.monotonic()
            return
        self._tiles[key] = QPixmap.fromImage(img)
        while len(self._tiles) > 800:
            self._tiles.popitem(last=False)
        self.update()

    def _fallback(self, z: int, x: int, y: int) -> tuple[QPixmap, QRectF] | None:
        """Part of an already loaded lower-zoom tile covering (z, x, y)."""
        for d in range(1, 5):
            pz = z - d
            if pz < 0:
                break
            pm = self._tiles.get((pz, x >> d, y >> d))
            if pm is not None:
                size = TILE / 2 ** d
                return pm, QRectF((x % 2 ** d) * size, (y % 2 ** d) * size, size, size)
        return None

    # ------------------------------------------------------------ painting
    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        w, h = self.width(), self.height()
        p.fillRect(self.rect(), QColor("#0d0f12"))
        z = self.zoom
        n = 2 ** z
        x0, y0 = self._cx - w / 2, self._cy - h / 2
        for ty in range(max(0, math.floor(y0 / TILE)), min(n - 1, math.floor((y0 + h) / TILE)) + 1):
            for tx in range(math.floor(x0 / TILE), math.floor((x0 + w) / TILE) + 1):
                target = QRectF(tx * TILE - x0, ty * TILE - y0, TILE, TILE)
                pm = self._tile(z, tx % n, ty)
                if pm is not None:
                    p.drawPixmap(target, pm, QRectF(0, 0, pm.width(), pm.height()))
                else:
                    fb = self._fallback(z, tx % n, ty)
                    if fb:
                        p.drawPixmap(target, fb[0], fb[1])

        # GPX tracks
        p.setPen(QPen(RED, 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        for seg in self.tracks:
            sx, _sy = self._screen(*seg[0])
            fx, _fy = project(*seg[0], z)
            shift = sx - (fx - self._cx + w / 2)  # same world copy for the whole segment
            pts = []
            for lat, lon in seg:
                x, y = project(lat, lon, z)
                pts.append(QPointF(x - self._cx + w / 2 + shift, y - self._cy + h / 2))
            p.drawPolyline(QPolygonF(pts))

        # markers
        def dot(m: Marker, color: QColor, r: float) -> None:
            x, y = self._screen(m.lat, m.lon)
            if -20 < x < w + 20 and -20 < y < h + 20:
                p.setPen(QPen(Qt.GlobalColor.white, 2))
                p.setBrush(color)
                p.drawEllipse(QPointF(x, y), r, r)

        for m in self.photos:
            if not m.selected:
                dot(m, GREEN, 5.5)
        for m in self.photos:
            if m.selected:
                dot(m, BLUE, 7)
        for m in self.pending:
            dot(m, ORANGE, 5.5)

        if self.pin:
            x, y = self._screen(*self.pin)
            path = QPainterPath()
            path.moveTo(x, y)
            path.cubicTo(x - 4, y - 10, x - 11, y - 15, x - 11, y - 24)
            path.arcTo(x - 11, y - 35, 22, 22, 180, -180)
            path.cubicTo(x + 11, y - 15, x + 4, y - 10, x, y)
            p.setPen(QPen(QColor("#7a1d18"), 1.5))
            p.setBrush(RED)
            p.drawPath(path)
            p.setBrush(Qt.GlobalColor.white)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(x, y - 24), 4, 4)

        # attribution (required by the OpenStreetMap tile usage policy)
        text = "© OpenStreetMap contributors"
        f = QFont(self.font())
        f.setPointSizeF(max(7.0, f.pointSizeF() - 1.5))
        p.setFont(f)
        r = p.fontMetrics().boundingRect(text).adjusted(-5, -2, 5, 2)
        r.moveBottomRight(QPoint(w - 1, h - 1))
        p.fillRect(r, QColor(255, 255, 255, 190))
        p.setPen(QColor("#333"))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)

        if self._dragover:
            p.setPen(QPen(BLUE, 3, Qt.PenStyle.DashLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRect(self.rect().adjusted(2, 2, -3, -3))
        p.end()

    # ------------------------------------------------------------ interaction
    def _hit(self, pos: QPointF, markers: list[Marker], radius: float = 9) -> Marker | None:
        best, best_d = None, radius * radius
        for m in markers:
            x, y = self._screen(m.lat, m.lon)
            d = (x - pos.x()) ** 2 + (y - pos.y()) ** 2
            if d <= best_d:
                best, best_d = m, d
        return best

    def _on_pin(self, pos: QPointF) -> bool:
        if not self.pin:
            return False
        x, y = self._screen(*self.pin)
        return abs(pos.x() - x) <= 12 and y - 36 <= pos.y() <= y + 2

    def mousePressEvent(self, ev) -> None:
        if ev.button() != Qt.MouseButton.LeftButton:
            return
        self._press = ev.position().toPoint()
        self._press_center = (self._cx, self._cy)
        self._dragging_map = False
        self._dragging_pin = self._on_pin(ev.position())
        self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, ev) -> None:
        pos = ev.position()
        if self._press is None:
            over = self._on_pin(pos) or self._hit(pos, self.photos) is not None
            self.setCursor(Qt.CursorShape.PointingHandCursor if over else Qt.CursorShape.OpenHandCursor)
            return
        d = pos.toPoint() - self._press
        if self._dragging_pin:
            # the pin tip follows the cursor
            self.pin = self.latlon_at(pos)
            self.update()
            return
        if self._dragging_map or d.manhattanLength() > 4:
            self._dragging_map = True
            self._cx = self._press_center[0] - d.x()
            self._cy = self._press_center[1] - d.y()
            self._clamp()
            self.update()

    def mouseReleaseEvent(self, ev) -> None:
        if ev.button() != Qt.MouseButton.LeftButton or self._press is None:
            return
        pos = ev.position()
        moved = (pos.toPoint() - self._press).manhattanLength() > 4
        self._press = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        if self._dragging_pin:
            self._dragging_pin = False
            if moved and self.pin:
                self.pinMoved.emit(*self.pin)
            return
        if self._dragging_map:
            self._dragging_map = False
            return
        m = self._hit(pos, self.photos)
        if m is not None:
            self.markerClicked.emit(m.key)
            return
        lat, lon = self.latlon_at(pos)
        self.pin = (lat, lon)
        self.update()
        self.clicked.emit(lat, lon)

    def mouseDoubleClickEvent(self, ev) -> None:
        if ev.button() == Qt.MouseButton.LeftButton:
            self.zoom_by(1, ev.position())

    def wheelEvent(self, ev) -> None:
        self._wheel += ev.angleDelta().y()
        while abs(self._wheel) >= 120:
            step = 1 if self._wheel > 0 else -1
            self._wheel -= step * 120
            self.zoom_by(step, ev.position())
        ev.accept()

    def event(self, ev) -> bool:
        if ev.type() == ev.Type.ToolTip:
            pos = QPointF(ev.pos())
            m = self._hit(pos, self.pending) or self._hit(pos, self.photos)
            if m is not None and m.tip:
                QToolTip.showText(ev.globalPos(), m.tip, self)
            else:
                QToolTip.hideText()
                ev.ignore()
            return True
        return super().event(ev)

    # ------------------------------------------------------------ drag and drop
    def dragEnterEvent(self, ev) -> None:
        if ev.mimeData().hasFormat(MIME):
            ev.acceptProposedAction()
            self._dragover = True
            self.update()

    def dragMoveEvent(self, ev) -> None:
        if ev.mimeData().hasFormat(MIME):
            ev.acceptProposedAction()

    def dragLeaveEvent(self, _ev) -> None:
        self._dragover = False
        self.update()

    def dropEvent(self, ev) -> None:
        self._dragover = False
        self.update()
        data = ev.mimeData()
        if not data.hasFormat(MIME):
            return
        paths = bytes(data.data(MIME)).decode("utf-8").split("\n")
        paths = [x for x in paths if x]
        if not paths:
            return
        ev.acceptProposedAction()
        lat, lon = self.latlon_at(ev.position())
        self.pin = (lat, lon)
        self.photosDropped.emit(paths, lat, lon)
