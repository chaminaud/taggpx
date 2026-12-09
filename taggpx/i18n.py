# taggpx — photo EXIF editor and geotagger
# Copyright (C) 2026 Hervé Chaminaud
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Translations (English source strings, French catalog in locale_fr.py).

Usage: ``from .i18n import _`` then ``_("Open folder")`` or
``_("{n} photo(s)", n=3)`` (str.format placeholders, also translated).
"""

from __future__ import annotations

import locale
import os

LANGUAGES = {"en": "English", "fr": "Français"}

_lang = "en"
_catalog: dict[str, str] = {}


def system_language() -> str:
    """'fr' or 'en', from the environment / OS locale."""
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        v = os.environ.get(var)
        if v:
            return "fr" if v.lower().startswith("fr") else "en"
    try:
        loc = locale.getlocale()[0] or ""
    except ValueError:
        loc = ""
    if not loc:
        try:
            from PySide6.QtCore import QLocale

            loc = QLocale.system().name()
        except Exception:
            loc = ""
    return "fr" if loc.lower().startswith("fr") else "en"


def set_language(lang: str | None) -> str:
    """Select the language ('en', 'fr', or None/'' for the system one). Returns it."""
    global _lang, _catalog
    lang = lang if lang in LANGUAGES else system_language()
    _lang = lang
    if lang == "fr":
        from .locale_fr import FR

        _catalog = FR
    else:
        _catalog = {}
    return lang


def language() -> str:
    return _lang


def _(text: str, /, **kw) -> str:
    s = _catalog.get(text, text)
    return s.format(**kw) if kw else s
