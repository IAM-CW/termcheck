/*
 * termcheck in the browser.
 *
 * This file mirrors the matching rules of the Python tool in src/termcheck,
 * so the page and the command line agree on what counts as a banned term:
 * whole words by default, case-insensitive, casing carried over to the fix,
 * longest term first, and code in markdown left alone.
 *
 * It runs in a browser (as window.TermEngine) and in Node (for the tests).
 */
(function (root, factory) {
  var engine = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = engine;
  } else {
    root.TermEngine = engine;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var MATCH_MODES = ["word", "substring", "regex"];
  var RESERVED_KEYS = ["settings", "defaults", "required", "include", "pack"];

  function escapeRegex(text) {
    return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  function isWordChar(ch) {
    return /[A-Za-z0-9_]/.test(ch || "");
  }

  function compilePattern(term, match, caseSensitive) {
    var flags = caseSensitive ? "g" : "gi";
    if (match === "regex") {
      return new RegExp(term, flags);
    }
    // Collapse runs of whitespace so "click  here" still matches "click here".
    var pattern = term.trim().split(/\s+/).map(escapeRegex).join("\\s+");
    if (match === "word") {
      var left = isWordChar(term.trim().charAt(0)) ? "\\b" : "";
      var right = isWordChar(term.trim().slice(-1)) ? "\\b" : "";
      pattern = left + pattern + right;
    }
    return new RegExp(pattern, flags);
  }

  /*
   * Turn one entry into a term. An entry is "banned: replacement",
   * "banned: { replacement, match, case_sensitive, preserve_case, note, example }",
   * or, in list form, "{ term, replacement, ... }".
   */
  function makeTerm(raw, defaults) {
    defaults = defaults || {};
    if (typeof raw === "string") raw = { term: raw, replacement: "" };
    if (!raw || typeof raw !== "object") {
      throw new Error("Each term must be text or a set of options.");
    }
    var term = raw.term || raw.banned || raw.from;
    if (!term || typeof term !== "string") {
      throw new Error("A term entry is missing its banned word.");
    }
    var replacement = raw.replacement;
    if (replacement === undefined) replacement = raw.use;
    if (replacement === undefined) replacement = raw.to;
    if (replacement === undefined || replacement === null) replacement = "";
    replacement = String(replacement);

    var match = String(raw.match || defaults.match || "word");
    if (MATCH_MODES.indexOf(match) === -1) {
      throw new Error('"' + term + '" has match: ' + match + ". Use word, substring or regex.");
    }
    var caseSensitive = pick(raw.case_sensitive, defaults.case_sensitive, false);
    var preserveCase = pick(raw.preserve_case, defaults.preserve_case, true);
    var note = raw.note ? String(raw.note) : "";
    var example = raw.example ? String(raw.example) : "";
    var source = text(raw.source, defaults.source);
    var link = text(raw.link, defaults.link);
    var label = raw.label ? String(raw.label) : term;

    var regex;
    try {
      regex = compilePattern(term, match, caseSensitive);
    } catch (err) {
      throw new Error('"' + term + '" is not a valid pattern: ' + err.message);
    }
    return {
      term: term,
      replacement: replacement,
      match: match,
      caseSensitive: caseSensitive,
      preserveCase: preserveCase,
      note: note,
      example: example,
      source: source,
      link: link,
      label: label,
      regex: regex,
    };
  }

  function text(value, fallback) {
    if (value !== undefined && value !== null && value !== "") return String(value);
    if (fallback !== undefined && fallback !== null) return String(fallback);
    return "";
  }

  /*
   * One entry under required:, a statement the text must contain. It has a
   * name, the suggested wording (text), and optionally a pattern that any
   * acceptable wording matches, and a "when" pattern that says the statement
   * is only needed if the text mentions something.
   */
  function makeRequirement(raw) {
    if (!raw || typeof raw !== "object" || Array.isArray(raw)) {
      throw new Error("Each required statement needs a name and its wording.");
    }
    var name = raw.name;
    if (!name || typeof name !== "string") {
      throw new Error("A required statement is missing its name.");
    }
    var wording = raw.text ? String(raw.text) : "";
    var pattern = raw.pattern ? String(raw.pattern) : "";
    if (!wording && !pattern) {
      throw new Error('"' + name + '" needs its wording.');
    }
    var regex;
    var when = null;
    try {
      regex = pattern
        ? new RegExp(pattern, "i")
        : new RegExp(wording.trim().split(/\s+/).map(escapeRegex).join("\\s+"), "i");
      if (raw.when) when = new RegExp(String(raw.when), "i");
    } catch (err) {
      throw new Error('"' + name + '" has a pattern the page cannot read: ' + err.message);
    }
    return {
      name: name,
      text: wording,
      regex: regex,
      when: when,
      note: raw.note ? String(raw.note) : "",
      source: raw.source ? String(raw.source) : "",
      link: raw.link ? String(raw.link) : "",
    };
  }

  /* The required statements that apply to this text and are not in it. */
  function missingStatements(fullText, requirements) {
    return (requirements || []).filter(function (req) {
      if (req.when && !req.when.test(fullText)) return false;
      return !req.regex.test(fullText);
    });
  }

  function pick(value, fallback, last) {
    if (value !== undefined && value !== null) return Boolean(value);
    if (fallback !== undefined && fallback !== null) return Boolean(fallback);
    return last;
  }

  /* Read the object that terms.yml parses into. Returns { terms, problems }. */
  function compileTerms(data) {
    var problems = [];
    if (!data || typeof data !== "object") {
      return { terms: [], problems: ["The word list is empty."] };
    }
    var defaults = data.defaults && typeof data.defaults === "object" ? data.defaults : {};
    var rawTerms;
    if ("terms" in data) {
      rawTerms = data.terms;
    } else {
      rawTerms = {};
      Object.keys(data).forEach(function (key) {
        if (RESERVED_KEYS.indexOf(key) === -1) rawTerms[key] = data[key];
      });
    }

    var entries = [];
    if (Array.isArray(rawTerms)) {
      entries = rawTerms.slice();
    } else if (rawTerms && typeof rawTerms === "object") {
      Object.keys(rawTerms).forEach(function (key) {
        var value = rawTerms[key];
        if (value && typeof value === "object" && !Array.isArray(value)) {
          entries.push(Object.assign({ term: key }, value));
        } else {
          entries.push({ term: key, replacement: value === null ? "" : value });
        }
      });
    }

    var terms = [];
    entries.forEach(function (entry) {
      try {
        terms.push(makeTerm(entry, defaults));
      } catch (err) {
        problems.push(err.message);
      }
    });

    var requirements = [];
    var rawRequired = data.required || [];
    if (!Array.isArray(rawRequired)) rawRequired = [rawRequired];
    rawRequired.forEach(function (entry) {
      try {
        requirements.push(makeRequirement(entry));
      } catch (err) {
        problems.push(err.message);
      }
    });

    var include = data.include || [];
    if (typeof include === "string") include = [include];
    var pack = data.pack && typeof data.pack === "object" ? data.pack : {};

    return {
      terms: sortTerms(terms),
      requirements: requirements,
      include: Array.isArray(include) ? include.map(String) : [],
      pack: { name: pack.name ? String(pack.name) : "", description: pack.description ? String(pack.description) : "" },
      problems: problems,
    };
  }

  function termKey(term) {
    return (term.caseSensitive ? term.term : term.term.toLowerCase()) + "|" + term.caseSensitive;
  }

  /*
   * Combine several compiled lists. A term or statement that appears twice
   * is kept once, the first time it is seen, as the command line does.
   */
  function mergeCompiled(lists) {
    var seenTerms = {};
    var seenNames = {};
    var terms = [];
    var requirements = [];
    var problems = [];
    lists.forEach(function (list) {
      (list.terms || []).forEach(function (term) {
        var key = termKey(term);
        if (!seenTerms[key]) {
          seenTerms[key] = true;
          terms.push(term);
        }
      });
      (list.requirements || []).forEach(function (req) {
        if (!seenNames[req.name]) {
          seenNames[req.name] = true;
          requirements.push(req);
        }
      });
      problems = problems.concat(list.problems || []);
    });
    return { terms: sortTerms(terms), requirements: requirements, problems: problems };
  }

  /*
   * Load a list file and the files it includes. readText(url) returns the
   * file's text and parseYaml(text) turns it into an object, so this works
   * with fetch in the page and with the file system in the tests. A file's
   * own terms replace the same terms from a file it includes.
   */
  async function loadPack(url, readText, parseYaml, seen) {
    seen = seen || [];
    if (seen.indexOf(url) !== -1) throw new Error(url + " includes itself.");
    var compiled = compileTerms(parseYaml(await readText(url)));
    var parts = [];
    for (var i = 0; i < compiled.include.length; i++) {
      parts.push(await loadPack(resolveUrl(compiled.include[i], url), readText, parseYaml, seen.concat([url])));
    }
    var merged = mergeCompiled([compiled].concat(parts));
    merged.pack = compiled.pack;
    return merged;
  }

  function resolveUrl(name, base) {
    if (/^[a-z]+:\/\//i.test(name) || name.charAt(0) === "/") return name;
    var slash = base.lastIndexOf("/");
    var parts = (slash === -1 ? "" : base.slice(0, slash + 1)) + name;
    var out = [];
    parts.split("/").forEach(function (part, index) {
      if (part === "..") out.pop();
      else if (part !== "." || index === 0) out.push(part);
    });
    return out.join("/");
  }

  /* Longest first, so "click here to" wins over "click here" on the same span. */
  function sortTerms(terms) {
    return terms.slice().sort(function (a, b) {
      return b.term.length - a.term.length;
    });
  }

  function isTitle(text) {
    var words = text.match(/[A-Za-z]+/g);
    if (!words) return false;
    return words.every(function (w) {
      return w.charAt(0) === w.charAt(0).toUpperCase() && w.slice(1) === w.slice(1).toLowerCase();
    });
  }

  function isUpper(text) {
    return /[A-Za-z]/.test(text) && text === text.toUpperCase();
  }

  /* The replacement, with the casing of the text that was found carried over. */
  function replacementFor(term, found) {
    if (term.caseSensitive || !term.preserveCase) return term.replacement;
    if (found.length > 1 && isUpper(found)) return term.replacement.toUpperCase();
    var first = found.charAt(0);
    var rest = found.slice(1);
    var startsUpper = /[A-Z]/.test(first);
    if ((startsUpper && rest === rest.toLowerCase()) || isTitle(found)) {
      return term.replacement.charAt(0).toUpperCase() + term.replacement.slice(1);
    }
    return term.replacement;
  }

  /* Non-overlapping hits in one line, left to right. */
  function findInLine(line, terms) {
    var hits = [];
    terms.forEach(function (term) {
      term.regex.lastIndex = 0;
      var m;
      while ((m = term.regex.exec(line)) !== null) {
        if (m[0].length === 0) {
          term.regex.lastIndex += 1;
          continue;
        }
        hits.push({ start: m.index, end: m.index + m[0].length, found: m[0], term: term });
      }
    });
    hits.sort(function (a, b) {
      return a.start - b.start || (b.end - b.start) - (a.end - a.start);
    });
    var kept = [];
    var cursor = -1;
    hits.forEach(function (hit) {
      if (hit.start >= cursor) {
        kept.push(hit);
        cursor = hit.end;
      }
    });
    return kept;
  }

  /* Split text into lines, keeping each line ending so the text can be rebuilt exactly. */
  function splitLines(text) {
    var lines = [];
    var re = /\r\n|\r|\n/g;
    var start = 0;
    var m;
    while ((m = re.exec(text)) !== null) {
      lines.push({ body: text.slice(start, m.index), ending: m[0], offset: start });
      start = m.index + m[0].length;
    }
    if (start < text.length || lines.length === 0) {
      lines.push({ body: text.slice(start), ending: "", offset: start });
    }
    return lines;
  }

  var FENCE = /^\s{0,3}(`{3,}|~{3,})/;
  var INLINE_CODE = /`[^`\n]+`/g;

  function maskInlineCode(line) {
    return line.replace(INLINE_CODE, function (m) {
      return new Array(m.length + 1).join(" ");
    });
  }

  /* The text to match on each line, or null for lines inside a code block. */
  function scannableLines(lines, skipCode) {
    var out = [];
    var fence = null;
    lines.forEach(function (line) {
      if (!skipCode) {
        out.push(line.body);
        return;
      }
      var opener = FENCE.exec(line.body);
      if (fence !== null) {
        if (opener && opener[1].charAt(0) === fence.charAt(0) && opener[1].length >= fence.length) {
          fence = null;
        }
        out.push(null);
        return;
      }
      if (opener) {
        fence = opener[1];
        out.push(null);
        return;
      }
      out.push(maskInlineCode(line.body));
    });
    return out;
  }

  /*
   * Find every banned term in the text. Each catch has its line number,
   * column, position in the whole text, the words found, and the fix.
   */
  function check(text, terms, options) {
    var skipCode = !options || options.skipCode !== false;
    var lines = splitLines(text);
    var candidates = scannableLines(lines, skipCode);
    var catches = [];
    lines.forEach(function (line, index) {
      var candidate = candidates[index];
      if (candidate === null) return;
      findInLine(candidate, terms).forEach(function (hit) {
        var found = line.body.slice(hit.start, hit.end);
        catches.push({
          line: index + 1,
          column: hit.start + 1,
          start: line.offset + hit.start,
          end: line.offset + hit.end,
          found: found,
          term: hit.term,
          replacement: replacementFor(hit.term, found),
          fixable: hit.term.replacement !== "",
          note: hit.term.note,
          example: hit.term.example || "",
          source: hit.term.source,
          link: hit.term.link,
        });
      });
    });
    return catches;
  }

  /* Apply every fix that has an approved replacement. Returns { text, fixed, left }. */
  function fix(text, terms, options) {
    var catches = check(text, terms, options);
    var out = [];
    var cursor = 0;
    var fixed = 0;
    var left = [];
    catches.forEach(function (c) {
      if (!c.fixable) {
        left.push(c);
        return;
      }
      out.push(text.slice(cursor, c.start));
      out.push(c.replacement);
      cursor = c.end;
      fixed += 1;
    });
    out.push(text.slice(cursor));
    return { text: out.join(""), fixed: fixed, left: left };
  }

  /* ---- Word files ---------------------------------------------------- */

  /*
   * Pull paragraph text out of word/document.xml. Word splits a sentence into
   * many runs whenever formatting changes, so every run in a paragraph is
   * joined before matching. This reads the XML tag by tag, with no library,
   * and works the same way as src/termcheck/docx.py.
   */
  function docxXmlToParagraphs(xml) {
    var token = /<(\/?)([A-Za-z_][\w.-]*:)?([A-Za-z_][\w.-]*)[^>]*?(\/?)>|([^<]+)/g;
    var paragraphs = [];
    var open = [];
    var inText = 0;
    var m;
    while ((m = token.exec(xml)) !== null) {
      if (m[5] !== undefined) {
        if (inText > 0 && open.length) {
          var text = decodeEntities(m[5]);
          open.forEach(function (index) {
            paragraphs[index] += text;
          });
        }
        continue;
      }
      var closing = m[1] === "/";
      var selfClosing = m[4] === "/";
      var prefix = m[2] || "";
      var name = m[3];
      if (prefix !== "w:") continue;
      if (name === "p") {
        if (closing) open.pop();
        else if (!selfClosing) {
          paragraphs.push("");
          open.push(paragraphs.length - 1);
        } else paragraphs.push("");
      } else if (name === "t") {
        if (closing) inText = Math.max(0, inText - 1);
        else if (!selfClosing) inText += 1;
      } else if (!closing && open.length) {
        var extra = name === "tab" ? "\t" : name === "br" || name === "cr" ? " " : "";
        if (extra) {
          open.forEach(function (index) {
            paragraphs[index] += extra;
          });
        }
      }
    }
    return paragraphs.filter(function (text) {
      return text.trim() !== "";
    });
  }

  function decodeEntities(text) {
    return text.replace(/&(#x[0-9a-fA-F]+|#[0-9]+|amp|lt|gt|quot|apos);/g, function (all, code) {
      if (code === "amp") return "&";
      if (code === "lt") return "<";
      if (code === "gt") return ">";
      if (code === "quot") return '"';
      if (code === "apos") return "'";
      var n = code.charAt(1) === "x" ? parseInt(code.slice(2), 16) : parseInt(code.slice(1), 10);
      return String.fromCodePoint(n);
    });
  }

  /* Find one file inside a zip archive and return its bytes, with no library. */
  async function unzipEntry(buffer, wanted) {
    var bytes = new Uint8Array(buffer);
    var view = new DataView(buffer);
    var eocd = -1;
    for (var i = bytes.length - 22; i >= Math.max(0, bytes.length - 65557); i--) {
      if (view.getUint32(i, true) === 0x06054b50) {
        eocd = i;
        break;
      }
    }
    if (eocd < 0) throw new Error("This is not a Word (.docx) file.");
    var count = view.getUint16(eocd + 10, true);
    var pos = view.getUint32(eocd + 16, true);
    var decoder = new TextDecoder();
    for (var n = 0; n < count; n++) {
      if (view.getUint32(pos, true) !== 0x02014b50) break;
      var method = view.getUint16(pos + 10, true);
      var compressedSize = view.getUint32(pos + 20, true);
      var nameLength = view.getUint16(pos + 28, true);
      var extraLength = view.getUint16(pos + 30, true);
      var commentLength = view.getUint16(pos + 32, true);
      var localOffset = view.getUint32(pos + 42, true);
      var name = decoder.decode(bytes.subarray(pos + 46, pos + 46 + nameLength));
      if (name === wanted) {
        var localNameLength = view.getUint16(localOffset + 26, true);
        var localExtraLength = view.getUint16(localOffset + 28, true);
        var dataStart = localOffset + 30 + localNameLength + localExtraLength;
        var data = bytes.subarray(dataStart, dataStart + compressedSize);
        if (method === 0) return data;
        if (method !== 8) throw new Error("This Word file uses a format the page cannot open.");
        if (typeof DecompressionStream === "undefined") {
          throw new Error("This browser cannot open Word files. Copy the text and paste it instead.");
        }
        var stream = new Blob([data]).stream().pipeThrough(new DecompressionStream("deflate-raw"));
        return new Uint8Array(await new Response(stream).arrayBuffer());
      }
      pos += 46 + nameLength + extraLength + commentLength;
    }
    throw new Error("This file has no document text. Is it a Word (.docx) file?");
  }

  async function readDocx(buffer) {
    var xmlBytes = await unzipEntry(buffer, "word/document.xml");
    return docxXmlToParagraphs(new TextDecoder().decode(xmlBytes));
  }

  return {
    makeTerm: makeTerm,
    makeRequirement: makeRequirement,
    compileTerms: compileTerms,
    mergeCompiled: mergeCompiled,
    loadPack: loadPack,
    resolveUrl: resolveUrl,
    missingStatements: missingStatements,
    sortTerms: sortTerms,
    replacementFor: replacementFor,
    findInLine: findInLine,
    splitLines: splitLines,
    check: check,
    fix: fix,
    docxXmlToParagraphs: docxXmlToParagraphs,
    readDocx: readDocx,
  };
});
