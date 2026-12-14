"""Command-line entry point for termcheck."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import __version__
from .report import render
from .scanner import (
    FileError,
    find_missing,
    fix_text_file,
    is_docx_file,
    is_text_file,
    iter_files,
    scan_file,
)
from .terms import ConfigError, Settings, load_terms, merge_term_files

EXIT_OK = 0
EXIT_VIOLATIONS = 1
EXIT_ERROR = 2

DEFAULT_TERMS_FILENAME = "terms.yml"
TERMS_FILENAMES = ("terms.yml", "terms.yaml", ".termcheck.yml", ".termcheck.yaml")


def find_terms_file(start: Path) -> Path | None:
    """Look for a terms file in the target folder, then upward to the repo root."""
    start = start.resolve()
    start = start if start.is_dir() else start.parent
    for directory in [start, *start.parents]:
        for name in TERMS_FILENAMES:
            candidate = directory / name
            if candidate.is_file():
                return candidate
        if (directory / ".git").exists():
            break
    return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="termcheck",
        description=(
            "Scan .md, .txt, and .docx files for banned terms and report the "
            "approved replacement for each one."
        ),
        epilog="Exit codes: 0 clean, 1 violations found, 2 configuration or read error.",
    )
    parser.add_argument(
        "path",
        nargs="?",
        default=".",
        type=Path,
        help="folder or file to scan (default: the current folder)",
    )
    parser.add_argument(
        "-t",
        "--terms",
        type=Path,
        action="append",
        metavar="PATH",
        help=(
            f"path to a terms file or rule pack (default: nearest {DEFAULT_TERMS_FILENAME}); "
            "repeat it to combine packs, e.g. --terms terms.yml --terms packs/eu-ai-act.yml"
        ),
    )
    parser.add_argument(
        "--fix",
        action="store_true",
        help="apply the approved replacements in .md and .txt files (.docx is report-only)",
    )
    parser.add_argument(
        "-f",
        "--format",
        choices=("text", "markdown", "json", "github"),
        default="text",
        help="output format (default: text)",
    )
    parser.add_argument(
        "-s",
        "--summary",
        type=Path,
        metavar="PATH",
        help=(
            "append a markdown report to this file, whatever --format is set to; "
            'point it at "$GITHUB_STEP_SUMMARY" inside a GitHub Actions job'
        ),
    )
    parser.add_argument(
        "-e",
        "--ext",
        action="append",
        dest="extensions",
        metavar="EXT",
        help="only scan this extension; repeatable, overrides the terms file setting",
    )
    parser.add_argument(
        "-x",
        "--exclude",
        action="append",
        default=[],
        metavar="GLOB",
        help="skip paths matching this glob; repeatable",
    )
    parser.add_argument(
        "--include-code",
        action="store_true",
        help="also check fenced and inline code in markdown (skipped by default)",
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="print nothing; rely on the exit code",
    )
    parser.add_argument("-V", "--version", action="version", version=f"termcheck {__version__}")
    return parser


def _settings_from_args(base: Settings, args: argparse.Namespace) -> Settings:
    extensions = base.extensions
    if args.extensions:
        extensions = tuple(
            ext.lower() if ext.startswith(".") else f".{ext.lower()}" for ext in args.extensions
        )
    return Settings(
        extensions=extensions,
        exclude=tuple(base.exclude) + tuple(args.exclude),
        exclude_dirs=base.exclude_dirs,
        skip_code_blocks=False if args.include_code else base.skip_code_blocks,
    )


def write_summary(
    path: Path,
    violations: list,
    errors: list[FileError],
    root: Path,
    files_scanned: int,
    fixed: int,
    missing: list | None = None,
) -> None:
    """Append a markdown report to path, leaving anything already there intact."""
    existing = ""
    if path.exists():
        existing = path.read_text(encoding="utf-8", errors="replace")
    with open(path, "a", encoding="utf-8") as handle:
        if existing and not existing.endswith("\n"):
            handle.write("\n")
        if existing.strip():
            handle.write("\n")
        render("markdown", violations, errors, root, files_scanned, fixed, handle, missing or [])


def _silence_broken_pipe() -> None:
    """Point stdout at /dev/null so interpreter shutdown does not re-raise."""
    devnull = os.open(os.devnull, os.O_WRONLY)
    os.dup2(devnull, sys.stdout.fileno())


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    stream = sys.stdout

    root: Path = args.path
    if not root.exists():
        print(f"termcheck: no such file or folder: {root}", file=sys.stderr)
        return EXIT_ERROR

    terms_paths = args.terms or []
    if not terms_paths:
        found_terms = find_terms_file(root)
        if found_terms is None:
            print(
                f"termcheck: no {DEFAULT_TERMS_FILENAME} found in {root} or its parents.\n"
                f"Create one, or point at it with --terms.",
                file=sys.stderr,
            )
            return EXIT_ERROR
        terms_paths = [found_terms]

    try:
        term_file = merge_term_files([load_terms(path) for path in terms_paths])
    except ConfigError as exc:
        print(f"termcheck: {exc}", file=sys.stderr)
        return EXIT_ERROR

    settings = _settings_from_args(term_file.settings, args)
    terms = list(term_file.terms)
    requirements = list(term_file.requirements)

    violations = []
    missing = []
    errors: list[FileError] = []
    files_scanned = 0
    fixed = 0

    for path in iter_files(root, settings):
        files_scanned += 1
        if args.fix and is_text_file(path):
            try:
                fixed += fix_text_file(path, terms, settings)
            except OSError as exc:
                errors.append(FileError(path=path, message=f"cannot write {path}: {exc}"))
        found, error = scan_file(path, terms, settings)
        violations.extend(found)
        if error is not None:
            errors.append(error)
        else:
            missing.extend(find_missing(path, requirements))

    if args.summary is not None:
        try:
            write_summary(args.summary, violations, errors, root, files_scanned, fixed, missing)
        except OSError as exc:
            print(f"termcheck: cannot write {args.summary}: {exc}", file=sys.stderr)
            return EXIT_ERROR

    if not args.quiet:
        try:
            render(args.format, violations, errors, root, files_scanned, fixed, stream, missing)
            if args.fix and any(is_docx_file(v.path) for v in violations) and args.format == "text":
                print(
                    "Word files are reported only; --fix does not rewrite .docx.",
                    file=stream,
                )
            stream.flush()
        except BrokenPipeError:
            # A reader such as `head` closed the pipe. The exit code still matters.
            _silence_broken_pipe()

    if errors:
        return EXIT_ERROR
    return EXIT_VIOLATIONS if violations or missing else EXIT_OK


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
