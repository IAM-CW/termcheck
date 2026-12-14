"""The phone page (web/engine.js) must find exactly what the command line finds."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import yaml

from termcheck.scanner import find_missing, fix_text_file, scan_text_file
from termcheck.terms import load_terms, merge_term_files

ROOT = Path(__file__).resolve().parents[1]
SHIPPED = ROOT / "terms.yml"
NODE = shutil.which("node")

SAMPLES = [
    "We utilize a cutting edge wallet in order to keep your crypto safe.\n"
    "Going forward, our e-mail updates will be very short.\n"
    "Click here to touch base with the team on Github.\n",
    "UTILIZE it. Utilize it. utilize it. A useful tool.\n",
    "Run `utilize` now.\n```\nutilize\n```\nAt this point in time we circle back.\n",
    "No risk-free coin, and no guaranteed returns. Best in class synergy, e mail us.\r\n",
    "Nothing on the list here.",
]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.parametrize("text", SAMPLES)
def test_page_and_command_line_agree(tmp_path, text):
    doc = tmp_path / "doc.md"
    doc.write_bytes(text.encode("utf-8"))
    loaded = load_terms(SHIPPED)

    expected = [
        {
            "line": v.line,
            "column": v.column,
            "found": v.found,
            "replacement": v.replacement if v.fixable and v.term.replacement else "",
        }
        for v in scan_text_file(doc, loaded.terms, loaded.settings)
    ]

    result = subprocess.run(
        [NODE, str(ROOT / "tests" / "web" / "crosscheck.cjs"), str(doc), str(SHIPPED)],
        capture_output=True,
        text=True,
        check=True,
    )
    page = json.loads(result.stdout)
    assert page["problems"] == []
    assert page["catches"] == expected

    fix_text_file(doc, loaded.terms, loaded.settings)
    assert page["fixed"] == doc.read_bytes().decode("utf-8")


PACK_SAMPLES = [
    "Our cryptocurrency offers guaranteed returns and is risk-free.\n"
    "The price will rise, and holders earn 8% interest. Read the Whitepaper.\n"
    "This stablecoin is MiCA-approved. A utility token is coming.\n",
    "We utilize a deepfake filter that is bias-free and AI Act certified.\n"
    "The foundation model keeps a human in the loop for AI users.\n",
    "Hi! You're chatting with an AI assistant. This crypto-asset may lose its value in part or in full.\n",
]
PACK_COMBOS = [
    ["terms.yml", "packs/mica-white-paper.yml"],
    ["packs/mica-marketing.yml"],
    ["terms.yml", "packs/eu-ai-act.yml", "packs/eu-ai-act-ai-notice.yml"],
    [entry["file"] for entry in yaml.safe_load((ROOT / "packs" / "index.yml").read_text())["packs"]],
]


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.parametrize("combo", PACK_COMBOS, ids=lambda c: "+".join(Path(p).stem for p in c))
@pytest.mark.parametrize("text", PACK_SAMPLES)
def test_page_and_command_line_agree_on_packs(tmp_path, combo, text):
    doc = tmp_path / "doc.md"
    doc.write_bytes(text.encode("utf-8"))
    loaded = merge_term_files([load_terms(ROOT / p) for p in combo])

    expected = [
        {
            "line": v.line,
            "column": v.column,
            "found": v.found,
            "replacement": v.replacement if v.fixable and v.term.replacement else "",
        }
        for v in scan_text_file(doc, loaded.terms, loaded.settings)
    ]
    result = subprocess.run(
        [NODE, str(ROOT / "tests" / "web" / "crosscheck.cjs"), str(doc), *[str(ROOT / p) for p in combo]],
        capture_output=True,
        text=True,
        check=True,
    )
    page = json.loads(result.stdout)
    assert page["problems"] == []
    assert page["catches"] == expected
    assert page["missing"] == [m.requirement.name for m in find_missing(doc, loaded.requirements)]

    fix_text_file(doc, loaded.terms, loaded.settings)
    assert page["fixed"] == doc.read_bytes().decode("utf-8")
