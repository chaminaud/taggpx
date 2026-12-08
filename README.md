# taggpx

Éditeur de métadonnées photo (EXIF / XMP / IPTC) avec géotagging, dans une appli web locale.

- **Tous formats** gérés par ExifTool : JPEG, HEIC/HEIF, AVIF, PNG, TIFF, WebP, RAW (CR2, CR3, NEF, ARW, DNG, ORF, RW2, RAF…), vidéos MP4/MOV.
- **Géotagging** (latitude, longitude, altitude, date GPS, direction) depuis :
  - une **trace GPX** (interpolation sur l'heure de prise de vue, fuseau horaire et correction d'horloge de l'appareil) ;
  - un **clic sur la carte OpenStreetMap**, une recherche d'adresse, ou un glisser-déposer de miniature sur la carte (altitude du terrain automatique via OpenTopoData) ;
  - **une autre photo** déjà géolocalisée (position, localisation, direction) : clic droit sur la photo source
    → « Appliquer sa position aux photos sélectionnées », bouton « 📍 Synchroniser la position »,
    ou Ctrl+C sur la photo source puis Ctrl+V sur les photos sélectionnées.
- **Localisation** automatique (ville, région, pays, code pays, lieu) par géocodage inverse Nominatim, écrite en XMP et IPTC.
- **Édition EXIF** : titre, description, auteur, copyright, mots-clés, note, date, n'importe quel tag ; décalage de dates en lot.
- Copie de sauvegarde `fichier_original` (option), ou écriture dans un sidecar `.xmp` pour les RAW.

## Installation (Fedora)

```bash
sudo dnf install perl-Image-ExifTool
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
```

## Lancement

```bash
.venv/bin/python -m taggpx            # ouvre http://127.0.0.1:8765/
.venv/bin/python -m taggpx --port 9000 --no-browser
```

Sélection : clic, Ctrl+clic, Maj+clic, Ctrl+A. Double-clic : aperçu en grand. Clic droit : menu de la photo.
Ctrl+C / Ctrl+V : copier la position de la photo active / la coller sur la sélection.
Ctrl+F : rechercher dans les EXIF de la photo active (nom, valeur ou groupe, sans tenir compte des accents).
Ctrl+C dans le terminal arrête l'application (les écritures en cours ont 3 s pour se terminer).

## Tests

```bash
.venv/bin/python -m pytest
```

## Notes

- Le serveur n'écoute que sur `127.0.0.1` et refuse les requêtes venant d'autres sites.
- Carte, recherche, géocodage et altitude nécessitent Internet (OpenStreetMap, Nominatim, OpenTopoData). Les résultats sont mis en cache dans `~/.cache/taggpx/`.
- Sidecar : `photo.xmp` à côté de `photo.CR2` (convention Adobe).
- Variables d'environnement : `TAGGPX_EXIFTOOL` (chemin d'exiftool), `TAGGPX_NOMINATIM`, `TAGGPX_OPENTOPODATA` (serveurs alternatifs).

## Licence

Copyright (C) 2026 Hervé Chaminaud

taggpx est un logiciel libre : vous pouvez le redistribuer et/ou le modifier selon les termes de la
**GNU Lesser General Public License** telle que publiée par la Free Software Foundation, version 3
de la licence ou (à votre choix) toute version ultérieure. Voir [`COPYING.LESSER`](COPYING.LESSER)
et [`COPYING`](COPYING) (GNU GPL v3, à laquelle la LGPL renvoie).

Ce programme est distribué dans l'espoir qu'il sera utile, mais SANS AUCUNE GARANTIE.
