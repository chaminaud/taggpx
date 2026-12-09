# taggpx

[![Release](https://img.shields.io/github/v/release/chaminaud/taggpx)](https://github.com/chaminaud/taggpx/releases/latest) [![Build](https://github.com/chaminaud/taggpx/actions/workflows/build.yml/badge.svg)](https://github.com/chaminaud/taggpx/actions/workflows/build.yml) [![License: LGPL v3+](https://img.shields.io/badge/license-LGPL--3.0--or--later-blue)](COPYING.LESSER)

*[English version](README.md)*

Éditeur de métadonnées photo (EXIF / XMP / IPTC) avec géotagging, en application de bureau pour Linux et
Windows. Interface en **français** et en **anglais** (Qt / PySide6).

**[⬇ Télécharger la dernière version](https://github.com/chaminaud/taggpx/releases/latest)** — AppImage Linux et exécutable Windows portable, rien d'autre à installer.

![Fenêtre principale de taggpx : grille de photos, carte OpenStreetMap avec la position des photos, panneau de géotagging](docs/screenshot-fr.png)

- **Tous formats** gérés par ExifTool : JPEG, HEIC/HEIF, AVIF, PNG, TIFF, WebP, RAW (CR2, CR3, NEF, ARW, DNG,
  ORF, RW2, RAF…), vidéos MP4/MOV.
- **Géotagging** (latitude, longitude, altitude, date GPS, direction) depuis :
  - une **trace GPX** (interpolation sur l'heure de prise de vue, fuseau horaire, correction d'horloge de
    l'appareil et décalage des heures du GPX) ;
  - un **clic sur la carte OpenStreetMap**, une recherche de lieu, ou des miniatures **glissées sur la carte**
    (altitude du terrain automatique via OpenTopoData) ;
  - **une autre photo** déjà géolocalisée (position, localisation, direction) : clic droit sur la photo source
    → « Appliquer sa position aux photos sélectionnées », bouton « 📍 Synchroniser la position »,
    ou Ctrl+C sur la photo source puis Ctrl+V sur les photos sélectionnées.
- **Localisation** automatique (ville, région, pays, code pays, lieu) par géocodage inverse Nominatim, écrite en
  XMP et IPTC.
- **Édition EXIF** : titre, description, auteur, copyright, mots-clés, note, date, n'importe quel tag ; décalage
  de dates en lot ; recherche dans toutes les métadonnées d'une photo (Ctrl+F).
- Copie de sauvegarde `fichier_original` (option), ou écriture dans un sidecar `.xmp` pour les RAW.

## Téléchargement

Versions prêtes à l'emploi (Python, Qt et ExifTool inclus), sur la [page des versions](https://github.com/chaminaud/taggpx/releases/latest) :

| Système | Fichier | Lancement |
|---|---|---|
| Linux x86-64 (Ubuntu 22.04+, Debian 12+, Fedora 36+…) | `taggpx-<version>-x86_64.AppImage` | `chmod +x taggpx-*.AppImage` puis double-clic, ou `./taggpx-*.AppImage` |
| Windows 10 / 11 (64 bits) | `taggpx-<version>-windows-x64.exe` | portable : le copier où l'on veut et double-cliquer, rien à installer |

- L'AppImage utilise le `perl` du système pour faire tourner l'ExifTool qu'elle contient (perl est présent sur
  presque toutes les distributions) ; sans perl, elle utilise un `exiftool` installé. Si l'AppImage ne démarre
  pas, installer FUSE (`sudo apt install fuse3`) ou la lancer avec `--appimage-extract-and-run`.
- L'exécutable Windows n'est pas signé : au premier lancement, SmartScreen peut demander confirmation
  (« Informations complémentaires → Exécuter quand même »). Il se décompresse dans un dossier temporaire à
  chaque lancement, ce qui prend une ou deux secondes.

## Utilisation

```bash
taggpx [dossier] [--lang fr|en]
```

La langue suit celle du système ; la changer dans **Options → Langue**.

Choisir le dossier de photos en haut (chemin à taper, **Parcourir…**, ou liste des sous-dossiers ; sous Windows
la liste propose aussi les lecteurs `C:\`, `D:\`…).

- Sélection : clic, Ctrl+clic, Maj+clic, Ctrl+A. Double-clic : aperçu en grand. Clic droit : menu de la photo.
- Ctrl+C / Ctrl+V sur les photos : copier la position de la photo active / la coller sur la sélection.
- Ctrl+F : rechercher dans les EXIF de la photo active (nom, valeur ou groupe, sans tenir compte des accents).
- Carte : clic pour placer le repère (le faire glisser pour le déplacer), molette pour zoomer, glisser pour se
  déplacer ; y déposer des miniatures pour les géolocaliser.
- Les écritures se font photo par photo en arrière-plan ; **Arrêter** interrompt après la photo en cours.

## Lancer depuis les sources

Nécessite Python 3.10+ et ExifTool.

| Distribution | ExifTool |
|---|---|
| Fedora | `sudo dnf install perl-Image-ExifTool` |
| Debian / Ubuntu / Mint | `sudo apt install libimage-exiftool-perl python3-venv` |
| Arch / Manjaro | `sudo pacman -S perl-image-exiftool` |
| Windows | `winget install -e --id OliverBetz.ExifTool` |

```bash
git clone https://github.com/chaminaud/taggpx.git
cd taggpx
./install-linux.sh                 # ou : python3 -m venv .venv && .venv/bin/pip install -e .
.venv/bin/taggpx
```

Sous Windows : `install-windows.bat`, puis `taggpx.bat`.

Tests : `.venv/bin/pip install -e '.[dev]' && .venv/bin/python -m pytest`

## Construire les paquets

| Paquet | Commande | Remarques |
|---|---|---|
| AppImage Linux | `packaging/build-appimage.sh` | construite dans un conteneur Ubuntu 22.04 (podman ou docker) pour une large compatibilité ; `--native` pour utiliser le Python local |
| exe Windows, sous Windows | `powershell -ExecutionPolicy Bypass -File packaging\build-windows.ps1` | nécessite Python 3.10+ |
| exe Windows, depuis Linux | `packaging/build-windows-wine.sh` | Python Windows sous Wine dans un conteneur ; utilise PySide6 6.9 (Qt 6.10+ a besoin de l'ICU de Windows, absente de Wine) |

Les scripts téléchargent ExifTool (exiftool.org) et l'incluent ; les résultats vont dans `dist/`.
Le workflow GitHub `.github/workflows/build.yml` construit les deux sur un tag `v*` et les joint à la release.

## Notes

- Carte, recherche, localisation et altitude nécessitent Internet (OpenStreetMap, Nominatim, OpenTopoData).
  Tuiles, résultats et miniatures sont mis en cache dans `~/.cache/taggpx/` (Linux) ou
  `%LOCALAPPDATA%\taggpx\cache` (Windows).
- Sidecar : `photo.xmp` à côté de `photo.CR2` (convention Adobe).
- Variables d'environnement : `TAGGPX_EXIFTOOL` (chemin d'exiftool, prioritaire sur la version incluse),
  `TAGGPX_NOMINATIM`, `TAGGPX_OPENTOPODATA` (serveurs alternatifs).

## Licence

Copyright (C) 2026 Hervé Chaminaud

taggpx est un logiciel libre : vous pouvez le redistribuer et/ou le modifier selon les termes de la
**GNU Lesser General Public License** telle que publiée par la Free Software Foundation, version 3
de la licence ou (à votre choix) toute version ultérieure. Voir [`COPYING.LESSER`](COPYING.LESSER)
et [`COPYING`](COPYING) (GNU GPL v3, à laquelle la LGPL renvoie).

Ce programme est distribué dans l'espoir qu'il sera utile, mais SANS AUCUNE GARANTIE.

Les paquets contiennent aussi ExifTool (Phil Harvey, licence Artistic de Perl / GPL), Qt et PySide6 (LGPL v3)
et Python (licence PSF).
