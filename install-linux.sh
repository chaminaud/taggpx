#!/bin/sh
# Installation de taggpx sous Linux (environnement Python local dans .venv)
set -e
cd "$(dirname "$0")"

if ! command -v exiftool >/dev/null 2>&1; then
  echo "ExifTool n'est pas installé :"
  echo "  Fedora        : sudo dnf install perl-Image-ExifTool"
  echo "  Debian/Ubuntu : sudo apt install libimage-exiftool-perl"
  echo "  Arch          : sudo pacman -S perl-image-exiftool"
  echo "  openSUSE      : sudo zypper install exiftool"
fi

[ -d .venv ] || python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip >/dev/null
.venv/bin/python -m pip install -e .
echo
echo "Installation terminée / done. Lancement / start: .venv/bin/taggpx"
