# House style

This folder holds the prose that ships to readers. Every pull request runs
termcheck against it, so a banned term fails the build before it reaches a
reader.

## What the check does

termcheck reads `terms.yml` at the root of the repo and scans every `.md`,
`.txt`, and `.docx` file. Each violation shows up twice: as an annotation on the
line in the pull request diff, and as a table in the job summary of the run.

## Fixing a failure

Run the same check on your machine:

```bash
pip install .
termcheck docs/
```

Most failures are a straight swap, so `--fix` handles them:

```bash
termcheck --fix docs/
git diff
```

Read the diff before you commit. The tool swaps words. It does not know when the
result reads badly in context.

Word files are reported, never rewritten, so those edits stay manual.

## Changing the rules

A term that no longer belongs, or one the team never agreed to, is a change to
`terms.yml` rather than a reason to skip the check. Add the term, its approved
replacement, and a note saying why. The README covers the format.
