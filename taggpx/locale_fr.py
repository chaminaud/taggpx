# taggpx — photo EXIF editor and geotagger
# Copyright (C) 2026 Hervé Chaminaud
# SPDX-License-Identifier: LGPL-3.0-or-later
"""French translation: English source string -> French."""

FR = {
    # actions / backend
    "File not found: {path}": "Fichier introuvable : {path}",
    "Folder not found: {path}": "Dossier introuvable : {path}",
    "Unsupported format: {ext}": "Format non pris en charge : {ext}",
    "No photo selected": "Aucune photo sélectionnée",
    "This photo has no GPS coordinates": "Cette photo n'a pas de coordonnées GPS",
    "No GPX track loaded": "Aucune trace GPX chargée",
    "Invalid coordinates": "Coordonnées invalides",
    "(location not found: {err})": "(localisation non trouvée : {err})",
    "{name}: no timestamped point": "{name} : aucun point horodaté",
    "No capture date": "Pas de date de prise de vue",
    "Outside the track": "Hors de la trace",
    "Invalid time zone: {err}": "Fuseau invalide : {err}",
    "No metadata read": "Aucune métadonnée lue",
    "No shift": "Aucun décalage",
    "Cannot create sidecar: {err}": "Sidecar impossible : {err}",
    "Nothing to write": "Rien à écrire",
    "ExifTool not found. Install it (Linux: 'sudo dnf install perl-Image-ExifTool' or 'sudo apt install "
    "libimage-exiftool-perl'; Windows: 'winget install OliverBetz.ExifTool') or set its path in the "
    "TAGGPX_EXIFTOOL variable.":
        "ExifTool introuvable. Installez-le (Linux : 'sudo dnf install perl-Image-ExifTool' ou 'sudo apt install "
        "libimage-exiftool-perl' ; Windows : 'winget install OliverBetz.ExifTool') ou indiquez son chemin dans la "
        "variable TAGGPX_EXIFTOOL.",
    "unexpected end of stream (code {code})": "fin de flux inattendue (code {code})",
    "ExifTool stopped: {err}": "ExifTool s'est arrêté : {err}",
    "ExifTool error": "Erreur ExifTool",
    "Service unavailable: {err}": "Service indisponible : {err}",

    # map
    "Zoom in": "Zoom avant",
    "Zoom out": "Zoom arrière",

    # photo grid
    "no preview": "aperçu indisponible",
    "no GPS": "sans GPS",

    # EXIF tree
    "Click a tag to edit it": "Cliquer sur un tag pour le modifier",
    "Tag": "Tag",
    "Value": "Valeur",
    "sidecar .xmp": "sidecar .xmp",

    # menus
    "&File": "&Fichier",
    "&Open folder…": "&Ouvrir un dossier…",
    "&Refresh": "&Actualiser",
    "Load &GPX track…": "Charger une trace &GPX…",
    "&Quit": "&Quitter",
    "&Edit": "É&dition",
    "Copy position of the active photo": "Copier la position de la photo active",
    "Paste position on the selected photos": "Coller la position sur les photos sélectionnées",
    "Select &all": "&Tout sélectionner",
    "Select &none": "&Rien sélectionner",
    "Select photos without GPS": "Sélectionner les photos sans GPS",
    "&Find in EXIF": "&Rechercher dans les EXIF",
    "&Options": "&Options",
    "Keep a backup copy (file_original)": "Garder une copie de sauvegarde (fichier_original)",
    "RAW: write to a .xmp sidecar": "RAW : écrire dans un sidecar .xmp",
    "Fill in the location (city, country)": "Remplir la localisation (ville, pays)",
    "Automatic altitude": "Altitude automatique",
    "&Language": "&Langue",
    "System default": "Langue du système",
    "&Help": "&Aide",
    "&About taggpx": "À &propos de taggpx",
    "About taggpx": "À propos de taggpx",
    "<h3>taggpx {version}</h3><p>Photo metadata editor (EXIF / XMP / IPTC) and geotagger.</p>"
    "<p>Copyright © 2026 Hervé Chaminaud<br>Licence: GNU LGPL 3.0 or later.</p>"
    "<p>Metadata: ExifTool by Phil Harvey.<br>"
    "Map data © OpenStreetMap contributors; geocoding: Nominatim; altitude: OpenTopoData.</p>":
        "<h3>taggpx {version}</h3><p>Éditeur de métadonnées photo (EXIF / XMP / IPTC) et géotagging.</p>"
        "<p>Copyright © 2026 Hervé Chaminaud<br>Licence : GNU LGPL 3.0 ou ultérieure.</p>"
        "<p>Métadonnées : ExifTool de Phil Harvey.<br>"
        "Carte © les contributeurs d'OpenStreetMap ; géocodage : Nominatim ; altitude : OpenTopoData.</p>",
    "The language will change after a restart. Restart now?":
        "La langue changera au prochain démarrage. Redémarrer maintenant ?",
    "A task is running. Stop it and quit?": "Un traitement est en cours. L'arrêter et quitter ?",

    # folder bar
    "Parent folder": "Dossier parent",
    "Photo folder (e.g. /home/me/Pictures or C:\\Users\\me\\Pictures)":
        "Dossier de photos (ex. /home/moi/Images ou C:\\Users\\moi\\Pictures)",
    "Open": "Ouvrir",
    "Browse…": "Parcourir…",
    "Subfolders ({n})…": "Sous-dossiers ({n})…",
    "Backup copy": "Copie de sauvegarde",
    "ExifTool keeps a file_original copy before modifying":
        "ExifTool conserve une copie fichier_original avant modification",
    "RAW → .xmp sidecar": "RAW → sidecar .xmp",
    "For RAW files, write to a .xmp file next to it instead of modifying the RAW":
        "Pour les RAW, écrire dans un fichier .xmp à côté au lieu de modifier le RAW",
    "Location (city, country)": "Localisation (ville, pays)",
    "Fill in city / region / country with OpenStreetMap (Nominatim)":
        "Remplir ville / région / pays via OpenStreetMap (Nominatim)",
    "ExifTool not found!": "ExifTool introuvable !",
    "ExifTool is not installed: see the README (Linux: sudo dnf install perl-Image-ExifTool or "
    "sudo apt install libimage-exiftool-perl).":
        "ExifTool n'est pas installé : voir le README (Linux : sudo dnf install perl-Image-ExifTool ou "
        "sudo apt install libimage-exiftool-perl).",
    "Photo folder": "Dossier de photos",
    "Loading…": "Chargement…",
    "No photo in this folder.": "Aucune photo dans ce dossier.",

    # library toolbar
    "All": "Tout",
    "None": "Aucun",
    "Without GPS": "Sans GPS",
    "📍 Sync position": "📍 Synchroniser la position",
    "Copies the position of the geotagged photo of the selection to the other selected photos "
    "(right-click a photo for more options)":
        "Copie la position de la photo géolocalisée de la sélection vers les autres photos sélectionnées "
        "(clic droit sur une photo pour plus d'options)",
    "Size": "Taille",
    "{n} / {total} selected": "{n} / {total} sélectionnée(s)",

    # tabs
    "Map": "Carte",
    "GPX": "GPX",
    "Other photo": "Autre photo",
    "EXIF": "EXIF",
    "Dates": "Dates",
    "Stop": "Arrêter",

    # map tab
    "Search for a place, an address…": "Rechercher un lieu, une adresse…",
    "Search": "Chercher",
    "Searching…": "Recherche…",
    "No result": "Aucun résultat",
    "Search: {err}": "Recherche : {err}",
    "Click the map to place the pin (draggable), or drag thumbnails onto the map.":
        "Cliquez sur la carte pour placer le repère (déplaçable), ou glissez des miniatures sur la carte.",
    "Lat": "Lat",
    "Lon": "Lon",
    "Alt (m)": "Alt (m)",
    "⛰ Auto": "⛰ Auto",
    "Ground altitude (OpenTopoData)": "Altitude du terrain (OpenTopoData)",
    "Direction (°)": "Direction (°)",
    "optional": "facultatif",
    "Apply to the selected photos": "Appliquer aux photos sélectionnées",
    "Apply to the {n} selected photo(s)": "Appliquer aux {n} photo(s) sélectionnée(s)",
    "Clear GPS of the selected photos": "Effacer le GPS des sélectionnées",
    "(unknown place)": "(lieu inconnu)",
    "Location unavailable: {err}": "Localisation indisponible : {err}",
    "Altitude: ": "Altitude : ",
    "First place the pin.": "Placez d'abord le repère.",
    "First place the pin on the map.": "Placez d'abord le repère sur la carte.",
    "Unknown altitude at this place": "Altitude inconnue à cet endroit",
    "Map position": "Position carte",
    "Dropped on the map": "Dépôt sur la carte",

    # GPX tab
    "Load GPX…": "Charger un GPX…",
    "Clear": "Vider",
    "No track loaded.": "Aucune trace chargée.",
    "{files} — {count} points, from {start} to {end}": "{files} — {count} points, du {start} au {end}",
    "(times shifted by {offset})": "(heures décalées de {offset})",
    "Camera time zone": "Fuseau de l'appareil",
    "Use the offset recorded by the camera": "Utiliser le décalage enregistré par l'appareil",
    "Use OffsetTimeOriginal when the photo has it": "Utiliser OffsetTimeOriginal quand la photo le contient",
    "GPX time shift": "Décalage des heures GPX",
    "Shifts all the times of the GPX track (e.g. +01:00:00 if the GPS recorded local time as if it were UTC "
    "in winter, or -01:00:00 the other way round)":
        "Décale toutes les heures de la trace GPX (ex. +01:00:00 si le GPS a enregistré l'heure locale comme si "
        "c'était UTC en hiver, ou -01:00:00 dans l'autre sens)",
    "⬇ Save shifted GPX…": "⬇ Enregistrer le GPX décalé…",
    "Save the track with the shifted times": "Enregistrer la trace avec les heures décalées",
    "Clock correction": "Correction horloge",
    "To add to the camera time to get the exact time (e.g. -00:01:30 if the camera is 90 s fast)":
        "À ajouter à l'heure de l'appareil pour obtenir l'heure exacte (ex. -00:01:30 si l'appareil avance de 90 s)",
    "Tolerance (min)": "Tolérance (min)",
    "Max gap (min)": "Trou max (min)",
    "Maximum gap between two GPX points to interpolate": "Écart max entre deux points GPX pour interpoler",
    "Preview": "Prévisualiser",
    "Write positions": "Écrire les positions",
    "Write positions ({n})": "Écrire les positions ({n})",
    "Photo": "Photo",
    "Time (local)": "Heure (locale)",
    "Position": "Position",
    "Method": "Méthode",
    "exact": "exact",
    "interpolated": "interpolé",
    "nearest ({s} s)": "proche ({s} s)",
    "Load GPX tracks": "Charger des traces GPX",
    "GPX tracks (*.gpx);;All files (*)": "Traces GPX (*.gpx);;Tous les fichiers (*)",
    "GPX tracks (*.gpx)": "Traces GPX (*.gpx)",
    "GPX loaded: {n} points": "GPX chargé : {n} points",
    "track_shifted": "trace_decalee",
    "Save shifted GPX": "Enregistrer le GPX décalé",
    "Saved: {path}": "Enregistré : {path}",
    "GPX time shift: format ±HH:MM:SS": "Décalage GPX : format ±HH:MM:SS",
    "Clock correction: format ±HH:MM:SS": "Correction horloge : format ±HH:MM:SS",
    "No GPX track loaded.": "Aucune trace GPX chargée.",
    "No photo.": "Aucune photo.",
    "GPX: {ok}/{n} photo(s) located": "GPX : {ok}/{n} photo(s) positionnée(s)",

    # other photo tab
    "Copies the position (and the location) of an already geotagged photo to the selected photos. "
    "Faster: right-click the source photo → “Apply its position…”, the “📍 Sync position” button, "
    "or Ctrl+C on the source photo then Ctrl+V on the selected photos. "
    "The options below also apply to these shortcuts.":
        "Copie la position (et la localisation) d'une photo déjà géolocalisée vers les photos sélectionnées. "
        "Plus rapide : clic droit sur la photo source → « Appliquer sa position… », le bouton « 📍 Synchroniser "
        "la position », ou Ctrl+C sur la photo source puis Ctrl+V sur les photos sélectionnées. "
        "Les options ci-dessous s'appliquent aussi à ces raccourcis.",
    "Path of the reference photo": "Chemin de la photo de référence",
    "Active photo": "Photo active",
    "Use the active photo (last clicked)": "Utiliser la photo active (dernière cliquée)",
    "Read": "Lire",
    "Also copy its location": "Copier aussi sa localisation",
    "Copy its direction": "Copier sa direction",
    "Reference photo": "Photo de référence",
    "Reference photo: {err}": "Photo de référence : {err}",
    "dir. {d}°": "dir. {d}°",
    "First click a photo.": "Cliquez d'abord sur une photo.",

    # EXIF tab
    "Search the EXIF: name, value or group (e.g. iso, canon, gps lat)…  Ctrl+F":
        "Rechercher dans les EXIF : nom, valeur ou groupe (ex. iso, canon, gps lat)…  Ctrl+F",
    "Click a photo to show its metadata.": "Cliquez sur une photo pour afficher ses métadonnées.",
    "{found} / {total} tags": "{found} / {total} tags",
    "{total} tags": "{total} tags",
    "Reading EXIF: ": "Lecture EXIF : ",
    "Edit": "Modifier",
    "Title": "Titre",
    "Description": "Description",
    "Author": "Auteur",
    "Copyright": "Copyright",
    "Keywords": "Mots-clés",
    "Rating (0-5)": "Note (0-5)",
    "Capture date": "Date de prise de vue",
    "Time zone offset": "Décalage horaire",
    "comma separated": "séparés par des virgules",
    "YYYY:MM:DD HH:MM:SS": "AAAA:MM:JJ HH:MM:SS",
    "Apply the modified fields to the selected photos": "Appliquer les champs modifiés aux sélectionnées",
    "Tag (e.g. XMP-dc:Title, Make, IPTC:Headline)": "Tag (ex. XMP-dc:Title, Make, IPTC:Headline)",
    "Value (empty = delete)": "Valeur (vide = supprimer)",
    "Write": "Écrire",
    "Date expected as YYYY:MM:DD HH:MM:SS": "Date attendue au format AAAA:MM:JJ HH:MM:SS",
    "No field modified.": "Aucun champ modifié.",
    "Enter a tag name.": "Indiquez un nom de tag.",
    "Invalid tag name.": "Nom de tag invalide.",
    "Metadata": "Métadonnées",
    "Tag {name}": "Tag {name}",

    # dates tab
    "Shifts all the dates (DateTimeOriginal, CreateDate, ModifyDate…) of the selected photos, for example "
    "if the camera clock was wrong.":
        "Décale toutes les dates (DateTimeOriginal, CreateDate, ModifyDate…) des photos sélectionnées, par "
        "exemple si l'horloge de l'appareil était mal réglée.",
    "+ forward": "+ avancer",
    "− backward": "− reculer",
    "Days": "Jours",
    "Hours": "Heures",
    "Minutes": "Minutes",
    "Seconds": "Secondes",
    "Shift the dates": "Décaler les dates",
    "Zero shift.": "Décalage nul.",
    "Shift the dates of {n} photo(s) by {sign}{s} s?": "Décaler les dates de {n} photo(s) de {sign}{s} s ?",
    "Shifting dates": "Décalage des dates",

    # batches, messages
    "First select one or more photos.": "Sélectionnez d'abord une ou plusieurs photos.",
    "A task is already running.": "Un traitement est déjà en cours.",
    "{what}: {ok}/{all} file(s) modified": "{what} : {ok}/{all} fichier(s) modifié(s)",
    "{what}: stopped after {n} photo(s)": "{what} : arrêté après {n} photo(s)",
    "Delete the GPS coordinates of {n} photo(s)?": "Supprimer les coordonnées GPS de {n} photo(s) ?",
    "Clearing GPS": "Effacement GPS",
    "Position of {name}": "Position de {name}",
    "Select other photos than the source photo.": "Sélectionnez d'autres photos que la photo source.",
    "{name} has no GPS coordinates to copy.": "{name} n'a pas de coordonnées GPS à copier.",
    "Position of {name} copied ({lat}, {lon}{loc}). Ctrl+V to paste it on the selected photos.":
        "Position de {name} copiée ({lat}, {lon}{loc}). Ctrl+V pour la coller sur les photos sélectionnées.",
    "No position copied (Ctrl+C on a geotagged photo).":
        "Aucune position copiée (Ctrl+C sur une photo géolocalisée).",
    "No geotagged photo in the selection: add the source photo (Ctrl+click), or right-click it.":
        "Aucune photo géolocalisée dans la sélection : ajoutez la photo source (Ctrl+clic), ou faites un clic "
        "droit dessus.",
    "Several different positions in the selection: right-click the source photo → “Apply its position…”.":
        "Plusieurs positions différentes dans la sélection : faites un clic droit sur la photo source → "
        "« Appliquer sa position… ».",
    "Also select the photos to geotag.": "Sélectionnez aussi les photos à géolocaliser.",
    "Replace the position of {n} photo(s) with that of {name}?":
        "Remplacer la position de {n} photo(s) par celle de {name} ?",

    # context menu
    "📍 Apply its position to the {n} selected photo(s)": "📍 Appliquer sa position aux {n} photo(s) sélectionnée(s)",
    "Copy the position": "Copier la position",
    "Paste the position of {name} on {n} photo(s)": "Coller la position de {name} sur {n} photo(s)",
    "Center the map on this photo": "Centrer la carte sur cette photo",
    "Place the map pin here": "Placer le repère de la carte ici",
    "Use as reference photo": "Utiliser comme photo de référence",
    "Show in full size": "Afficher en grand",
    "Clear GPS ({n} photo(s))": "Effacer le GPS ({n} photo(s))",
}
