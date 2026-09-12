import json

import pytest

from termcheck.cli import EXIT_ERROR, EXIT_OK, EXIT_VIOLATIONS, main

BASIC = "terms:\n  utilize: use\n  in order to: to\n"


@pytest.fixture
def project(tmp_path, terms_file):
    terms_file(BASIC)
    return tmp_path


def run(args, capsys):
    code = main([str(a) for a in args])
    return code, capsys.readouterr()


def test_clean_folder_exits_zero(project, capsys):
    (project / "doc.md").write_text("All good here.\n")
    code, out = run([project], capsys)
    assert code == EXIT_OK
    assert "No banned terms found" in out.out


def test_violations_exit_one_for_ci(project, capsys):
    (project / "doc.md").write_text("We utilize it.\n")
    code, out = run([project], capsys)
    assert code == EXIT_VIOLATIONS
    assert "doc.md" in out.out
    assert "line 1" in out.out
    assert "utilize" in out.out and "use" in out.out


def test_text_output_names_paragraphs_for_docx(project, make_docx, capsys):
    make_docx("doc.docx", ["We utilize it."])
    code, out = run([project], capsys)
    assert code == EXIT_VIOLATIONS
    assert "paragraph 1" in out.out


def test_fix_rewrites_markdown_and_text(project, capsys):
    md = project / "doc.md"
    txt = project / "notes.txt"
    md.write_text("We utilize it in order to ship.\n")
    txt.write_text("Utilize this.\n")
    code, out = run(["--fix", project], capsys)
    assert code == EXIT_OK
    assert md.read_text() == "We use it to ship.\n"
    assert txt.read_text() == "Use this.\n"
    assert "Fixed 3 violations" in out.out


def test_fix_reports_docx_as_unfixable(project, make_docx, capsys):
    make_docx("doc.docx", ["We utilize it."])
    code, out = run(["--fix", project], capsys)
    assert code == EXIT_VIOLATIONS
    assert "does not rewrite .docx" in out.out


def test_json_output(project, capsys):
    (project / "doc.md").write_text("We utilize it.\n")
    code, out = run(["--format", "json", project], capsys)
    payload = json.loads(out.out)
    assert code == EXIT_VIOLATIONS
    assert payload["violation_count"] == 1
    entry = payload["violations"][0]
    assert entry["file"] == "doc.md"
    assert (entry["line"], entry["found"], entry["replacement"]) == (1, "utilize", "use")
    assert entry["unit"] == "line" and entry["fixable"] is True


def test_github_annotations(project, capsys):
    (project / "doc.md").write_text("We utilize it.\n")
    _code, out = run(["--format", "github", project], capsys)
    assert out.out.startswith("::error file=doc.md,line=1,col=4::")


def test_quiet_prints_nothing(project, capsys):
    (project / "doc.md").write_text("We utilize it.\n")
    code, out = run(["--quiet", project], capsys)
    assert code == EXIT_VIOLATIONS
    assert out.out == ""


def test_missing_terms_file_exits_two(tmp_path, capsys):
    (tmp_path / "doc.md").write_text("hello\n")
    code, out = run([tmp_path], capsys)
    assert code == EXIT_ERROR
    assert "no terms.yml found" in out.err


def test_broken_terms_file_exits_two(tmp_path, terms_file, capsys):
    terms_file("terms: [oops\n")
    code, out = run([tmp_path], capsys)
    assert code == EXIT_ERROR
    assert "not valid YAML" in out.err


def test_missing_path_exits_two(tmp_path, capsys):
    code, out = run([tmp_path / "nowhere"], capsys)
    assert code == EXIT_ERROR
    assert "no such file or folder" in out.err


def test_unreadable_docx_exits_two(project, capsys):
    (project / "broken.docx").write_text("not a zip")
    code, out = run([project], capsys)
    assert code == EXIT_ERROR
    assert "error:" in out.out


def test_explicit_terms_path(tmp_path, capsys):
    rules = tmp_path / "house-style.yml"
    rules.write_text(BASIC)
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "doc.md").write_text("We utilize it.\n")
    code, _out = run(["--terms", rules, docs], capsys)
    assert code == EXIT_VIOLATIONS


def test_terms_file_found_in_a_parent_folder(project, capsys):
    nested = project / "docs" / "guides"
    nested.mkdir(parents=True)
    (nested / "doc.md").write_text("We utilize it.\n")
    code, _out = run([nested], capsys)
    assert code == EXIT_VIOLATIONS


def test_exclude_and_ext_flags(project, capsys):
    (project / "skip.md").write_text("We utilize it.\n")
    (project / "keep.txt").write_text("We utilize it.\n")
    code, out = run(["--exclude", "skip.md", "--ext", "md", project], capsys)
    assert code == EXIT_OK
    assert "0 files" in out.out or "No banned terms" in out.out


