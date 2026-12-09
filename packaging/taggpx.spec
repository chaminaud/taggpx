# PyInstaller spec for taggpx.
#   Linux (AppImage): onedir build, see build-appimage.sh
#   Windows: single portable .exe (TAGGPX_ONEFILE=1), see build-windows.ps1
# An ExifTool copy found in packaging/build/exiftool-linux (or -windows) is bundled as "exiftool/".
import os
import sys
from pathlib import Path

HERE = Path(SPECPATH)
ROOT = HERE.parent
ONEFILE = os.environ.get("TAGGPX_ONEFILE") == "1"
WINDOWS = sys.platform == "win32"

datas = [(str(ROOT / "taggpx" / "resources"), "resources")]
exiftool = HERE / "build" / ("exiftool-windows" if WINDOWS else "exiftool-linux")
if exiftool.is_dir():
    datas.append((str(exiftool), "exiftool"))

# Qt modules the application does not use (keeps the bundle small). QtOpenGL and QtDBus
# must stay: the X11 (xcb) platform plugin depends on them.
excludes = [
    "tkinter", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtQuickControls2",
    "PySide6.QtPdf", "PySide6.QtPdfWidgets", "PySide6.QtOpenGLWidgets",
    "PySide6.QtDesigner", "PySide6.QtHelp", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtXml",
    "PySide6.QtConcurrent", "PySide6.QtPrintSupport", "PySide6.QtUiTools",
    "PySide6.QtNetwork", "PySide6.QtSvgWidgets", "PySide6.QtLabsStyleKit", "PySide6.QtQmlFeatures",
]

a = Analysis(
    [str(HERE / "run_taggpx.py")],
    pathex=[str(ROOT)],
    datas=datas,
    hiddenimports=["taggpx.locale_fr"],
    excludes=excludes,
    noarchive=False,
)
pyz = PYZ(a.pure)

common = dict(
    name="taggpx",
    debug=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(HERE / "taggpx.ico") if WINDOWS else None,
)

if ONEFILE:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], runtime_tmpdir=None, **common)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **common)
    coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="taggpx")
