// Prints what web/engine.js finds in a text, as JSON, so the Python tests can
// confirm the page and the command line agree. Used by tests/test_web_engine.py.
// Usage: node tests/web/crosscheck.cjs TERMS_FILE TEXT_FILE

const fs = require("node:fs");
const engine = require("../../web/engine.js");
const yaml = require("../../web/vendor/js-yaml.min.js");

const [termsPath, textPath] = process.argv.slice(2);
const compiled = engine.compileTerms(yaml.load(fs.readFileSync(termsPath, "utf8")));
const text = fs.readFileSync(textPath, "utf8");
const catches = engine.check(text, compiled.terms).map((c) => ({
  line: c.line,
  column: c.column,
  found: c.found,
  replacement: c.fixable ? c.replacement : "",
}));
process.stdout.write(JSON.stringify({ problems: compiled.problems, catches, fixed: engine.fix(text, compiled.terms).text }));