def test_include_code_flag(project, capsys):
    (project / "doc.md").write_text("```\nutilize\n```\n")
    assert run([project], capsys)[0] == EXIT_OK
    assert run(["--include-code", project], capsys)[0] == EXIT_VIOLATIONS


def test_scanning_a_single_file(project, capsys):
    doc = project / "doc.md"
    doc.write_text("We utilize it.\n")
    code, out = run([doc], capsys)
    assert code == EXIT_VIOLATIONS
    assert "doc.md" in out.out


def test_relative_path_still_finds_terms_in_a_parent(project, monkeypatch, capsys):
    nested = project / "docs"
    nested.mkdir()
    (nested / "doc.md").write_text("We utilize it.\n")
    monkeypatch.chdir(nested)
    code, out = run(["."], capsys)
    assert code == EXIT_VIOLATIONS
    assert "utilize" in out.out


def test_terms_search_stops_at_the_repo_root(tmp_path, capsys):
    (tmp_path / "terms.yml").write_text(BASIC)
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "doc.md").write_text("We utilize it.\n")
    code, out = run([repo], capsys)
    assert code == EXIT_ERROR
    assert "no terms.yml found" in out.err


def test_github_output_does_not_repeat_the_note(tmp_path, terms_file, capsys):
    terms_file("terms:\n  - term: very\n    replacement: ''\n    note: Cut it.\n")
    (tmp_path / "doc.md").write_text("It is very fast.\n")
    _code, out = run(["--format", "github", tmp_path], capsys)
    assert out.out.count("Cut it.") == 1


def test_broken_pipe_does_not_traceback(project, capsys, monkeypatch):
    (project / "doc.md").write_text("We utilize it.\n")

    class ClosedPipe:
        def write(self, _text):
            raise BrokenPipeError()

        def flush(self):
            raise BrokenPipeError()

    monkeypatch.setattr("termcheck.cli.sys.stdout", ClosedPipe())
    monkeypatch.setattr("termcheck.cli._silence_broken_pipe", lambda: None)
    assert main([str(project)]) == EXIT_VIOLATIONS


def test_markdown_format_goes_to_stdout(project, capsys):
    (project / "doc.md").write_text("We utilize it.\n")
    code, out = run(["--format", "markdown", project], capsys)
    assert code == EXIT_VIOLATIONS
    assert out.out.startswith("## termcheck\n")
    assert "| `doc.md` | 1 |" in out.out
    assert "| 1 | `utilize` | `use` |" in out.out


def test_summary_writes_a_markdown_file(project, capsys):
    (project / "doc.md").write_text("We utilize it.\n")
    summary = project / "summary.md"
    code, _out = run(["--summary", summary, project], capsys)
    assert code == EXIT_VIOLATIONS
    assert "| `doc.md` | 1 |" in summary.read_text()


def test_summary_is_independent_of_the_stdout_format(project, capsys):
    (project / "doc.md").write_text("We utilize it.\n")
    summary = project / "summary.md"
    _code, out = run(["--format", "github", "--summary", summary, project], capsys)
    assert out.out.startswith("::error ")
    assert summary.read_text().startswith("## termcheck\n")


def test_summary_is_written_even_when_quiet(project, capsys):
    (project / "doc.md").write_text("We utilize it.\n")
    summary = project / "summary.md"
    _code, out = run(["--quiet", "--summary", summary, project], capsys)
    assert out.out == ""
    assert "utilize" in summary.read_text()


def test_summary_appends_and_keeps_existing_content(project, capsys):
    (project / "doc.md").write_text("We utilize it.\n")
    summary = project / "summary.md"
    summary.write_text("# Job summary so far")
    run(["--summary", summary, project], capsys)
    run(["--summary", summary, project], capsys)
    text = summary.read_text()
    assert text.startswith("# Job summary so far\n\n## termcheck")
    assert text.count("## termcheck") == 2


def test_summary_records_a_clean_run(project, capsys):
    (project / "doc.md").write_text("All clear.\n")
    summary = project / "summary.md"
    code, _out = run(["--summary", summary, project], capsys)
    assert code == EXIT_OK
    assert "No banned terms found" in summary.read_text()


def test_summary_after_fix_reports_what_changed(project, capsys):
    (project / "doc.md").write_text("We utilize it.\n")
    summary = project / "summary.md"
    code, _out = run(["--fix", "--summary", summary, project], capsys)
    assert code == EXIT_OK
    assert "Fixed 1 violation." in summary.read_text()


def test_unwritable_summary_exits_two(project, capsys):
    (project / "doc.md").write_text("We utilize it.\n")
    code, out = run(["--summary", project / "missing" / "s.md", project], capsys)
    assert code == EXIT_ERROR
    assert "cannot write" in out.err
