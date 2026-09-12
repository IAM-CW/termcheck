"""Loading and compiling the term list from terms.yml."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

try:
    import yaml
except ImportError:  # pragma: no cover - exercised only without PyYAML
    yaml = None


class ConfigError(Exception):
    """Raised when terms.yml is missing, unreadable, or malformed."""


VALID_MATCH_MODES = ("word", "substring", "regex")

DEFAULT_EXTENSIONS = (".md", ".txt", ".docx")

# Folder names skipped anywhere in the tree. Globs are allowed, so build output
# such as src/pkg.egg-info never turns into a wall of false violations in CI.
DEFAULT_EXCLUDE_DIRS = (
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "venv",
    ".venv",
    "__pycache__",
    ".tox",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "dist",
    "build",
    "site-packages",
    "*.egg-info",
)


@dataclass(frozen=True)
class Term:
    """One banned term and the replacement it should become."""

    term: str
    replacement: str
    match: str = "word"
    case_sensitive: bool = False
    preserve_case: bool = True
    note: str = ""
    regex: re.Pattern[str] = None  # type: ignore[assignment]

    def finditer(self, text: str) -> Iterator[re.Match[str]]:
        return self.regex.finditer(text)

    def replacement_for(self, matched: str) -> str:
        """The replacement text, with the casing of the matched text carried over."""
        if self.case_sensitive or not self.preserve_case:
            return self.replacement
        if matched.isupper() and len(matched) > 1:
            return self.replacement.upper()
        if matched[:1].isupper() and matched[1:].islower() or matched.istitle():
            return self.replacement[:1].upper() + self.replacement[1:]
        return self.replacement


@dataclass(frozen=True)
class Settings:
    """Scan-wide options, all settable from terms.yml and overridable on the CLI."""

    extensions: tuple[str, ...] = DEFAULT_EXTENSIONS
    exclude: tuple[str, ...] = ()
    exclude_dirs: tuple[str, ...] = DEFAULT_EXCLUDE_DIRS
    skip_code_blocks: bool = True


@dataclass(frozen=True)
class TermFile:
    terms: tuple[Term, ...]
    settings: Settings
    path: Path


def _word_boundary(pattern: str, term: str) -> str:
    """Wrap in \\b only on the edges where a boundary is meaningful."""
    left = r"\b" if term[:1].isalnum() or term[:1] == "_" else ""
    right = r"\b" if term[-1:].isalnum() or term[-1:] == "_" else ""
    return f"{left}{pattern}{right}"


def _compile(term: str, match: str, case_sensitive: bool) -> re.Pattern[str]:
    flags = 0 if case_sensitive else re.IGNORECASE
    if match == "regex":
        try:
            return re.compile(term, flags)
        except re.error as exc:
            raise ConfigError(f"invalid regex for term {term!r}: {exc}") from exc
    # Collapse runs of whitespace so "click  here" still matches "click here".
    pattern = r"\s+".join(re.escape(part) for part in term.split())
    if match == "word":
        pattern = _word_boundary(pattern, term)
    return re.compile(pattern, flags)


def _as_term(raw: Any, defaults: dict[str, Any]) -> Term:
    if isinstance(raw, str):
        raw = {"term": raw, "replacement": ""}
    if not isinstance(raw, dict):
        raise ConfigError(f"each term must be a string or a mapping, got {type(raw).__name__}")

    term = raw.get("term") or raw.get("banned") or raw.get("from")
    if not term or not isinstance(term, str):
        raise ConfigError(f"term entry is missing a 'term' key: {raw!r}")

    replacement = raw.get("replacement", raw.get("use", raw.get("to", "")))
    if replacement is None:
        replacement = ""
    if not isinstance(replacement, str):
        raise ConfigError(f"replacement for {term!r} must be text")

    match = str(raw.get("match", defaults.get("match", "word")))
    if match not in VALID_MATCH_MODES:
        raise ConfigError(
            f"term {term!r} has match: {match!r}; expected one of {', '.join(VALID_MATCH_MODES)}"
        )

    case_sensitive = bool(raw.get("case_sensitive", defaults.get("case_sensitive", False)))
    preserve_case = bool(raw.get("preserve_case", defaults.get("preserve_case", True)))
    note = str(raw.get("note", "") or "")

    return Term(
        term=term,
        replacement=replacement,
        match=match,
        case_sensitive=case_sensitive,
        preserve_case=preserve_case,
        note=note,
        regex=_compile(term, match, case_sensitive),
    )


def _as_tuple(value: Any, field: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if isinstance(value, str):
        return (value,)
    if isinstance(value, (list, tuple)):
        return tuple(str(item) for item in value)
    raise ConfigError(f"settings.{field} must be a string or a list of strings")


def _normalize_extensions(values: tuple[str, ...]) -> tuple[str, ...]:
    out = []
    for value in values:
        value = value.strip().lower()
        if not value:
            continue
        out.append(value if value.startswith(".") else f".{value}")
    return tuple(out)


def _parse_settings(raw: Any) -> Settings:
    if raw is None:
        return Settings()
    if not isinstance(raw, dict):
        raise ConfigError("'settings' must be a mapping")
    extensions = _normalize_extensions(_as_tuple(raw.get("extensions"), "extensions"))
    exclude_dirs = _as_tuple(raw.get("exclude_dirs"), "exclude_dirs")
    return Settings(
        extensions=extensions or DEFAULT_EXTENSIONS,
        exclude=_as_tuple(raw.get("exclude"), "exclude"),
        exclude_dirs=exclude_dirs or DEFAULT_EXCLUDE_DIRS,
        skip_code_blocks=bool(raw.get("skip_code_blocks", True)),
    )


def load_terms(path: Path) -> TermFile:
    """Read terms.yml and return compiled terms plus scan settings."""
    if yaml is None:
        raise ConfigError("PyYAML is required to read terms.yml; install it with: pip install pyyaml")
    if not path.is_file():
        raise ConfigError(f"no terms file at {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path} is not valid YAML: {exc}") from exc
    except OSError as exc:
        raise ConfigError(f"cannot read {path}: {exc}") from exc

    if data is None:
        raise ConfigError(f"{path} is empty")
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a mapping at the top level")

    settings = _parse_settings(data.get("settings"))
    defaults = data.get("defaults") or {}
    if not isinstance(defaults, dict):
        raise ConfigError("'defaults' must be a mapping")

    if "terms" in data:
        raw_terms = data["terms"]
    else:
        raw_terms = {k: v for k, v in data.items() if k not in ("settings", "defaults")}

    entries: list[Any] = []
    if isinstance(raw_terms, dict):
        for key, value in raw_terms.items():
            if isinstance(value, dict):
                entries.append({"term": key, **value})
            else:
                entries.append({"term": key, "replacement": "" if value is None else value})
    elif isinstance(raw_terms, list):
        entries = list(raw_terms)
    else:
        raise ConfigError("'terms' must be a mapping of term -> replacement, or a list")

    if not entries:
        raise ConfigError(f"{path} defines no terms")

    terms = tuple(_as_term(entry, defaults) for entry in entries)
    seen: set[tuple[str, bool]] = set()
    for term in terms:
        key = (term.term if term.case_sensitive else term.term.lower(), term.case_sensitive)
        if key in seen:
            raise ConfigError(f"duplicate term {term.term!r} in {path}")
        seen.add(key)
    # Longest first, so "click here to" wins over "click here" on the same span.
    terms = tuple(sorted(terms, key=lambda t: len(t.term), reverse=True))
    return TermFile(terms=terms, settings=settings, path=path)
