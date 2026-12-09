# taggpx — photo EXIF editor and geotagger
# Copyright (C) 2026 Hervé Chaminaud
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Main window."""

from __future__ import annotations

import os
import re
import sys
import zoneinfo
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QByteArray, QDir, QProcess, QSettings, QSize, Qt, QTimeZone, QTimer
from PySide6.QtGui import (QAction, QActionGroup, QColor, QDoubleValidator, QIcon, QImage, QIntValidator,
                           QKeySequence, QPixmap)
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QCompleter, QDialog, QFileDialog,
                               QFileSystemModel, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                               QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSlider, QSpinBox, QSplitter,
                               QTableWidget, QTableWidgetItem, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from .. import __version__, actions, geocode, library, thumbs
from ..gpx import Track
from ..i18n import LANGUAGES, _, language
from ..system import cache_dir, resource_dir
from .exiftree import ExifTree, TagRole, ValueRole
from .mapwidget import MapWidget, Marker
from .photogrid import PhotoModel, PhotoView, tile_sub
from .workers import Batch, run_async

OK, ERR, INFO = "ok", "err", "info"
LOG_COLORS = {OK: QColor("#3fb950"), ERR: QColor("#f85149"), INFO: QColor("#8b949e")}

# common fields: key -> tags read (in order of preference) / written
COMMON = {
    "title": {"read": ["XMP-dc:Title", "IPTC:ObjectName"], "write": ["XMP-dc:Title", "IPTC:ObjectName"]},
    "description": {"read": ["XMP-dc:Description", "IFD0:ImageDescription", "IPTC:Caption-Abstract"],
                    "write": ["EXIF:ImageDescription", "XMP-dc:Description", "IPTC:Caption-Abstract"]},
    "artist": {"read": ["IFD0:Artist", "XMP-dc:Creator", "IPTC:By-line"],
               "write": ["EXIF:Artist", "XMP-dc:Creator", "IPTC:By-line"]},
    "copyright": {"read": ["IFD0:Copyright", "XMP-dc:Rights", "IPTC:CopyrightNotice"],
                  "write": ["EXIF:Copyright", "XMP-dc:Rights", "IPTC:CopyrightNotice"]},
    "keywords": {"read": ["XMP-dc:Subject", "IPTC:Keywords"], "write": ["XMP-dc:Subject", "IPTC:Keywords"],
                 "list": True},
    "rating": {"read": ["XMP-xmp:Rating"], "write": ["XMP-xmp:Rating"]},
    "datetime": {"read": ["ExifIFD:DateTimeOriginal", "XMP-exif:DateTimeOriginal", "XMP-photoshop:DateCreated",
                          "QuickTime:CreateDate", "PNG:CreationTime"],
                 "write": ["DateTimeOriginal", "CreateDate"]},
    "offset": {"read": ["ExifIFD:OffsetTimeOriginal"],
               "write": ["OffsetTimeOriginal", "OffsetTimeDigitized", "OffsetTime"]},
}

HMS_RE = re.compile(r"^([+-])?(\d+)(?::(\d{1,2}))?(?::(\d{1,2}))?$")


def parse_hms(s: str) -> int | None:
    """'±HH:MM:SS' -> seconds, or None."""
    m = HMS_RE.match(s.strip())
    if not m:
        return None
    sign = -1 if m.group(1) == "-" else 1
    return sign * (int(m.group(2)) * 3600 + int(m.group(3) or 0) * 60 + int(m.group(4) or 0))


def fnum(v, d: int = 6) -> str:
    return "" if v is None else f"{float(v):.{d}f}"


def local_time(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        return datetime.fromisoformat(iso).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return iso


def float_or_none(text: str) -> float | None:
    text = text.strip().replace(",", ".")
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def system_tz() -> str:
    try:
        tz = bytes(QTimeZone.systemTimeZoneId()).decode()
        return tz or "UTC"
    except Exception:
        return "UTC"


class Lightbox(QDialog):
    def __init__(self, parent, photo: dict) -> None:
        super().__init__(parent)
        self.setWindowTitle(photo["name"])
        self.setStyleSheet("background: #000;")
        lay = QVBoxLayout(self)
        self.img = QLabel(_("Loading…"))
        self.img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.img.setStyleSheet("color: #8b949e;")
        cap = QLabel(f"{photo['name']}   {tile_sub(photo)}")
        cap.setStyleSheet("color: #8b949e;")
        cap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.img, 1)
        lay.addWidget(cap)
        self._pm = None
        screen = parent.screen().availableGeometry()
        self.resize(int(screen.width() * 0.85), int(screen.height() * 0.85))

        def load():
            data = thumbs.thumbnail(photo["path"], 1280)
            return QImage.fromData(data) if data else None

        def ok(img):
            if img is None or img.isNull():
                self.img.setText(_("no preview"))
                return
            self._pm = QPixmap.fromImage(img)
            self._fit()

        run_async(load, ok, lambda _e: ok(None))

    def _fit(self) -> None:
        if self._pm:
            self.img.setPixmap(self._pm.scaled(self.img.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                               Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self._fit()

    def mousePressEvent(self, _ev) -> None:
        self.accept()


class MainWindow(QMainWindow):
    def __init__(self, start_dir: str | None = None) -> None:
        super().__init__()
        self.settings = QSettings("taggpx", "taggpx")
        self.setWindowTitle("taggpx")
        icon = resource_dir() / "resources" / "taggpx.png"
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        self.track = Track()
        self.dir = ""
        self.parent_dir: str | None = None
        self.ref: dict | None = None
        self.clip: dict | None = None
        self.active: str | None = None
        self.active_meta: dict | None = None
        self.batch: Batch | None = None
        self.pin_seq = 0
        self.start_dir = start_dir

        self.model = PhotoModel(self)
        self._build_menus()
        self._build_ui()
        self._restore()
        QTimer.singleShot(0, self._startup)

    # ================================================================ UI
    def _build_menus(self) -> None:
        mb = self.menuBar()
        m = mb.addMenu(_("&File"))
        a = m.addAction(_("&Open folder…"), self.browse_dir)
        a.setShortcut(QKeySequence.StandardKey.Open)
        m.addAction(_("&Refresh"), lambda: self.open_dir(self.dir)).setShortcut(QKeySequence("F5"))
        m.addAction(_("Load &GPX track…"), self.load_gpx_dialog)
        m.addSeparator()
        a = m.addAction(_("&Quit"), self.close)
        a.setShortcut(QKeySequence.StandardKey.Quit)

        m = mb.addMenu(_("&Edit"))
        self.act_copy = QAction(_("Copy position of the active photo"), self)
        self.act_copy.setShortcut(QKeySequence.StandardKey.Copy)
        self.act_copy.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.act_copy.triggered.connect(self.copy_active_position)
        self.act_paste = QAction(_("Paste position on the selected photos"), self)
        self.act_paste.setShortcut(QKeySequence.StandardKey.Paste)
        self.act_paste.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.act_paste.triggered.connect(self.paste_position)
        m.addAction(self.act_copy)
        m.addAction(self.act_paste)
        m.addSeparator()
        m.addAction(_("Select &all"), lambda: self.view.selectAll())
        m.addAction(_("Select &none"), lambda: self.view.clearSelection())
        m.addAction(_("Select photos without GPS"), self.select_no_gps)
        m.addSeparator()
        a = m.addAction(_("&Find in EXIF"), self.focus_exif_search)
        a.setShortcut(QKeySequence.StandardKey.Find)

        m = mb.addMenu(_("&Options"))
        self.opt_backup = m.addAction(_("Keep a backup copy (file_original)"))
        self.opt_sidecar = m.addAction(_("RAW: write to a .xmp sidecar"))
        self.opt_geocode = m.addAction(_("Fill in the location (city, country)"))
        self.opt_autoelev = m.addAction(_("Automatic altitude"))
        for a, key, default in ((self.opt_backup, "opt_backup", True), (self.opt_sidecar, "opt_sidecar", False),
                                (self.opt_geocode, "opt_geocode", True), (self.opt_autoelev, "opt_autoelev", True)):
            a.setCheckable(True)
            a.setChecked(self.settings.value(key, default, type=bool))
            a.toggled.connect(lambda v, k=key: self.settings.setValue(k, v))
        m.addSeparator()
        lm = m.addMenu(_("&Language"))
        group = QActionGroup(self)
        current = self.settings.value("language", "", type=str)
        for code, label in [("", _("System default")), *LANGUAGES.items()]:
            a = lm.addAction(label)
            a.setCheckable(True)
            a.setChecked(code == current)
            group.addAction(a)
            a.triggered.connect(lambda _c=False, c=code: self.set_language(c))

        m = mb.addMenu(_("&Help"))
        m.addAction(_("&About taggpx"), self.about)

    def _build_ui(self) -> None:
        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- folder bar
        bar = QWidget()
        bar.setObjectName("bar")
        hb = QHBoxLayout(bar)
        hb.setContentsMargins(8, 6, 8, 6)
        self.btn_up = QToolButton(text="⬆")
        self.btn_up.setToolTip(_("Parent folder"))
        self.btn_up.clicked.connect(lambda: self.parent_dir and self.open_dir(self.parent_dir))
        self.dir_edit = QLineEdit()
        self.dir_edit.setPlaceholderText(_("Photo folder (e.g. /home/me/Pictures or C:\\Users\\me\\Pictures)"))
        fs = QFileSystemModel(self)
        fs.setFilter(QDir.Filter.AllDirs | QDir.Filter.NoDotAndDotDot | QDir.Filter.Drives)
        fs.setRootPath("")
        comp = QCompleter(fs, self)
        self.dir_edit.setCompleter(comp)
        self.dir_edit.returnPressed.connect(lambda: self.open_dir(self.dir_edit.text().strip()))
        btn_open = QPushButton(_("Open"))
        btn_open.clicked.connect(lambda: self.open_dir(self.dir_edit.text().strip()))
        btn_browse = QPushButton(_("Browse…"))
        btn_browse.clicked.connect(self.browse_dir)
        self.subdirs = QComboBox()
        self.subdirs.setMinimumWidth(160)
        self.subdirs.activated.connect(self._subdir_chosen)
        self.status = QLabel()
        hb.addWidget(QLabel("<b>taggpx</b>"))
        hb.addWidget(self.btn_up)
        hb.addWidget(self.dir_edit, 1)
        hb.addWidget(btn_open)
        hb.addWidget(btn_browse)
        hb.addWidget(self.subdirs)
        hb.addSpacing(12)
        for a, label, tip in (
                (self.opt_backup, _("Backup copy"), _("ExifTool keeps a file_original copy before modifying")),
                (self.opt_sidecar, _("RAW → .xmp sidecar"),
                 _("For RAW files, write to a .xmp file next to it instead of modifying the RAW")),
                (self.opt_geocode, _("Location (city, country)"),
                 _("Fill in city / region / country with OpenStreetMap (Nominatim)"))):
            cb = QCheckBox(label)
            cb.setToolTip(tip)
            cb.setChecked(a.isChecked())
            cb.toggled.connect(a.setChecked)
            a.toggled.connect(cb.setChecked)
            hb.addWidget(cb)
        hb.addSpacing(12)
        hb.addWidget(self.status)
        root.addWidget(bar)

        # --- library | side
        self.hsplit = QSplitter(Qt.Orientation.Horizontal)
        lib = QWidget()
        lv = QVBoxLayout(lib)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(0)
        tb = QWidget()
        tb.setObjectName("bar")
        th = QHBoxLayout(tb)
        th.setContentsMargins(8, 4, 8, 4)
        for label, fn in ((_("All"), lambda: self.view.selectAll()), (_("None"), lambda: self.view.clearSelection()),
                          (_("Without GPS"), self.select_no_gps)):
            b = QPushButton(label)
            b.clicked.connect(fn)
            th.addWidget(b)
        self.btn_sync = QPushButton(_("📍 Sync position"))
        self.btn_sync.setToolTip(_("Copies the position of the geotagged photo of the selection to the other "
                                   "selected photos (right-click a photo for more options)"))
        self.btn_sync.clicked.connect(self.sync_selection)
        th.addWidget(self.btn_sync)
        self.sel_count = QLabel()
        self.sel_count.setStyleSheet("color: #8b949e;")
        th.addWidget(self.sel_count)
        th.addStretch(1)
        th.addWidget(QLabel(_("Size")))
        self.zoom = QSlider(Qt.Orientation.Horizontal)
        self.zoom.setRange(90, 260)
        self.zoom.setFixedWidth(120)
        self.zoom.valueChanged.connect(self._tile_size)
        th.addWidget(self.zoom)
        lv.addWidget(tb)
        self.view = PhotoView(self.model)
        self.view.selectionModel().selectionChanged.connect(self._selection_changed)
        self.view.selectionModel().currentChanged.connect(self._current_changed)
        self.view.doubleClicked.connect(lambda idx: Lightbox(self, self.model.photos[idx.row()]).exec())
        self.view.customContextMenuRequested.connect(self._context_menu)
        self.view.addAction(self.act_copy)
        self.view.addAction(self.act_paste)
        lv.addWidget(self.view, 1)
        self.hsplit.addWidget(lib)

        side = QWidget()
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 0, 0, 0)
        sv.setSpacing(0)
        self.vsplit = QSplitter(Qt.Orientation.Vertical)
        self.map = MapWidget(cache_dir() / "tiles", geocode.USER_AGENT)
        self.map.clicked.connect(lambda lat, lon: self.set_pin(lat, lon))
        self.map.pinMoved.connect(lambda lat, lon: self.set_pin(lat, lon))
        self.map.markerClicked.connect(self.select_only)
        self.map.photosDropped.connect(self._photos_dropped)
        self.map.addAction(self.act_copy)
        self.map.addAction(self.act_paste)
        self.vsplit.addWidget(self.map)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._scroll(self._tab_map()), _("Map"))
        self.tabs.addTab(self._scroll(self._tab_gpx()), _("GPX"))
        self.tabs.addTab(self._scroll(self._tab_photo()), _("Other photo"))
        self.tab_exif_index = self.tabs.addTab(self._tab_exif(), _("EXIF"))
        self.tabs.addTab(self._scroll(self._tab_dates()), _("Dates"))
        self.vsplit.addWidget(self.tabs)
        self.vsplit.setStretchFactor(0, 1)
        self.vsplit.setStretchFactor(1, 1)
        sv.addWidget(self.vsplit, 1)

        # progress + log
        self.progress = QWidget()
        self.progress.setObjectName("bar")
        ph = QHBoxLayout(self.progress)
        ph.setContentsMargins(8, 3, 8, 3)
        self.progress_bar = QProgressBar()
        self.progress_label = QLabel()
        btn_stop = QPushButton(_("Stop"))
        btn_stop.clicked.connect(lambda: self.batch and self.batch.stop())
        ph.addWidget(self.progress_label, 1)
        ph.addWidget(self.progress_bar, 1)
        ph.addWidget(btn_stop)
        self.progress.hide()
        sv.addWidget(self.progress)
        self.log_list = QListWidget()
        self.log_list.setObjectName("log")
        self.log_list.setMaximumHeight(130)
        self.log_list.setWordWrap(True)
        sv.addWidget(self.log_list)
        self.hsplit.addWidget(side)
        self.hsplit.setStretchFactor(0, 45)
        self.hsplit.setStretchFactor(1, 55)
        root.addWidget(self.hsplit, 1)
        self.setCentralWidget(central)

    @staticmethod
    def _scroll(w: QWidget) -> QScrollArea:
        sa = QScrollArea()
        sa.setWidgetResizable(True)
        sa.setFrameShape(QScrollArea.Shape.NoFrame)
        sa.setWidget(w)
        return sa

    @staticmethod
    def _hint(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setStyleSheet("color: #8b949e; font-size: 11px;")
        return lbl

    @staticmethod
    def _row(*widgets, stretch_last: bool = False) -> QHBoxLayout:
        h = QHBoxLayout()
        for w in widgets:
            if isinstance(w, str):
                w = QLabel(w)
            h.addWidget(w)
        if not stretch_last:
            h.addStretch(1)
        return h

    def _tab_map(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        self.search = QLineEdit()
        self.search.setPlaceholderText(_("Search for a place, an address…"))
        self.search.returnPressed.connect(self.do_search)
        b = QPushButton(_("Search"))
        b.clicked.connect(self.do_search)
        v.addLayout(self._row(self.search, b, stretch_last=True))
        self.search_results = QListWidget()
        self.search_results.setMaximumHeight(110)
        self.search_results.hide()
        self.search_results.itemClicked.connect(self._search_pick)
        v.addWidget(self.search_results)
        v.addWidget(self._hint(_("Click the map to place the pin (draggable), or drag thumbnails onto the map.")))
        dv = QDoubleValidator()
        self.pin_lat, self.pin_lon, self.pin_alt = QLineEdit(), QLineEdit(), QLineEdit()
        for e in (self.pin_lat, self.pin_lon, self.pin_alt):
            e.setMaximumWidth(120)
        self.pin_lat.editingFinished.connect(self._pin_edited)
        self.pin_lon.editingFinished.connect(self._pin_edited)
        b = QPushButton(_("⛰ Auto"))
        b.setToolTip(_("Ground altitude (OpenTopoData)"))
        b.clicked.connect(self.fetch_elevation)
        v.addLayout(self._row(_("Lat"), self.pin_lat, _("Lon"), self.pin_lon, _("Alt (m)"), self.pin_alt, b))
        cb = QCheckBox(self.opt_autoelev.text())
        cb.setChecked(self.opt_autoelev.isChecked())
        cb.toggled.connect(self.opt_autoelev.setChecked)
        self.opt_autoelev.toggled.connect(cb.setChecked)
        self.pin_dir = QLineEdit()
        self.pin_dir.setPlaceholderText(_("optional"))
        self.pin_dir.setValidator(dv)
        self.pin_dir.setMaximumWidth(100)
        v.addLayout(self._row(cb, _("Direction (°)"), self.pin_dir))
        self.pin_place = QLabel()
        self.pin_place.setWordWrap(True)
        self.pin_place.setStyleSheet("color: #8b949e;")
        v.addWidget(self.pin_place)
        self.btn_apply_pin = QPushButton(_("Apply to the selected photos"))
        self.btn_apply_pin.setProperty("primary", True)
        self.btn_apply_pin.clicked.connect(self.apply_pin)
        b2 = QPushButton(_("Clear GPS of the selected photos"))
        b2.clicked.connect(lambda: self.clear_gps(self.view.selected_paths()))
        v.addLayout(self._row(self.btn_apply_pin, b2))
        v.addStretch(1)
        return w

    def _tab_gpx(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        b_load = QPushButton(_("Load GPX…"))
        b_load.clicked.connect(self.load_gpx_dialog)
        b_clear = QPushButton(_("Clear"))
        b_clear.clicked.connect(self.clear_gpx)
        v.addLayout(self._row(b_load, b_clear))
        self.gpx_info = QLabel(_("No track loaded."))
        self.gpx_info.setWordWrap(True)
        self.gpx_info.setStyleSheet("color: #8b949e;")
        v.addWidget(self.gpx_info)
        self.gpx_tz = QComboBox()
        self.gpx_tz.setEditable(True)
        zones = sorted(zoneinfo.available_timezones())
        here = self.settings.value("gpx_tz", "", type=str) or system_tz()
        if "UTC" not in zones:
            zones.insert(0, "UTC")
        if here not in zones:
            zones.insert(0, here)
        self.gpx_tz.addItems(zones)
        self.gpx_tz.setCurrentText(here)
        self.gpx_tz.setMinimumWidth(200)
        self.gpx_useoffset = QCheckBox(_("Use the offset recorded by the camera"))
        self.gpx_useoffset.setToolTip(_("Use OffsetTimeOriginal when the photo has it"))
        self.gpx_useoffset.setChecked(True)
        v.addLayout(self._row(_("Camera time zone"), self.gpx_tz, self.gpx_useoffset))
        self.gpx_offset = QLineEdit(self.settings.value("gpx_offset", "+00:00:00", type=str))
        self.gpx_offset.setMaximumWidth(100)
        self.gpx_offset.setToolTip(_("Shifts all the times of the GPX track (e.g. +01:00:00 if the GPS recorded "
                                     "local time as if it were UTC in winter, or -01:00:00 the other way round)"))
        self.gpx_offset.textChanged.connect(self.show_track_info)
        self.gpx_offset.editingFinished.connect(self._gpx_offset_changed)
        b_dl = QPushButton(_("⬇ Save shifted GPX…"))
        b_dl.setToolTip(_("Save the track with the shifted times"))
        b_dl.clicked.connect(self.save_shifted_gpx)
        v.addLayout(self._row(_("GPX time shift"), self.gpx_offset, b_dl))
        self.gpx_camoffset = QLineEdit("+00:00:00")
        self.gpx_camoffset.setMaximumWidth(100)
        self.gpx_camoffset.setToolTip(_("To add to the camera time to get the exact time "
                                        "(e.g. -00:01:30 if the camera is 90 s fast)"))
        self.gpx_tol = QSpinBox()
        self.gpx_tol.setRange(0, 1440)
        self.gpx_tol.setValue(5)
        self.gpx_gap = QSpinBox()
        self.gpx_gap.setRange(0, 1440)
        self.gpx_gap.setValue(30)
        self.gpx_gap.setToolTip(_("Maximum gap between two GPX points to interpolate"))
        v.addLayout(self._row(_("Clock correction"), self.gpx_camoffset, _("Tolerance (min)"), self.gpx_tol,
                              _("Max gap (min)"), self.gpx_gap))
        b_prev = QPushButton(_("Preview"))
        b_prev.clicked.connect(self.gpx_preview)
        self.btn_gpx_apply = QPushButton(_("Write positions"))
        self.btn_gpx_apply.setProperty("primary", True)
        self.btn_gpx_apply.setEnabled(False)
        self.btn_gpx_apply.clicked.connect(self.gpx_apply)
        v.addLayout(self._row(b_prev, self.btn_gpx_apply))
        self.gpx_table = QTableWidget(0, 4)
        self.gpx_table.setHorizontalHeaderLabels([_("Photo"), _("Time (local)"), _("Position"), _("Method")])
        self.gpx_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.gpx_table.horizontalHeader().setStretchLastSection(True)
        self.gpx_table.verticalHeader().hide()
        self.gpx_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.gpx_table.cellClicked.connect(lambda r, _c: self.select_only(self.gpx_table.item(r, 0).data(Qt.ItemDataRole.UserRole)))
        v.addWidget(self.gpx_table, 1)
        return w

    def _tab_photo(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(self._hint(_(
            "Copies the position (and the location) of an already geotagged photo to the selected photos. "
            "Faster: right-click the source photo → “Apply its position…”, the “📍 Sync position” button, "
            "or Ctrl+C on the source photo then Ctrl+V on the selected photos. "
            "The options below also apply to these shortcuts.")))
        self.ref_path = QLineEdit()
        self.ref_path.setPlaceholderText(_("Path of the reference photo"))
        self.ref_path.returnPressed.connect(self.load_ref)
        b_act = QPushButton(_("Active photo"))
        b_act.setToolTip(_("Use the active photo (last clicked)"))
        b_act.clicked.connect(self._ref_active)
        b_browse = QPushButton(_("Browse…"))
        b_browse.clicked.connect(self._ref_browse)
        b_read = QPushButton(_("Read"))
        b_read.clicked.connect(self.load_ref)
        v.addLayout(self._row(self.ref_path, b_act, b_browse, b_read, stretch_last=True))
        self.ref_info = QLabel()
        self.ref_info.setWordWrap(True)
        self.ref_info.setStyleSheet("color: #8b949e;")
        v.addWidget(self.ref_info)
        self.ref_copyloc = QCheckBox(_("Also copy its location"))
        self.ref_copyloc.setChecked(self.settings.value("ref_copyloc", True, type=bool))
        self.ref_copyloc.toggled.connect(lambda x: self.settings.setValue("ref_copyloc", x))
        self.ref_copydir = QCheckBox(_("Copy its direction"))
        self.ref_copydir.setChecked(self.settings.value("ref_copydir", False, type=bool))
        self.ref_copydir.toggled.connect(lambda x: self.settings.setValue("ref_copydir", x))
        v.addLayout(self._row(self.ref_copyloc, self.ref_copydir))
        self.btn_ref_apply = QPushButton(_("Apply to the selected photos"))
        self.btn_ref_apply.setProperty("primary", True)
        self.btn_ref_apply.setEnabled(False)
        self.btn_ref_apply.clicked.connect(lambda: self.ref and self.copy_position_to(self.ref, self.view.selected_paths()))
        v.addLayout(self._row(self.btn_ref_apply))
        v.addStretch(1)
        return w

    def _tab_exif(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        self.tag_filter = QLineEdit()
        self.tag_filter.setClearButtonEnabled(True)
        self.tag_filter.setPlaceholderText(_("Search the EXIF: name, value or group (e.g. iso, canon, gps lat)…  Ctrl+F"))
        self.tag_filter.textChanged.connect(self.render_meta)
        self.tag_filter.returnPressed.connect(self._tag_filter_enter)
        self.tag_count = QLabel()
        self.tag_count.setStyleSheet("color: #8b949e;")
        v.addLayout(self._row(self.tag_filter, self.tag_count, stretch_last=True))
        self.exif_active = QLabel(_("Click a photo to show its metadata."))
        self.exif_active.setStyleSheet("color: #8b949e;")
        self.exif_active.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        v.addWidget(self.exif_active)

        self.edit_toggle = QToolButton()
        self.edit_toggle.setText(_("Edit"))
        self.edit_toggle.setCheckable(True)
        self.edit_toggle.setChecked(self.settings.value("exif_edit_open", True, type=bool))
        self.edit_toggle.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.edit_toggle.setAutoRaise(True)
        v.addWidget(self.edit_toggle)
        self.edit_box = QWidget()
        g = QGridLayout(self.edit_box)
        g.setContentsMargins(0, 0, 0, 0)
        self.form: dict[str, QLineEdit | QPlainTextEdit] = {}
        labels = {
            "title": _("Title"), "description": _("Description"), "artist": _("Author"),
            "copyright": _("Copyright"), "keywords": _("Keywords"), "rating": _("Rating (0-5)"),
            "datetime": _("Capture date"), "offset": _("Time zone offset"),
        }
        for i, (key, label) in enumerate(labels.items()):
            if key == "description":
                e = QPlainTextEdit()
                e.setFixedHeight(48)
                e.textChanged.connect(lambda e=e: self._mark_dirty(e))
            else:
                e = QLineEdit()
                e.textEdited.connect(lambda _t, e=e: self._mark_dirty(e))
            e.setProperty("orig", "")
            self.form[key] = e
            f = QFormLayout()
            f.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
            f.setContentsMargins(0, 0, 0, 0)
            f.addRow(label, e)
            g.addLayout(f, i // 2, i % 2)
        self.form["keywords"].setPlaceholderText(_("comma separated"))
        self.form["rating"].setValidator(QIntValidator(0, 5))
        self.form["datetime"].setPlaceholderText(_("YYYY:MM:DD HH:MM:SS"))
        self.form["offset"].setPlaceholderText("+01:00")
        b = QPushButton(_("Apply the modified fields to the selected photos"))
        b.setProperty("primary", True)
        b.clicked.connect(self.submit_form)
        g.addLayout(self._row(b), 4, 0, 1, 2)
        self.tag_name = QLineEdit()
        self.tag_name.setPlaceholderText(_("Tag (e.g. XMP-dc:Title, Make, IPTC:Headline)"))
        self.tag_value = QLineEdit()
        self.tag_value.setPlaceholderText(_("Value (empty = delete)"))
        self.tag_value.returnPressed.connect(self.write_generic_tag)
        b = QPushButton(_("Write"))
        b.clicked.connect(self.write_generic_tag)
        g.addLayout(self._row(self.tag_name, self.tag_value, b, stretch_last=True), 5, 0, 1, 2)
        self.exif_split = QSplitter(Qt.Orientation.Vertical)
        self.exif_split.setChildrenCollapsible(False)
        self.exif_split.addWidget(self._scroll(self.edit_box))

        def toggle(on: bool) -> None:
            self.exif_split.widget(0).setVisible(on)
            self.edit_toggle.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
            self.settings.setValue("exif_edit_open", on)
        self.edit_toggle.toggled.connect(toggle)
        toggle(self.edit_toggle.isChecked())

        self.tree = ExifTree()
        self.tree.setMinimumHeight(120)
        self.tree.itemClicked.connect(self._tag_clicked)
        self.exif_split.addWidget(self.tree)
        self.exif_split.setStretchFactor(1, 1)
        v.addWidget(self.exif_split, 1)
        return w

    def _tab_dates(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(self._hint(_("Shifts all the dates (DateTimeOriginal, CreateDate, ModifyDate…) of the selected "
                                 "photos, for example if the camera clock was wrong.")))
        self.shift_sign = QComboBox()
        self.shift_sign.addItem(_("+ forward"), 1)
        self.shift_sign.addItem(_("− backward"), -1)
        self.shift = {}
        row = [self.shift_sign]
        for key, label, mx in (("d", _("Days"), 100000), ("h", _("Hours"), 1000000),
                               ("m", _("Minutes"), 1000000), ("s", _("Seconds"), 1000000)):
            sb = QSpinBox()
            sb.setRange(0, mx)
            self.shift[key] = sb
            row += [label, sb]
        v.addLayout(self._row(*row))
        b = QPushButton(_("Shift the dates"))
        b.setProperty("primary", True)
        b.clicked.connect(self.shift_dates)
        v.addLayout(self._row(b))
        v.addStretch(1)
        return w

    # ================================================================ settings
    def _restore(self) -> None:
        geo = self.settings.value("geometry", type=QByteArray)
        if geo:
            self.restoreGeometry(geo)
        else:
            self.resize(1400, 900)
        self.hsplit.setSizes([620, 780])
        self.vsplit.setSizes([480, 420])
        for key, splitter in (("hsplit", self.hsplit), ("vsplit", self.vsplit)):
            st = self.settings.value(key, type=QByteArray)
            if st:
                splitter.restoreState(st)
        size = self.settings.value("tile_size", 150, type=int)
        self.zoom.setValue(size)
        self.view.set_tile_size(size)
        self.tabs.setCurrentIndex(self.settings.value("tab", 0, type=int))

    def closeEvent(self, ev) -> None:
        if self.batch:
            if QMessageBox.question(self, "taggpx", _("A task is running. Stop it and quit?")) != \
                    QMessageBox.StandardButton.Yes:
                ev.ignore()
                return
            self.batch.stop()
        s = self.settings
        s.setValue("geometry", self.saveGeometry())
        s.setValue("hsplit", self.hsplit.saveState())
        s.setValue("vsplit", self.vsplit.saveState())
        s.setValue("tile_size", self.zoom.value())
        s.setValue("tab", self.tabs.currentIndex())
        s.setValue("gpx_tz", self.gpx_tz.currentText())
        lat, lon = self.map.center()
        s.setValue("map_view", f"{lat:.6f},{lon:.6f},{self.map.zoom}")
        super().closeEvent(ev)

    def set_language(self, code: str) -> None:
        self.settings.setValue("language", code)
        self.settings.sync()
        r = QMessageBox.question(self, "taggpx", _("The language will change after a restart. Restart now?"))
        if r == QMessageBox.StandardButton.Yes:
            self.close()
            if not self.isVisible():
                restart()

    def about(self) -> None:
        QMessageBox.about(self, _("About taggpx"), _(
            "<h3>taggpx {version}</h3>"
            "<p>Photo metadata editor (EXIF / XMP / IPTC) and geotagger.</p>"
            "<p>Copyright © 2026 Hervé Chaminaud<br>"
            "Licence: GNU LGPL 3.0 or later.</p>"
            "<p>Metadata: ExifTool by Phil Harvey.<br>"
            "Map data © OpenStreetMap contributors; geocoding: Nominatim; altitude: OpenTopoData.</p>",
            version=__version__))

    # ================================================================ helpers
    def log(self, msg: str, kind: str = INFO) -> None:
        it = QListWidgetItem(f"{datetime.now().strftime('%H:%M:%S')}  {msg}")
        it.setForeground(LOG_COLORS.get(kind, LOG_COLORS[INFO]))
        self.log_list.insertItem(0, it)
        while self.log_list.count() > 500:
            self.log_list.takeItem(self.log_list.count() - 1)

    def log_error(self, prefix: str = ""):
        return lambda e: self.log(f"{prefix}{e}", ERR)

    def opts(self) -> dict:
        return {"backup": self.opt_backup.isChecked(), "sidecar": self.opt_sidecar.isChecked()}

    def require_selection(self) -> list[str] | None:
        paths = self.view.selected_paths()
        if not paths:
            self.log(_("First select one or more photos."), ERR)
            return None
        return paths

    def confirm(self, text: str) -> bool:
        return QMessageBox.question(self, "taggpx", text) == QMessageBox.StandardButton.Yes

    # ================================================================ startup / library
    def _startup(self) -> None:
        def ok(s):
            if s["exiftool"]:
                self.status.setText(f"ExifTool {s['exiftool_version']}")
                self.status.setStyleSheet("color: #3fb950;")
            else:
                self.status.setText(_("ExifTool not found!"))
                self.status.setStyleSheet("color: #f85149;")
                self.log(_("ExifTool is not installed: see the README (Linux: sudo dnf install perl-Image-ExifTool "
                           "or sudo apt install libimage-exiftool-perl)."), ERR)
        run_async(actions.status, ok, self.log_error())
        view = self.settings.value("map_view", "", type=str)
        try:
            lat, lon, z = view.split(",")
            self.map.set_view(float(lat), float(lon), int(z))
        except ValueError:
            pass
        start = self.start_dir or self.settings.value("dir", "", type=str) or library.default_dir()
        self.open_dir(start, fit=not self.settings.value("map_view", "", type=str))

    def browse_dir(self) -> None:
        d = QFileDialog.getExistingDirectory(self, _("Photo folder"), self.dir or library.default_dir())
        if d:
            self.open_dir(d)

    def _subdir_chosen(self, i: int) -> None:
        path = self.subdirs.itemData(i)
        if path:
            self.open_dir(path)

    def open_dir(self, directory: str, fit: bool = True) -> None:
        if not directory:
            return
        same = os.path.abspath(os.path.expanduser(directory)) == self.dir
        if not same:
            self.view.show_message(_("Loading…"))

        def ok(d):
            keep = d["dir"] == self.dir
            selected = set(self.view.selected_paths()) if keep else set()
            current = self.active if keep else None
            scroll = self.view.verticalScrollBar().value()
            self.dir = d["dir"]
            self.parent_dir = d["parent"]
            self.btn_up.setEnabled(bool(d["parent"]))
            self.dir_edit.setText(d["dir"])
            self.settings.setValue("dir", d["dir"])
            if not keep:
                self.model.pending.clear()
                self.map.set_pending_markers([])
                self.btn_gpx_apply.setEnabled(False)
                self.gpx_table.setRowCount(0)
                self.active = None
            self.model.set_photos(d["photos"])
            self.view.show_message(None if d["photos"] else _("No photo in this folder."))
            self.subdirs.clear()
            self.subdirs.addItem(_("Subfolders ({n})…", n=len(d["subdirs"])), None)
            for s in d["subdirs"]:
                self.subdirs.addItem(s["name"], s["path"])
            if len(d["roots"]) > 1:
                self.subdirs.insertSeparator(self.subdirs.count())
                for r in d["roots"]:
                    self.subdirs.addItem(r, r)
            if keep:
                sm = self.view.selectionModel()
                for path in selected:
                    row = self.model.row_of(path)
                    if row >= 0:
                        sm.select(self.model.index(row), sm.SelectionFlag.Select)
                if current and self.model.row_of(current) >= 0:
                    sm.setCurrentIndex(self.model.index(self.model.row_of(current)), sm.SelectionFlag.NoUpdate)
                self.view.verticalScrollBar().setValue(scroll)
            self.update_selection_ui()
            if fit and not keep:
                pts = [(p["lat"], p["lon"]) for p in d["photos"] if p.get("has_gps")]
                self.map.fit_bounds(pts)

        def err(e):
            self.view.show_message(str(e))
            self.log(str(e), ERR)

        run_async(lambda: library.browse(directory), ok, err)

    def _tile_size(self, v: int) -> None:
        self.view.set_tile_size(v)

    def select_no_gps(self) -> None:
        sm = self.view.selectionModel()
        sm.clearSelection()
        for i, p in enumerate(self.model.photos):
            if not p.get("has_gps"):
                sm.select(self.model.index(i), sm.SelectionFlag.Select)

    def select_only(self, path: str) -> None:
        row = self.model.row_of(path)
        if row < 0:
            return
        idx = self.model.index(row)
        self.view.selectionModel().setCurrentIndex(idx, self.view.selectionModel().SelectionFlag.ClearAndSelect)
        self.view.scrollTo(idx)

    def _selection_changed(self, *_a) -> None:
        self.update_selection_ui()

    def update_selection_ui(self) -> None:
        n = len(self.view.selectionModel().selectedIndexes())
        self.sel_count.setText(_("{n} / {total} selected", n=n, total=len(self.model.photos)))
        self.btn_apply_pin.setText(_("Apply to the {n} selected photo(s)", n=n))
        self.draw_photo_markers()

    def draw_photo_markers(self) -> None:
        sel = set(self.view.selected_paths())
        self.map.set_photo_markers([
            Marker(p["lat"], p["lon"], p["path"], p["name"], p["path"] in sel)
            for p in self.model.photos if p.get("has_gps")
        ])

    def _current_changed(self, cur, _prev) -> None:
        if cur.isValid():
            self.set_active(self.model.photos[cur.row()]["path"])

    def update_photos(self, entries: list[dict]) -> None:
        self.model.update_photos(entries)
        self.draw_photo_markers()

    # ================================================================ active photo / EXIF
    def set_active(self, path: str) -> None:
        self.active = path
        p = self.model.photo(path)
        if p and p.get("has_gps") and not self.map.contains(p["lat"], p["lon"]):
            self.map.pan_to(p["lat"], p["lon"])
        self.exif_active.setText(path)

        def ok(meta):
            if self.active != path:
                return
            self.active_meta = meta
            self.render_meta()
            self.fill_form(meta)

        run_async(lambda: actions.read_meta(path), ok, self.log_error(_("Reading EXIF: ")))

    def render_meta(self) -> None:
        found, total = self.tree.show_meta(self.active_meta, self.tag_filter.text())
        if self.active_meta is None:
            self.tag_count.setText("")
        elif self.tag_filter.text().strip():
            self.tag_count.setText(_("{found} / {total} tags", found=found, total=total))
        else:
            self.tag_count.setText(_("{total} tags", total=total))

    def _tag_filter_enter(self) -> None:
        it = self.tree.first_tag_item()
        if it:
            self._tag_clicked(it)

    def focus_exif_search(self) -> None:
        self.tabs.setCurrentIndex(self.tab_exif_index)
        self.tag_filter.setFocus()
        self.tag_filter.selectAll()

    def _tag_clicked(self, item, _col: int = 0) -> None:
        tag = item.data(0, TagRole)
        if not tag:
            return
        self.edit_toggle.setChecked(True)
        self.tag_name.setText(tag)
        self.tag_value.setText(item.data(0, ValueRole) or "")
        self.tag_value.setFocus()

    @staticmethod
    def _text(e) -> str:
        return e.toPlainText() if isinstance(e, QPlainTextEdit) else e.text()

    def _mark_dirty(self, e) -> None:
        dirty = self._text(e) != e.property("orig")
        e.setStyleSheet("border: 1px solid #d29922;" if dirty else "")

    def fill_form(self, meta: dict) -> None:
        groups = {k: dict(v) for k, v in meta["groups"].items()}
        if meta.get("sidecar"):
            for g, t in meta["sidecar"]["groups"].items():
                groups.setdefault(g, {}).update(t)
        for key, d in COMMON.items():
            v = ""
            for full in d["read"]:
                g, _sep, k = full.partition(":")
                x = groups.get(g, {}).get(k)
                if x not in (None, ""):
                    v = ", ".join(map(str, x)) if isinstance(x, list) else str(x)
                    break
            e = self.form[key]
            e.blockSignals(True)
            if isinstance(e, QPlainTextEdit):
                e.setPlainText(v)
            else:
                e.setText(v)
            e.blockSignals(False)
            e.setProperty("orig", v)
            e.setStyleSheet("")

    def submit_form(self) -> None:
        paths = self.require_selection()
        if not paths:
            return
        tags = {}
        for key, d in COMMON.items():
            e = self.form[key]
            raw = self._text(e)
            if raw == (e.property("orig") or ""):
                continue
            v = raw.strip()
            if d.get("list"):
                value = [s.strip() for s in v.split(",") if s.strip()]
            else:
                value = v or None
            if key == "datetime" and v and not re.match(r"^\d{4}:\d{2}:\d{2} \d{2}:\d{2}(:\d{2})?$", v):
                self.log(_("Date expected as YYYY:MM:DD HH:MM:SS"), ERR)
                return
            for t in d["write"]:
                tags[t] = value
        if not tags:
            self.log(_("No field modified."))
            return
        self.write_tags(paths, tags, _("Metadata"))

    def write_generic_tag(self) -> None:
        paths = self.require_selection()
        if not paths:
            return
        name = self.tag_name.text().strip()
        if not name:
            self.log(_("Enter a tag name."), ERR)
            return
        if re.search(r"[\s=<>]", name):
            self.log(_("Invalid tag name."), ERR)
            return
        v = self.tag_value.text()
        self.write_tags(paths, {name: v if v != "" else None}, _("Tag {name}", name=name))

    # ================================================================ batches
    def report(self, results: list[dict]) -> None:
        for r in results:
            name = os.path.basename(r["path"])
            if r["ok"]:
                loc = ", ".join([v for v in (r.get("location") or {}).values() if v][:3])
                msg = r.get("message") or ""
                extra = f" ({msg})" if msg and "image files" not in msg else ""
                self.log(f"✔ {name}{' — ' + loc if loc else ''}{extra}", OK)
            else:
                self.log(f"✘ {name}: {r['message']}", ERR)

    def run_batch(self, what: str, items: list, path_of, work) -> None:
        """Processes items one by one in the background: the tile being written shows
        a spinner, then is refreshed as soon as its photo is written."""
        if self.batch:
            self.log(_("A task is already running."), ERR)
            return
        if not items:
            return
        self.batch = batch = Batch(items, work, self)
        self.progress.show()
        self.progress_bar.setRange(0, len(items))
        self.progress_bar.setValue(0)
        stats = {"ok": 0, "all": 0, "active": False}

        def started(i, item):
            path = path_of(item)
            self.progress_bar.setValue(i)
            self.progress_label.setText(f"{what}: {i + 1}/{len(items)} — {os.path.basename(path)}")
            self.model.busy.add(path)
            self.model.failed.discard(path)
            self.model.refresh(path)

        def done(item, r):
            path = path_of(item)
            self.model.busy.discard(path)
            if isinstance(r, Exception):
                stats["all"] += 1
                self.log(f"✘ {os.path.basename(path)}: {r}", ERR)
                self.model.failed.add(path)
            else:
                self.update_photos(r["photos"])
                self.report(r["results"])
                stats["all"] += len(r["results"])
                good = sum(1 for x in r["results"] if x["ok"])
                stats["ok"] += good
                if good < len(r["results"]):
                    self.model.failed.add(path)
            self.model.refresh(path)
            if path == self.active:
                stats["active"] = True

        def finished(stopped):
            if stopped:
                self.log(_("{what}: stopped after {n} photo(s)", what=what, n=stats["all"]), ERR)
            self.batch = None
            self.progress.hide()
            self.log(_("{what}: {ok}/{all} file(s) modified", what=what, ok=stats["ok"], all=stats["all"]),
                     OK if stats["ok"] == stats["all"] else ERR)
            if stats["active"] and self.active:
                self.set_active(self.active)
            batch.deleteLater()

        batch.started.connect(started)
        batch.done.connect(done)
        batch.finished.connect(finished)
        batch.start()

    def write_tags(self, paths: list[str], tags: dict, what: str) -> None:
        o = self.opts()
        self.run_batch(what, paths, lambda p: p,
                       lambda p: actions.write_meta([p], tags, o["backup"], o["sidecar"]))

    def geotag(self, items: list[dict], what: str) -> None:
        o = self.opts()
        geo = self.opt_geocode.isChecked()
        lang = language()
        self.run_batch(what, items, lambda it: it["path"],
                       lambda it: actions.geotag([it], geo, lang, o["backup"], o["sidecar"]))

    def clear_gps(self, paths: list[str]) -> None:
        if not paths:
            self.log(_("First select one or more photos."), ERR)
            return
        if not self.confirm(_("Delete the GPS coordinates of {n} photo(s)?", n=len(paths))):
            return
        o = self.opts()
        self.run_batch(_("Clearing GPS"), paths, lambda p: p,
                       lambda p: actions.clear_gps([p], o["backup"], o["sidecar"]))

    def shift_dates(self) -> None:
        paths = self.require_selection()
        if not paths:
            return
        secs = (self.shift["d"].value() * 86400 + self.shift["h"].value() * 3600
                + self.shift["m"].value() * 60 + self.shift["s"].value())
        if not secs:
            self.log(_("Zero shift."))
            return
        seconds = secs * self.shift_sign.currentData()
        sign = "+" if seconds > 0 else "−"
        if not self.confirm(_("Shift the dates of {n} photo(s) by {sign}{s} s?", n=len(paths), sign=sign, s=secs)):
            return
        o = self.opts()
        self.run_batch(_("Shifting dates"), paths, lambda p: p,
                       lambda p: actions.shift_dates([p], seconds, o["backup"], o["sidecar"]))

    # ================================================================ map tab
    def set_pin(self, lat: float, lon: float, pan: bool = False, fetch_info: bool = True) -> None:
        lon = (lon + 180) % 360 - 180
        self.map.set_pin(lat, lon)
        self.pin_lat.setText(fnum(lat))
        self.pin_lon.setText(fnum(lon))
        if pan:
            self.map.set_view(lat, lon, max(self.map.zoom, 14))
        if fetch_info:
            self.refresh_pin_info()

    def _pin_edited(self) -> None:
        lat, lon = float_or_none(self.pin_lat.text()), float_or_none(self.pin_lon.text())
        if lat is not None and lon is not None and -90 <= lat <= 90:
            if self.map.pin and abs(self.map.pin[0] - lat) < 1e-7 and abs(self.map.pin[1] - lon) < 1e-7:
                return
            self.set_pin(lat, lon, pan=True)

    def refresh_pin_info(self) -> None:
        lat, lon = float_or_none(self.pin_lat.text()), float_or_none(self.pin_lon.text())
        if lat is None or lon is None:
            return
        self.pin_seq += 1
        seq = self.pin_seq
        if self.opt_autoelev.isChecked():
            def elev_ok(v):
                if seq == self.pin_seq and v is not None:
                    self.pin_alt.setText(str(v))
            run_async(lambda: geocode.elevation(lat, lon), elev_ok, self.log_error(_("Altitude: ")))
        if self.opt_geocode.isChecked():
            self.pin_place.setText("…")
            lang = language()

            def ok(loc):
                if seq == self.pin_seq:
                    self.pin_place.setText(loc.get("display_name") or _("(unknown place)"))

            def err(e):
                if seq == self.pin_seq:
                    self.pin_place.setText(_("Location unavailable: {err}", err=e))
            run_async(lambda: geocode.reverse(lat, lon, lang), ok, err)
        else:
            self.pin_place.setText("")

    def fetch_elevation(self) -> None:
        lat, lon = float_or_none(self.pin_lat.text()), float_or_none(self.pin_lon.text())
        if lat is None or lon is None:
            self.log(_("First place the pin."), ERR)
            return

        def ok(v):
            self.pin_alt.setText("" if v is None else str(v))
            if v is None:
                self.log(_("Unknown altitude at this place"), ERR)
        run_async(lambda: geocode.elevation(lat, lon), ok, self.log_error(_("Altitude: ")))

    def do_search(self) -> None:
        q = self.search.text().strip()
        if not q:
            return
        self.search_results.clear()
        self.search_results.addItem(_("Searching…"))
        self.search_results.show()
        lang = language()

        def ok(res):
            self.search_results.clear()
            if not res:
                self.search_results.addItem(_("No result"))
            for r in res:
                it = QListWidgetItem(r["name"])
                it.setData(Qt.ItemDataRole.UserRole, (r["lat"], r["lon"]))
                self.search_results.addItem(it)

        def err(e):
            self.search_results.hide()
            self.log(_("Search: {err}", err=e), ERR)
        run_async(lambda: geocode.search(q, lang), ok, err)

    def _search_pick(self, it: QListWidgetItem) -> None:
        ll = it.data(Qt.ItemDataRole.UserRole)
        if ll:
            self.set_pin(ll[0], ll[1], pan=True)
            self.search_results.hide()

    def apply_pin(self) -> None:
        paths = self.require_selection()
        if not paths:
            return
        lat, lon = float_or_none(self.pin_lat.text()), float_or_none(self.pin_lon.text())
        if lat is None or lon is None:
            self.log(_("First place the pin on the map."), ERR)
            return
        alt = float_or_none(self.pin_alt.text())
        direction = float_or_none(self.pin_dir.text())
        self.geotag([{"path": p, "lat": lat, "lon": lon, "alt": alt, "direction": direction} for p in paths],
                    _("Map position"))

    def _photos_dropped(self, paths: list[str], lat: float, lon: float) -> None:
        self.set_pin(lat, lon, fetch_info=False)
        auto = self.opt_autoelev.isChecked()

        def go(alt):
            if auto:
                self.pin_alt.setText("" if alt is None else str(alt))
            self.geotag([{"path": p, "lat": lat, "lon": lon, "alt": alt} for p in paths], _("Dropped on the map"))
            self.refresh_pin_info()

        if auto:
            run_async(lambda: geocode.elevation(lat, lon), go, lambda _e: go(None))
        else:
            go(None)

    # ================================================================ GPX tab
    def gpx_offset_value(self) -> int | None:
        v = parse_hms(self.gpx_offset.text())
        self.gpx_offset.setStyleSheet("" if v is not None else "border: 1px solid #f85149;")
        return v

    def _gpx_offset_changed(self) -> None:
        self.settings.setValue("gpx_offset", self.gpx_offset.text())
        if self.model.pending:
            self.gpx_preview()

    def show_track_info(self) -> None:
        info = self.track.info()
        if not info["count"]:
            self.gpx_info.setText(_("No track loaded."))
            return
        off = self.gpx_offset_value() or 0
        info = self.track.info(off)
        text = _("{files} — {count} points, from {start} to {end}", files=", ".join(info["files"]),
                 count=info["count"], start=local_time(info["start"]), end=local_time(info["end"]))
        if off:
            text += " " + _("(times shifted by {offset})", offset=self.gpx_offset.text().strip())
        self.gpx_info.setText(text)

    def load_gpx_dialog(self) -> None:
        files, _f = QFileDialog.getOpenFileNames(self, _("Load GPX tracks"), self.dir or "",
                                                 _("GPX tracks (*.gpx);;All files (*)"))
        if not files:
            return

        def ok(errors):
            for m in errors:
                self.log(m, ERR)
            info = self.track.info()
            self.map.set_tracks(info["segments"])
            pts = [pt for seg in info["segments"] for pt in seg]
            self.map.fit_bounds(pts, max_zoom=17, padding=20)
            self.show_track_info()
            self.log(_("GPX loaded: {n} points", n=info["count"]), OK)
            self.tabs.setCurrentIndex(1)
        run_async(lambda: actions.load_gpx(self.track, files), ok, self.log_error("GPX: "))

    def clear_gpx(self) -> None:
        self.track.clear()
        self.map.set_tracks([])
        self.model.pending.clear()
        self.map.set_pending_markers([])
        self.gpx_table.setRowCount(0)
        self.btn_gpx_apply.setEnabled(False)
        self.btn_gpx_apply.setText(_("Write positions"))
        self.show_track_info()
        self.model.refresh()

    def save_shifted_gpx(self) -> None:
        off = self.gpx_offset_value()
        if off is None:
            self.log(_("GPX time shift: format ±HH:MM:SS"), ERR)
            return
        if not self.track.points:
            self.log(_("No GPX track loaded."), ERR)
            return
        sign = "+" if off >= 0 else "-"
        s = abs(off)
        name = _("track_shifted") + f"_{sign}{s // 3600:02d}h{s % 3600 // 60:02d}m{s % 60:02d}s.gpx"
        path, _f = QFileDialog.getSaveFileName(self, _("Save shifted GPX"), str(Path(self.dir or "") / name),
                                               _("GPX tracks (*.gpx)"))
        if not path:
            return
        try:
            Path(path).write_text(self.track.to_xml(off), encoding="utf-8")
            self.log(_("Saved: {path}", path=path), OK)
        except OSError as e:
            self.log(str(e), ERR)

    def gpx_preview(self) -> None:
        paths = self.view.selected_paths() or [p["path"] for p in self.model.photos]
        if not paths:
            self.log(_("No photo."), ERR)
            return
        cam = parse_hms(self.gpx_camoffset.text())
        if cam is None:
            self.log(_("Clock correction: format ±HH:MM:SS"), ERR)
            return
        off = self.gpx_offset_value()
        if off is None:
            self.log(_("GPX time shift: format ±HH:MM:SS"), ERR)
            return
        tz = self.gpx_tz.currentText().strip() or "UTC"
        use = self.gpx_useoffset.isChecked()
        tol, gap = self.gpx_tol.value() * 60, self.gpx_gap.value() * 60

        def ok(matches):
            self.model.pending = {m["path"]: m for m in matches}
            markers = []
            self.gpx_table.setRowCount(len(matches))
            good = 0
            for row, m in enumerate(matches):
                name = os.path.basename(m["path"])
                t = local_time(m.get("time_utc"))
                it = QTableWidgetItem(name)
                it.setData(Qt.ItemDataRole.UserRole, m["path"])
                self.gpx_table.setItem(row, 0, it)
                self.gpx_table.setItem(row, 1, QTableWidgetItem(t))
                if m.get("error"):
                    e = QTableWidgetItem(m["error"])
                    e.setForeground(QColor("#d29922"))
                    self.gpx_table.setItem(row, 2, e)
                    self.gpx_table.setItem(row, 3, QTableWidgetItem(""))
                    continue
                good += 1
                markers.append(Marker(m["lat"], m["lon"], m["path"], f"{name}\n{t}"))
                alt = f" · {round(m['alt'])} m" if m.get("alt") is not None else ""
                self.gpx_table.setItem(row, 2, QTableWidgetItem(f"{m['lat']:.5f}, {m['lon']:.5f}{alt}"))
                how = {"exact": _("exact"), "interpolated": _("interpolated"),
                       "nearest": _("nearest ({s} s)", s=round(m["delta_s"]))}[m["method"]]
                self.gpx_table.setItem(row, 3, QTableWidgetItem(how))
            self.map.set_pending_markers(markers)
            self.btn_gpx_apply.setEnabled(good > 0)
            self.btn_gpx_apply.setText(_("Write positions ({n})", n=good))
            self.log(_("GPX: {ok}/{n} photo(s) located", ok=good, n=len(matches)), OK if good else ERR)
            self.model.refresh()
            if markers:
                self.map.fit_bounds([(mk.lat, mk.lon) for mk in markers], max_zoom=16)

        run_async(lambda: actions.gpx_match(self.track, paths, tz, use, cam, tol, gap, off), ok,
                  self.log_error("GPX: "))

    def gpx_apply(self) -> None:
        items = [{"path": m["path"], "lat": m["lat"], "lon": m["lon"], "alt": m.get("alt"),
                  "time_utc": m.get("time_utc")} for m in self.model.pending.values() if not m.get("error")]
        self.model.pending.clear()
        self.map.set_pending_markers([])
        self.btn_gpx_apply.setEnabled(False)
        self.model.refresh()
        self.geotag(items, "GPX")

    # ================================================================ other photo / copy position
    def _ref_active(self) -> None:
        if not self.active:
            self.log(_("First click a photo."), ERR)
            return
        self.ref_path.setText(self.active)
        self.load_ref()

    def _ref_browse(self) -> None:
        path, _f = QFileDialog.getOpenFileName(self, _("Reference photo"), self.dir or "")
        if path:
            self.ref_path.setText(path)
            self.load_ref()

    def load_ref(self) -> None:
        path = self.ref_path.text().strip()
        if not path:
            return
        self.ref = None
        self.btn_ref_apply.setEnabled(False)

        def ok(r):
            self.ref = r
            loc = ", ".join(v for v in (r.get("location") or {}).values() if v)
            text = f"{fnum(r['lat'])}, {fnum(r['lon'])}"
            if r.get("alt") is not None:
                text += f" · {r['alt']:.1f} m"
            if r.get("direction") is not None:
                text += " · " + _("dir. {d}°", d=r["direction"])
            if loc:
                text += f" — {loc}"
            self.ref_info.setText(text)
            self.set_pin(r["lat"], r["lon"], pan=True, fetch_info=False)
            if r.get("alt") is not None:
                self.pin_alt.setText(str(r["alt"]))
            self.btn_ref_apply.setEnabled(True)

        def err(e):
            self.ref_info.setText(str(e))
            self.log(_("Reference photo: {err}", err=e), ERR)
        run_async(lambda: actions.source_photo(path), ok, err)

    def copy_position_to(self, ref: dict, paths: list[str]) -> None:
        if not paths:
            self.log(_("First select one or more photos."), ERR)
            return
        copy_loc = self.ref_copyloc.isChecked() and bool(ref.get("location"))
        items = [{"path": p, "lat": ref["lat"], "lon": ref["lon"], "alt": ref.get("alt"),
                  "direction": ref.get("direction") if self.ref_copydir.isChecked() else None,
                  "location": ref["location"] if copy_loc else None}
                 for p in paths if p != ref["path"]]
        if not items:
            self.log(_("Select other photos than the source photo."), ERR)
            return
        self.geotag(items, _("Position of {name}", name=os.path.basename(ref["path"])))

    def sync_from(self, path: str, targets: list[str]) -> None:
        run_async(lambda: actions.source_photo(path), lambda ref: self.copy_position_to(ref, targets),
                  self.log_error())

    def copy_active_position(self) -> None:
        p = self.model.photo(self.active) if self.active else None
        if not p:
            return
        if not p.get("has_gps"):
            self.log(_("{name} has no GPS coordinates to copy.", name=p["name"]), ERR)
            return
        self.copy_position(p["path"])

    def copy_position(self, path: str) -> None:
        def ok(ref):
            old = self.model.clip
            self.clip = ref
            self.model.clip = path
            if old:
                self.model.refresh(old)
            self.model.refresh(path)
            loc = ", ".join([v for v in (ref.get("location") or {}).values() if v][:2])
            self.log(_("Position of {name} copied ({lat}, {lon}{loc}). Ctrl+V to paste it on the selected photos.",
                       name=os.path.basename(path), lat=fnum(ref["lat"], 5), lon=fnum(ref["lon"], 5),
                       loc=f" — {loc}" if loc else ""), OK)
        run_async(lambda: actions.source_photo(path), ok, self.log_error())

    def paste_position(self) -> None:
        if not self.clip:
            self.log(_("No position copied (Ctrl+C on a geotagged photo)."), ERR)
            return
        paths = self.require_selection()
        if paths:
            self.copy_position_to(self.clip, paths)

    def sync_selection(self) -> None:
        paths = self.require_selection()
        if not paths:
            return
        with_gps = [self.model.photo(p) for p in paths if self.model.photo(p).get("has_gps")]
        if not with_gps:
            self.log(_("No geotagged photo in the selection: add the source photo (Ctrl+click), "
                       "or right-click it."), ERR)
            return
        distinct = {f"{p['lat']:.6f},{p['lon']:.6f}" for p in with_gps}
        src = with_gps[0]
        if len(distinct) > 1:
            act = self.model.photo(self.active) if self.active else None
            if act and act.get("has_gps") and self.active in paths:
                src = act
            else:
                self.log(_("Several different positions in the selection: right-click the source photo → "
                           "“Apply its position…”."), ERR)
                return
        others = [p for p in paths if p != src["path"]]
        if not others:
            self.log(_("Also select the photos to geotag."), ERR)
            return
        if len(distinct) > 1 and not self.confirm(
                _("Replace the position of {n} photo(s) with that of {name}?", n=len(others), name=src["name"])):
            return
        self.sync_from(src["path"], others)

    # ================================================================ context menu
    def _context_menu(self, pos) -> None:
        idx = self.view.indexAt(pos)
        if not idx.isValid():
            return
        p = self.model.photos[idx.row()]
        sel = self.view.selected_paths()
        others = [x for x in sel if x != p["path"]]
        menu = QMenu(self)
        head = p["name"] + (f" — {p['lat']:.5f}, {p['lon']:.5f}" if p.get("has_gps") else " — " + _("no GPS"))
        h = menu.addAction(head)
        h.setEnabled(False)
        menu.addSeparator()
        if p.get("has_gps"):
            a = menu.addAction(_("📍 Apply its position to the {n} selected photo(s)", n=len(others)),
                               lambda: self.sync_from(p["path"], others))
            a.setEnabled(bool(others))
            a = menu.addAction(_("Copy the position"), lambda: self.copy_position(p["path"]))
            a.setShortcut(QKeySequence.StandardKey.Copy)
        if self.clip:
            targets = sel if p["path"] in sel else [p["path"]]
            clip = self.clip
            a = menu.addAction(_("Paste the position of {name} on {n} photo(s)",
                                 name=os.path.basename(clip["path"]), n=len(targets)),
                               lambda: self.copy_position_to(clip, targets))
            a.setShortcut(QKeySequence.StandardKey.Paste)
            a.setEnabled(any(x != clip["path"] for x in targets))
        if p.get("has_gps"):
            menu.addSeparator()
            menu.addAction(_("Center the map on this photo"),
                           lambda: self.map.set_view(p["lat"], p["lon"], max(self.map.zoom, 15)))

            def place_pin():
                self.set_pin(p["lat"], p["lon"], pan=True)
                if p.get("alt") is not None:
                    self.pin_alt.setText(str(p["alt"]))
            menu.addAction(_("Place the map pin here"), place_pin)

            def use_ref():
                self.ref_path.setText(p["path"])
                self.load_ref()
                self.tabs.setCurrentIndex(2)
            menu.addAction(_("Use as reference photo"), use_ref)
        menu.addSeparator()
        menu.addAction(_("Show in full size"), lambda: Lightbox(self, p).exec())
        targets = sel if p["path"] in sel else [p["path"]]
        a = menu.addAction(_("Clear GPS ({n} photo(s))", n=len(targets)), lambda: self.clear_gps(targets))
        a.setEnabled(any((self.model.photo(x) or {}).get("has_gps") for x in targets))
        menu.exec(self.view.viewport().mapToGlobal(pos))


def restart() -> None:
    """Starts a new instance of the application (used after a language change)."""
    appimage = os.environ.get("APPIMAGE")
    if appimage:
        QProcess.startDetached(appimage, sys.argv[1:])
    elif getattr(sys, "frozen", False):
        QProcess.startDetached(sys.executable, sys.argv[1:])
    else:
        QProcess.startDetached(sys.executable, ["-m", "taggpx", *sys.argv[1:]])
    QApplication.quit()
