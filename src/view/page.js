/* Only on a page of its own: choosing the language, opening the picture. */
(function () {
  "use strict";
  var mains = Array.from(document.querySelectorAll("main"));
  var look = window.AppAnatomyLook;
  var packed = document.getElementById("as-images"), images = null;
  function unpack() {
    if (!images) {
      var bytes = Uint8Array.from(atob(packed.textContent), function (c) { return c.charCodeAt(0); });
      images = new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
    }
    return images;
  }
  function show(lang) {
    mains.forEach(function (m) {
      m.hidden = m.lang !== lang;
      var select = m.querySelector("select");
      if (select) select.value = lang;
      if (!m.hidden) { document.title = m.dataset.title; document.documentElement.lang = lang; }
    });
  }
  mains.forEach(function (main) {
    var select = main.querySelector("select");
    if (select) select.addEventListener("change", function () {
      var lang = select.value;
      show(lang);
      var now = mains.find(function (m) { return m.lang === lang; }).querySelector("select");
      now.focus();
      hand();
    });
    main.querySelector(".as-save").addEventListener("click", async function () {
      var root = main.querySelector(".as"), build = main.querySelector(".as-build"), all = await unpack();
      look.openPicture({
        texts: JSON.parse(main.dataset.look), lang: main.lang, name: packed.dataset.name, grouping: root.dataset.grouping,
        tools: !!build, withTools: !!build && build.checked, load: function (key) { return all[key]; }
      });
    });
  });
  // the pages of the single apps get the same language and look
  function hand() {
    var lang = document.documentElement.lang;
    document.querySelectorAll(".as-apps a").forEach(function (a) { a.hash = look.hash(lang); });
  }
  look.changed(hand);
  var footer = document.querySelector("footer[data-owner]");
  if (footer) look.suggest(footer.dataset.owner);
  var wanted = [look.given.lang, (navigator.language || "").slice(0, 2)].find(function (l) { return mains.some(function (m) { return m.lang === l; }); });
  if (wanted) show(wanted);
  hand();
  // shown in App Anatomy before it is saved: the other pages are not there yet
  if (look.given.preview) document.querySelectorAll(".as-apps a").forEach(function (a) { a.addEventListener("click", function (e) { e.preventDefault(); }); });
  if (look.given.at === "end") addEventListener("load", function () { setTimeout(function () { scrollTo(0, document.documentElement.scrollHeight); }); });
})();
