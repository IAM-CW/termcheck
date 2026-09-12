from pathlib import Path

from termcheck.scanner import find_in_line, fix_text_file, iter_files, scan, scan_file
from termcheck.terms import Settings, load_terms

BASIC = "terms:\n  utilize: use\n  in order to: to\n  click here: the link text\n"


def _terms(terms_file, text=BASIC):
    return load_terms(terms_file(text))


def test_reports_file_line_term_and_replacement(tmp_path, terms_file):
    loaded = _terms(terms_file)
    doc = tmp_path / "doc.md"
    doc.write_text("Fine line.\nWe utilize the tool in order to ship.\n")
    violations, errors, count = scan(tmp_path, loaded.terms, loaded.settings)
    assert errors == [] and count == 1
    assert [(v.line, v.found, v.replacement) for v in violations] == [
        (2, "utilize", "use"),
        (2, "in order to", "to"),
    ]
    assert violations[0].path == doc
    assert violations[0].column == 4


def test_case_insensitive_with_case_preserved_on_fix(tmp_path, terms_file):
    loaded = _terms(terms_file)
    doc = tmp_path / "doc.txt"
    doc.write_text("Utilize it. UTILIZE it. utilize it.\n")
    violations, _, _ = scan(tmp_path, loaded.terms, loaded.settings)
    assert [v.replacement for v in violations] == ["Use", "USE", "use"]
    fix_text_file(doc, loaded.terms, loaded.settings)
    assert doc.read_text() == "Use it. USE it. use it.\n"


def test_case_sensitive_term_only_matches_exactly(tmp_path, terms_file):
    loaded = _terms(
        terms_file, "terms:\n  - term: Github\n    replacement: GitHub\n    case_sensitive: true\n"
    )
    (tmp_path / "doc.md").write_text("Github and github and GitHub\n")
    violations, _, _ = scan(tmp_path, loaded.terms, loaded.settings)
    assert [v.found for v in violations] == ["Github"]


def test_word_match_does_not_fire_inside_a_longer_word(tmp_path, terms_file):
    loaded = _terms(terms_file, "terms:\n  use: apply\n")
    (tmp_path / "doc.md").write_text("useful used user\nuse it\n")
    violations, _, _ = scan(tmp_path, loaded.terms, loaded.settings)
    assert [(v.line, v.found) for v in violations] == [(2, "use")]


def test_substring_match_fires_inside_words(tmp_path, terms_file):
    loaded = _terms(
        terms_file, "terms:\n  - term: util\n    replacement: use\n    match: substring\n"
    )
    (tmp_path / "doc.md").write_text("utility\n")
    violations, _, _ = scan(tmp_path, loaded.terms, loaded.settings)
    assert [v.found for v in violations] == ["util"]


def test_overlapping_terms_report_the_longest_once(terms_file):
    loaded = _terms(terms_file, "terms:\n  click: select\n  click here: the link text\n")
    hits = find_in_line("Please click here now.", loaded.terms)
    assert [(h[2], h[3].replacement) for h in hits] == [("click here", "the link text")]


def test_multi_word_term_tolerates_extra_spacing(terms_file):
    loaded = _terms(terms_file)
    hits = find_in_line("click   here", loaded.terms)
    assert [h[2] for h in hits] == ["click   here"]


def test_markdown_code_is_skipped_by_default(tmp_path, terms_file):
    loaded = _terms(terms_file)
    (tmp_path / "doc.md").write_text(
        "Call `utilize()` directly.\n"
        "```python\n"
        "utilize(x)\n"
        "```\n"
        "We utilize it.\n"
    )
    violations, _, _ = scan(tmp_path, loaded.terms, loaded.settings)
    assert [(v.line, v.found) for v in violations] == [(5, "utilize")]


def test_code_is_checked_when_skipping_is_off(tmp_path, terms_file):
    loaded = _terms(terms_file)
    settings = Settings(extensions=loaded.settings.extensions, skip_code_blocks=False)
    (tmp_path / "doc.md").write_text("```\nutilize\n```\n")
    violations, _, _ = scan(tmp_path, loaded.terms, settings)
    assert len(violations) == 1


def test_code_fences_are_not_special_in_txt(tmp_path, terms_file):
    loaded = _terms(terms_file)
    (tmp_path / "doc.txt").write_text("```\nutilize\n```\n")
    violations, _, _ = scan(tmp_path, loaded.terms, loaded.settings)
    assert len(violations) == 1


