"""The rule packs in packs/ are what people rely on for compliance wording, so each one is tested."""

from pathlib import Path

import pytest
import yaml

from termcheck.cli import EXIT_OK, EXIT_VIOLATIONS, main
from termcheck.scanner import find_missing, scan_text_file
from termcheck.terms import Settings, load_terms, merge_term_files

ROOT = Path(__file__).resolve().parents[1]
INDEX = yaml.safe_load((ROOT / "packs" / "index.yml").read_text())["packs"]
PACK_FILES = [ROOT / entry["file"] for entry in INDEX]


@pytest.mark.parametrize("path", PACK_FILES, ids=[e["id"] for e in INDEX])
def test_every_pack_loads_and_has_a_name(path):
    loaded = load_terms(path)
    assert loaded.terms or loaded.requirements
    meta = yaml.safe_load(path.read_text())["pack"]
    assert meta["name"] and meta["description"]


@pytest.mark.parametrize("path", PACK_FILES, ids=[e["id"] for e in INDEX])
def test_every_term_and_statement_cites_a_source(path):
    loaded = load_terms(path)
    if path.name == "terms.yml":
        return  # The house style is a sample, not law.
    for term in loaded.terms:
        assert term.source, f"{term.term} has no source"
    for requirement in loaded.requirements:
        assert requirement.source, f"{requirement.name} has no source"


@pytest.mark.parametrize("path", PACK_FILES, ids=[e["id"] for e in INDEX])
def test_suggested_wording_meets_its_own_check(path):
    """Pasting the wording a pack suggests must clear that pack's check."""
    for requirement in load_terms(path).requirements:
        assert requirement.is_met_by(requirement.text), requirement.name


def _write(tmp_path, text, name="doc.md"):
    doc = tmp_path / name
    doc.write_text(text)
    return doc


def _found(path, doc):
    loaded = load_terms(path)
    return [v.found for v in scan_text_file(doc, loaded.terms, Settings())]


def test_mica_wording_catches_value_claims_and_terms(tmp_path):
    doc = _write(
        tmp_path,
        "Our cryptocurrency offers guaranteed returns and is risk-free.\n"
        "The price will rise, and holders earn 8% interest. Read the whitepaper.\n"
        "This stablecoin is MiCA-approved.\n",
    )
    found = _found(ROOT / "packs" / "mica-wording.yml", doc)
    for expected in (
        "cryptocurrency",
        "guaranteed returns",
        "risk-free",
        "price will rise",
        "earn 8% interest",
        "whitepaper",
        "stablecoin",
        "MiCA-approved",
    ):
        assert expected in found


def test_mica_wording_leaves_correct_wording_alone(tmp_path):
    doc = _write(
        tmp_path,
        "The crypto-asset may lose its value in part or in full.\n"
        "This crypto-asset white paper describes an e-money token.\n",
    )
    assert _found(ROOT / "packs" / "mica-wording.yml", doc) == []


def test_house_style_does_not_fight_mica_terms(tmp_path):
    doc = _write(tmp_path, "A crypto-asset and crypto assets, but not crypto.\n")
    assert _found(ROOT / "terms.yml", doc) == ["crypto"]


def test_white_paper_reports_each_missing_statement(tmp_path):
    doc = _write(tmp_path, "The crypto-asset may lose its value in part or in full.\n")
    loaded = load_terms(ROOT / "packs" / "mica-white-paper.yml")
    names = [m.requirement.name for m in find_missing(doc, loaded.requirements)]
    assert "Loss of value warning" not in names
    assert "Not-approved statement" in names
    assert "Deposit guarantee warning" in names
    # The utility token warning only applies to utility tokens.
    assert "Utility token warning" not in names


def test_utility_token_warning_applies_when_a_utility_token_is_offered(tmp_path):
    doc = _write(tmp_path, "This utility token gives access to the platform.\n")
    loaded = load_terms(ROOT / "packs" / "mica-white-paper.yml")
    names = [m.requirement.name for m in find_missing(doc, loaded.requirements)]
    assert "Utility token warning" in names


def test_a_complete_white_paper_passes(tmp_path):
    loaded = load_terms(ROOT / "packs" / "mica-white-paper.yml")
    text = "\n\n".join(r.text for r in loaded.requirements) + "\n"
    doc = _write(tmp_path, text)
    pack = str(ROOT / "packs" / "mica-white-paper.yml")
    assert main(["--quiet", "--terms", pack, str(doc)]) == EXIT_OK


def test_missing_statements_fail_the_check_and_are_reported(tmp_path, capsys):
    doc = _write(tmp_path, "Buy our token today.\n")
    pack = str(ROOT / "packs" / "mica-marketing.yml")
    code = main(["--terms", pack, str(doc)])
    out = capsys.readouterr().out
    assert code == EXIT_VIOLATIONS
    assert "Not-reviewed statement" in out
    assert "MiCA Article 7(1)(e)" in out
    assert "3 missing required statements" in out


def test_ai_act_wording(tmp_path):
    doc = _write(
        tmp_path,
        "Our deepfake filter is bias-free and AI Act certified.\n"
        "The foundation model keeps a human in the loop for AI users.\n",
    )
    found = _found(ROOT / "packs" / "eu-ai-act.yml", doc)
    for expected in ("deepfake", "bias-free", "AI Act certified", "foundation model", "human in the loop", "AI users"):
        assert expected in found


def test_ai_notice_accepts_plain_disclosures(tmp_path):
    loaded = load_terms(ROOT / "packs" / "eu-ai-act-ai-notice.yml")
    ok = _write(tmp_path, "Hi! You're chatting with an AI assistant called Ada.\n", "ok.md")
    assert find_missing(ok, loaded.requirements) == []
    bad = _write(tmp_path, "Hi! I'm Ada, how can I help?\n", "bad.md")
    assert [m.requirement.name for m in find_missing(bad, loaded.requirements)] == ["AI interaction notice"]


def test_terms_can_be_repeated_to_combine_packs(tmp_path, capsys):
    doc = _write(tmp_path, "We utilize a whitepaper.\n")
    code = main(["--terms", str(ROOT / "terms.yml"), "--terms", str(ROOT / "packs" / "mica-wording.yml"), str(doc)])
    out = capsys.readouterr().out
    assert code == EXIT_VIOLATIONS
    assert "utilize" in out and "whitepaper" in out


def test_merging_keeps_a_repeated_term_once():
    house = load_terms(ROOT / "packs" / "mica-wording.yml")
    merged = merge_term_files([house, load_terms(ROOT / "packs" / "mica-white-paper.yml")])
    assert len(merged.terms) == len(house.terms)


def test_json_report_lists_missing_statements(tmp_path, capsys):
    import json

    doc = _write(tmp_path, "Nothing here.\n")
    main(["--format", "json", "--terms", str(ROOT / "packs" / "eu-ai-act-ai-notice.yml"), str(doc)])
    payload = json.loads(capsys.readouterr().out)
    assert payload["missing_count"] == 1
    assert payload["missing"][0]["source"] == "EU AI Act Article 50(1) and 50(5)"
