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

## Prérequis

- **Python 3.10 ou plus récent**
- **ExifTool** (le moteur qui lit et écrit les métadonnées)
- Un navigateur web récent (Firefox, Chrome, Edge…)
- Une connexion Internet pour la carte, la recherche de lieux, la ville/le pays et l'altitude
  (le reste fonctionne hors ligne)

## Installation sous Linux

1. **Installer ExifTool, Python et Git** avec le gestionnaire de paquets :

   | Distribution | Commande |
   |---|---|
   | Fedora | `sudo dnf install perl-Image-ExifTool python3 git` |
   | Debian / Ubuntu / Mint | `sudo apt install libimage-exiftool-perl python3 python3-venv git` |
   | Arch / Manjaro | `sudo pacman -S perl-image-exiftool python git` |
   | openSUSE | `sudo zypper install exiftool python3 git` |

2. **Récupérer taggpx et l'installer** :

   ```bash
   git clone https://github.com/chaminaud/taggpx.git
   cd taggpx
   ./install-linux.sh
   ```

   (ou à la main : `python3 -m venv .venv && .venv/bin/pip install -e .`)

3. **Lancer** :

   ```bash
   .venv/bin/python -m taggpx
   ```

   Le navigateur s'ouvre sur http://127.0.0.1:8765/. **Ctrl+C** dans le terminal pour arrêter.

## Installation sous Windows (10 / 11)

1. **Installer Python, ExifTool et Git** : ouvrir *PowerShell* ou *Invite de commandes* et taper :

   ```powershell
   winget install -e --id Python.Python.3.13
   winget install -e --id OliverBetz.ExifTool
   winget install -e --id Git.Git
   ```

   Fermer puis rouvrir la fenêtre pour que les nouveaux programmes soient trouvés.

   Sans winget : Python sur [python.org](https://www.python.org/downloads/windows/) (cocher
   « Add python.exe to PATH »), ExifTool sur [oliverbetz.de](https://oliverbetz.de/pages/Artikel/ExifTool-for-Windows)
   (installeur) ou [exiftool.org](https://exiftool.org/install.html#Windows). Git est facultatif : le bouton
   *Code → Download ZIP* de la page GitHub suffit (décompresser l'archive).

2. **Récupérer taggpx** :

   ```powershell
   git clone https://github.com/chaminaud/taggpx.git
   cd taggpx
   ```

3. **Installer** : double-cliquer sur **`install-windows.bat`** (ou le lancer dans la fenêtre).
   Il crée l'environnement Python dans `.venv` et installe les dépendances.

4. **Lancer** : double-cliquer sur **`taggpx.bat`**. Le navigateur s'ouvre sur http://127.0.0.1:8765/.
   Pour arrêter, **Ctrl+C** dans la fenêtre noire (ou la fermer).
   Astuce : clic droit sur `taggpx.bat` → *Envoyer vers → Bureau (créer un raccourci)*.

Installation manuelle équivalente :

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\python -m taggpx
```

Si ExifTool n'est pas trouvé (installé ailleurs que dans `C:\Program Files\ExifTool`, ou version
portable d'exiftool.org : renommer `exiftool(-k).exe` en `exiftool.exe` et garder le dossier
`exiftool_files` à côté), indiquer son chemin une fois pour toutes, puis rouvrir la fenêtre :

```powershell
setx TAGGPX_EXIFTOOL "C:\chemin\vers\exiftool.exe"
```

## Utilisation

```bash
python -m taggpx                       # port 8765, ouvre le navigateur
python -m taggpx --port 9000 --no-browser
```

Choisir le dossier de photos en haut (chemin à taper ou liste des sous-dossiers ; sous Windows la liste
propose aussi les lecteurs `C:\`, `D:\`…).

Sélection : clic, Ctrl+clic, Maj+clic, Ctrl+A. Double-clic : aperçu en grand. Clic droit : menu de la photo.
Ctrl+C / Ctrl+V : copier la position de la photo active / la coller sur la sélection.
Ctrl+F : rechercher dans les EXIF de la photo active (nom, valeur ou groupe, sans tenir compte des accents).
Ctrl+C dans le terminal arrête l'application (les écritures en cours ont 3 s pour se terminer).

## Mise à jour

```bash
git pull
.venv/bin/pip install -e .            # Windows : .venv\Scripts\python -m pip install -e .
```

## Tests

```bash
.venv/bin/pip install -e '.[dev]'
.venv/bin/python -m pytest            # Windows : .venv\Scripts\python -m pytest
```

## Notes

- Le serveur n'écoute que sur `127.0.0.1` et refuse les requêtes venant d'autres sites.
- Carte, recherche, géocodage et altitude nécessitent Internet (OpenStreetMap, Nominatim, OpenTopoData).
  Résultats et miniatures sont mis en cache dans `~/.cache/taggpx/` (Linux) ou
  `%LOCALAPPDATA%\taggpx\cache` (Windows).
- Sidecar : `photo.xmp` à côté de `photo.CR2` (convention Adobe).
- Variables d'environnement : `TAGGPX_EXIFTOOL` (chemin d'exiftool), `TAGGPX_NOMINATIM`, `TAGGPX_OPENTOPODATA` (serveurs alternatifs).

## Licence

Copyright (C) 2026 Hervé Chaminaud

taggpx est un logiciel libre : vous pouvez le redistribuer et/ou le modifier selon les termes de la
**GNU Lesser General Public License** telle que publiée par la Free Software Foundation, version 3
de la licence ou (à votre choix) toute version ultérieure. Voir [`COPYING.LESSER`](COPYING.LESSER)
et [`COPYING`](COPYING) (GNU GPL v3, à laquelle la LGPL renvoie).

Ce programme est distribué dans l'espoir qu'il sera utile, mais SANS AUCUNE GARANTIE.
