"""The phone page (web/engine.js) must find exactly what the command line finds."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from termcheck.scanner import fix_text_file, scan_text_file
from termcheck.terms import load_terms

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
        [NODE, str(ROOT / "tests" / "web" / "crosscheck.cjs"), str(SHIPPED), str(doc)],
        capture_output=True,
        text=True,
        check=True,
    )
    page = json.loads(result.stdout)
    assert page["problems"] == []
    assert page["catches"] == expected

    fix_text_file(doc, loaded.terms, loaded.settings)
    assert page["fixed"] == doc.read_bytes().decode("utf-8")
