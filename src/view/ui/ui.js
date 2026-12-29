/* The page to click on. All it does goes through ui.py on this computer. */
(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var look = window.AppAnatomyLook;
  var texts = {}, lang = "en", state = { apps: [], languages: [] }, busy = false, ended = false, editing = null, folder = null;

  function say(key, values) {
    var text = key.split(".").reduce(function (t, k) { return t && t[k]; }, texts[lang]) || key;
    return text.replace(/\{(\w+)\}/g, function (all, name) { return values && name in values ? values[name] : all; });
  }

  function make(tag, className, text) {
    var el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;
    return el;
  }

  function button(text, action, className) {
    var b = make("button", className, text);
    b.type = "button";
    b.addEventListener("click", action);
    return b;
  }

  function status(text, kind) {
    $("status").hidden = !text;
    $("status").className = kind || "";
    $("status").textContent = text || "";
  }

  function end() {
    ended = true;
    document.querySelectorAll("dialog[open]").forEach(function (d) { d.close(); });
    document.querySelectorAll("button,select,input").forEach(function (b) { b.disabled = true; });
    $("list").replaceChildren();
    status(say("ended"));
  }

  async function ask(address, body) {
    var answer;
    try {
      answer = await fetch(address, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    } catch (error) {
      end();
      throw { ended: true };
    }
    if (answer.status === 403 || answer.status === 404) { end(); throw { ended: true }; }  // started anew, this page is an old one
    var data = await answer.json();
    if (!answer.ok) throw { text: say("errors." + data.error, { detail: data.detail }) };
    return data;
  }

  function lock(on) {
    busy = on;
    document.querySelectorAll("main button:not(#quit), dialog button:not(.close)").forEach(function (b) { b.disabled = on; });
  }

  /* Runs one thing after the other; problems are shown where the user is looking. */
  async function work(text, action, dialog) {
    if (busy || ended) return;
    var error = dialog && dialog.querySelector(".error");
    if (error) { error.className = "error busy"; error.textContent = text; error.hidden = false; }
    lock(true);
    status(text, "busy");
    try {
      var done = await action();
      if (error) error.hidden = true;
      await refresh();
      status(done);
    } catch (problem) {
      if (!problem.ended) {
        var words = problem.text || String(problem);
        status(error && dialog.open ? "" : words, "bad");
        if (error && dialog.open) { error.className = "error"; error.textContent = words; error.hidden = false; error.scrollIntoView({ block: "nearest" }); }
      }
    }
    if (!ended) lock(false);
  }

  // ---------------------------------------------------------------- the list

  function kind() { return $("anonymous").checked ? "anonymous" : "apps"; }

  /* The picture, with a look at it first. */
  function picture(app) {
    var made = kind(), id = app ? (made === "apps" ? app.id : app.hidden_id) : "";
    look.openPicture({
      texts: texts[lang].look, lang: state.languages.includes(lang) ? lang : state.languages[0], name: id || "overview", anonymous: made === "anonymous",
      tools: app ? app.tools : state.apps.some(function (a) { return a.tools; }),
      load: async function (key) {
        var answer = await fetch("pages/" + made + "/" + (id ? id + "/" : "") + "images/" + key + ".svg");
        if (!answer.ok) throw new Error(answer.status);
        return answer.text();
      }
    });
  }

  /* A page as a file, with a look at it first. What is not wanted is not in the file at all. */
  var page = { title: true, summary: true, version: true, date: true, legend: true, tools: true, brought: true, copyright: true, grouping: "function", theme: "auto" };
  try { Object.assign(page, look.kept("page")); } catch (e) { /* nothing chosen yet */ }

  function savePage(app) {
    var made = kind(), id = app ? (made === "apps" ? app.id : app.hidden_id) : "", words = texts[lang].look, frame = null;
    var useless = [!app || made === "anonymous" ? "summary" : "", made === "anonymous" || app && !app.version ? "version" : "",
      (app ? app.tools : state.apps.some(function (a) { return a.tools; })) ? "" : "tools", (app ? app.brought : state.apps.some(function (a) { return a.brought; })) ? "" : "brought"];
    function address(what, wanted) {
      return what + "?" + new URLSearchParams({ kind: made, app: id, show: JSON.stringify(wanted) });
    }
    look.panel({
      texts: words, heading: say(app ? "save_page" : "save_all"), shown: say("page_shows"), saveText: say(app ? "save_page" : "save_all"), options: page, anonymous: made === "anonymous",
      parts: ["title", "summary", "version", "date", "legend", "tools", "brought", "copyright"].map(function (p) {
        return [p, p === "summary" ? say("page_summary") : p === "brought" ? say("page_brought") : p === "tools" ? words.show_build : words[p]];
      }),
      themes: ["auto", "light", "dark"], theme: page.theme, grouping: page.grouping, store: keepPage,
      preview: function (wanted, box, current, changed) {
        page.grouping = wanted.grouping;
        page.theme = wanted.theme;
        keepPage();
        return new Promise(function (done, failed) {
          var next = make("iframe");
          box.classList.add("as-page");
          next.title = say("page_preview");
          next.setAttribute("sandbox", "allow-scripts");
          next.addEventListener("load", function () {
            if (!current()) { next.remove(); return done([]); }
            if (frame) frame.remove();
            frame = next;
            done(useless);
          });
          next.addEventListener("error", failed);
          next.src = address("preview", wanted) + "#" + new URLSearchParams(Object.assign({ lang: lang, preview: 1 }, changed === "copyright" || changed === "brought" ? { at: "end" } : {}));
          box.prepend(next);  // under the old one, which stays until the new one is there
        });
      },
      save: function (wanted) {
        var a = make("a");
        a.href = address("download", wanted);
        a.download = "";
        a.click();
      }
    });
  }

  function keepPage() { look.keep("page", page); }

  function links(app) {
    var open = make("a", "", say("open")), image = button(say("image"), function () { picture(app); }), save = button(say(app ? "save_page" : "save_all"), function () { savePage(app); });
    var id = app ? (kind() === "apps" ? app.id : app.hidden_id) : "";
    open.href = "pages/" + kind() + "/" + (id ? id + "/" : "") + "index.html" + look.hash(lang, kind() === "anonymous");
    open.target = "_blank";
    open.rel = "noopener";
    [open, image, save].forEach(function (a) { a.setAttribute("aria-label", a.textContent + ": " + (app ? app.name : say("all_apps"))); });
    return [open, image, save];
  }

  function row(title, about, actions, notes) {
    var el = make("section", "app"), side = make("div"), tools = make("div", "as-tools");
    var facts = make("p", "soft as-facts"), line = make("span");
    line.append.apply(line, about.map(function (fact) { return make("span", "", fact); }));
    facts.append(line);
    side.append(make("h2", "", title), facts);
    tools.append.apply(tools, actions);
    el.append(side, tools);
    if (notes && notes.length) {
      var list = make("div", "notes soft");
      list.append.apply(list, notes);
      el.append(list);
    }
    return el;
  }

  function note(text, action, run) {
    var p = make("p", "", text + (action ? " " : ""));
    if (action) p.append(button(action, run));
    return p;
  }

  function day(text) {
    return new Date(text + "T12:00:00").toLocaleDateString(lang, { day: "2-digit", month: "2-digit", year: "numeric" });
  }

  function draw() {
    if (ended) return;
    $("anonymous-note").hidden = !$("anonymous").checked;
    $("update-all").hidden = state.apps.length < 2;
    var rows = state.apps.map(function (app) {
      var about = [app.version && say("version", { version: app.version }), say("parts", { count: app.count }), say("read_on", { date: day(app.date) })];
      var notes = [], named = function (b) { b.setAttribute("aria-label", b.textContent + ": " + app.name); return b; };
      if (!app.found) notes.push(note(say("folder_gone", { folder: app.folder })));
      if (app.unclear) notes.push(note(say("unclear", { count: app.unclear }), say("look_up"), function () { lookup(app); }));
      if (app.unsorted) notes.push(note(say("unsorted", { count: app.unsorted }), say("copy_order"), function () { copyOrder(app); }));
      if (app.gaps) notes.push(note(say("gaps", { count: app.gaps })));
      var actions = links(app).concat(app.found ? [named(button(say("update"), function () { update([app]); }))] : [], [named(button(say("edit"), function () { edit(app); }))]);
      return row(app.name, about.filter(Boolean), actions, notes);
    });
    if (rows.length > 1) rows.unshift(row(say("all_apps"), [say("apps_count", { count: rows.length })], links(null)));
    $("list").replaceChildren.apply($("list"), rows.length ? rows : [make("p", "empty", say("none"))]);
    if (busy) lock(true);
  }

  async function refresh() {
    state = await ask("state");
    look.suggest(state.copyright);
    draw();
  }

  function update(apps) {
    work(say("working"), async function () {
      var changes = 0;
      for (var app of apps) {
        status(say("working_update", { name: app.name }), "busy");
        changes += (await ask("update", { app_id: app.id })).changes;
      }
      return apps.length === 1 ? say("done_update", { name: apps[0].name, count: changes }) : say("done_update_all", { count: changes });
    });
  }

  async function copyOrder(app) {
    try {
      await navigator.clipboard.writeText(say("order", { id: app.id }));
      status(say("copied"));
    } catch (error) {  // the browser does not allow it: show the text instead
      status(say("order", { id: app.id }));
    }
  }

  // ---------------------------------------------------------------- questions

  function question(title, text, yes, more, action) {
    $("ask-title").textContent = title;
    $("ask-text").textContent = text;
    $("ask-yes").textContent = yes;
    $("ask-more").hidden = !more;
    $("ask-more").open = false;
    if (more) {
      $("ask-more").querySelector("summary").textContent = more.title;
      $("ask-more").querySelector("ul").replaceChildren.apply($("ask-more").querySelector("ul"), more.lines.map(function (l) { return make("li", "", l); }));
    }
    $("ask-yes").onclick = function () { $("ask").close(); action(); };
    $("ask").showModal();
  }

  function lookup(app) {
    work(say("working"), async function () {
      var plan = await ask("lookup", { app_id: app.id, send: false });
      if (!plan.names.length) return say("lookup_nothing");
      question(say("lookup_title"), say("lookup_text", { count: plan.names.length }), say("lookup_yes"),
        { title: say("lookup_more"), lines: plan.names.concat(plan.hosts.map(function (h) { return "→ " + h; })) }, function () {
          work(say("working_lookup"), async function () {
            var done = await ask("lookup", { app_id: app.id, send: true });
            return say("done_lookup", { count: done.names.length - done.failed, empty: done.empty, failed: done.failed });
          });
        });
      return "";
    });
  }

  function edit(app) {
    editing = app;
    $("edit").querySelector(".error").hidden = true;
    $("edit-name").value = app.name;
    $("edit-online").value = app.offline === null ? "" : app.offline ? "no" : "yes";
    $("edit-summary").replaceChildren.apply($("edit-summary"), state.languages.map(function (code) {
      var label = make("label", "field"), input = make("input");
      input.type = "text"; input.maxLength = 160; input.dataset.language = code; input.value = app.summary[code] || "";
      label.append(make("span", "", say("summary", { language: (texts[code] || {}).language || code })), input);
      return label;
    }));
    $("edit").showModal();
  }

  $("edit-form").addEventListener("submit", function (e) {
    e.preventDefault();
    var summary = {};
    $("edit-summary").querySelectorAll("input").forEach(function (i) { summary[i.dataset.language] = i.value; });
    work(say("working"), async function () {
      await ask("edit", { app_id: editing.id, name: $("edit-name").value, summary: summary, offline: { yes: false, no: true }[$("edit-online").value] ?? null });
      $("edit").close();
      return say("done_edit");
    }, $("edit"));
  });

  $("remove").addEventListener("click", function () {
    var app = editing;
    $("edit").close();
    question(say("remove_title", { name: app.name }), say("remove_text"), say("remove"), null, function () {
      work(say("working"), async function () {
        await ask("remove", { app_id: app.id });
        return say("done_remove", { name: app.name });
      });
    });
  });

  // ---------------------------------------------------------------- choosing a folder

  function folderRow(f, known, enter) {
    var li = make("li"), name = enter ? button(f.name, function () { visit(f.path); }, "name") : make("span", "name", f.name);
    name.title = f.path;
    li.append(name);
    if (known.includes(f.path)) li.append(make("span", "tag", say("taken")));
    else if (f.project) {
      if (enter) li.append(make("span", "tag", say("project")));
      var b = button(say("take"), function () { take(f.path, f.name); }, "link");
      b.setAttribute("aria-label", say("take") + ": " + f.name);
      li.append(b);
    }
    return li;
  }

  async function visit(path) {
    var error = $("folder").querySelector(".error");
    try {
      var data = await ask("folders?path=" + encodeURIComponent(path || ""));
      folder = data;
      error.hidden = true;
      $("path").value = data.path;
      $("up").disabled = !data.parent;
      if (!path) {
        $("near-part").hidden = !data.near.length;
        $("near").replaceChildren.apply($("near"), data.near.map(function (f) { return folderRow(f, data.known, false); }));
      }
      $("drives").replaceChildren.apply($("drives"), data.drives.length > 1 ? data.drives.map(function (d) { return button(d, function () { visit(d); }); }) : []);
      $("inside").replaceChildren.apply($("inside"), data.folders.length ? data.folders.map(function (f) { return folderRow(f, data.known, true); }) : [make("li", "soft", say("no_folders"))]);
      $("inside").scrollTop = 0;
      return true;
    } catch (problem) {
      if (!problem.ended) { error.className = "error"; error.textContent = problem.text || String(problem); error.hidden = false; }
      return false;
    }
  }

  function take(path, name) {
    work(say("working_add", { name: name }), async function () {
      var done = await ask("add", { path: path });
      $("folder").close();
      state = await ask("state");
      return say("done_add", { name: state.apps.find(function (a) { return a.id === done.id; }).name });
    }, $("folder"));
  }

  $("add").addEventListener("click", async function () { if (await visit("") || !ended) $("folder").showModal(); });
  $("path-form").addEventListener("submit", function (e) { e.preventDefault(); visit($("path").value); });
  $("up").addEventListener("click", function () { visit(folder.parent); });
  $("take-this").addEventListener("click", function () { take(folder.path, folder.path); });

  // ---------------------------------------------------------------- start

  function speak(code) {
    lang = code;
    document.documentElement.lang = code;
    document.querySelectorAll("[data-text]").forEach(function (el) { el.textContent = say(el.dataset.text); });
    document.querySelectorAll("[data-label]").forEach(function (el) { el.setAttribute("aria-label", say(el.dataset.label)); });
    document.querySelectorAll("[data-theme-choice]").forEach(function (el) { el.title = say(el.dataset.label); });
    status("");
    draw();
  }

  document.querySelectorAll("dialog .close").forEach(function (b) { b.addEventListener("click", function () { b.closest("dialog").close(); }); });
  $("anonymous").addEventListener("change", draw);
  look.changed(draw);  // the links hand the choices on
  $("update-all").addEventListener("click", function () { update(state.apps.filter(function (a) { return a.found; })); });
  $("quit").addEventListener("click", async function () { try { await ask("quit", {}); } catch (e) { return; } end(); });
  $("language").addEventListener("change", function () { try { localStorage.setItem("language", $("language").value); } catch (e) { /* not kept then */ } speak($("language").value); });

  (async function () {
    texts = await ask("texts");
    Object.keys(texts).forEach(function (code) { var o = make("option", "", texts[code].language); o.value = code; $("language").append(o); });
    var kept = null;
    try { kept = localStorage.getItem("language"); } catch (e) { /* not kept */ }
    var first = [kept, navigator.language.slice(0, 2), "en"].find(function (c) { return texts[c]; });
    $("language").value = first;
    $("language").setAttribute("aria-label", "Language");
    speak(first);
    status(say("working"), "busy");
    try { await refresh(); status(""); } catch (problem) { if (!problem.ended) status(problem.text || String(problem), "bad"); }
    setInterval(function () { if (!ended && !busy) ask("ping").catch(function () {}); }, 30000);
  })();
})();
