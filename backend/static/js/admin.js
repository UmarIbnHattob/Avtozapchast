/* To'liq admin panel:
   - qorong'i / yorug' mavzu tugmasi, tanlov sayt va menejer paneli bilan umumiy ("zap.theme");
   - planshet va telefonda ro'yxat filtri tepada turadi, bosilganda ochiladi (filtr tanlangan bo'lsa ochiq). */
(function () {
  "use strict";
  var root = document.documentElement;
  function sync(button) { button.setAttribute("aria-pressed", root.getAttribute("data-theme") === "light" ? "false" : "true"); }
  document.querySelectorAll("[data-admin-theme]").forEach(function (button) {
    sync(button);
    button.addEventListener("click", function () {
      var next = root.getAttribute("data-theme") === "light" ? "dark" : "light";
      root.setAttribute("data-theme", next);
      try { localStorage.setItem("zap.theme", next); } catch (e) { /* maxfiy rejim */ }
      sync(button);
    });
  });
  var filter = document.getElementById("changelist-filter");
  var title = filter && filter.querySelector("h2");
  if (title && window.matchMedia("(max-width: 1100px)").matches) {
    var toggle = function (collapsed) {
      filter.classList.toggle("is-collapsed", collapsed);
      title.setAttribute("aria-expanded", collapsed ? "false" : "true");
    };
    title.setAttribute("role", "button");
    title.tabIndex = 0;
    toggle(!document.getElementById("changelist-filter-clear"));
    title.addEventListener("click", function () { toggle(!filter.classList.contains("is-collapsed")); });
    title.addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); title.click(); }
    });
  }
})();
