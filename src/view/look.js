/* For the made pages and the page to click on: light or dark, and the picture with a look
   at it before it is saved. The picture itself is drawn by render.py; here parts of it are
   only left out, and the owner's name is added. The window for it is also used by ui.js
   for a whole page. */
window.AppAnatomyLook = (function () {
  "use strict";
  var SIGNS = {
    light: '<circle cx="8" cy="8" r="3.2"/><path d="M8 1v1.6M8 13.4V15M1 8h1.6M13.4 8H15M3.05 3.05l1.1 1.1M11.85 11.85l1.1 1.1M3.05 12.95l1.1-1.1M11.85 4.15l1.1-1.1"/>',
    dark: '<path d="M13.6 9.9A6 6 0 0 1 6.1 2.4a6 6 0 1 0 7.5 7.5Z"/>',
    auto: '<circle cx="8" cy="8" r="6"/><path d="M8 2a6 6 0 0 1 0 12Z" fill="currentColor"/>'
  };
  var PARTS = ["title", "version", "date", "legend", "copyright"];
  var system = matchMedia("(prefers-color-scheme: dark)"), given = {}, listeners = [];
  try { given = Object.fromEntries(new URLSearchParams(location.hash.slice(1))); } catch (e) { /* none */ }

  function keep(name, value) { try { localStorage.setItem(name, value); } catch (e) { /* not kept then */ } }
  function kept(name) { try { return localStorage.getItem(name); } catch (e) { return null; } }

  // ---------------------------------------------------------------- light or dark

  // a page can be made to start light or dark
  var theme = [given.theme, document.documentElement.dataset.theme, kept("theme")].find(function (t) { return t === "light" || t === "dark"; }) || "";
  function shownTheme() { return theme || (system.matches ? "dark" : "light"); }
  function signs(root) {
    root.querySelectorAll("[data-theme-choice]").forEach(function (b) {
      if (!b.firstChild) b.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true">' + SIGNS[b.dataset.themeChoice] + "</svg>";
    });
  }
  function applyTheme() {
    document.documentElement.dataset.theme = theme || "auto";
    document.querySelectorAll(".as").forEach(function (el) { el.dataset.theme = theme || "auto"; });
    document.querySelectorAll(".as-theme:not(.as-picture *) [data-theme-choice]").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.themeChoice === shownTheme())); });
    listeners.forEach(function (tell) { tell(); });
  }

  // ---------------------------------------------------------------- what the picture says

  /* Kept choices. Before NEW, the copyright was off without anyone having chosen that. */
  var NEW = 2;
  function choices(text) {
    var found = JSON.parse(text) || {};
    if (found.v !== NEW) delete found.copyright;
    return found;
  }

  var options = { title: true, version: true, date: true, legend: true, copyright: true, owner: "" };
  [kept("picture"), given.picture].forEach(function (text) {
    try {
      var found = choices(text);
      PARTS.forEach(function (p) { if (typeof found[p] === "boolean") options[p] = found[p]; });
      if (typeof found.owner === "string") options.owner = found.owner.slice(0, 80);
    } catch (e) { /* nothing chosen yet */ }
  });
  function keepPicture() {
    keep("picture", JSON.stringify(handed()));
    listeners.forEach(function (tell) { tell(); });
  }
  function handed() { return Object.assign({ v: NEW }, Object.fromEntries(PARTS.concat("owner").map(function (p) { return [p, options[p]]; }))); }

  /* The picture with only the chosen parts: what follows a missing part moves up. */
  function compose(svg, wanted, gap) {
    var root = new DOMParser().parseFromString(svg, "image/svg+xml").documentElement, part = {}, before = "";
    root.querySelectorAll("[data-part]").forEach(function (g) { part[g.dataset.part] = g; });
    var about = [wanted.version && part.about.dataset.version, wanted.date && part.about.dataset.date].filter(Boolean).join(" · ");
    if (about) part.about.querySelector("text").textContent = about;
    var show = { title: wanted.title, about: !!about, legend: wanted.legend, rows: true };
    var y = 0, moved = 0;
    ["title", "about", "legend", "rows"].forEach(function (name) {
      if (!show[name]) { part[name].remove(); return; }
      y += gap[name][before];
      moved = y - Number(part[name].dataset.at);
      part[name].setAttribute("transform", "translate(0 " + moved + ")");
      before = name;
    });
    var first = part.rows.querySelector("path");
    if (first && !show.title && !show.about && !show.legend) first.remove();  // no line above the first group
    var height = Number(root.getAttribute("height")) + moved, owner = (wanted.owner || "").trim();
    if (wanted.copyright && owner) {
      var line = root.ownerDocument.createElementNS("http://www.w3.org/2000/svg", "text");
      [["x", 32], ["y", height + 6 - moved], ["font-size", 12], ["fill", root.dataset.soft]].forEach(function (a) { line.setAttribute(a[0], a[1]); });
      line.textContent = "© " + new Date().getFullYear() + " " + owner;
      part.rows.append(line);
      height += 28;
    }
    root.setAttribute("height", height);
    root.setAttribute("viewBox", "0 0 " + root.getAttribute("width") + " " + height);
    root.querySelector("rect").setAttribute("height", height);
    return { svg: new XMLSerializer().serializeToString(root), without: ["version", "date"].filter(function (p) { return !part.about.dataset[p]; }) };
  }

  function make(tag, className, text) {
    var el = document.createElement(tag);
    if (className) el.className = className;
    if (text) el.textContent = text;
    return el;
  }

  function choice(name, names, texts, signsOnly, pick) {
    var group = make("div", signsOnly ? "as-theme" : "as-switch"), current;
    group.setAttribute("role", "group");
    group.setAttribute("aria-label", name);
    names.forEach(function (key, i) {
      var b = make("button", "", signsOnly ? "" : texts[i]);
      b.type = "button";
      b.value = key;
      if (signsOnly) { b.dataset.themeChoice = key; b.title = texts[i]; b.setAttribute("aria-label", texts[i]); }
      b.addEventListener("click", function () { set(key); pick(); });
      group.append(b);
    });
    function set(key) {
      current = key;
      group.querySelectorAll("button").forEach(function (b) { b.setAttribute("aria-pressed", String(b.value === key)); });
    }
    return { el: group, set: set, get: function () { return current; } };
  }

  function check(text, on, change) {
    var label = make("label", "as-check"), input = make("input");
    input.type = "checkbox";
    input.checked = on;
    input.addEventListener("change", change);
    label.append(input, make("span", "", text));
    return { el: label, input: input };
  }

  /* The window with choices on the left and what comes out of them on the right.
     about: texts, heading, shown (title of the choices), saveText, options (kept choices), parts [[key, text]],
     loose (keys that are not kept), themes, theme, grouping, anonymous, store(), preview(wanted, box) -> keys that
     do not apply, save(wanted) */
  function panel(about) {
    var texts = about.texts, dialog = make("dialog", "as as-picture"), turn = 0, wanted = {}, checks = {};
    dialog.dataset.theme = theme || "auto";
    var heading = make("h2", "", about.heading), error = make("p", "as-none"), box = make("div", "as-preview"), side = make("div", "as-options");
    heading.id = "as-picture-title";
    dialog.setAttribute("aria-labelledby", heading.id);
    error.setAttribute("role", "alert");

    var grouping = choice(texts.group_by, ["function", "language", "license"], [texts.by_function, texts.by_language, texts.by_license], false, draw);
    var look = choice(texts.theme, about.themes, about.themes.map(function (t) { return texts[t]; }), true, draw);
    grouping.set(about.grouping);
    look.set(about.theme);
    var fields = make("fieldset"), owner = make("input", "as-owner"), warning = make("p", "as-note", texts.anonymous);
    fields.append(make("legend", "", about.shown));
    about.parts.forEach(function (part) {
      var key = part[0];
      // what hides the app's name never starts with its owner's name on it
      wanted[key] = about.options[key] && !(key === "copyright" && (about.anonymous || !options.owner));
      checks[key] = check(part[1], wanted[key], function () {
        wanted[key] = checks[key].input.checked;
        store();
        draw(key);
        if (key === "copyright" && wanted[key] && !owner.value) owner.focus();
      });
      fields.append(checks[key].el);
      if (key === "copyright") fields.append(owner, warning);
    });
    owner.type = "text"; owner.maxLength = 80; owner.placeholder = texts.owner; owner.autocomplete = "off";
    owner.setAttribute("aria-label", texts.owner);
    owner.value = options.owner;
    var typing;
    owner.addEventListener("input", function () { store(); clearTimeout(typing); typing = setTimeout(draw, 250, "copyright"); });

    function store() {
      about.parts.forEach(function (part) {
        if (!(about.loose || []).includes(part[0]) && !(part[0] === "copyright" && about.anonymous)) about.options[part[0]] = wanted[part[0]];
      });
      if (!about.anonymous) options.owner = owner.value.trim();
      about.store();
      keepPicture();
    }

    async function draw(changed) {
      var mine = ++turn;
      owner.hidden = !wanted.copyright;
      warning.hidden = !(about.anonymous && wanted.copyright);
      save.disabled = true;
      Object.assign(wanted, { owner: owner.value.trim(), grouping: grouping.get(), theme: look.get() });
      try {
        var useless = await about.preview(wanted, box, function () { return mine === turn; }, changed);
        if (mine !== turn) return;
        about.parts.forEach(function (part) { checks[part[0]].el.hidden = useless.includes(part[0]); });
        error.textContent = "";
        save.disabled = false;
      } catch (problem) {
        if (mine === turn) error.textContent = texts.failed;
      }
    }

    var end = make("div", "as-tools end"), close = make("button", "", texts.close), save = make("button", "main", about.saveText);
    close.type = save.type = "button";
    close.addEventListener("click", function () { dialog.close(); });
    save.addEventListener("click", function () { about.save(wanted); });
    end.append(close, save);
    side.append(grouping.el, look.el, fields);
    var middle = make("div", "as-middle");
    middle.append(side, box);
    dialog.append(heading, error, middle, end);
    signs(dialog);
    dialog.addEventListener("close", function () { dialog.remove(); });
    document.body.append(dialog);
    dialog.showModal();
    draw();
  }

  /* about: texts, lang, name (of the file), load(key) -> picture, grouping, tools (are there
     build tools?), withTools, anonymous */
  function openPicture(about) {
    var texts = about.texts, image = new Image();
    image.alt = "";
    function name(wanted) { return [about.lang, wanted.grouping, wanted.theme].join("-"); }
    options.tools = !!about.withTools;
    panel({
      texts: texts, heading: texts.preview, shown: texts.shown, saveText: texts.save, options: options, loose: ["tools"], store: function () {},
      parts: PARTS.concat("tools").map(function (p) { return [p, p === "tools" ? texts.show_build : texts[p]]; }),
      themes: ["light", "dark"], theme: shownTheme(), grouping: about.grouping || "function", anonymous: about.anonymous,
      preview: async function (wanted, box, current) {
        if (!image.isConnected) {
          box.append(image);
          box.tabIndex = 0;
          box.setAttribute("role", "group");
          box.setAttribute("aria-label", texts.preview);
        }
        var made = compose(await about.load(name(wanted) + (wanted.tools ? "-build" : "")), wanted, texts.gaps);
        if (!current()) return [];
        image.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(made.svg);
        await image.decode();
        // a very long picture would be too small to read as a whole
        box.classList.toggle("as-long", image.naturalHeight > 1.4 * image.naturalWidth);
        return made.without.concat(about.tools ? [] : "tools");
      },
      save: function (wanted) {
        var canvas = document.createElement("canvas");
        canvas.width = image.naturalWidth * 2; canvas.height = image.naturalHeight * 2;
        canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
        canvas.toBlob(function (blob) {
          var a = document.createElement("a");
          a.href = URL.createObjectURL(blob);
          a.download = about.name + "-" + name(wanted) + ".png";
          a.click();
          setTimeout(function () { URL.revokeObjectURL(a.href); }, 10000);
        }, "image/png");
      }
    });
  }

  // ---------------------------------------------------------------- start

  signs(document);
  document.querySelectorAll("[data-theme-choice]").forEach(function (b) {
    b.addEventListener("click", function () { theme = b.dataset.themeChoice; keep("theme", theme); applyTheme(); });
  });
  system.addEventListener("change", applyTheme);
  applyTheme();

  return {
    panel: panel,
    keep: function (name, chosen) { keep(name, JSON.stringify(Object.assign({}, chosen, { v: NEW }))); },
    kept: function (name) { return choices(kept(name)); },
    openPicture: openPicture,
    given: given,
    suggest: function (owner) { options.owner = options.owner || owner; },
    changed: function (tell) { listeners.push(tell); },
    /* Hands the choices to another page, since a page opened from App Anatomy cannot keep any. */
    hash: function (lang, anonymous) {
      var hand = Object.assign(handed(), anonymous ? { copyright: false, owner: "" } : {});
      return "#" + new URLSearchParams(Object.assign({ lang: lang, picture: JSON.stringify(hand) }, theme ? { theme: theme } : {}));
    }
  };
})();
