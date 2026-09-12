"""Minimal .docx text extraction, with no third-party dependencies.

A .docx file is a zip archive; word/document.xml holds the body. Text lives in
<w:t> elements inside <w:r> runs, and Word splits a single sentence across many
runs whenever formatting or a spell-check marker changes. We join every run in a
paragraph so a term that straddles runs is still found.
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

DOCUMENT_PARTS = ("word/document.xml",)


class DocxError(Exception):
    """Raised when a .docx file cannot be opened or parsed."""


@dataclass(frozen=True)
class Paragraph:
    """One paragraph of a Word document, numbered from 1 in document order."""

    number: int
    text: str


def _paragraph_text(paragraph: ElementTree.Element) -> str:
    parts: list[str] = []
    for node in paragraph.iter():
        if node.tag == f"{W}t":
            parts.append(node.text or "")
        elif node.tag in (f"{W}tab",):
            parts.append("\t")
        elif node.tag in (f"{W}br", f"{W}cr"):
            parts.append(" ")
    return "".join(parts)


def read_paragraphs(path: Path) -> list[Paragraph]:
    """Return the document's paragraphs in order, skipping empty ones."""
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            part = next((name for name in DOCUMENT_PARTS if name in names), None)
            if part is None:
                raise DocxError(f"{path} has no word/document.xml; is it a Word file?")
            raw = archive.read(part)
    except zipfile.BadZipFile as exc:
        raise DocxError(f"{path} is not a readable .docx file: {exc}") from exc
    except OSError as exc:
        raise DocxError(f"cannot read {path}: {exc}") from exc

    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError as exc:
        raise DocxError(f"{path} contains malformed XML: {exc}") from exc

    paragraphs: list[Paragraph] = []
    number = 0
    # .//w:p is document order, and covers paragraphs nested in tables.
    for node in root.iter(f"{W}p"):
        number += 1
        text = _paragraph_text(node)
        if text.strip():
            paragraphs.append(Paragraph(number=number, text=text))
    return paragraphs
