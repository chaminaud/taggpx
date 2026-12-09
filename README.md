# taggpx

[![Release](https://img.shields.io/github/v/release/chaminaud/taggpx)](https://github.com/chaminaud/taggpx/releases/latest) [![Build](https://github.com/chaminaud/taggpx/actions/workflows/build.yml/badge.svg)](https://github.com/chaminaud/taggpx/actions/workflows/build.yml) [![License: LGPL v3+](https://img.shields.io/badge/license-LGPL--3.0--or--later-blue)](COPYING.LESSER)

*[Version française](README.fr.md)*

Desktop photo metadata editor (EXIF / XMP / IPTC) and geotagger, for Linux and Windows.
Interface in **English** and **French** (Qt / PySide6).

**[⬇ Download the latest release](https://github.com/chaminaud/taggpx/releases/latest)** — Linux AppImage and portable Windows executable, nothing else to install.

![taggpx main window: photo grid, OpenStreetMap map with photo positions, geotagging panel](docs/screenshot-en.png)

- **All formats** handled by ExifTool: JPEG, HEIC/HEIF, AVIF, PNG, TIFF, WebP, RAW (CR2, CR3, NEF, ARW, DNG,
  ORF, RW2, RAF…), MP4/MOV videos.
- **Geotagging** (latitude, longitude, altitude, GPS date, direction) from:
  - a **GPX track** (interpolated on the capture time, with time zone, camera clock correction and GPX time shift);
  - a **click on the OpenStreetMap map**, a place search, or thumbnails **dragged onto the map**
    (ground altitude filled in automatically with OpenTopoData);
  - **another photo** already geotagged (position, location, direction): right-click the source photo
    → “Apply its position to the selected photos”, the “📍 Sync position” button,
    or Ctrl+C on the source photo then Ctrl+V on the selected photos.
- **Location** filled in automatically (city, region, country, country code, place) by Nominatim reverse
  geocoding, written to XMP and IPTC.
- **EXIF editing**: title, description, author, copyright, keywords, rating, date, any tag; batch date shift;
  search in all the metadata of a photo (Ctrl+F).
- Optional backup copy `file_original`, or writing to a `.xmp` sidecar for RAW files.

## Download

Ready-to-run builds (Python, Qt and ExifTool included), on the [releases page](https://github.com/chaminaud/taggpx/releases/latest):

| System | File | How to run |
|---|---|---|
| Linux x86-64 (Ubuntu 22.04+, Debian 12+, Fedora 36+…) | `taggpx-<version>-x86_64.AppImage` | `chmod +x taggpx-*.AppImage` then double-click it or run `./taggpx-*.AppImage` |
| Windows 10 / 11 (64-bit) | `taggpx-<version>-windows-x64.exe` | portable: copy it anywhere and double-click it, nothing to install |

- The AppImage uses the system's `perl` to run its bundled ExifTool (perl is present on almost every
  distribution); without perl it uses an installed `exiftool`. If the AppImage does not start, install FUSE
  (`sudo apt install fuse3`) or run it with `--appimage-extract-and-run`.
- The Windows executable is not signed: on first start, SmartScreen may ask to confirm (“More info → Run anyway”).
  It unpacks itself in a temporary folder at each start, which takes a second or two.

## Usage

```bash
taggpx [folder] [--lang en|fr]
```

The language follows the system; change it in **Options → Language**.

Choose the photo folder at the top (type a path, **Browse…**, or the subfolder list; on Windows the list also
offers the drives `C:\`, `D:\`…).

- Selection: click, Ctrl+click, Shift+click, Ctrl+A. Double-click: large preview. Right-click: photo menu.
- Ctrl+C / Ctrl+V on the photos: copy the position of the active photo / paste it on the selection.
- Ctrl+F: search the EXIF of the active photo (name, value or group, accent-insensitive).
- Map: click to place the pin (drag it to move it), wheel to zoom, drag to pan; drop thumbnails on it to geotag them.
- Writes are done photo by photo in the background; **Stop** interrupts after the current photo.

## Running from the sources

Requires Python 3.10+ and ExifTool.

| Distribution | ExifTool |
|---|---|
| Fedora | `sudo dnf install perl-Image-ExifTool` |
| Debian / Ubuntu / Mint | `sudo apt install libimage-exiftool-perl python3-venv` |
| Arch / Manjaro | `sudo pacman -S perl-image-exiftool` |
| Windows | `winget install -e --id OliverBetz.ExifTool` |

```bash
git clone https://github.com/chaminaud/taggpx.git
cd taggpx
./install-linux.sh                 # or: python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/taggpx
```

On Windows: `install-windows.bat`, then `taggpx.bat`.

Tests: `.venv/bin/pip install -e '.[dev]' && .venv/bin/python -m pytest`

## Building the packages

| Package | Command | Notes |
|---|---|---|
| Linux AppImage | `packaging/build-appimage.sh` | builds in an Ubuntu 22.04 container (podman or docker) for wide compatibility; `--native` to use the local Python |
| Windows exe, on Windows | `powershell -ExecutionPolicy Bypass -File packaging\build-windows.ps1` | needs Python 3.10+ |
| Windows exe, from Linux | `packaging/build-windows-wine.sh` | Windows Python under Wine in a container; uses PySide6 6.9 (Qt 6.10+ needs the Windows ICU that Wine lacks) |

The scripts download ExifTool (exiftool.org) and bundle it; results go to `dist/`.
The GitHub workflow `.github/workflows/build.yml` builds both on a `v*` tag and attaches them to the release.

## Notes

- Map, place search, location and altitude need Internet (OpenStreetMap, Nominatim, OpenTopoData).
  Map tiles, results and thumbnails are cached in `~/.cache/taggpx/` (Linux) or `%LOCALAPPDATA%\taggpx\cache` (Windows).
- Sidecar: `photo.xmp` next to `photo.CR2` (Adobe convention).
- Environment variables: `TAGGPX_EXIFTOOL` (path of exiftool, takes precedence over the bundled one),
  `TAGGPX_NOMINATIM`, `TAGGPX_OPENTOPODATA` (alternative servers).

## License

Copyright (C) 2026 Hervé Chaminaud

taggpx is free software: you can redistribute it and/or modify it under the terms of the
**GNU Lesser General Public License** as published by the Free Software Foundation, either version 3
of the License, or (at your option) any later version. See [`COPYING.LESSER`](COPYING.LESSER)
and [`COPYING`](COPYING) (GNU GPL v3, which the LGPL refers to).

This program is distributed in the hope that it will be useful, but WITHOUT ANY WARRANTY.

The packages also contain ExifTool (Phil Harvey, Perl Artistic License / GPL), Qt and PySide6 (LGPL v3)
and Python (PSF License).
