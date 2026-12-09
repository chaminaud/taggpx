"""Différences entre systèmes (Linux, macOS, Windows) et ressources embarquées."""

from __future__ import annotations

import os
import shutil
import string
import subprocess
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"
FROZEN = getattr(sys, "frozen", False)


def resource_dir() -> Path:
    """Dossier des ressources (icône, ExifTool embarqué) : à côté du paquet,
    ou dans le dossier d'extraction de PyInstaller."""
    if FROZEN:
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent


def bundled_exiftool() -> list[str] | None:
    """ExifTool embarqué dans l'AppImage / l'exécutable Windows, s'il y en a un.

    Windows : exiftool/exiftool.exe (+ exiftool_files) ; Linux : exiftool/exiftool
    (script Perl, lancé avec le perl du système)."""
    base = resource_dir() / "exiftool"
    if IS_WINDOWS:
        exe = base / "exiftool.exe"
        return [str(exe)] if exe.is_file() else None
    script = base / "exiftool"
    perl = shutil.which("perl")
    if script.is_file() and perl:
        return [perl, str(script)]
    return None


def find_exiftool() -> str | None:
    """Chemin de l'exécutable exiftool, ou None.

    Ordre : variable TAGGPX_EXIFTOOL, PATH, puis emplacements d'installation
    courants sous Windows (installeur officiel, winget, Scoop, Chocolatey).
    """
    env = os.environ.get("TAGGPX_EXIFTOOL")
    if env:
        return env if Path(env).is_file() or shutil.which(env) else None
    found = shutil.which("exiftool")
    if found:
        return found
    if IS_WINDOWS:
        candidates = []
        for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "ProgramData"):
            base = os.environ.get(var)
            if not base:
                continue
            candidates += [
                Path(base) / "ExifTool" / "ExifTool.exe",
                Path(base) / "Programs" / "ExifTool" / "ExifTool.exe",
                Path(base) / "chocolatey" / "bin" / "exiftool.exe",
            ]
        candidates += [
            Path.home() / "scoop" / "shims" / "exiftool.exe",
            Path.home() / "ExifTool" / "exiftool.exe",
        ]
        for c in candidates:
            if c.is_file():
                return str(c)
    return None


def exiftool_command() -> list[str] | None:
    """Commande à lancer pour ExifTool : variable TAGGPX_EXIFTOOL, sinon version
    embarquée, sinon celle du système."""
    if os.environ.get("TAGGPX_EXIFTOOL"):
        exe = find_exiftool()
        return [exe] if exe else None
    return bundled_exiftool() or ([exe] if (exe := find_exiftool()) else None)


def popen_kwargs() -> dict:
    """Options de sous-processus : pas de fenêtre de console sous Windows,
    et isolé du Ctrl+C du terminal (l'appli le ferme elle-même)."""
    if IS_WINDOWS:
        return {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def cache_dir() -> Path:
    if IS_WINDOWS:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / "taggpx" / "cache"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "taggpx"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "taggpx"


def roots() -> list[str]:
    """Lecteurs disponibles (Windows) ou racine '/'."""
    if IS_WINDOWS:
        return [f"{d}:\\" for d in string.ascii_uppercase if os.path.exists(f"{d}:\\")]
    return ["/"]


def default_pictures_dirs() -> list[Path]:
    home = Path.home()
    dirs = [home / "Images", home / "Pictures"]
    if IS_WINDOWS:
        one = os.environ.get("OneDrive")
        if one:
            dirs = [Path(one) / "Images", Path(one) / "Pictures"] + dirs
    return dirs + [home]
