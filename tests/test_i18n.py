"""The French catalog covers every translatable string, with the same placeholders."""

import ast
import string
from pathlib import Path

from taggpx import i18n
from taggpx.locale_fr import FR

PKG = Path(__file__).resolve().parent.parent / "taggpx"


def source_strings() -> set[str]:
    found = set()
    for f in PKG.rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if (isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_" and n.args
                    and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str)):
                found.add(n.args[0].value)
    return found


def fields(s: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(s) if f}


def test_catalog_complete():
    src = source_strings()
    assert len(src) > 100
    assert sorted(src - FR.keys()) == []
    assert sorted(FR.keys() - src) == []  # no stale entries


def test_placeholders_match():
    for en, fr in FR.items():
        assert fields(en) == fields(fr), en


def test_switch_language():
    try:
        i18n.set_language("fr")
        assert i18n._("Open") == "Ouvrir"
        assert i18n._("{n} / {total} selected", n=2, total=5) == "2 / 5 sélectionnée(s)"
        i18n.set_language("en")
        assert i18n._("Open") == "Open"
    finally:
        i18n.set_language("en")
