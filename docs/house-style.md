# House style

This folder holds prose that reaches readers. Every pull request runs termcheck
against it, so a retired term fails the build before it reaches anyone outside
the team.

## Why the list exists

Wording drifts for ordinary reasons. A contract changes and the vendor name in
the whitepaper does not. A term gets revised in one document and survives in
four others. None of that is anyone's fault, and all of it is visible to the
people the material was written for.

`terms.yml` is the record of what the approved wording is. The check is what
makes the record binding.

## When the check fails

Run it on your own machine first.

```bash
pip install .
termcheck docs/
```

Most failures are a straight swap.

```bash
termcheck --fix docs/
git diff
```

Read the diff before you commit. The tool swaps words. It does not know when the
result reads badly in the sentence around it.

Some terms are reported and never rewritten. Those are the ones where the
approved wording is not a drop-in, so the sentence has to be rebuilt by hand.
Word files are reported and never rewritten either, which keeps formatting and
tracked changes intact.

## Changing the rules

A term that no longer belongs is a change to `terms.yml`, not a reason to skip
the check. Add the term, the wording that replaces it, and a note saying why it
changed. The note prints under the violation, so whoever hits the error months
later understands the decision instead of guessing at it.

Anything that comes out of a signed document or a compliance review goes into
the list the same day it is agreed. That is the whole reason for keeping one.
