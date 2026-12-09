# taggpx — photo EXIF editor and geotagger
# Copyright (C) 2026 Hervé Chaminaud
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Launch: python -m taggpx [folder] [--lang en|fr]"""

from __future__ import annotations

import argparse
import os
import signal
import sys

STYLE = """
QWidget { font-size: 10pt; }
QWidget#bar { background: #1e2228; }
QListWidget#log { background: #0d0f12; font-family: monospace; font-size: 9pt; border: none; }
QPushButton[primary="true"] { background: #3d8bfd; border: 1px solid #3d8bfd; color: white; padding: 4px 12px; border-radius: 4px; }
QPushButton[primary="true"]:hover { background: #5a9dfd; }
QPushButton[primary="true"]:disabled { background: #2a3d5a; color: #8b949e; border-color: #2a3d5a; }
QListView { background: #15181c; border: none; }
"""


def dark_palette():
    from PySide6.QtGui import QColor, QPalette

    pal = QPalette()
    c = {
        QPalette.ColorRole.Window: "#15181c", QPalette.ColorRole.WindowText: "#e6e8eb",
        QPalette.ColorRole.Base: "#1b1f24", QPalette.ColorRole.AlternateBase: "#20252b",
        QPalette.ColorRole.ToolTipBase: "#2a2f36", QPalette.ColorRole.ToolTipText: "#e6e8eb",
        QPalette.ColorRole.Text: "#e6e8eb", QPalette.ColorRole.Button: "#2a2f36",
        QPalette.ColorRole.ButtonText: "#e6e8eb", QPalette.ColorRole.BrightText: "#ffffff",
        QPalette.ColorRole.Highlight: "#3d8bfd", QPalette.ColorRole.HighlightedText: "#ffffff",
        QPalette.ColorRole.Link: "#3d8bfd", QPalette.ColorRole.PlaceholderText: "#6e7681",
        QPalette.ColorRole.Mid: "#3a414a", QPalette.ColorRole.Dark: "#0d0f12",
    }
    for role, color in c.items():
        pal.setColor(role, QColor(color))
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, QColor("#6e7681"))
    return pal


def main() -> None:
    from . import i18n

    ap = argparse.ArgumentParser(prog="taggpx", description="Photo EXIF editor and geotagger")
    ap.add_argument("folder", nargs="?", help="photo folder to open")
    ap.add_argument("--lang", choices=sorted(i18n.LANGUAGES), help="interface language (default: system)")
    args = ap.parse_args()

    from PySide6.QtCore import QLibraryInfo, QLocale, QSettings, QTranslator
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    QApplication.setApplicationName("taggpx")
    QApplication.setOrganizationName("taggpx")
    QApplication.setDesktopFileName("taggpx")
    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setPalette(dark_palette())
    app.setStyleSheet(STYLE)

    lang = i18n.set_language(args.lang or QSettings("taggpx", "taggpx").value("language", "", type=str))
    if lang != "en":
        # translations of Qt's own dialogs (buttons, file dialog…)
        qt_tr = QTranslator(app)
        if qt_tr.load(QLocale(lang), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
            app.installTranslator(qt_tr)

    from .exif import ET
    from .gui.mainwindow import MainWindow
    from .system import resource_dir

    icon = resource_dir() / "resources" / "taggpx.png"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))

    # Ctrl+C in the terminal closes the window properly
    signal.signal(signal.SIGINT, lambda *_a: app.closeAllWindows())
    from PySide6.QtCore import QTimer

    tick = QTimer()
    tick.start(300)
    tick.timeout.connect(lambda: None)  # lets Python handle signals

    folder = os.path.abspath(args.folder) if args.folder else None
    win = MainWindow(folder)
    win.show()
    code = app.exec()
    ET.close()
    for stream in (sys.stdout, sys.stderr):
        if stream:  # None in a windowed Windows build
            stream.flush()
    # do not wait for worker threads possibly still busy (network, thumbnails)
    os._exit(code)


if __name__ == "__main__":
    main()
