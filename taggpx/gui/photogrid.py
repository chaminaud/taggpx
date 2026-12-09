# taggpx — photo EXIF editor and geotagger
# Copyright (C) 2026 Hervé Chaminaud
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Photo library grid: model (photos + thumbnails), tile delegate, view."""

from __future__ import annotations

from collections import OrderedDict

from PySide6.QtCore import (QAbstractListModel, QMimeData, QModelIndex, QRect, QRectF, QSize, Qt,
                            QThreadPool, Signal)
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QLabel, QListView, QStyle, QStyledItemDelegate

from .. import thumbs
from ..i18n import _
from .mapwidget import MIME
from .workers import run_async

PhotoRole = Qt.ItemDataRole.UserRole + 1
PathRole = Qt.ItemDataRole.UserRole + 2

BG = QColor("#1e2228")
IMG_BG = QColor("#0d0f12")
ACCENT = QColor("#3d8bfd")
SEL_BG = QColor("#1d2a3d")
MUTED = QColor("#8b949e")
TEXT = QColor("#e6e8eb")
GREEN = QColor("#3fb950")
ORANGE = QColor("#d29922")
RED = QColor("#f85149")


def tile_sub(p: dict) -> str:
    parts = []
    dt = p.get("datetime")
    if dt and len(dt) >= 16 and dt[4] == ":":
        parts.append(f"{dt[8:10]}/{dt[5:7]}/{dt[0:4]} {dt[11:16]}")
    elif dt:
        parts.append(dt[:16])
    place = ", ".join(x for x in (p.get("city"), p.get("country")) if x)
    if place:
        parts.append(place)
    return " · ".join(parts)


class PhotoModel(QAbstractListModel):
    thumbReady = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.photos: list[dict] = []
        self._row: dict[str, int] = {}
        self.pending: dict[str, dict] = {}   # path -> GPX match proposed
        self.busy: set[str] = set()
        self.failed: set[str] = set()
        self.clip: str | None = None
        self._thumbs: OrderedDict[tuple[str, str], QPixmap] = OrderedDict()
        self._requested: set[tuple[str, str]] = set()
        self._none: set[tuple[str, str]] = set()
        self._generation = 0
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(4)

    # -------------------------------------------------- content
    def set_photos(self, photos: list[dict]) -> None:
        self.beginResetModel()
        self.photos = list(photos)
        self._row = {p["path"]: i for i, p in enumerate(self.photos)}
        self.busy.clear()
        self.failed.clear()
        self._generation += 1
        self._requested.clear()
        self.endResetModel()

    def update_photos(self, entries: list[dict]) -> None:
        for e in entries or []:
            i = self._row.get(e["path"])
            if i is None:
                continue
            self.photos[i] = e
            self.refresh(e["path"])

    def photo(self, path: str) -> dict | None:
        i = self._row.get(path)
        return self.photos[i] if i is not None else None

    def row_of(self, path: str) -> int:
        return self._row.get(path, -1)

    def refresh(self, path: str | None = None) -> None:
        if path is None:
            if self.photos:
                self.dataChanged.emit(self.index(0), self.index(len(self.photos) - 1))
            return
        i = self._row.get(path)
        if i is not None:
            idx = self.index(i)
            self.dataChanged.emit(idx, idx)

    # -------------------------------------------------- Qt model
    def rowCount(self, parent=QModelIndex()) -> int:
        return 0 if parent.isValid() else len(self.photos)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if not index.isValid():
            return None
        p = self.photos[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return p["name"]
        if role == PhotoRole:
            return p
        if role == PathRole:
            return p["path"]
        if role == Qt.ItemDataRole.ToolTipRole:
            tip = [p["path"]]
            if p.get("has_gps"):
                alt = f" · {round(p['alt'])} m" if p.get("alt") is not None else ""
                tip.append(f"GPS {p['lat']:.5f}, {p['lon']:.5f}{alt}")
            sub = tile_sub(p)
            if sub:
                tip.append(sub)
            return "\n".join(tip)
        return None

    def flags(self, index):
        f = super().flags(index)
        return f | Qt.ItemFlag.ItemIsDragEnabled if index.isValid() else f

    def mimeTypes(self) -> list[str]:
        return [MIME]

    def mimeData(self, indexes) -> QMimeData:
        rows = sorted({i.row() for i in indexes})
        md = QMimeData()
        md.setData(MIME, "\n".join(self.photos[r]["path"] for r in rows).encode("utf-8"))
        return md

    def supportedDragActions(self):
        return Qt.DropAction.CopyAction

    # -------------------------------------------------- thumbnails
    def thumb(self, p: dict, size: int = 320) -> QPixmap | None:
        """Cached thumbnail, or None (then requested in the background)."""
        key = (p["path"], p.get("mtime", ""))
        pm = self._thumbs.get(key)
        if pm is not None:
            self._thumbs.move_to_end(key)
            return pm
        if key in self._none or key in self._requested:
            return None
        self._requested.add(key)
        gen = self._generation
        path = p["path"]

        def load():
            if gen != self._generation:  # folder changed meanwhile
                return None
            data = thumbs.thumbnail(path, size)
            if not data:
                return False
            img = QImage.fromData(data)
            return img if not img.isNull() else False

        def ok(img):
            self._requested.discard(key)
            if img is None:
                return
            if img is False:
                self._none.add(key)
            else:
                if img.width() > 280:
                    img = img.scaledToWidth(280, Qt.TransformationMode.SmoothTransformation)
                self._thumbs[key] = QPixmap.fromImage(img)
                while len(self._thumbs) > 700:
                    self._thumbs.popitem(last=False)
            self.refresh(path)

        run_async(load, ok, lambda _e: ok(False), pool=self.pool)
        return None

    def has_no_preview(self, p: dict) -> bool:
        return (p["path"], p.get("mtime", "")) in self._none


class TileDelegate(QStyledItemDelegate):
    def __init__(self, model: PhotoModel, parent=None) -> None:
        super().__init__(parent)
        self.model = model
        self.size = 150

    def tile_size(self) -> QSize:
        fm_h = 15
        return QSize(self.size, round(self.size * 3 / 4) + 2 * fm_h + 8)

    def sizeHint(self, _option, _index) -> QSize:
        return self.tile_size()

    def paint(self, painter: QPainter, option, index) -> None:
        p = index.data(PhotoRole)
        if p is None:
            return
        m = self.model
        path = p["path"]
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(option.rect).adjusted(3, 3, -3, -3)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        current = bool(option.state & QStyle.StateFlag.State_HasFocus) or \
            (option.widget is not None and option.widget.currentIndex() == index)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(SEL_BG if selected else BG)
        painter.drawRoundedRect(r, 6, 6)

        # image (4:3 area)
        img_r = QRectF(r.x() + 2, r.y() + 2, r.width() - 4, (r.width() - 4) * 3 / 4)
        painter.fillRect(img_r, IMG_BG)
        pm = m.thumb(p)
        if pm is not None:
            s = pm.size().scaled(img_r.size().toSize(), Qt.AspectRatioMode.KeepAspectRatio)
            target = QRectF(0, 0, s.width(), s.height())
            target.moveCenter(img_r.center())
            painter.drawPixmap(target, pm, QRectF(pm.rect()))
        else:
            painter.setPen(MUTED)
            painter.drawText(img_r, Qt.AlignmentFlag.AlignCenter,
                             _("no preview") if m.has_no_preview(p) else "…")

        small = QFont(option.font)
        small.setPointSizeF(max(7.0, option.font.pointSizeF() - 1.5))
        painter.setFont(small)
        fm = painter.fontMetrics()

        def badge(text: str, color: QColor, right: bool) -> None:
            w = fm.horizontalAdvance(text) + 10
            h = fm.height() + 2
            x = img_r.right() - w - 3 if right else img_r.left() + 3
            br = QRectF(x, img_r.top() + 3, w, h)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 165))
            painter.drawRoundedRect(br, h / 2, h / 2)
            painter.setPen(color)
            painter.drawText(br, Qt.AlignmentFlag.AlignCenter, text)

        pend = m.pending.get(path)
        if pend and not pend.get("error"):
            badge("GPX", ORANGE, True)
        elif p.get("has_gps"):
            badge("● GPS", GREEN, True)
        else:
            badge(_("no GPS"), MUTED, True)
        if p.get("raw"):
            badge("RAW+xmp" if p.get("sidecar") else "RAW", MUTED, False)

        # texts
        y = img_r.bottom() + 2
        name = ("📋 " if m.clip == path else "") + p["name"]
        text_r = QRectF(r.x() + 5, y, r.width() - 10, fm.height() + 2)
        painter.setFont(option.font if option.font.pointSizeF() < 10 else small)
        painter.setPen(TEXT)
        painter.drawText(text_r, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                         painter.fontMetrics().elidedText(name, Qt.TextElideMode.ElideMiddle, int(text_r.width())))
        painter.setFont(small)
        painter.setPen(MUTED)
        sub_r = text_r.translated(0, text_r.height())
        painter.drawText(sub_r, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                         fm.elidedText(tile_sub(p), Qt.TextElideMode.ElideRight, int(sub_r.width())))

        # state overlays
        if path in m.busy:
            painter.fillRect(img_r, QColor(13, 15, 18, 150))
            painter.setPen(QPen(ACCENT, 4))
            c = img_r.center()
            painter.drawArc(QRectF(c.x() - 12, c.y() - 12, 24, 24), 0, 270 * 16)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        if path in m.failed:
            painter.setPen(QPen(RED, 2))
            painter.drawRoundedRect(r, 6, 6)
        elif selected:
            painter.setPen(QPen(ACCENT, 2))
            painter.drawRoundedRect(r, 6, 6)
        if current:
            painter.setPen(QPen(Qt.GlobalColor.white, 1.5))
            painter.drawRoundedRect(r.adjusted(2.5, 2.5, -2.5, -2.5), 5, 5)
        painter.restore()


class PhotoView(QListView):
    """Icon grid with click / Ctrl+click / Shift+click selection, drag to the map."""

    activated_path = Signal(str)

    def __init__(self, model: PhotoModel, parent=None) -> None:
        super().__init__(parent)
        self.setModel(model)
        self.delegate = TileDelegate(model, self)
        self.setItemDelegate(self.delegate)
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setMovement(QListView.Movement.Static)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setUniformItemSizes(True)
        self.setSpacing(2)
        self.setDragEnabled(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.setDefaultDropAction(Qt.DropAction.CopyAction)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.setWordWrap(False)
        self.empty = QLabel(self.viewport())
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setStyleSheet("color: #8b949e; padding: 20px;")
        self.empty.setWordWrap(True)
        self.empty.hide()

    def set_tile_size(self, size: int) -> None:
        self.delegate.size = size
        self.setGridSize(self.delegate.tile_size() + QSize(4, 4))
        self.doItemsLayout()

    def show_message(self, text: str | None) -> None:
        if text:
            self.empty.setText(text)
            self.empty.setGeometry(QRect(0, 0, self.viewport().width(), 80))
            self.empty.show()
        else:
            self.empty.hide()

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self.empty.setGeometry(QRect(0, 0, self.viewport().width(), 80))

    def selected_paths(self) -> list[str]:
        rows = sorted(i.row() for i in self.selectionModel().selectedIndexes())
        m: PhotoModel = self.model()
        return [m.photos[r]["path"] for r in rows]
