"""The terms.yml shipped in this repo is the example everyone copies, so it is tested."""

from pathlib import Path

from termcheck.cli import EXIT_VIOLATIONS, main
from termcheck.terms import load_terms

SHIPPED = Path(__file__).resolve().parents[1] / "terms.yml"


def test_shipped_terms_file_parses():
    loaded = load_terms(SHIPPED)
    assert len(loaded.terms) > 5
    assert loaded.settings.extensions == (".md", ".txt", ".docx")


def test_shipped_terms_catch_what_they_claim_to(tmp_path, capsys):
    doc = tmp_path / "doc.md"
    doc.write_text(
        "We utilize the portal in order to file claims.\n"
        "Going forward, the Github repo wins. Send an e-mail.\n"
    )
    code = main(["--terms", str(SHIPPED), str(tmp_path)])
    out = capsys.readouterr().out
    assert code == EXIT_VIOLATIONS
    for expected in ("utilize", "in order to", "Going forward", "Github", "e-mail"):
        assert expected in out


def test_fixing_with_the_shipped_terms_leaves_judgement_calls_alone(tmp_path):
    doc = tmp_path / "doc.md"
    doc.write_text("We utilize a very fast tool. Click here.\n")
    main(["--fix", "--quiet", "--terms", str(SHIPPED), str(tmp_path)])
    assert doc.read_text() == "We use a very fast tool. Click here.\n"
