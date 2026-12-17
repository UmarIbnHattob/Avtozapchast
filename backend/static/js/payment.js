/* Buyurtma sahifasi: QR orqali to'lov — summani / raqamni nusxalash, summa maydonini formatlash va shaklni ikki marta
   yuborishdan himoya. QR kattalashtirish — ui.js pastki varag'i ([data-sheet-open]); bu yerda faqat <dialog> yo'q
   eski brauzer uchun zaxira (rasmning o'zi ochiladi). */
(function () {
  "use strict";

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text);
    }
    // HTTP yoki eski brauzer: vaqtinchalik textarea orqali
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
    var button = event.target.closest("[data-copy-text]");
    if (button) {
      var label = button.querySelector("span") || button;
      var original = label.textContent;
      copyText(button.getAttribute("data-copy-text")).then(function () {
        label.textContent = button.getAttribute("data-copied") || original;
        button.classList.add("is-copied");
        if (window.zapToast && button.getAttribute("data-copied")) window.zapToast(button.getAttribute("data-copied") + ": " + button.getAttribute("data-copy-text"), "success");
        setTimeout(function () {
          label.textContent = original;
          button.classList.remove("is-copied");
        }, 1600);
      }, function () {});
      return;
    }
    var opener = event.target.closest("[data-qr-open]");
    if (opener) {
      var dialog = document.getElementById(opener.getAttribute("data-qr-open"));
      if (!dialog || typeof dialog.showModal !== "function") {
        // <dialog> qo'llab-quvvatlanmasa — rasmning o'zi ochiladi
        var img = opener.querySelector("img");
        if (img) window.open(img.src, "_blank", "noopener");
      }
      return;
    }
  });

  // Summa: yozish paytida minglik bo'shliqlar ("1500000" → "1 500 000"); serverga raqamlar yetib boradi
  document.querySelectorAll(".pay-form input[name=amount]").forEach(function (input) {
    function format() {
      // Kursor o'rni saqlanadi: undan oldingi raqamlar soni bo'yicha qayta topiladi
      var caret = input.selectionStart == null ? input.value.length : input.selectionStart;
      var before = input.value.slice(0, caret).replace(/\D/g, "").length;
      var digits = input.value.replace(/\D/g, "");
      var formatted = digits ? digits.replace(/\B(?=(\d{3})+(?!\d))/g, " ") : "";
      input.value = formatted;
      if (document.activeElement !== input) return;
      var pos = 0;
      for (var seen = 0; pos < formatted.length && seen < before; pos++) {
        if (/\d/.test(formatted[pos])) seen++;
      }
      try { input.setSelectionRange(pos, pos); } catch (e) { /* ba'zi turlarda qo'llanmaydi */ }
    }
    input.addEventListener("input", format);
    format();
  });

  // Server shaklni xato bilan qaytardi: shakl ochiq, ekranda; fokus — birinchi xato maydonda (bo'lmasa — xatolar
  // xulosasida). Toast server xabaridan (messages) chiqadi
  document.querySelectorAll(".pay-form[data-has-errors]").forEach(function (form) {
    var first = form.querySelector('[aria-invalid="true"], .has-error input, .has-error select, .has-error textarea');
    var summary = form.querySelector("[data-error-summary]");
    if (first && window.zapForm) { window.zapForm.focus(first); return; }
    var details = form.closest("details");
    if (details) details.open = true;
    if (summary) {
      summary.scrollIntoView({ block: "start" });
      summary.focus({ preventScroll: true });
    }
  });

  document.querySelectorAll("form[data-once]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      var btn = form.querySelector("button[type=submit]");
      if (!btn) return;
      setTimeout(function () {
        if (event.defaultPrevented || btn.disabled) return; // mijoz tekshiruvi to'xtatgan bo'lsa — tugma faol qoladi
        btn.disabled = true;
        btn.setAttribute("data-locked", "1");
        btn.classList.add("is-sending");
        if (btn.getAttribute("data-sending")) {
          btn.setAttribute("data-label", btn.innerHTML);
          btn.textContent = btn.getAttribute("data-sending");
        }
      }, 0);
    });
  });

  // Orqaga qaytilganda (bfcache): faqat shu skript o'chirgan tugmalar qayta yoqiladi (ui.js — data-locked),
  // bu yerda faqat yorliq tiklanadi
  window.addEventListener("pageshow", function (event) {
    if (!event.persisted) return;
    document.querySelectorAll("form[data-once] button[data-label]").forEach(function (b) {
      b.innerHTML = b.getAttribute("data-label");
      b.removeAttribute("data-label");
      b.classList.remove("is-sending");
    });
  });
})();
