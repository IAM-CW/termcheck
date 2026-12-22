// Tests for the browser version of termcheck (web/engine.js).
// Run with: node --test tests/web/

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const zlib = require("node:zlib");

const engine = require("../../web/engine.js");
const yaml = require("../../web/vendor/js-yaml.min.js");

const ROOT = path.resolve(__dirname, "..", "..");
const shipped = engine.compileTerms(yaml.load(fs.readFileSync(path.join(ROOT, "terms.yml"), "utf8")));

function terms(data) {
  const result = engine.compileTerms(data);
  assert.deepEqual(result.problems, []);
  return result.terms;
}

test("the shipped terms.yml loads with no problems", () => {
  assert.deepEqual(shipped.problems, []);
  assert.ok(shipped.terms.length > 5);
});

test("catches the shipped terms, with line numbers and fixes", () => {
  const text = "We utilize the portal in order to file claims.\nGoing forward, the Github repo wins. Send an e-mail.\n";
  const found = engine.check(text, shipped.terms).map((c) => [c.line, c.found, c.replacement]);
  assert.deepEqual(found, [
    [1, "utilize", "use"],
    [1, "in order to", "to"],
    [2, "Going forward", "From now on"],
    [2, "Github", "GitHub"],
    [2, "e-mail", "email"],
  ]);
});

test("matches whole words only, so 'use' does not fire inside 'useful'", () => {
  const t = terms({ terms: { use: "apply" } });
  assert.equal(engine.check("A useful tool.", t).length, 0);
  assert.equal(engine.check("Use it.", t).length, 1);
});

test("carries the casing over to the fix", () => {
  const t = terms({ terms: { utilize: "use" } });
  assert.equal(engine.fix("Utilize it. UTILIZE it. utilize it.", t).text, "Use it. USE it. use it.");
});

test("case_sensitive only matches the exact casing", () => {
  const t = terms({ terms: { Github: { replacement: "GitHub", case_sensitive: true } } });
  assert.equal(engine.check("github and Github", t).length, 1);
});

test("an empty replacement is flagged but never rewritten", () => {
  const result = engine.fix("We utilize a very fast tool. Click here.", shipped.terms);
  assert.equal(result.text, "We use a very fast tool. Click here.");
  assert.equal(result.fixed, 1);
  assert.deepEqual(result.left.map((c) => c.found), ["very", "Click here"]);
});

test("regex terms catch a family of spellings", () => {
  const found = engine.check("e-mail, e mail and email", shipped.terms).map((c) => c.found);
  assert.deepEqual(found, ["e-mail", "e mail"]);
});

test("the longest term wins when two overlap", () => {
  const t = terms({ terms: { "click here": "", "click here to": "go to" } });
  const found = engine.check("Click here to start.", t);
  assert.equal(found.length, 1);
  assert.equal(found[0].found, "Click here to");
});

test("extra spaces inside a phrase still match", () => {
  const t = terms({ terms: { "in order to": "to" } });
  assert.equal(engine.fix("We met in  order to plan.", t).text, "We met to plan.");
});

test("code in markdown is left alone", () => {
  const t = terms({ terms: { utilize: "use" } });
  const text = "Run `utilize` now.\n```\nutilize\n```\nutilize this.";
  const found = engine.check(text, t);
  assert.equal(found.length, 1);
  assert.equal(found[0].line, 5);
});

test("fixing keeps Windows line endings", () => {
  const t = terms({ terms: { utilize: "use" } });
  assert.equal(engine.fix("utilize\r\nutilize\r\n", t).text, "use\r\nuse\r\n");
});

test("the list form and defaults are understood", () => {
  const t = terms({
    defaults: { case_sensitive: true },
    terms: [{ term: "Github", replacement: "GitHub" }, { term: "utilize", replacement: "use" }],
  });
  assert.equal(engine.check("github Github", t).length, 1);
});

test("a bad entry is reported, and the good ones still load", () => {
  const result = engine.compileTerms({ terms: { "([": { match: "regex" }, utilize: "use" } });
  assert.equal(result.terms.length, 1);
  assert.equal(result.problems.length, 1);
});

// A tiny .docx built by hand: a zip holding word/document.xml with one
// sentence split across two runs, the way Word saves it.
function makeDocx(xml) {
  const name = Buffer.from("word/document.xml");
  const data = zlib.deflateRawSync(Buffer.from(xml));
  const local = Buffer.alloc(30);
  local.writeUInt32LE(0x04034b50, 0);
  local.writeUInt16LE(8, 8);
  local.writeUInt32LE(data.length, 18);
  local.writeUInt32LE(xml.length, 22);
  local.writeUInt16LE(name.length, 26);
  const central = Buffer.alloc(46);
  central.writeUInt32LE(0x02014b50, 0);
  central.writeUInt16LE(8, 10);
  central.writeUInt32LE(data.length, 20);
  central.writeUInt32LE(xml.length, 24);
  central.writeUInt16LE(name.length, 28);
  central.writeUInt32LE(0, 42);
  const centralStart = local.length + name.length + data.length;
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0);
  end.writeUInt16LE(1, 8);
  end.writeUInt16LE(1, 10);
  end.writeUInt32LE(central.length + name.length, 12);
  end.writeUInt32LE(centralStart, 16);
  const all = Buffer.concat([local, name, data, central, name, end]);
  return all.buffer.slice(all.byteOffset, all.byteOffset + all.length);
}

