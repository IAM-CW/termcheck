/* The termcheck page: load the word list, check text, show fixes. */
(function () {
  "use strict";

  var engine = window.TermEngine;
  var TERMS_URLS = ["terms.yml", "https://raw.githubusercontent.com/IAM-CW/termcheck/main/terms.yml"];

  var SAMPLE =
    "We utilize a cutting edge wallet in order to keep your crypto safe.\n" +
    "Going forward, our e-mail updates will be very short.\n" +
    "Click here to touch base with the team on Github.";

  var $ = function (id) {
    return document.getElementById(id);
  };

  var state = {
    listTerms: [],
    ownTerms: [],
    checked: false,
    markdown: true,
  };

  function allTerms() {
    return engine.sortTerms(state.ownTerms.concat(state.listTerms));
  }

  function plural(n, one, many) {
    return n + " " + (n === 1 ? one : many);
  }

  function setStatus(el, text, isError) {
    el.textContent = text;
    el.classList.toggle("error", Boolean(isError));
  }

  /* ---- Word list ---------------------------------------------------- */

  async function loadList() {
    var lastError = null;
    for (var i = 0; i < TERMS_URLS.length; i++) {
      try {
        var response = await fetch(TERMS_URLS[i], { cache: "no-cache" });
        if (!response.ok) throw new Error("HTTP " + response.status);
        var data = window.jsyaml.load(await response.text());
        var compiled = engine.compileTerms(data);
        state.listTerms = compiled.terms;
        renderList();
        var message = "Checking against " + plural(compiled.terms.length, "word", "words") + " on the list.";
        if (compiled.problems.length) {
          message += " " + plural(compiled.problems.length, "entry was", "entries were") + " skipped: " + compiled.problems.join(" ");
        }
        setStatus($("list-status"), message, compiled.problems.length > 0);
        if (state.checked) runCheck();
        return;
      } catch (err) {
        lastError = err;
      }
    }
    setStatus(
      $("list-status"),
      "The word list could not load (" + (lastError && lastError.message) + "). Words you add below still work.",
      true
    );
  }

  function renderList() {
    var body = $("terms-body");
    body.textContent = "";
    state.listTerms
      .slice()
      .sort(function (a, b) {
        return a.term.toLowerCase().localeCompare(b.term.toLowerCase());
      })
      .forEach(function (term) {
        var row = document.createElement("tr");
        var banned = document.createElement("td");
        banned.textContent = term.match === "regex" ? term.term + " (pattern)" : term.term;
        var use = document.createElement("td");
        if (term.replacement) {
          use.textContent = term.replacement;
        } else {
          use.textContent = term.note || "Rewrite the sentence yourself";
          use.className = "none";
        }
        row.appendChild(banned);
        row.appendChild(use);
        body.appendChild(row);
      });
  }

  /* ---- Checking ----------------------------------------------------- */

  function runCheck() {
    var text = $("input").value;
    state.checked = true;
    $("results").hidden = false;
    $("fixed").hidden = true;

    if (!text.trim()) {
      $("summary").textContent = "Paste some text or open a file first.";
      $("preview").textContent = "";
      $("catches").textContent = "";
      $("fix").hidden = true;
      return;
    }

    var catches = engine.check(text, allTerms(), { skipCode: state.markdown });
    renderPreview(text, catches);
    renderCatches(catches);

    var fixable = catches.filter(function (c) {
      return c.fixable;
    }).length;
    if (!catches.length) {
      $("summary").textContent = "Nothing to change. Your text follows the list.";
    } else {
      var lead = plural(catches.length, "word to change", "words to change") + ".";
      var rest = catches.length - fixable;
      if (rest) lead += " " + plural(rest, "needs", "need") + " you to rewrite the sentence.";
      $("summary").textContent = lead;
    }
    $("fix").hidden = fixable === 0;
  }

  function renderPreview(text, catches) {
    var preview = $("preview");
    preview.textContent = "";
    var cursor = 0;
    catches.forEach(function (c) {
      preview.appendChild(document.createTextNode(text.slice(cursor, c.start)));
      var mark = document.createElement("mark");
      mark.textContent = c.found;
      if (!c.fixable) mark.className = "flag";
      preview.appendChild(mark);
      if (c.fixable) {
        var swap = document.createElement("span");
        swap.className = "swap";
        swap.textContent = c.replacement;
        preview.appendChild(swap);
      }
      cursor = c.end;
    });
    preview.appendChild(document.createTextNode(text.slice(cursor)));
  }

  function renderCatches(catches) {
    var list = $("catches");
    list.textContent = "";
    catches.forEach(function (c) {
      var item = document.createElement("li");
      var where = document.createElement("span");
      where.className = "where";
      where.textContent = "Line " + c.line;
      item.appendChild(where);

      var found = document.createElement("span");
      found.className = "found";
      found.textContent = c.found;
      item.appendChild(found);

      if (c.fixable) {
        item.appendChild(document.createTextNode(" change to "));
        var to = document.createElement("span");
        to.className = "to";
        to.textContent = c.replacement;
        item.appendChild(to);
      } else {
        item.appendChild(document.createTextNode(" has no direct swap"));
      }

      if (c.note) {
        var note = document.createElement("span");
        note.className = "note";
        note.textContent = c.note;
        item.appendChild(note);
      }
      list.appendChild(item);
    });
  }

  function runFix() {
    var result = engine.fix($("input").value, allTerms(), { skipCode: state.markdown });
    $("fixed-text").value = result.text;
    var note = "Fixed " + plural(result.fixed, "word", "words") + ".";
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
    if ($("file-note").dataset.docx === "yes") {
      note += " Paste this back into your Word document.";
    }
    $("fixed-note").textContent = note;
    setStatus($("copy-status"), "");
    $("fixed").hidden = false;
    $("fixed").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  async function copyFixed() {
    var text = $("fixed-text").value;
    try {
      await navigator.clipboard.writeText(text);
      setStatus($("copy-status"), "Copied. You can paste it anywhere now.");
    } catch (err) {
      var box = $("fixed-text");
      box.removeAttribute("readonly");
      box.focus();
      box.select();
      box.setSelectionRange(0, text.length);
      var ok = false;
      try {
        ok = document.execCommand("copy");
      } catch (e) {
        ok = false;
      }
      box.setAttribute("readonly", "");
      setStatus(
        $("copy-status"),
        ok ? "Copied. You can paste it anywhere now." : "Your phone blocked copying. Press and hold the text above, then choose Copy.",
        !ok
      );
    }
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
    var exists = allTerms().some(function (t) {
      return t.term.toLowerCase() === termText.toLowerCase();
    });
    if (exists) {
      setStatus($("own-status"), '"' + termText + '" is already on the list.', true);
      return;
    }
    try {
      state.ownTerms.push(engine.makeTerm({ term: termText, replacement: replacement }));
    } catch (err) {
      setStatus($("own-status"), err.message, true);
      return;
    }
    $("own-term").value = "";
    $("own-replacement").value = "";
    setStatus($("own-status"), 'Added "' + termText + '".');
    renderOwn();
    if (state.checked) runCheck();
  }

  function renderOwn() {
    var list = $("own-list");
    list.textContent = "";
    state.ownTerms.forEach(function (term, index) {
      var item = document.createElement("li");
      var label = document.createElement("span");
      label.textContent = term.term + (term.replacement ? " → " + term.replacement : " (flag only)");
      var remove = document.createElement("button");
      remove.type = "button";
      remove.textContent = "Remove";
      remove.setAttribute("aria-label", "Remove " + term.term);
      remove.addEventListener("click", function () {
        state.ownTerms.splice(index, 1);
        renderOwn();
        setStatus($("own-status"), 'Removed "' + term.term + '".');
        if (state.checked) runCheck();
      });
      item.appendChild(label);
      item.appendChild(remove);
      list.appendChild(item);
    });
  }

  /* ---- Wiring ------------------------------------------------------- */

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
    $("input").value = SAMPLE;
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

  loadList();
})();
