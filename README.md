# termcheck

Three documents about the same company named two different custody providers. Vesting terms that had changed months earlier still showed up in their old form in material going to investors.

Nobody caught either one, because catching them meant one person reading every file while holding the approved wording in her head. That works until she is busy, and it leaves no record of what the approved wording was.

termcheck keeps the approved wording in one file, `terms.yml`. Each retired word sits next to the word that replaced it. termcheck finds every place an old word survived and tells you what to use instead.

The same idea works for regulated writing. termcheck ships rule packs for MiCA and the EU AI Act. They flag the wording those rules warn against, such as promises about a token's future value or claims that an AI system is free of bias, and they list the statements a document is required to carry when one is missing. Each rule names the article it comes from and links to it.

## Try it on your phone

**[Open termcheck](https://iam-cw.github.io/termcheck/)**

1. Under **Rules to check against**, tap the packs you want. House style is on to start with, and your picks are remembered on your phone.
2. Tap **Try a sample** to see what those packs catch, or paste your own text into the box.
3. Tap **Check my text**. Each catch is marked, the approved word sits right next to it, and any required statement your text is missing is listed with wording you can copy.
4. Tap **Swap the words for me**, then **Copy fixed text**, and paste the clean version wherever you need it.

A link can open the page with packs already picked. For example, [this one checks a MiCA white paper](https://iam-cw.github.io/termcheck/?packs=mica-white-paper) and [this one checks a chatbot against the EU AI Act](https://iam-cw.github.io/termcheck/?packs=eu-ai-act,eu-ai-act-ai-notice).

You can also tap **Open a file** to check a `.txt`, `.md` or Word (`.docx`) file, and add your own words for that visit under **Add your own words**. Everything runs on your phone, and nothing you paste or open is sent anywhere.

The page reads the same files as the command line below, so when you change a list on GitHub, the page and every check pick up the change.

## Rule packs

| Pack | File | What it checks |
| --- | --- | --- |
| House style | `terms.yml` | A sample house style: plain words, and no claims nobody can stand behind |
| MiCA white paper | `packs/mica-white-paper.yml` | The statements Article 6 requires in a crypto-asset white paper, plus MiCA wording |
| MiCA marketing | `packs/mica-marketing.yml` | The statements Article 7 requires in a marketing communication, plus MiCA wording |
| MiCA wording | `packs/mica-wording.yml` | MiCA's defined terms, and claims about future value, approval and interest |
| EU AI Act wording | `packs/eu-ai-act.yml` | The Act's defined terms, and claims about bias, accuracy and approval it does not support |
| EU AI Act notices | `packs/eu-ai-act-ai-notice.yml` | The Article 50 notice that people are talking to an AI system, and the label on deep fakes |

termcheck checks wording. It is not legal advice, and passing it does not make a document compliant. It cannot tell whether a statement is true, whether your token or system is in scope, or whether the rest of a document meets the rules. Use it to catch the wording problems early, then have the document reviewed.

To add a pack, write a file in `packs/` and add it to `packs/index.yml`, which sets the order the page shows them in.

## On the command line

The command-line version scans whole folders. It reports the file and the line for each catch and exits 1 when it finds anything, so a pull request that brings back a retired word fails before a reviewer has to notice it. It reads `.md`, `.txt`, and `.docx`.

```
$ termcheck docs/
docs/guide.md
  line 3  utilize -> use
  line 3  in order to -> to
  line 5  Github -> GitHub

docs/report.docx
  paragraph 2  going forward -> from now on

4 violations in 2 of 7 files scanned.
```

## Status

termcheck is early. The tests pass and the pull request check runs, but it has been used on a small set of documents by one person, so the rough edges have not all been found yet. If you point it at a real documentation set and something breaks or the output reads oddly, open an issue. Contributions are welcome, especially term rules that need more than a straight swap.

## Install

Requires Python 3.10 or later.

```bash
pip install .
```

For development, with the test suite:

```bash
pip install -e ".[dev]"
pytest
node --test tests/web/engine.test.cjs
```

The pytest suite also runs the page's checker side by side with the Python one, when Node is installed, to make sure both find the same words.

You can also run it without installing:

```bash
PYTHONPATH=src python3 -m termcheck docs/
```

## Use

```bash
termcheck                    # scan the current folder
termcheck docs/              # scan a folder
termcheck docs/guide.md      # scan one file
termcheck --fix docs/        # apply replacements in .md and .txt
termcheck --terms style.yml docs/
termcheck --terms terms.yml --terms packs/mica-white-paper.yml whitepaper.docx
```

Repeat `--terms` to check against several lists at once. A term or statement that appears in more than one list is checked once, and the first list's settings are used.

termcheck looks for `terms.yml` in the folder you point it at, then walks up
through the parent folders until it hits one containing `.git`. It also accepts
`terms.yaml`, `.termcheck.yml`, and `.termcheck.yaml`. Use `--terms` to name a
file anywhere else.

### Options

| Flag | What it does |
| --- | --- |
| `--fix` | Rewrite `.md` and `.txt` files with the approved replacements |
| `-t`, `--terms PATH` | Use this terms file instead of searching for one. Repeatable |
| `-f`, `--format text\|markdown\|json\|github` | Output format, default `text` |
| `-s`, `--summary PATH` | Append a markdown report to this file, whatever `--format` is set to |
| `-e`, `--ext EXT` | Only scan this extension. Repeatable |
| `-x`, `--exclude GLOB` | Skip paths matching this glob. Repeatable |
| `--include-code` | Also check code blocks and inline code in markdown |
| `--quiet` | Print nothing and rely on the exit code |
| `-V`, `--version` | Print the version |

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | No violations |
| 1 | Violations found, or a required statement is missing |
| 2 | Bad terms file, missing path, or a file that could not be read |

CI should treat 1 as a style failure and 2 as a broken setup.

## Adding a new term

Open `terms.yml` and add a line under `terms:`. The left side is the banned
term. The right side is what should replace it.

```yaml
terms:
  utilize: use
  in order to: to
  touch base: talk
```

That is the whole format for most entries. Matching is case-insensitive and
respects word boundaries, so `use` does not fire inside `useful`, and `Utilize`
at the start of a sentence is caught and fixed to `Use`.

Commit the change and every writer and CI run picks it up on the next scan.

### Terms that need more than a swap

Use the longer form when an entry needs options or an explanation:

```yaml
terms:
  click here:
    replacement: ""
    note: "Name the destination so the link reads on its own."

  Github:
    replacement: GitHub
    case_sensitive: true

  '\be[- ]mail\b':
    replacement: email
    match: regex
    note: "One word, no hyphen."
```

| Key | Default | What it does |
| --- | --- | --- |
| `replacement` | `""` | The approved wording. Leave it empty to flag the term without proposing a fix |
| `match` | `word` | `word` matches whole words, `substring` matches anywhere, `regex` treats the term as a regular expression |
| `case_sensitive` | `false` | Only match the exact casing you wrote |
| `preserve_case` | `true` | Carry the casing of the text found over to the replacement, so `UTILIZE` becomes `USE` |
| `note` | none | A line of guidance printed under the violation |
| `example` | none | A sentence before and after the fix, shown under the note. Most useful when `replacement` is empty and the writer has to rebuild the sentence |
| `source` | none | Where the rule comes from, such as `MiCA Article 6(4)`. Shown with the catch |
| `link` | none | A web address for the source. The page links the source to it |
| `label` | the term | How the page shows a regex term in its rule list, so people see `crypto` and not the pattern |

An empty `replacement` means the term is reported but never rewritten, even with
`--fix`. Use it for anything that needs a writer's judgment.

A list is also accepted if you prefer it, or need the same term twice with
different options:

```yaml
terms:
  - term: click here
    replacement: ""
    note: "Name the destination."
  - term: utilize
    replacement: use
```

### Defaults for every term

`defaults:` sets the starting value for the per-term options. Any term can
override it.

```yaml
defaults:
  case_sensitive: true

terms:
  Github: GitHub
```

### Statements a document must carry

`required:` lists wording that has to appear somewhere in the text. A file that is missing one fails the check, and the report names the statement, its source and the suggested wording.

```yaml
required:
  - name: AI interaction notice
    text: "You are interacting with an AI system."
    pattern: '(?:interacting|chatting|talking)\s+(?:with|to)\s+(?:an?\s+)?AI\b'
    source: EU AI Act Article 50(1)
    link: https://ai-act-service-desk.ec.europa.eu/en/ai-act/article-50
  - name: Deep fake label
    text: "This content has been artificially generated or manipulated."
    when: '\bdeep ?fakes?\b'
    pattern: 'artificially\s+generated|AI[- ]generated'
```

| Key | What it does |
| --- | --- |
| `name` | What the statement is called in the report. Required |
| `text` | The suggested wording. Without a `pattern`, this exact wording is what the check looks for, with any spacing |
| `pattern` | A regular expression that any acceptable wording matches, so a writer can phrase it their own way |
| `when` | A regular expression. The statement is only required when the text matches it |
| `note`, `source`, `link` | Guidance and the rule it comes from, as for terms |

### Packs that build on each other

`include:` pulls in the terms and statements of other files, named relative to this one. A term the file defines itself replaces the same term from an included file. `pack:` gives the file a name and a one-line description for the page.

```yaml
pack:
  name: MiCA marketing
  description: The statements Article 7 requires in a crypto-asset marketing communication.

include: mica-wording.yml

defaults:
  source: MiCA
  link: https://eur-lex.europa.eu/eli/reg/2023/1114/oj
```

A `source` or `link` under `defaults:` applies to every term in the file that does not set its own.

### Settings

`settings:` controls what gets scanned. The CLI flags override it.

```yaml
settings:
  extensions: [.md, .txt, .docx]
  exclude:
    - "CHANGELOG.md"
    - "vendor/**"
  exclude_dirs: [.git, node_modules, build]
  skip_code_blocks: true
```

| Key | Default | What it does |
| --- | --- | --- |
| `extensions` | `.md`, `.txt`, `.docx` | File types to scan |
| `exclude` | none | Glob patterns, matched against the path relative to the scan root and against the bare filename |
| `exclude_dirs` | `.git`, `node_modules`, `venv`, `__pycache__`, `dist`, `build`, `.pytest_cache`, `*.egg-info`, and similar | Folder names skipped anywhere in the tree. Globs are allowed, so build output never shows up as violations |
| `skip_code_blocks` | `true` | Ignore fenced blocks and `inline code` in markdown |

## What `--fix` changes

`--fix` rewrites `.md` and `.txt` files in place, then rescans and reports
whatever is left. Line endings and the final newline are preserved, including
CRLF. Casing is carried over, so `Utilize the form` becomes `Use the form`.

Three things are never rewritten:

`.docx` files are reported only. Rewriting Word XML in place risks losing
formatting, comments, and tracked changes, so termcheck leaves those edits to
you.

Terms with an empty `replacement` are reported only, since there is no approved
wording to insert.

Code in markdown is left alone unless you pass `--include-code`.

Run `--fix` on a clean working tree and read the diff before committing. The
tool does not know when a replacement reads badly in context.

## Word files

termcheck reads `word/document.xml` directly, with no third-party dependency.
Word splits a sentence across many runs whenever formatting changes, so the text
of each paragraph is joined before matching. A term broken across runs is still
caught.

Locations in `.docx` output are paragraph numbers, counted from the start of the
document and including paragraphs inside tables. Headers, footers, footnotes,
and comments are not scanned.

## Markdown reports

`--format markdown` prints a report grouped by file: a table of counts, then one
table per file listing every violation in it.

```bash
termcheck --format markdown docs/ > report.md
```

````markdown
## termcheck

10 violations in 3 of 3 files scanned.

| File | Violations |
| --- | ---: |
| `guide.md` | 6 |
| `notes.txt` | 1 |
| `report.docx` | 3 |

### guide.md

| Line | Found | Use instead | Note |
| ---: | --- | --- | --- |
| 3 | `utilize` | `use` |  |
| 3 | `in order to` | `to` |  |
| 4 | `Github` | `GitHub` |  |
| 4 | `e-mail` | `email` | One word, no hyphen. |

### notes.txt

| Line | Found | Use instead | Note |
| ---: | --- | --- | --- |
| 2 | `very` | _no replacement_ | Cut the intensifier or pick a stronger word. |
````

Word files get a `Paragraph` column instead of `Line`. The Note column appears
only when a term in that file carries one. Terms with no approved replacement
are marked `_no replacement_`, since `--fix` will not touch them.

`--summary PATH` writes that same report to a file while `--format` keeps
controlling what goes to the console, so one run can annotate a build log and
file a report at once. It appends rather than overwrites, which is what
`$GITHUB_STEP_SUMMARY` expects, and it still writes under `--quiet`.

```bash
termcheck --format github --summary "$GITHUB_STEP_SUMMARY" docs/
```

## Running in CI

```yaml
name: termcheck

on:
  pull_request:

permissions:
  contents: read

jobs:
  terminology:
    name: Check terminology
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.12"
      - run: pip install .
      - name: Check terminology
        run: >
          termcheck
          --format github
          --summary "$GITHUB_STEP_SUMMARY"
          docs/
```

This repo ships that workflow at `.github/workflows/termcheck.yml`, where it
runs on every pull request. A violation fails the job. Teams that want the check
advisory for a while can add `continue-on-error: true` to the step.

A missing statement shows up as its own annotation and in its own table in the summary, and `--format json` lists it under `missing`.

Each violation shows up twice: `--format github` prints annotations that attach
to the line in the pull request diff, and `--summary` files the markdown report
under the run's job summary. Use `--format json` to feed the results into
another tool:

```json
{
  "files_scanned": 7,
  "violation_count": 1,
  "violations": [
    {
      "file": "docs/guide.md",
      "line": 3,
      "column": 4,
      "unit": "line",
      "found": "utilize",
      "term": "utilize",
      "replacement": "use",
      "note": "",
      "fixable": true,
      "context": "We utilize the portal."
    }
  ],
  "errors": []
}
```

As a pre-commit hook:

```yaml
repos:
  - repo: local
    hooks:
      - id: termcheck
        name: termcheck
        entry: termcheck
        language: system
        files: '\.(md|txt|docx)$'
```

## Layout

```
src/termcheck/terms.py     reads terms.yml and compiles each term
src/termcheck/scanner.py   walks folders, matches lines, applies fixes
src/termcheck/docx.py      pulls paragraph text out of Word files
src/termcheck/report.py    text, markdown, JSON, and GitHub Actions output
src/termcheck/cli.py       argument parsing and exit codes
index.html                 the phone page, served with GitHub Pages
web/engine.js              the page's checker, with the same matching rules
web/app.js                 the page's buttons, pack picker and results
web/style.css, web/fonts/  the page's look, with Bricolage Grotesque (SIL Open Font License)
terms.yml                  the example house style
packs/                     the MiCA and EU AI Act rule packs, and the page's list of packs
docs/                      prose the pull request check scans
tests/                     pytest suite, and tests/web for the page
.github/workflows/         termcheck on every pull request, tests on every push
```

## License

MIT
