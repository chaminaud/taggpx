"""Différences entre systèmes (Linux, macOS, Windows)."""

from __future__ import annotations

import os
import shutil
import string
import subprocess
import sys
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"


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
