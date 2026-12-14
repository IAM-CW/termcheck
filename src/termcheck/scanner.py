"""Walking a folder, matching terms line by line, and applying fixes."""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

from .docx import DocxError, read_paragraphs
from .terms import Requirement, Settings, Term

TEXT_EXTENSIONS = (".md", ".markdown", ".txt", ".text")
MARKDOWN_EXTENSIONS = (".md", ".markdown")

FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
LINE_ENDING = re.compile(r"\r\n|\r|\n")
INLINE_CODE = re.compile(r"`[^`\n]+`")


@dataclass(frozen=True)
class Violation:
    """One banned term found at one place in one file."""

    path: Path
    line: int
    column: int
    found: str
    term: Term
    line_text: str
    fixable: bool

    @property
    def replacement(self) -> str:
        return self.term.replacement_for(self.found)

    @property
    def advice(self) -> str:
        if self.term.replacement:
            return f'use "{self.replacement}"'
        return "remove it" if not self.term.note else self.term.note


@dataclass(frozen=True)
class Missing:
    """A required statement that a file does not contain."""

    path: Path
    requirement: Requirement


@dataclass(frozen=True)
class FileError:
    """A file that could not be read at all."""

    path: Path
    message: str


def is_text_file(path: Path) -> bool:
    return path.suffix.lower() in TEXT_EXTENSIONS


def is_docx_file(path: Path) -> bool:
    return path.suffix.lower() == ".docx"


def iter_files(root: Path, settings: Settings) -> Iterator[Path]:
    """Yield every scannable file under root, in a stable order."""
    if root.is_file():
        yield root
        return
    extensions = set(settings.extensions)
    for path in sorted(root.rglob("*")):
        if path.is_dir():
            continue
        if path.suffix.lower() not in extensions:
            continue
        try:
            relative = path.relative_to(root)
        except ValueError:  # pragma: no cover - rglob always yields children
            relative = path
        if any(
            fnmatch.fnmatch(part, pattern)
            for part in relative.parts[:-1]
            for pattern in settings.exclude_dirs
        ):
            continue
        if path.name.startswith("~$"):  # Word lock files
            continue
        posix = relative.as_posix()
        if any(
            fnmatch.fnmatch(posix, pattern) or fnmatch.fnmatch(path.name, pattern)
            for pattern in settings.exclude
        ):
            continue
        yield path


def _mask_inline_code(line: str) -> str:
    """Blank out `code spans` while keeping every other character's position."""
    return INLINE_CODE.sub(lambda m: " " * len(m.group(0)), line)


def find_in_line(line: str, terms: Iterable[Term]) -> list[tuple[int, int, str, Term]]:
    """Return non-overlapping (start, end, matched_text, term) hits, left to right."""
    hits: list[tuple[int, int, str, Term]] = []
    for term in terms:
        for match in term.finditer(line):
            if match.group(0):
                hits.append((match.start(), match.end(), match.group(0), term))
    hits.sort(key=lambda hit: (hit[0], -(hit[1] - hit[0])))
    kept: list[tuple[int, int, str, Term]] = []
    cursor = -1
    for hit in hits:
        if hit[0] >= cursor:
            kept.append(hit)
            cursor = hit[1]
    return kept


def _scannable_lines(
    lines: list[str], path: Path, settings: Settings
) -> Iterator[tuple[int, str]]:
    """Yield (line number, text to match against), masking markdown code."""
    markdown = path.suffix.lower() in MARKDOWN_EXTENSIONS and settings.skip_code_blocks
    fence: str | None = None
    for number, line in enumerate(lines, start=1):
        if markdown:
            opener = FENCE.match(line)
            if fence is not None:
                if opener and opener.group(1)[0] == fence[0] and len(opener.group(1)) >= len(fence):
                    fence = None
                continue
            if opener:
                fence = opener.group(1)
                continue
            yield number, _mask_inline_code(line)
        else:
            yield number, line