test("reads a Word file and joins text that Word split into runs", async () => {
  const xml =
    '<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">' +
    "<w:body><w:p><w:r><w:t>We util</w:t></w:r><w:r><w:t>ize the portal.</w:t></w:r></w:p>" +
    "<w:p></w:p><w:p><w:r><w:t>Going forward.</w:t></w:r></w:p></w:body></w:document>";
  const paragraphs = await engine.readDocx(makeDocx(xml));
  assert.deepEqual(paragraphs, ["We utilize the portal.", "Going forward."]);
  const found = engine.check(paragraphs.join("\n"), shipped.terms).map((c) => c.found);
  assert.deepEqual(found, ["utilize", "Going forward"]);
});

test("Word text with tabs, breaks and escaped characters reads cleanly", () => {
  const xml =
    '<w:document xmlns:w="x"><w:body><w:p><w:r><w:t xml:space="preserve">Tom &amp; Ann</w:t>' +
    "<w:tab/><w:t>said</w:t><w:br/><w:t>hi</w:t></w:r></w:p></w:body></w:document>";
  assert.deepEqual(engine.docxXmlToParagraphs(xml), ["Tom & Ann\tsaid hi"]);
});

// ---- Rule packs ----------------------------------------------------------

const readFile = async (file) => fs.readFileSync(path.join(ROOT, file), "utf8");
const packIndex = yaml.load(fs.readFileSync(path.join(ROOT, "packs", "index.yml"), "utf8")).packs;

test("every pack in packs/index.yml loads, with a name and no problems", async () => {
  for (const entry of packIndex) {
    const pack = await engine.loadPack(entry.file, readFile, yaml.load);
    assert.deepEqual(pack.problems, [], entry.file);
    assert.ok(pack.pack.name, entry.file);
    assert.ok(pack.terms.length + pack.requirements.length > 0, entry.file);
  }
});

test("each pack's suggested wording passes its own check", async () => {
  for (const entry of packIndex) {
    const pack = await engine.loadPack(entry.file, readFile, yaml.load);
    for (const req of pack.requirements) {
      assert.ok(req.regex.test(req.text), entry.file + ": " + req.name);
    }
  }
});

test("a pack pulls in the files it includes", async () => {
  const pack = await engine.loadPack("packs/mica-white-paper.yml", readFile, yaml.load);
  const found = engine.check("Read our whitepaper about this stablecoin.", pack.terms).map((c) => c.found);
  assert.deepEqual(found, ["whitepaper", "stablecoin"]);
  const catchOne = engine.check("whitepaper", pack.terms)[0];
  assert.equal(catchOne.source, "MiCA Article 6");
  assert.match(catchOne.link, /^https:\/\//);
});

test("missing statements, and statements only needed when a topic comes up", () => {
  const compiled = engine.compileTerms({
    required: [
      { name: "Notice", text: "You are interacting with an AI system." },
      { name: "Label", text: "This content is AI-generated.", when: "\\bdeep ?fakes?\\b" },
    ],
  });
  assert.deepEqual(compiled.problems, []);
  const names = (text) => engine.missingStatements(text, compiled.requirements).map((r) => r.name);
  assert.deepEqual(names("Hello there."), ["Notice"]);
  assert.deepEqual(names("We make a deepfake."), ["Notice", "Label"]);
  assert.deepEqual(names("You are   interacting with an AI system. A deep fake. This content is AI-generated."), []);
});

test("merging packs keeps a repeated term or statement once", () => {
  const a = engine.compileTerms({ terms: { utilize: "use" }, required: [{ name: "X", text: "x" }] });
  const b = engine.compileTerms({ terms: { Utilize: "employ", whitepaper: "white paper" }, required: [{ name: "X", text: "y" }] });
  const merged = engine.mergeCompiled([a, b]);
  assert.deepEqual(merged.terms.map((t) => t.term).sort(), ["utilize", "whitepaper"]);
  assert.equal(merged.terms.find((t) => t.term === "utilize").replacement, "use");
  assert.equal(merged.requirements.length, 1);
});

test("a regex term can carry a friendly label", () => {
  const list = terms({ terms: { "\\bcrypto\\b(?![- ]?assets?\\b)": { replacement: "digital asset", match: "regex", label: "crypto" } } });
  assert.equal(list[0].label, "crypto");
  assert.deepEqual(engine.check("crypto and crypto-asset", list).map((c) => c.found), ["crypto"]);
});

test("a catch carries the rule's example sentence", () => {
  const t = terms({ terms: { "risk-free": { replacement: "", note: "Say what the risk is.", example: "Write that the token can lose its value." } } });
  const [hit] = engine.check("It is risk-free.", t);
  assert.equal(hit.fixable, false);
  assert.equal(hit.example, "Write that the token can lose its value.");
});

test("every shipped rule with no replacement has an example", () => {
  const files = ["terms.yml", "packs/mica-wording.yml", "packs/eu-ai-act.yml"];
  for (const file of files) {
    const loaded = engine.compileTerms(yaml.load(fs.readFileSync(path.join(ROOT, file), "utf8")));
    assert.deepEqual(loaded.problems, []);
    for (const term of loaded.terms) {
      if (term.replacement === "") assert.ok(term.example, file + ": " + term.label + " has no example");
    }
  }
});
