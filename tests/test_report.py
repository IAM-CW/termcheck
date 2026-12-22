import io
from pathlib import Path

import pytest

from termcheck.report import render
from termcheck.scanner import FileError, scan
from termcheck.terms import load_terms

BASIC = "terms:\n  utilize: use\n  click here: ''\n"


def _render(tmp_path, terms_file, files, fmt="markdown", terms=BASIC, fixed=0):
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    loaded = load_terms(terms_file(terms))
    violations, errors, count = scan(tmp_path, loaded.terms, loaded.settings)
    stream = io.StringIO()
    render(fmt, violations, errors, tmp_path, count, fixed, stream)
    return stream.getvalue()


def test_markdown_has_a_heading_and_counts(tmp_path, terms_file):
    out = _render(tmp_path, terms_file, {"a.md": "We utilize it.\n"})
    assert out.startswith("## termcheck\n")
    assert "1 violation in 1 of 1 file scanned." in out


def test_markdown_counts_table_lists_every_file(tmp_path, terms_file):
    out = _render(
        tmp_path,
        terms_file,
        {"a.md": "utilize utilize\n", "b.txt": "utilize\n", "c.md": "clean\n"},
    )
    assert "| File | Violations |\n| --- | ---: |\n" in out
    assert "| `a.md` | 2 |" in out
    assert "| `b.txt` | 1 |" in out
    assert "`c.md`" not in out


def test_markdown_groups_violations_under_a_heading_per_file(tmp_path, terms_file):
    out = _render(tmp_path, terms_file, {"docs/a.md": "utilize\n", "b.txt": "utilize\n"})
    assert out.index("### b.txt") < out.index("### docs/a.md") or "### docs/a.md" in out
    assert out.count("| Line | Found | Use instead |") == 2


def test_markdown_rows_carry_line_term_and_replacement(tmp_path, terms_file):
    out = _render(tmp_path, terms_file, {"a.md": "ok\nWe utilize it.\n"})
    assert "| 2 | `utilize` | `use` |" in out


def test_markdown_marks_terms_with_no_replacement(tmp_path, terms_file):
    out = _render(tmp_path, terms_file, {"a.md": "Click here.\n"})
    assert "_no replacement_" in out


def test_markdown_note_column_appears_only_when_a_note_exists(tmp_path, terms_file):
    terms = "terms:\n  - term: utilize\n    replacement: use\n    note: Plain words.\n"
    with_note = _render(tmp_path, terms_file, {"a.md": "utilize\n"}, terms=terms)
    assert "| Line | Found | Use instead | Note |" in with_note
    assert "Plain words." in with_note

    plain = _render(tmp_path, terms_file, {"b.md": "utilize\n"}, terms="terms:\n  utilize: use\n")
    assert "| Line | Found | Use instead |\n" in plain
    assert "Note" not in plain


def test_markdown_uses_paragraph_for_docx(tmp_path, terms_file, make_docx):
    make_docx("a.docx", ["Clean.", "We utilize it."])
    loaded = load_terms(terms_file(BASIC))
    violations, _errors, count = scan(tmp_path, loaded.terms, loaded.settings)
    stream = io.StringIO()
    render("markdown", violations, [], tmp_path, count, 0, stream)
    out = stream.getvalue()
    assert "| Paragraph | Found | Use instead |" in out
    assert "| 2 | `utilize` |" in out


def test_markdown_clean_run(tmp_path, terms_file):
    out = _render(tmp_path, terms_file, {"a.md": "All clear.\n"})
    assert "No banned terms found in 1 file scanned." in out
    assert "| File |" not in out


def test_markdown_reports_fixes(tmp_path, terms_file):
    out = _render(tmp_path, terms_file, {"a.md": "clean\n"}, fixed=3)
    assert "Fixed 3 violations." in out


def test_markdown_lists_unreadable_files(tmp_path, terms_file):
    (tmp_path / "broken.docx").write_bytes(b"not a zip")
    out = _render(tmp_path, terms_file, {"a.md": "clean\n"})
    assert "### Files that could not be read" in out
    assert "broken.docx" in out


@pytest.mark.parametrize(
    "term, expected",
    [
        ("a|b", "`a\\|b`"),
        ("`code`", "`` `code` ``"),
        ("a`b", "``a`b``"),
    ],
)
def test_markdown_escapes_table_breaking_characters(tmp_path, terms_file, term, expected):
    # A .txt file, so markdown inline-code masking does not hide the backtick cases.
    terms = f"terms:\n  - term: {term!r}\n    replacement: fine\n    match: substring\n"
    out = _render(tmp_path, terms_file, {"a.txt": f"x {term} y\n"}, terms=terms)
    assert expected in out


def test_markdown_escapes_pipes_in_notes(tmp_path, terms_file):
    terms = "terms:\n  - term: utilize\n    replacement: use\n    note: 'a | b'\n"
    out = _render(tmp_path, terms_file, {"a.md": "utilize\n"}, terms=terms)
    assert "a \\| b" in out


def test_markdown_table_column_counts_are_consistent(tmp_path, terms_file):
    terms = "terms:\n  - term: utilize\n    replacement: use\n    note: Plain words.\n  - term: very\n    replacement: ''\n"
    out = _render(tmp_path, terms_file, {"a.md": "We utilize a very fast tool.\n"}, terms=terms)
    rows = [line for line in out.splitlines() if line.startswith("|")]
    widths = {line.count("|") for line in rows if "---" not in line}
    counts_table = 3  # File + count
    assert widths == {counts_table, 5}


def test_markdown_shows_the_example_with_the_note(tmp_path, terms_file):
    terms = (
        "terms:\n  - term: risk-free\n    replacement: ''\n    note: Say what the risk is.\n"
        "    example: Write that the token can lose its value.\n"
    )
    out = _render(tmp_path, terms_file, {"a.md": "risk-free\n"}, terms=terms)
    assert "Say what the risk is. Example: Write that the token can lose its value." in out
