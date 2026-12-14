// Prints what web/engine.js finds in a text, as JSON, so the Python tests can
// confirm the page and the command line agree. Used by tests/test_web_engine.py.
// Usage: node tests/web/crosscheck.cjs TEXT_FILE TERMS_FILE [TERMS_FILE ...]

const fs = require("node:fs");
const engine = require("../../web/engine.js");
const yaml = require("../../web/vendor/js-yaml.min.js");

async function main() {
  const [textPath, ...termPaths] = process.argv.slice(2);
  const read = async (file) => fs.readFileSync(file, "utf8");
  const lists = [];
  for (const file of termPaths) lists.push(await engine.loadPack(file, read, yaml.load));
  const compiled = engine.mergeCompiled(lists);
  const text = fs.readFileSync(textPath, "utf8");
  const catches = engine.check(text, compiled.terms).map((c) => ({
    line: c.line,
    column: c.column,
    found: c.found,
    replacement: c.fixable ? c.replacement : "",
  }));
  process.stdout.write(
    JSON.stringify({
      problems: compiled.problems,
      catches,
      missing: engine.missingStatements(text, compiled.requirements).map((r) => r.name),
      fixed: engine.fix(text, compiled.terms).text,
    }),
  );
}

main().catch((err) => {
  process.stderr.write(String(err && err.stack ? err.stack : err));
  process.exit(2);
});
