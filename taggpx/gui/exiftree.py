# taggpx — photo EXIF editor and geotagger
# Copyright (C) 2026 Hervé Chaminaud
# SPDX-License-Identifier: LGPL-3.0-or-later
"""Tree of all metadata of a photo, with accent-insensitive search and highlighting."""

from __future__ import annotations

import html
import re
import unicodedata

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QAbstractTextDocumentLayout, QPalette, QTextDocument
from PySide6.QtWidgets import QStyle, QStyledItemDelegate, QStyleOptionViewItem, QTreeWidget, QTreeWidgetItem

from ..i18n import _

TagRole = Qt.ItemDataRole.UserRole + 1     # "Group:Tag"
ValueRole = Qt.ItemDataRole.UserRole + 2
HtmlRole = Qt.ItemDataRole.UserRole + 3

OPEN_GROUPS = re.compile(r"^(GPS|IFD0|ExifIFD|XMP|IPTC|Composite)")


def fold(s: str) -> str:
    """Lower case without accents."""
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower()


def search_terms(text: str) -> list[str]:
    return [t for t in fold(text).split() if t]


def highlight(text: str, terms: list[str]) -> str:
    """HTML of text with the terms highlighted (original text kept, accents included)."""
    text = str(text)
    if not terms:
        return html.escape(text)
    norm, idx = [], []
    for i, ch in enumerate(text):
        for f in fold(ch):
            norm.append(f)
            idx.append(i)
    norm_s = "".join(norm)
    marks = [False] * len(text)
    for t in terms:
        start = 0
        while (at := norm_s.find(t, start)) != -1:
            for k in range(at, at + len(t)):
                marks[idx[k]] = True
            start = at + len(t)
    out, open_ = [], False
    for i, ch in enumerate(text):
        if marks[i] != open_:
            out.append("<span style='background:#6b5320;color:#fff'>" if marks[i] else "</span>")
            open_ = marks[i]
        out.append(html.escape(ch))
    if open_:
        out.append("</span>")
    return "".join(out)


class HtmlDelegate(QStyledItemDelegate):
    """Draws the HtmlRole of an item as rich text."""

    def _doc(self, option, index) -> QTextDocument:
        doc = QTextDocument()
        doc.setDefaultFont(option.font)
        doc.setDocumentMargin(1)
        doc.setHtml(index.data(HtmlRole) or html.escape(str(index.data() or "")))
        return doc

    def paint(self, painter, option, index) -> None:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        doc = self._doc(opt, index)
        opt.text = ""
        style = opt.widget.style() if opt.widget else None
        if style:
            style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)
        text_rect = style.subElementRect(QStyle.SubElement.SE_ItemViewItemText, opt, opt.widget) \
            if style else opt.rect
        doc.setTextWidth(text_rect.width())
        painter.save()
        painter.translate(text_rect.topLeft())
        painter.setClipRect(QRectF(0, 0, text_rect.width(), text_rect.height()))
        ctx = QAbstractTextDocumentLayout.PaintContext()
        color = opt.palette.color(QPalette.ColorRole.HighlightedText if opt.state & QStyle.StateFlag.State_Selected
                                  else QPalette.ColorRole.Text)
        if index.data(Qt.ItemDataRole.ForegroundRole) is not None and not opt.state & QStyle.StateFlag.State_Selected:
            color = index.data(Qt.ItemDataRole.ForegroundRole).color()
        ctx.palette.setColor(QPalette.ColorRole.Text, color)
        doc.documentLayout().draw(painter, ctx)
        painter.restore()

    def sizeHint(self, option, index) -> QSize:
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        doc = self._doc(opt, index)
        w = opt.rect.width() if opt.rect.width() > 0 else 400
        doc.setTextWidth(max(w - 8, 50))
        return QSize(int(doc.idealWidth()) + 8, int(doc.size().height()) + 2)


class ExifTree(QTreeWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setColumnCount(2)
        self.setHeaderLabels([_("Tag"), _("Value")])
        self.setItemDelegate(HtmlDelegate(self))
        self.setUniformRowHeights(False)
        self.setWordWrap(True)
        self.setAlternatingRowColors(True)
        self.header().setStretchLastSection(True)
        self.setColumnWidth(0, 220)
        self.meta: dict | None = None
        self.setToolTip(_("Click a tag to edit it"))

    def show_meta(self, meta: dict | None, query: str) -> tuple[int, int]:
        """Fills the tree; returns (tags shown, total tags)."""
        self.clear()
        self.meta = meta
        if not meta:
            return 0, 0
        terms = search_terms(query)
        sections = [("", meta["groups"])]
        if meta.get("sidecar"):
            sections.append((_("sidecar .xmp") + " · ", meta["sidecar"]["groups"]))
        total = found = 0
        for prefix, groups in sections:
            for g, tags in groups.items():
                gname = prefix + g
                rows = []
                for k, v in tags.items():
                    total += 1
                    val = ", ".join(map(str, v)) if isinstance(v, list) else str(v)
                    if all(t in fold(f"{gname} {k} {val}") for t in terms):
                        rows.append((k, val))
                if not rows:
                    continue
                found += len(rows)
                top = QTreeWidgetItem(self)
                top.setData(0, HtmlRole, f"<b>{highlight(gname, terms)}</b> <span style='color:#8b949e'>({len(rows)})</span>")
                top.setFirstColumnSpanned(True)
                for k, val in rows:
                    it = QTreeWidgetItem(top)
                    it.setData(0, HtmlRole, highlight(k, terms))
                    it.setData(1, HtmlRole, highlight(val, terms))
                    it.setData(0, TagRole, f"{g}:{k}")
                    it.setData(0, ValueRole, val)
                top.setExpanded(bool(terms) or bool(OPEN_GROUPS.match(g)))
        return found, total

    def first_tag_item(self) -> QTreeWidgetItem | None:
        for i in range(self.topLevelItemCount()):
            top = self.topLevelItem(i)
            if top.childCount():
                return top.child(0)
        return None
