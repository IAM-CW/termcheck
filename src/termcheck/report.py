"""Output formats: human-readable text, JSON, and GitHub Actions annotations."""

from __future__ import annotations

import json
import os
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


def _location(violation: Violation) -> str:
    if violation.path.suffix.lower() == ".docx":
        return f"paragraph {violation.line}"
    return f"line {violation.line}"


def render_text(
    violations: Sequence[Violation],
    errors: Sequence[FileError],
    root: Path,
    files_scanned: int,
    fixed: int,
    stream,
) -> None:
    style = _Style(_use_color(stream))
    by_file: dict[Path, list[Violation]] = {}
    for violation in violations:
        by_file.setdefault(violation.path, []).append(violation)

    for path, found in by_file.items():
        print(style.bold(_display_path(path, root)), file=stream)
        width = max(len(_location(v)) for v in found)
        for violation in sorted(found, key=lambda v: (v.line, v.column)):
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

    files = "file" if files_scanned == 1 else "files"
    if fixed:
        print(f"Fixed {fixed} {'violation' if fixed == 1 else 'violations'}.", file=stream)
    if violations:
        count = len(violations)
        label = "violation" if count == 1 else "violations"
        print(
            f"{count} {label} in {len(by_file)} of {files_scanned} {files} scanned.",
            file=stream,
        )
    elif not fixed:
        print(f"No banned terms found in {files_scanned} {files} scanned.", file=stream)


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
                "unit": "paragraph" if v.path.suffix.lower() == ".docx" else "line",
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
        if violation.path.suffix.lower() == ".docx":
            print(f"::error file={file}::paragraph {violation.line}: {message}", file=stream)
        else:
            print(
                f"::error file={file},line={violation.line},col={violation.column}::{message}",
                file=stream,
            )
    for error in errors:
        print(f"::error file={error.path}::{error.message}", file=stream)


RENDERERS = {"text": render_text, "json": render_json, "github": render_github}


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