def scan_text_file(path: Path, terms: Iterable[Term], settings: Settings) -> list[Violation]:
    lines = [body for body, _ending in split_lines(_read_text(path))]
    violations: list[Violation] = []
    for number, candidate in _scannable_lines(lines, path, settings):
        for start, _end, found, term in find_in_line(candidate, terms):
            violations.append(
                Violation(
                    path=path,
                    line=number,
                    column=start + 1,
                    found=found,
                    term=term,
                    line_text=lines[number - 1].strip(),
                    fixable=True,
                )
            )
    return violations


def scan_docx_file(path: Path, terms: Iterable[Term]) -> list[Violation]:
    violations: list[Violation] = []
    for paragraph in read_paragraphs(path):
        for start, _end, found, term in find_in_line(paragraph.text, terms):
            violations.append(
                Violation(
                    path=path,
                    line=paragraph.number,
                    column=start + 1,
                    found=found,
                    term=term,
                    line_text=paragraph.text.strip(),
                    fixable=False,
                )
            )
    return violations


def _read_text(path: Path) -> str:
    """Read a file without translating line endings, so --fix leaves them intact."""
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


def split_lines(text: str) -> list[tuple[str, str]]:
    """Split into (body, line ending) pairs. Joining them rebuilds the file exactly."""
    pairs: list[tuple[str, str]] = []
    start = 0
    for match in LINE_ENDING.finditer(text):
        pairs.append((text[start:match.start()], match.group(0)))
        start = match.end()
    if start < len(text):
        pairs.append((text[start:], ""))
    return pairs


def scan_file(
    path: Path, terms: Iterable[Term], settings: Settings
) -> tuple[list[Violation], FileError | None]:
    try:
        if is_docx_file(path):
            return scan_docx_file(path, terms), None
        return scan_text_file(path, terms, settings), None
    except DocxError as exc:
        return [], FileError(path=path, message=str(exc))
    except OSError as exc:
        return [], FileError(path=path, message=f"cannot read {path}: {exc}")


def scan(
    root: Path, terms: Iterable[Term], settings: Settings
) -> tuple[list[Violation], list[FileError], int]:
    """Scan every file under root. Returns violations, errors, and the file count."""
    terms = list(terms)
    violations: list[Violation] = []
    errors: list[FileError] = []
    count = 0
    for path in iter_files(root, settings):
        count += 1
        found, error = scan_file(path, terms, settings)
        violations.extend(found)
        if error is not None:
            errors.append(error)
    return violations, errors, count


def fix_text_file(path: Path, terms: Iterable[Term], settings: Settings) -> int:
    """Rewrite path with every banned term replaced. Returns the number of fixes."""
    pairs = split_lines(_read_text(path))
    bodies = [body for body, _ending in pairs]
    scannable = dict(_scannable_lines(bodies, path, settings))
    fixed = 0
    for index, (body, ending) in enumerate(pairs):
        candidate = scannable.get(index + 1)
        if candidate is None:
            continue
        out: list[str] = []
        cursor = 0
        for start, end, found, term in find_in_line(candidate, terms):
            if not term.replacement:
                continue  # Nothing approved to swap in; leave it for a human.
            out.append(body[cursor:start])
            out.append(term.replacement_for(found))
            cursor = end
            fixed += 1
        if not out:
            continue
        out.append(body[cursor:])
        pairs[index] = ("".join(out), ending)
    if fixed:
        with open(path, "w", encoding="utf-8", newline="") as handle:
            handle.write("".join(body + ending for body, ending in pairs))
    return fixed


def document_text(path: Path) -> str:
    """The whole text of a file, with Word paragraphs joined by new lines."""
    if is_docx_file(path):
        return "\n".join(paragraph.text for paragraph in read_paragraphs(path))
    return _read_text(path)


def find_missing(path: Path, requirements: Iterable[Requirement]) -> list[Missing]:
    """Every required statement that does not appear anywhere in the file."""
    requirements = list(requirements)
    if not requirements:
        return []
    try:
        text = document_text(path)
    except (DocxError, OSError):
        return []  # scan_file already reports files that cannot be read.
    return [
        Missing(path=path, requirement=r)
        for r in requirements
        if r.applies_to(text) and not r.is_met_by(text)
    ]
