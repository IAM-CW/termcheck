import pytest

from termcheck.terms import ConfigError, load_terms


def test_simple_mapping_without_terms_key(terms_file):
    path = terms_file("utilize: use\nleverage: use\n")
    loaded = load_terms(path)
    assert {t.term for t in loaded.terms} == {"utilize", "leverage"}
    assert all(t.match == "word" for t in loaded.terms)


def test_terms_key_and_settings(terms_file):
    path = terms_file(
        "settings:\n"
        "  extensions: [md, txt]\n"
        "  exclude: ['drafts/**']\n"
        "terms:\n"
        "  utilize: use\n"
    )
    loaded = load_terms(path)
    assert loaded.settings.extensions == (".md", ".txt")
    assert loaded.settings.exclude == ("drafts/**",)


def test_list_form_with_options(terms_file):
    path = terms_file(
        "terms:\n"
        "  - term: click here\n"
        "    replacement: the link text\n"
        "    note: Name the destination.\n"
        "  - term: Github\n"
        "    replacement: GitHub\n"
        "    case_sensitive: true\n"
    )
    terms = {t.term: t for t in load_terms(path).terms}
    assert terms["click here"].note == "Name the destination."
    assert terms["Github"].case_sensitive is True


def test_longest_term_first(terms_file):
    path = terms_file("terms:\n  click: select\n  click here: the link text\n")
    assert load_terms(path).terms[0].term == "click here"


def test_terms_sort_is_stable_for_equal_lengths(terms_file):
    path = terms_file("terms:\n  aaa: x\n  bbb: y\n  cc: z\n")
    terms = [t.term for t in load_terms(path).terms]
    assert terms.index("aaa") < terms.index("bbb")


@pytest.mark.parametrize(
    "text, message",
    [
        ("", "empty"),
        ("- just\n- a list\n", "mapping at the top level"),
        ("terms:\n  utilize: use\n  Utilize: use\n", "duplicate"),
        ("terms:\n  - replacement: use\n", "missing a 'term' key"),
        ("terms:\n  - term: x\n    match: fuzzy\n", "expected one of"),
        ("terms:\n  - term: '('\n    match: regex\n", "invalid regex"),
        ("terms: 12\n", "must be a mapping"),
        ("settings: nope\nterms:\n  a: b\n", "'settings' must be a mapping"),
    ],
)
def test_bad_config_is_reported(terms_file, text, message):
    with pytest.raises(ConfigError) as exc:
        load_terms(terms_file(text))
    assert message in str(exc.value)


def test_missing_file(tmp_path):
    with pytest.raises(ConfigError) as exc:
        load_terms(tmp_path / "nope.yml")
    assert "no terms file" in str(exc.value)


def test_defaults_apply_to_every_term(terms_file):
    path = terms_file("defaults:\n  case_sensitive: true\nterms:\n  Github: GitHub\n")
    assert load_terms(path).terms[0].case_sensitive is True
