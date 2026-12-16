/* Menejer paneli: nusxa olish, tasdiqlash, yetkazib beruvchi bo'yicha valyuta/ustama, ikki marta yuborishdan himoya. */
(function () {
  "use strict";

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    // HTTP (masalan, lokal tarmoq) uchun eski usul
    return new Promise(function (resolve, reject) {
      var area = document.createElement("textarea");
      area.value = text;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      try { document.execCommand("copy") ? resolve() : reject(); } catch (e) { reject(e); }
      document.body.removeChild(area);
    });
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-copy]");
    if (button) {
      var original = button.textContent;
      copyText(button.getAttribute("data-copy")).then(function () {
        button.textContent = "✓";
        setTimeout(function () { button.textContent = original; }, 1200);
      }, function () {});
      return;
    }
    var confirmButton = event.target.closest("[data-confirm-click]");
    if (confirmButton && !window.confirm(confirmButton.getAttribute("data-confirm-click"))) {
      event.preventDefault();
      event.stopPropagation();
    }
  });

  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (form.hasAttribute("data-confirm") && !window.confirm(form.getAttribute("data-confirm"))) {
      event.preventDefault();
      return;
    }
    // Ikki marta bosilishidan himoya (tugma qiymati yuborilgandan keyin o'chiriladi)
    setTimeout(function () {
      form.querySelectorAll("button[type=submit], button:not([type])").forEach(function (b) { b.disabled = true; });
    }, 0);
  });

  // Sahifa orqaga qaytilganda (bfcache) tugmalar yana faol bo'lsin
  window.addEventListener("pageshow", function () {
    document.querySelectorAll("button[disabled]").forEach(function (b) { b.disabled = false; });
  });

  // Yetkazib beruvchi tanlanganda — uning valyutasi va ustama foizi
  function supplierOptions() {
    var node = document.getElementById("supplier-options");
    if (!node) return {};
    var map = {};
    try {
      JSON.parse(node.textContent).forEach(function (s) { map[String(s.pk)] = s; });
    } catch (e) { /* bo'sh */ }
    return map;
  }

  // Menejer ustamani qo'lda yozsa — belgilab qo'yamiz: yetkazib beruvchi almashganda uning ustiga yozilmaydi
  document.addEventListener("input", function (event) {
    var field = event.target;
    if (field.name && /-markup_percent$/.test(field.name)) {
      if (field.value.trim()) field.setAttribute("data-manual", "1");
      else field.removeAttribute("data-manual");
    }
  });

  // Capture bosqichida ishlaydi — formadagi HTMX (change) so'rovidan OLDIN: preview yangi valyuta va ustama
  // bilan hisoblanadi, saqlashda ham aynan shu qiymatlar yuboriladi
  document.addEventListener("change", function (event) {
    var select = event.target;
    if (!select.name || !/-supplier$/.test(select.name)) return;
    var form = select.closest("form");
    var option = supplierOptions()[select.value];
    if (!form || !option) return;
    var prefix = select.name.replace(/-supplier$/, "");
    var currency = form.querySelector('[name="' + prefix + '-currency"]');
    var markup = form.querySelector('[name="' + prefix + '-markup_percent"]');
    if (currency) currency.value = option.currency;
    if (markup && !markup.hasAttribute("data-manual") && option.markup !== null && option.markup !== undefined) {
      markup.value = option.markup;
    }
  }, true);
})();
