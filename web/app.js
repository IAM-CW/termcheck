/* The termcheck page: load the rule packs, check text, show fixes and missing statements. */
(function () {
  "use strict";

  var engine = window.TermEngine;
  var RAW_BASE = "https://raw.githubusercontent.com/IAM-CW/termcheck/main/";
  var INDEX_FILE = "packs/index.yml";
  var STORE_KEY = "termcheck.packs";

  /* A short sample for each pack, so "Try a sample" shows what the picked packs catch. */
  var SAMPLES = {
    house:
      "We utilize a cutting edge wallet in order to keep your crypto safe.\n" +
      "Going forward, our e-mail updates will be very short.\n" +
      "Click here to touch base with the team on Github.",
    "mica-white-paper":
      "Welcome to the Nova token whitepaper. Nova is a utility token for our app.\n" +
      "The price will rise as more people join, so it is a safe investment.\n" +
      "The crypto-asset may lose its value in part or in full.",
    "mica-marketing":
      "Nova is the stablecoin that pays you. Earn 6% interest with guaranteed returns.\n" +
      "This cryptocurrency is MiCA-approved, so you can't lose.",
    "mica-wording": "Our cryptocurrency is risk-free and will rise in value. Read the whitepaper.",
    "eu-ai-act":
      "Our foundation model powers a deepfake detector that is bias-free.\n" +
      "It is AI Act certified, and a human in the loop reviews every result for AI users.",
    "eu-ai-act-ai-notice": "Hi, I'm Ada. Ask me anything about your account.",
  };

  var $ = function (id) {
    return document.getElementById(id);
  };

  var state = {
    index: [],
    packs: {},
    selected: [],
    ownTerms: [],
    checked: false,
    markdown: true,
  };

  function plural(n, one, many) {
    return n + " " + (n === 1 ? one : many);
  }

  function setStatus(el, text, isError) {
    el.textContent = text;
    el.classList.toggle("error", Boolean(isError));
  }

  function el(tag, className, text) {
    var node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function sourceLink(source, link) {
    if (!source) return null;
    if (!link || !/^https:\/\//.test(link)) return el("span", "source", source);
    var a = el("a", "source", source);
    a.href = link;
    a.target = "_blank";
    a.rel = "noopener";
    a.setAttribute("aria-label", source + " (opens the law text)");
    return a;
  }

  /* ---- Loading the packs -------------------------------------------- */

  async function readText(path) {
    var urls = [path, RAW_BASE + path];
    var lastError = null;
    for (var i = 0; i < urls.length; i++) {
      try {
        var response = await fetch(urls[i], { cache: "no-cache" });
        if (!response.ok) throw new Error("HTTP " + response.status);
        return await response.text();
      } catch (err) {
        lastError = err;
      }
    }
    throw new Error(path + " could not load (" + (lastError && lastError.message) + ")");
  }

  function initialSelection(index) {
    var ids = index.map(function (entry) {
      return entry.id;
    });
    var known = function (id) {
      return ids.indexOf(id) !== -1;
    };
    var fromUrl = new URLSearchParams(window.location.search).get("packs");
    if (fromUrl) {
      var picked = fromUrl.split(",").map(function (s) {
        return s.trim();
      }).filter(known);
      if (picked.length) return picked;
    }
    try {
      var stored = JSON.parse(window.localStorage.getItem(STORE_KEY) || "null");
      if (Array.isArray(stored)) return stored.filter(known);
    } catch (err) {
      /* Private browsing can block storage. The defaults are fine then. */
    }
    return index.filter(function (entry) {
      return entry.default;
    }).map(function (entry) {
      return entry.id;
    });
  }

  function saveSelection() {
    try {
      window.localStorage.setItem(STORE_KEY, JSON.stringify(state.selected));
    } catch (err) {
      /* Nothing to do: the picks still work for this visit. */
    }
  }

  async function loadPacks() {
    var index;
    try {
      index = (window.jsyaml.load(await readText(INDEX_FILE)) || {}).packs || [];
    } catch (err) {
      index = [{ id: "house", file: "terms.yml", group: "House", default: true }];
    }
    state.index = index.filter(function (entry) {
      return entry && entry.id && entry.file;
    });
    state.selected = initialSelection(state.index);

    var problems = [];
    await Promise.all(
      state.index.map(function (entry) {
        return engine
          .loadPack(String(entry.file), readText, window.jsyaml.load)
          .then(function (pack) {
            state.packs[entry.id] = pack;
            pack.problems.forEach(function (p) {
              problems.push((pack.pack.name || entry.id) + ": " + p);
            });
          })
          .catch(function (err) {
            problems.push(err.message);
          });
      })
    );
    state.selected = state.selected.filter(function (id) {
      return state.packs[id];
    });

    $("packs-loading").remove();
    renderPacks();
    renderRules();
    if (problems.length) {
      setStatus($("list-status"), "Some rules could not load and were skipped. " + problems.join(" "), true);
    }
    if (state.checked) runCheck();
  }

  /* ---- Pack picker -------------------------------------------------- */

  function renderPacks() {
    var box = $("packs");
    box.querySelectorAll(".pack").forEach(function (node) {
      node.remove();
    });
    state.index.forEach(function (entry) {
      var pack = state.packs[entry.id];
      if (!pack) return;
      var on = state.selected.indexOf(entry.id) !== -1;
      var button = el("button", "pack");
      button.type = "button";
      button.dataset.pack = entry.id;
      button.setAttribute("aria-pressed", on ? "true" : "false");

      var top = el("span", "pack-top");
      top.appendChild(el("span", "pack-group", entry.group || ""));
      top.appendChild(el("span", "pack-tick"));
      button.appendChild(top);
      button.appendChild(el("span", "pack-name", pack.pack.name || entry.id));
      button.appendChild(el("span", "pack-desc", pack.pack.description || ""));
      var counts = [];
      if (pack.terms.length) counts.push(plural(pack.terms.length, "wording rule", "wording rules"));
      if (pack.requirements.length) counts.push(plural(pack.requirements.length, "statement", "statements"));
      button.appendChild(el("span", "pack-count", counts.join(" and ")));

      button.addEventListener("click", function () {
        togglePack(entry.id);
      });
      box.appendChild(button);
    });
    updateListStatus();
  }

  function togglePack(id) {
    var at = state.selected.indexOf(id);
    if (at === -1) state.selected.push(id);
    else state.selected.splice(at, 1);
    state.selected = state.index
      .map(function (entry) {
        return entry.id;
      })
      .filter(function (packId) {
        return state.selected.indexOf(packId) !== -1;
      });
    saveSelection();
    document.querySelectorAll(".pack").forEach(function (node) {
      node.setAttribute("aria-pressed", state.selected.indexOf(node.dataset.pack) !== -1 ? "true" : "false");
    });
    updateListStatus();
    renderRules();
    if (state.checked) runCheck();
  }

  function active() {
    var merged = engine.mergeCompiled(
      state.selected.map(function (id) {
        return state.packs[id];
      })
    );
    merged.terms = engine.sortTerms(state.ownTerms.concat(merged.terms));
    return merged;
  }

  function updateListStatus() {
    if (!state.index.length) return;
    var list = active();
    var count = list.terms.length + list.requirements.length;
    if (!state.selected.length && !state.ownTerms.length) {
      setStatus($("list-status"), "Turn on at least one pack to check your text.", true);
    } else {
      var parts = [];
      if (list.terms.length) parts.push(plural(list.terms.length, "wording rule", "wording rules"));
      if (list.requirements.length) parts.push(plural(list.requirements.length, "required statement", "required statements"));
      setStatus($("list-status"), "Checking against " + parts.join(" and ") + ".");
    }
    $("list-count").textContent = plural(count, "rule", "rules") + " on";
  }

  /* ---- Checking ----------------------------------------------------- */

  function runCheck() {
    var text = $("input").value;
    state.checked = true;
    $("results").hidden = false;
    $("fixed").hidden = true;

    if (!text.trim()) {
      $("summary").textContent = "Paste some text or open a file first.";
      $("scores").hidden = true;
      $("preview-wrap").hidden = true;
      $("catches-wrap").hidden = true;
      $("missing-wrap").hidden = true;
      $("fix").hidden = true;
      return;
    }

    var list = active();
    if (!list.terms.length && !list.requirements.length) {
      $("summary").textContent = "Turn on at least one pack above, then check again.";
      $("scores").hidden = true;
      $("preview-wrap").hidden = true;
      $("catches-wrap").hidden = true;
      $("missing-wrap").hidden = true;
      $("fix").hidden = true;
      return;
    }
    var catches = engine.check(text, list.terms, { skipCode: state.markdown });
    var missing = engine.missingStatements(text, list.requirements);
    var fixable = catches.filter(function (c) {
      return c.fixable;
    }).length;
    var rewrite = catches.length - fixable;

    $("scores").hidden = false;
    $("score-fix").textContent = fixable;
    $("score-rewrite").textContent = rewrite;
    $("score-missing").textContent = missing.length;
    $("scores").querySelector(".fix").classList.toggle("zero", fixable === 0);
    $("scores").querySelector(".rewrite").classList.toggle("zero", rewrite === 0);
    $("scores").querySelector(".missing").classList.toggle("zero", missing.length === 0);

    $("preview-wrap").hidden = catches.length === 0;
    $("catches-wrap").hidden = catches.length === 0;
    renderPreview(text, catches);
    renderCatches(catches);
    renderMissing(missing);

    if (!catches.length && !missing.length) {
      $("summary").textContent = "All clear. Nothing in your text breaks the rules you picked.";
    } else {
      var parts = [];
      if (fixable) parts.push(plural(fixable, "word has", "words have") + " an approved swap");
      if (rewrite) parts.push(plural(rewrite, "phrase needs", "phrases need") + " you to rewrite the sentence");
      if (missing.length) parts.push(plural(missing.length, "required statement is", "required statements are") + " missing");
      $("summary").textContent = joinParts(parts) + ".";
    }
    $("fix").hidden = fixable === 0;
  }

  function joinParts(parts) {
    var text = parts.length < 3 ? parts.join(" and ") : parts.slice(0, -1).join(", ") + " and " + parts[parts.length - 1];
    return text.charAt(0).toUpperCase() + text.slice(1);
  }

  function renderPreview(text, catches) {
    var preview = $("preview");
    preview.textContent = "";
    var cursor = 0;
    catches.forEach(function (c) {
      preview.appendChild(document.createTextNode(text.slice(cursor, c.start)));
      var mark = el("mark", c.fixable ? "" : "flag", c.found);
      preview.appendChild(mark);
      if (c.fixable) preview.appendChild(el("span", "swap", c.replacement));
      cursor = c.end;
    });
    preview.appendChild(document.createTextNode(text.slice(cursor)));
  }

  function renderCatches(catches) {
    var list = $("catches");
    list.textContent = "";
    catches.forEach(function (c) {
      var item = el("li", c.fixable ? "catch fix" : "catch rewrite");
      var meta = el("div", "catch-meta");
      meta.appendChild(el("span", "where", "Line " + c.line));
      meta.appendChild(el("span", "kind", c.fixable ? "Swap" : "Rewrite"));
      item.appendChild(meta);

      var words = el("p", "catch-words");
      words.appendChild(el("span", "found", c.found));
      if (c.fixable) {
        words.appendChild(el("span", "arrow", "to"));
        words.appendChild(el("span", "to", c.replacement));
      }
      item.appendChild(words);

      if (c.note) item.appendChild(el("p", "note", c.note));
      else if (!c.fixable) item.appendChild(el("p", "note", "There is no direct swap for this. Rewrite the sentence."));
      if (c.example) {
        var example = el("p", "example");
        example.appendChild(el("span", "example-label", "Example"));
        example.appendChild(document.createTextNode(c.example));
        item.appendChild(example);
      }
      var src = sourceLink(c.source, c.link);
      if (src) item.appendChild(src);
      list.appendChild(item);
    });
  }

  function renderMissing(missing) {
    var list = $("missing");
    list.textContent = "";
    $("missing-wrap").hidden = missing.length === 0;
    missing.forEach(function (req) {
      var item = el("li", "statement");
      var head = el("div", "statement-head");
      head.appendChild(el("span", "statement-name", req.name));
      var src = sourceLink(req.source, req.link);
      if (src) head.appendChild(src);
      item.appendChild(head);
      if (req.note) item.appendChild(el("p", "note", req.note));
      if (req.text) {
        item.appendChild(el("blockquote", "wording", req.text));
        var copy = el("button", "chip copy", "Copy wording");
        copy.type = "button";
        copy.setAttribute("aria-label", "Copy the wording for " + req.name);
        copy.addEventListener("click", function () {
          copyText(req.text).then(function (ok) {
            copy.textContent = ok ? "Copied" : "Press and hold to copy";
            window.setTimeout(function () {
              copy.textContent = "Copy wording";
            }, 2200);
          });
        });
        item.appendChild(copy);
      }
      list.appendChild(item);
    });
  }

  function runFix() {
    var list = active();
    var text = $("input").value;
    var result = engine.fix(text, list.terms, { skipCode: state.markdown });
    var missing = engine.missingStatements(result.text, list.requirements);
    $("fixed-text").value = result.text;
    var note = "Swapped " + plural(result.fixed, "word", "words") + ".";
    if (result.left.length) {
      note +=
        " Still to rewrite yourself: " +
        result.left
          .map(function (c) {
            return '"' + c.found + '"';
          })
          .join(", ") +
        ".";
    }
    if (missing.length) {
      note += " " + plural(missing.length, "statement still needs", "statements still need") + " adding. Copy the wording from the list above.";
    }
    if ($("file-note").dataset.docx === "yes") {
      note += " Paste this back into your Word document.";
    }
    $("fixed-note").textContent = note;
    setStatus($("copy-status"), "");
    $("fixed").hidden = false;
    $("fixed").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  /* Copy text, falling back to a hidden box on phones that block the clipboard. */
  async function copyText(text, box) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (err) {
      var temp = box || el("textarea");
      if (!box) {
        temp.value = text;
        temp.className = "sr-only";
        document.body.appendChild(temp);
      }
      temp.removeAttribute("readonly");
      temp.focus();
      temp.select();
      temp.setSelectionRange(0, text.length);
      var ok = false;
      try {
        ok = document.execCommand("copy");
      } catch (e) {
        ok = false;
      }
      if (box) box.setAttribute("readonly", "");
      else temp.remove();
      return ok;
    }
  }

  async function copyFixed() {
    var ok = await copyText($("fixed-text").value, $("fixed-text"));
    setStatus(
      $("copy-status"),
      ok ? "Copied. You can paste it anywhere now." : "Your phone blocked copying. Press and hold the text above, then choose Copy.",
      !ok
    );
  }

  /* ---- Files -------------------------------------------------------- */

  async function openFile(file) {
    var note = $("file-note");
    note.hidden = false;
    note.dataset.docx = "no";
    var name = file.name || "file";
    var lower = name.toLowerCase();
    try {
      if (lower.endsWith(".docx")) {
        var paragraphs = await engine.readDocx(await file.arrayBuffer());
        $("input").value = paragraphs.join("\n");
        state.markdown = false;
        note.dataset.docx = "yes";
        setStatus(note, "Opened " + name + ". Each line below is one paragraph of the Word file.");
      } else if (lower.endsWith(".doc")) {
        throw new Error("Old .doc files cannot be opened. Save it as .docx, or copy the text and paste it.");
      } else {
        $("input").value = await file.text();
        state.markdown = !lower.endsWith(".txt");
        setStatus(note, "Opened " + name + ".");
      }
      runCheck();
    } catch (err) {
      setStatus(note, err.message, true);
    }
  }

  /* ---- Your own words ----------------------------------------------- */

  function addOwn(event) {
    event.preventDefault();
    var termText = $("own-term").value.trim();
    var replacement = $("own-replacement").value.trim();
    if (!termText) return;
    var exists = active().terms.some(function (t) {
      return t.term.toLowerCase() === termText.toLowerCase();
    });
    if (exists) {
      setStatus($("own-status"), '"' + termText + '" is already on the list.', true);
      return;
    }
    try {
      state.ownTerms.push(engine.makeTerm({ term: termText, replacement: replacement, source: "Your own word", note: replacement ? "" : "You added this to catch." }));
    } catch (err) {
      setStatus($("own-status"), err.message, true);
      return;
    }
    $("own-term").value = "";
    $("own-replacement").value = "";
    setStatus($("own-status"), 'Added "' + termText + '".');
    renderOwn();
    updateListStatus();
    if (state.checked) runCheck();
  }

  function renderOwn() {
    var list = $("own-list");
    list.textContent = "";
    state.ownTerms.forEach(function (term, index) {
      var item = el("li");
      item.appendChild(el("span", "", term.term + (term.replacement ? " → " + term.replacement : " (flag only)")));
      var remove = el("button", "chip ghost", "Remove");
      remove.type = "button";
      remove.setAttribute("aria-label", "Remove " + term.term);
      remove.addEventListener("click", function () {
        state.ownTerms.splice(index, 1);
        renderOwn();
        updateListStatus();
        setStatus($("own-status"), 'Removed "' + term.term + '".');
        if (state.checked) runCheck();
      });
      item.appendChild(remove);
      list.appendChild(item);
    });
  }

  /* ---- Every rule --------------------------------------------------- */

  function renderRules() {
    var box = $("rules");
    box.textContent = "";
    if (!state.selected.length) {
      box.appendChild(el("p", "hint", "No packs are on. Turn one on above to see its rules."));
      return;
    }
    state.selected.forEach(function (id) {
      var pack = state.packs[id];
      if (!pack) return;
      var section = el("section", "rule-pack");
      section.appendChild(el("h3", "", pack.pack.name || id));
      if (pack.terms.length) {
        var table = el("table", "terms");
        var head = el("thead");
        var headRow = el("tr");
        headRow.appendChild(el("th", "", "Watch for"));
        headRow.appendChild(el("th", "", "Use instead"));
        head.appendChild(headRow);
        table.appendChild(head);
        var body = el("tbody");
        pack.terms
          .slice()
          .sort(function (a, b) {
            return a.label.toLowerCase().localeCompare(b.label.toLowerCase());
          })
          .forEach(function (term) {
            var row = el("tr");
            var watch = el("td", "", term.label);
            var src = sourceLink(term.source, term.link);
            if (src && term.source !== pack.pack.name) watch.appendChild(src);
            row.appendChild(watch);
            row.appendChild(el("td", term.replacement ? "" : "none", term.replacement || term.note || "Rewrite the sentence"));
            body.appendChild(row);
          });
        table.appendChild(body);
        section.appendChild(table);
      }
      if (pack.requirements.length) {
        section.appendChild(el("p", "rule-sub", "Statements it must carry"));
        var list = el("ul", "rule-statements");
        pack.requirements.forEach(function (req) {
          var item = el("li", "", req.name + (req.when ? " (only when the topic comes up)" : ""));
          var src = sourceLink(req.source, req.link);
          if (src) item.appendChild(src);
          list.appendChild(item);
        });
        section.appendChild(list);
      }
      box.appendChild(section);
    });
  }

  /* ---- Wiring ------------------------------------------------------- */

  function sampleText() {
    var ids = state.selected.length ? state.selected : ["house"];
    var chosen = ids.filter(function (id) {
      // The wording pack's sample repeats what the white paper and marketing samples show.
      if (id === "mica-wording") return ids.indexOf("mica-white-paper") === -1 && ids.indexOf("mica-marketing") === -1;
      return true;
    });
    return chosen
      .map(function (id) {
        return SAMPLES[id];
      })
      .filter(Boolean)
      .join("\n\n");
  }

  $("check").addEventListener("click", function () {
    runCheck();
    $("results").scrollIntoView({ behavior: "smooth", block: "start" });
  });
  $("fix").addEventListener("click", runFix);
  $("copy").addEventListener("click", copyFixed);
  $("use-fixed").addEventListener("click", function () {
    $("input").value = $("fixed-text").value;
    runCheck();
    $("results").scrollIntoView({ behavior: "smooth", block: "start" });
  });
  $("sample").addEventListener("click", function () {
    $("input").value = sampleText() || SAMPLES.house;
    state.markdown = true;
    $("file-note").hidden = true;
    $("file-note").dataset.docx = "no";
    runCheck();
  });
  $("clear").addEventListener("click", function () {
    $("input").value = "";
    $("file-note").hidden = true;
    $("file-note").dataset.docx = "no";
    $("results").hidden = true;
    $("fixed").hidden = true;
    state.checked = false;
    state.markdown = true;
    $("input").focus();
  });
  $("file").addEventListener("change", function (event) {
    var file = event.target.files && event.target.files[0];
    if (file) openFile(file);
    event.target.value = "";
  });
  $("input").addEventListener("input", function () {
    if (state.checked) runCheck();
  });
  $("own-form").addEventListener("submit", addOwn);

  loadPacks();
})();
