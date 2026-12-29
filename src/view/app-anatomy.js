/* Works on every .as on the page: grouping, build tools, details, search. */
(function () {
  "use strict";
  document.querySelectorAll(".as[data-config]").forEach(function (root) {
    var config = JSON.parse(root.dataset.config);
    var rows = root.querySelector(".as-rows");
    var items = Array.from(rows.querySelectorAll(".as-item"));
    var search = root.querySelector(".as-search");
    var build = root.querySelector(".as-build");
    var part = root.querySelector(".as-part select");
    var LONG = 30, opened = {};  // a group longer than this is shortened until asked for
    var empty = root.querySelector(".as-empty");
    var indirect = root.querySelector(".as-indirect");
    var lines = indirect ? Array.from(indirect.querySelectorAll("tbody tr")) : [];
    var grouping = "function", open = null;

    function close() {
      if (!open) return;
      open.detail.hidden = true;
      open.item.append(open.detail);
      open.chip.setAttribute("aria-expanded", "false");
      open = null;
    }

    function update() {
      var words = search.value.trim().toLowerCase();
      var hit = function (el) { return !words || el.dataset.search.includes(words); };
      var found = 0;
      items.forEach(function (item) {
        // a search also finds build tools, so that nothing is missed
        item.hidden = !hit(item) || (item.dataset.function === "build" && !words && !(build && build.checked));
        if (part && part.value && !item.dataset.parts.split("|").includes(part.value)) item.hidden = true;
        if (!item.hidden) found++;
      });
      rows.querySelectorAll(".as-row").forEach(function (row) {
        var shown = Array.from(row.querySelectorAll(".as-item:not([hidden])"));
        var more = row.querySelector(".as-more"), cut = !words && !opened[grouping + row.dataset.key] && shown.length > LONG + 5;
        if (cut) shown.slice(LONG).forEach(function (item) { item.hidden = true; });
        if (cut && !more) {
          more = document.createElement("button");
          more.type = "button"; more.className = "as-more";
          more.addEventListener("click", function () {
            opened[grouping + row.dataset.key] = true;
            var next = row.querySelectorAll(".as-item:not([hidden])").length;
            update();
            var chips = row.querySelectorAll(".as-item:not([hidden]) .as-chip");
            if (chips[next]) chips[next].focus();
          });
          row.querySelector(".as-items").parentNode.append(more);
        }
        if (more) { more.hidden = !cut; more.textContent = config.more.replace("{count}", shown.length); }
      });
      if (open && open.item.hidden) close();
      rows.querySelectorAll(".as-row").forEach(function (row) {
        var none = row.querySelector(".as-none");
        row.hidden = none ? !!words : !row.querySelector(".as-item:not([hidden])");
      });
      root.querySelectorAll(".as-legend [data-language]").forEach(function (li) {
        li.hidden = !items.some(function (i) { return !i.hidden && i.dataset.language === li.dataset.language; });
      });
      var brought = 0;
      lines.forEach(function (line) { line.hidden = !hit(line); if (!line.hidden) brought++; });
      if (indirect) {
        indirect.hidden = !!words && !brought;
        indirect.open = words ? brought > 0 : indirect.dataset.wasOpen === "1";
      }
      empty.textContent = words && !found && !brought ? empty.dataset.text : "";
    }

    function regroup(name) {
      grouping = name;
      close();
      rows.replaceChildren.apply(rows, config.groups[name].map(function (group) {
        var row = document.createElement("section"), label = document.createElement("h" + config.level);
        var side = document.createElement("div"), list = document.createElement("ul");
        row.dataset.key = group[0];
        row.className = "as-row"; label.className = "as-label"; list.className = "as-items";
        label.textContent = group[1];
        list.append.apply(list, items.filter(function (i) { return i.dataset[name] === group[0]; }));
        side.append(list);
        if (!list.children.length) {
          var none = document.createElement("p");
          none.className = "as-none"; none.textContent = config.offline;
          side.append(none);
        }
        row.append(label, side);
        return row;
      }));
      root.querySelectorAll("[data-group]").forEach(function (b) {
        b.setAttribute("aria-pressed", String(b.dataset.group === name));
      });
      root.dataset.grouping = name;
      update();
    }

    items.forEach(function (item) {
      var chip = item.querySelector(".as-chip"), detail = item.querySelector(".as-detail");
      chip.addEventListener("click", function () {
        var same = open && open.item === item;
        close();
        if (same) return;
        item.closest(".as-items").after(detail);
        detail.hidden = false;
        chip.setAttribute("aria-expanded", "true");
        open = { item: item, chip: chip, detail: detail };
      });
    });
    root.querySelectorAll("[data-group]").forEach(function (b) {
      b.addEventListener("click", function () { regroup(b.dataset.group); });
    });
    root.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && open) { var chip = open.chip; close(); chip.focus(); }
    });
    if (indirect) indirect.querySelector("summary").addEventListener("click", function () {
      if (!search.value.trim()) indirect.dataset.wasOpen = indirect.open ? "0" : "1";
    });
    search.addEventListener("input", update);
    if (build) build.addEventListener("change", update);
    if (part) part.addEventListener("change", update);
    if (config.start && config.start !== grouping) regroup(config.start);
    root.dataset.grouping = grouping;
    update();
  });
})();