def test_scan_walks_subfolders_and_honours_excludes(tmp_path, terms_file):
    loaded = _terms(
        terms_file,
        "settings:\n  exclude: ['drafts/**']\nterms:\n  utilize: use\n",
    )
    (tmp_path / "drafts").mkdir()
    (tmp_path / "deep" / "deeper").mkdir(parents=True)
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "drafts" / "a.md").write_text("utilize\n")
    (tmp_path / "node_modules" / "b.md").write_text("utilize\n")
    (tmp_path / "deep" / "deeper" / "c.md").write_text("utilize\n")
    (tmp_path / "d.pdf").write_text("utilize\n")
    paths = [p.name for p in iter_files(tmp_path, loaded.settings)]
    assert paths == ["c.md"]


def test_fix_leaves_terms_without_a_replacement_alone(tmp_path, terms_file):
    loaded = _terms(
        terms_file,
        "terms:\n  utilize: use\n  - \n" if False else "terms:\n  utilize: use\n  very: ''\n",
    )
    doc = tmp_path / "doc.md"
    doc.write_text("We utilize a very fast tool.\n")
    fixed = fix_text_file(doc, loaded.terms, loaded.settings)
    assert fixed == 1
    assert doc.read_text() == "We use a very fast tool.\n"


def test_fix_preserves_line_endings_and_trailing_newline(tmp_path, terms_file):
    loaded = _terms(terms_file)
    doc = tmp_path / "doc.txt"
    doc.write_bytes(b"utilize it\r\nand utilize again")
    fix_text_file(doc, loaded.terms, loaded.settings)
    assert doc.read_bytes() == b"use it\r\nand use again"


def test_fix_does_not_touch_code(tmp_path, terms_file):
    loaded = _terms(terms_file)
    doc = tmp_path / "doc.md"
    doc.write_text("```\nutilize(x)\n```\nWe `utilize` and utilize.\n")
    fix_text_file(doc, loaded.terms, loaded.settings)
    assert doc.read_text() == "```\nutilize(x)\n```\nWe `utilize` and use.\n"


def test_fix_is_idempotent(tmp_path, terms_file):
    loaded = _terms(terms_file)
    doc = tmp_path / "doc.md"
    doc.write_text("We utilize it in order to ship.\n")
    first = fix_text_file(doc, loaded.terms, loaded.settings)
    after = doc.read_text()
    second = fix_text_file(doc, loaded.terms, loaded.settings)
    assert (first, second) == (2, 0)
    assert doc.read_text() == after == "We use it to ship.\n"


def test_scan_single_file_target(tmp_path, terms_file):
    loaded = _terms(terms_file)
    doc = tmp_path / "doc.md"
    doc.write_text("utilize\n")
    assert list(iter_files(doc, loaded.settings)) == [doc]


def test_unreadable_file_is_an_error_not_a_crash(tmp_path, terms_file):
    loaded = _terms(terms_file)
    bad = tmp_path / "broken.docx"
    bad.write_text("not a zip file")
    violations, error = scan_file(bad, loaded.terms, loaded.settings)
    assert violations == []
    assert "not a readable .docx" in error.message


def test_build_output_folders_are_skipped(tmp_path, terms_file):
    loaded = _terms(terms_file)
    for folder in ("src/pkg.egg-info", ".pytest_cache", "node_modules/pkg", "build"):
        (tmp_path / folder).mkdir(parents=True)
        (tmp_path / folder / "notes.txt").write_text("utilize\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "keep.md").write_text("utilize\n")
    assert [p.name for p in iter_files(tmp_path, loaded.settings)] == ["keep.md"]


def test_exclude_dirs_accepts_globs(tmp_path, terms_file):
    loaded = _terms(
        terms_file, "settings:\n  exclude_dirs: ['draft-*']\nterms:\n  utilize: use\n"
    )
    (tmp_path / "draft-v2").mkdir()
    (tmp_path / "draft-v2" / "a.md").write_text("utilize\n")
    (tmp_path / "final").mkdir()
    (tmp_path / "final" / "b.md").write_text("utilize\n")
    assert [p.name for p in iter_files(tmp_path, loaded.settings)] == ["b.md"]
