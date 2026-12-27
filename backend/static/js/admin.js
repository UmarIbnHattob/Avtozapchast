/* Boshqaruv bo'limlari: planshet va telefonda ro'yxat filtri tepada turadi, bosilganda ochiladi (filtr tanlangan bo'lsa
   ochiq). Mavzu, xabarlar va boshqa umumiy harakatlar — js/ui.js. */
(function () {
  "use strict";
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
