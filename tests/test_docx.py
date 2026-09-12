import pytest

from termcheck.docx import DocxError, read_paragraphs
from termcheck.scanner import scan
from termcheck.terms import load_terms

BASIC = "terms:\n  utilize: use\n  click here: the link text\n"


def test_reads_paragraphs_in_order(make_docx):
    path = make_docx("doc.docx", ["First para.", "Second para."])
    assert [p.text for p in read_paragraphs(path)] == ["First para.", "Second para."]


def test_empty_paragraphs_are_skipped_but_numbering_is_kept(make_docx):
    path = make_docx("doc.docx", ["Heading", "", "   ", "We utilize it."])
    paragraphs = read_paragraphs(path)
    assert [(p.number, p.text) for p in paragraphs] == [(1, "Heading"), (4, "We utilize it.")]


def test_term_split_across_runs_is_found(make_docx, tmp_path, terms_file):
    loaded = load_terms(terms_file(BASIC))
    make_docx("doc.docx", [["Please cli", "ck ", "here to sign up."]])
    violations, errors, _ = scan(tmp_path, loaded.terms, loaded.settings)
    assert errors == []
    assert [(v.line, v.found, v.replacement) for v in violations] == [
        (1, "click here", "the link text")
    ]


def test_violations_report_the_paragraph_number(make_docx, tmp_path, terms_file):
    loaded = load_terms(terms_file(BASIC))
    make_docx("doc.docx", ["Clean.", "Clean too.", "We utilize this."])
    violations, _, _ = scan(tmp_path, loaded.terms, loaded.settings)
    assert [(v.line, v.fixable) for v in violations] == [(3, False)]


def test_bad_zip_raises(tmp_path):
    path = tmp_path / "broken.docx"
    path.write_text("plain text")
    with pytest.raises(DocxError):
        read_paragraphs(path)


def test_zip_without_document_xml_raises(tmp_path):
    import zipfile

    path = tmp_path / "odd.docx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("hello.txt", "hi")
    with pytest.raises(DocxError) as exc:
        read_paragraphs(path)
    assert "no word/document.xml" in str(exc.value)


def test_paragraphs_inside_tables_are_scanned(tmp_path):
    import zipfile

    from termcheck.docx import W

    ns = W[1:-1]
    document = (
        f'<w:document xmlns:w="{ns}"><w:body>'
        "<w:p><w:r><w:t>Intro.</w:t></w:r></w:p>"
        "<w:tbl><w:tr><w:tc>"
        "<w:p><w:r><w:t>We utilize the form.</w:t></w:r></w:p>"
        "</w:tc></w:tr></w:tbl>"
        "</w:body></w:document>"
    )
    path = tmp_path / "table.docx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)
    assert [p.text for p in read_paragraphs(path)] == ["Intro.", "We utilize the form."]


def test_tabs_and_breaks_become_whitespace(tmp_path):
    import zipfile

    from termcheck.docx import W

    ns = W[1:-1]
    document = (
        f'<w:document xmlns:w="{ns}"><w:body><w:p>'
        "<w:r><w:t>click</w:t><w:br/><w:t>here</w:t></w:r>"
        "</w:p></w:body></w:document>"
    )
    path = tmp_path / "break.docx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", document)
    assert read_paragraphs(path)[0].text == "click here"
