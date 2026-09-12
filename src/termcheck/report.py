"""Output formats: text, markdown, JSON, and GitHub Actions annotations."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Iterable, Sequence

from .scanner import FileError, Violation


def _use_color(stream) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("TERMCHECK_FORCE_COLOR"):
        return True
    return bool(getattr(stream, "isatty", lambda: False)())


class _Style:
    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def _wrap(self, code: str, text: str) -> str:
        return f"\033[{code}m{text}\033[0m" if self.enabled else text

    def bold(self, text: str) -> str:
        return self._wrap("1", text)

    def red(self, text: str) -> str:
        return self._wrap("31", text)

    def green(self, text: str) -> str:
        return self._wrap("32", text)

    def dim(self, text: str) -> str:
        return self._wrap("2", text)


def _display_path(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix() if root.is_dir() else path.name
    except ValueError:
        return str(path)


def _is_docx(path: Path) -> bool:
    return path.suffix.lower() == ".docx"


def _location(violation: Violation) -> str:
    if _is_docx(violation.path):
        return f"paragraph {violation.line}"
    return f"line {violation.line}"


def _group_by_file(violations: Sequence[Violation]) -> dict[Path, list[Violation]]:
    """Violations keyed by file, in the order the files were scanned."""
    grouped: dict[Path, list[Violation]] = {}
    for violation in violations:
        grouped.setdefault(violation.path, []).append(violation)
    for found in grouped.values():
        found.sort(key=lambda v: (v.line, v.column))
    return grouped


def _summary_line(violations: Sequence[Violation], files_scanned: int, grouped: int) -> str:
    files = "file" if files_scanned == 1 else "files"
    if not violations:
        return f"No banned terms found in {files_scanned} {files} scanned."
    count = len(violations)
    label = "violation" if count == 1 else "violations"
    return f"{count} {label} in {grouped} of {files_scanned} {files} scanned."


def _fixed_line(fixed: int) -> str:
    return f"Fixed {fixed} {'violation' if fixed == 1 else 'violations'}."


def render_text(
    violations: Sequence[Violation],
    errors: Sequence[FileError],
    root: Path,
    files_scanned: int,
    fixed: int,
    stream,
) -> None:
    style = _Style(_use_color(stream))
    by_file = _group_by_file(violations)

    for path, found in by_file.items():
        print(style.bold(_display_path(path, root)), file=stream)
        width = max(len(_location(v)) for v in found)
        for violation in found:
            location = _location(violation).ljust(width)
            print(
                f"  {style.dim(location)}  {style.red(violation.found)}"
                f" -> {style.green(violation.replacement or '(no replacement)')}",
                file=stream,
            )
            if violation.term.note:
                print(f"  {' ' * width}  {style.dim(violation.term.note)}", file=stream)
        print(file=stream)

    for error in errors:
        print(style.red(f"error: {error.message}"), file=stream)

    if fixed:
        print(_fixed_line(fixed), file=stream)
    if violations or not fixed:
        print(_summary_line(violations, files_scanned, len(by_file)), file=stream)


def render_json(
    violations: Sequence[Violation],
    errors: Sequence[FileError],
    root: Path,
    files_scanned: int,
    fixed: int,
    stream,
) -> None:
    payload = {
        "files_scanned": files_scanned,
        "violations_fixed": fixed,
        "violation_count": len(violations),
        "violations": [
            {
                "file": _display_path(v.path, root),
                "line": v.line,
                "column": v.column,
                "unit": "paragraph" if _is_docx(v.path) else "line",
                "found": v.found,
                "term": v.term.term,
                "replacement": v.replacement,
                "note": v.term.note,
                "fixable": v.fixable,
                "context": v.line_text,
            }
            for v in violations
        ],
        "errors": [{"file": str(e.path), "message": e.message} for e in errors],
    }
    json.dump(payload, stream, indent=2)
    stream.write("\n")


def render_github(
    violations: Sequence[Violation],
    errors: Sequence[FileError],
    root: Path,
    files_scanned: int,
    fixed: int,
    stream,
) -> None:
    for violation in violations:
        file = _display_path(violation.path, root)
        message = f'banned term "{violation.found}": {violation.advice}'
        if violation.term.replacement and violation.term.note:
            message += f" ({violation.term.note})"
        if _is_docx(violation.path):
            print(f"::error file={file}::paragraph {violation.line}: {message}", file=stream)
        else:
            print(
                f"::error file={file},line={violation.line},col={violation.column}::{message}",
                file=stream,
            )
    for error in errors:
        print(f"::error file={error.path}::{error.message}", file=stream)


def _cell(text: str) -> str:
    """Escape a value so it cannot break out of a markdown table cell."""
    return text.replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ").strip()


def _code(text: str) -> str:
    """Wrap a term in backticks, using a longer fence when it contains backticks."""
    if not text:
        return ""
    runs = re.findall(r"`+", text)
    fence = "`" * (max((len(run) for run in runs), default=0) + 1)
    padding = " " if text.startswith("`") or text.endswith("`") else ""
    # A backslash is literal inside a code span, so only the pipe needs escaping.
    inner = text.replace("|", "\\|").replace("\n", " ")
    return f"{fence}{padding}{inner}{padding}{fence}"


def render_markdown(
    violations: Sequence[Violation],
    errors: Sequence[FileError],
    root: Path,
    files_scanned: int,
    fixed: int,
    stream,
) -> None:
    """A markdown report: one counts table, then a table of violations per file."""
    by_file = _group_by_file(violations)
    write = stream.write

    write("## termcheck\n\n")
    if fixed:
        write(f"{_fixed_line(fixed)}\n\n")
    write(f"{_summary_line(violations, files_scanned, len(by_file))}\n")

    if by_file:
        write("\n| File | Violations |\n| --- | ---: |\n")
        for path, found in by_file.items():
            write(f"| `{_cell(_display_path(path, root))}` | {len(found)} |\n")

    for path, found in by_file.items():
        unit = "Paragraph" if _is_docx(path) else "Line"
        with_notes = any(v.term.note for v in found)
        write(f"\n### {_cell(_display_path(path, root))}\n\n")
        header = f"| {unit} | Found | Use instead |"
        divider = "| ---: | --- | --- |"
        if with_notes:
            header += " Note |"
            divider += " --- |"
        write(f"{header}\n{divider}\n")
        for violation in found:
            replacement = _code(violation.replacement) or "_no replacement_"
            row = f"| {violation.line} | {_code(violation.found)} | {replacement} |"
            if with_notes:
                row += f" {_cell(violation.term.note)} |"
            write(f"{row}\n")

    if errors:
        write("\n### Files that could not be read\n\n")
        for error in errors:
            write(f"- `{_cell(str(error.path))}`: {_cell(error.message)}\n")


RENDERERS = {
    "text": render_text,
    "markdown": render_markdown,
    "json": render_json,
    "github": render_github,
}


def render(
    fmt: str,
    violations: Iterable[Violation],
    errors: Iterable[FileError],
    root: Path,
    files_scanned: int,
    fixed: int = 0,
    stream=None,
) -> None:
    stream = stream or sys.stdout
    RENDERERS[fmt](list(violations), list(errors), root, files_scanned, fixed, stream)
