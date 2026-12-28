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

  // Nusxa olindi: tugma ikonkasi 1.2 soniya "check" ga almashadi + qisqa toast (ekran o'quvchi uchun ham)
  function copied(button) {
    var use = button.querySelector("svg use");
    var href = use ? use.getAttribute("href") : null;
    if (use && href) use.setAttribute("href", href.replace(/#[\w-]+$/, "#check"));
    button.classList.add("is-copied");
    clearTimeout(button._copyTimer);
    button._copyTimer = setTimeout(function () {
      if (use && href) use.setAttribute("href", href);
      button.classList.remove("is-copied");
    }, 1200);
    var text = document.body.getAttribute("data-i18n-copied");
    if (text && window.zapToast) window.zapToast(text, "success");
  }

  function fieldText(element, attribute) {
    return document.getElementById(element.getAttribute(attribute)).value.trim();
  }

  function syncChips(field) {
    document.querySelectorAll('[data-insert-into="' + field.id + '"]').forEach(function (chip) {
      chip.setAttribute("aria-pressed", field.value.indexOf(chip.getAttribute("data-insert-text")) >= 0);
    });
  }
  document.addEventListener("input", function (event) {
    if (event.target.id && document.querySelector('[data-insert-into="' + event.target.id + '"]')) syncChips(event.target);
  });
  // Til tanlash: faqat tanlangan tildagi matn ko'rinadi (ikkinchisidagi tahrir yo'qolmaydi)
  document.addEventListener("change", function (event) {
    if (!event.target.matches || !event.target.matches("input[data-shows]")) return;
    document.querySelectorAll('input[name="' + event.target.name + '"][data-shows]').forEach(function (radio) {
      document.getElementById(radio.getAttribute("data-shows")).hidden = !radio.checked;
    });
  });
  if (navigator.share) {
    document.querySelectorAll("[data-share-from]").forEach(function (b) { b.hidden = false; });
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-copy]");
    if (button) {
      copyText(button.getAttribute("data-copy")).then(function () { copied(button); }, function () {});
      return;
    }
    // Maydondagi (menejer tahrirlagan) matn: nusxa olish, telefonning "Ulashish" oynasi, WhatsApp havolasi
    var fromButton = event.target.closest("[data-copy-from]");
    if (fromButton) {
      copyText(fieldText(fromButton, "data-copy-from")).then(function () { copied(fromButton); }, function () {});
      return;
    }
    var shareButton = event.target.closest("[data-share-from]");
    if (shareButton) {
      navigator.share({ text: fieldText(shareButton, "data-share-from") }).catch(function () {}); // bekor qilindi
      return;
    }
    var textLink = event.target.closest("[data-link-from]");
    if (textLink) {
      textLink.href = textLink.getAttribute("data-link-base") + encodeURIComponent(fieldText(textLink, "data-link-from"));
      return;
    }
    // Tayyor savol: bosilsa matn maydonga qo'shiladi, yana bosilsa olib tashlanadi
    var chip = event.target.closest("[data-insert-into]");
    if (chip) {
      var field = document.getElementById(chip.getAttribute("data-insert-into"));
      var text = chip.getAttribute("data-insert-text");
      var value = field.value;
      field.value = value.indexOf(text) >= 0
        ? value.replace(text, "").replace(/\n{2,}/g, "\n").trim()
        : (value.trim() ? value.trim() + "\n" : "") + text;
      syncChips(field);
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
    // novalidate shakl (HTMX hisob-kitobi uchun): bo'sh majburiy maydon tasdiq so'rashdan OLDIN ko'rsatiladi
    if (form.hasAttribute("data-validate") && !form.reportValidity()) {
      event.preventDefault();
      return;
    }
    if (form.hasAttribute("data-confirm") && !window.confirm(form.getAttribute("data-confirm"))) {
      event.preventDefault();
      return;
    }
    // HTMX shakllari (masalan, yordamchi) sahifani almashtirmaydi — tugmani htmx o'zi vaqtincha o'chiradi
    if (form.hasAttribute("data-no-lock")) return;
    // Ikki marta bosilishidan himoya (tugma qiymati yuborilgandan keyin o'chiriladi)
    setTimeout(function () {
      if (event.defaultPrevented) return; // yuborish to'xtatildi (tekshiruv, HTMX) — tugmalar faol qoladi
      // Faqat hozir faol tugmalar o'chiriladi va belgilanadi (data-locked): server o'chirib bergan tugmalar
      // (masalan, variant yo'q bo'lsa "Narxlarni yuborish") bfcache'dan qaytganda ham o'chiq qoladi — ui.js
      form.querySelectorAll("button[type=submit], button:not([type])").forEach(function (b) {
        if (b.disabled) return;
        b.disabled = true;
        b.setAttribute("data-locked", "1");
      });
    }, 0);
  });

  // ---- Sahifa ichida qidiruv ("Yana" menyusi, Biznes sozlamalari) ----
  // Lotin va kirill bir xil topiladi: "to'lov" = "tolov" = "тўлов", "yetkazish" = "етказиш"
  var CYR = { "а": "a", "б": "b", "в": "v", "г": "g", "ғ": "g", "д": "d", "е": "e", "ё": "yo", "ж": "j", "з": "z", "и": "i", "й": "y",
    "к": "k", "қ": "q", "л": "l", "м": "m", "н": "n", "о": "o", "ў": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f",
    "х": "h", "ҳ": "h", "ц": "s", "ч": "ch", "ш": "sh", "щ": "sh", "ъ": "", "ы": "i", "ь": "", "э": "e", "ю": "yu", "я": "ya" };
  function searchKey(text) {
    return (text || "").toLowerCase().replace(/[Ѐ-ӿ]/g, function (c) { return c in CYR ? CYR[c] : c; })
      .replace(/['’‘ʻʼ`´]/g, "").replace(/ye/g, "e").replace(/ts/g, "s").replace(/x/g, "h").replace(/\s+/g, " ").trim();
  }
  function each(selector, scope, fn) { Array.prototype.forEach.call(scope.querySelectorAll(selector), fn); }
  function itemKey(node) {
    if (!node._searchKey) node._searchKey = searchKey(node.textContent + " " + (node.getAttribute("data-search") || ""));
    return node._searchKey;
  }
  function panelSearch(input) {
    var words = searchKey(input.value).split(" ").filter(Boolean);
    var active = words.length > 0, total = 0;
    each("[data-search-group]", document, function (group) {
      var title = group.querySelector("[data-search-title]"), found = 0;
      var titleKey = title ? itemKey(title) : "";
      each("[data-search-item]", group, function (item) {
        var key = titleKey + " " + itemKey(item);
        var ok = words.every(function (w) { return key.indexOf(w) !== -1; });
        item.classList.toggle("is-filtered", active && !ok);
        if (ok && !item.hidden) found += 1;
      });
      group.classList.toggle("is-filtered", active ? !found : group.hasAttribute("data-search-only"));
      total += found;
    });
    each("[data-search-rest]", document, function (node) { node.classList.toggle("is-filtered", active); });
    each("[data-search-empty]", document, function (node) { node.classList.toggle("is-filtered", !active || total > 0); });
  }
  document.addEventListener("input", function (event) {
    if (event.target.matches && event.target.matches("[data-panel-search]")) panelSearch(event.target);
  });
  // Enter: natijalar allaqachon ekranda — telefonda klaviatura yopiladi
  document.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && event.target.matches && event.target.matches("[data-panel-search]")) {
      event.preventDefault();
      event.target.blur();
    }
  });
  // Orqaga qaytilganda brauzer maydondagi matnni tiklaydi — ro'yxat ham shunga mos bo'lsin
  window.addEventListener("pageshow", function () { each("[data-panel-search]", document, panelSearch); });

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

  // --- AI yordamchi: nomzodni tanlash → variant shaklini to'ldirish --------------------------
  // Hech narsa saqlanmaydi: maydonlar to'ldiriladi, narx hisobi (HTMX preview) yangilanadi, menejer tekshirib saqlaydi.
  var reducedMotion = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function quoteFormFor(prefix) {
    var forms = document.querySelectorAll("form[data-quote-form]");
    for (var i = 0; i < forms.length; i++) {
      var marker = forms[i].querySelector('input[name="_prefix"]');
      if (marker && marker.value === prefix) return forms[i];
    }
    return null;
  }

  function flashField(input) {
    var box = input.closest(".chip") || input.closest(".segmented > label") || input.closest(".field") || input;
    box.classList.remove("assist-filled");
    void box.offsetWidth; // animatsiyani qayta boshlash
    box.classList.add("assist-filled");
    setTimeout(function () { box.classList.remove("assist-filled"); }, 1800);
  }

  document.addEventListener("click", function (event) {
    var card = event.target.closest("[data-fill][data-prefix]");
    if (!card) return;
    var form = quoteFormFor(card.getAttribute("data-prefix"));
    if (!form) return;
    var values;
    try { values = JSON.parse(card.getAttribute("data-fill")); } catch (e) { return; }
    var last = null;
    Object.keys(values).forEach(function (name) {
      var fields = form.querySelectorAll('[name="' + name + '"]');
      if (!fields.length) return;
      var value = String(values[name]);
      if (fields[0].type === "radio") {
        fields.forEach(function (radio) {
          radio.checked = radio.value === value;
          if (radio.checked) { last = radio; flashField(radio); }
        });
        return;
      }
      var field = fields[0];
      if (field.tagName === "SELECT" && !Array.prototype.some.call(field.options, function (o) { return o.value === value; })) {
        return;
      }
      field.value = value;
      last = field;
      flashField(field);
    });
    var list = card.parentNode;
    if (list) list.querySelectorAll(".is-picked").forEach(function (c) { c.classList.remove("is-picked"); });
    card.classList.add("is-picked");
    if (last) {
      // Narx hisobini yangilash (shakldagi hx-trigger: input / change)
      last.dispatchEvent(new Event("input", { bubbles: true }));
      last.dispatchEvent(new Event("change", { bubbles: true }));
    }
    if (window.zapSegmentsRefresh) window.zapSegmentsRefresh(form);
    var anchor = form.querySelector(".form-group") || form;
    setTimeout(function () {
      anchor.scrollIntoView({ behavior: reducedMotion ? "auto" : "smooth", block: "start" });
    }, reducedMotion ? 0 : 220);
  });

  // "Omborda bor" usuli: chet eldan olib kelish maydonlari yashirinadi, muddat (qo'lda o'zgartirilmagan bo'lsa)
  // sozlamadagi ombor muddatiga almashadi va usul qaytarilsa — yana odatdagisiga.
  function stockUpdate(form) {
    var picked = form.querySelector('[name$="shipping_method"]:checked');
    var stock = !!picked && picked.value === "stock";
    form.querySelectorAll("[data-abroad-only]").forEach(function (box) { box.hidden = stock; });
    var from = form.querySelector('[name$="lead_time_min"]'), to = form.querySelector('[name$="lead_time_max"]');
    var other = form.getAttribute(stock ? "data-lead" : "data-lead-stock");
    var wanted = form.getAttribute(stock ? "data-lead-stock" : "data-lead").split(",");
    if (from && to && from.value + "," + to.value === other) { from.value = wanted[0]; to.value = wanted[1]; }
  }
  document.addEventListener("change", function (event) {
    if (event.target.matches('form[data-quote-form] [name$="shipping_method"]')) stockUpdate(event.target.closest("form"));
  });
  document.querySelectorAll("form[data-quote-form]").forEach(function (form) {
    var picked = form.querySelector('[name$="shipping_method"]:checked');
    if (picked && picked.value === "stock") stockUpdate(form);
  });

  // Oldindan to'lov foizi (partials/advance_percent.html): tez tanlash tugmalari va jonli summa.
  // Yaxlitlash serverdagi percent_of bilan bir xil (0,5 — yuqoriga).
  function percentUpdate(box) {
    var input = box.querySelector("[data-percent-input]");
    var out = box.querySelector("[data-percent-amount]");
    var percent = /^\d{1,3}$/.test(input.value.trim()) ? Number(input.value) : 0;
    var valid = percent >= 1 && percent <= 100;
    box.querySelectorAll("[data-percent]").forEach(function (b) {
      b.setAttribute("aria-pressed", Number(b.getAttribute("data-percent")) === percent ? "true" : "false");
    });
    input.setAttribute("aria-invalid", valid ? "false" : "true");
    var sum = Math.floor(Number(box.getAttribute("data-base")) * percent / 100 + 0.5);
    out.textContent = valid ? String(sum).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0") + " " + box.getAttribute("data-currency") : "—";
  }
  document.addEventListener("click", function (event) {
    var chip = event.target.closest("[data-percent]");
    if (!chip) return;
    var box = chip.closest("[data-percent-form]");
    box.querySelector("[data-percent-input]").value = chip.getAttribute("data-percent");
    percentUpdate(box);
  });
  document.addEventListener("input", function (event) {
    if (event.target.matches("[data-percent-input]")) percentUpdate(event.target.closest("[data-percent-form]"));
  });

  // Gorizontal chiplar: tanlangan chip ko'rinadigan joyda bo'lsin (masalan, "Rad etildi" ro'yxat oxirida)
  function revealSelectedChips() {
    document.querySelectorAll(".chips-scroll").forEach(function (row) {
      var current = row.querySelector("[aria-current], .is-selected");
      if (!current) return;
      var left = current.offsetLeft - row.offsetLeft;
      if (left + current.offsetWidth > row.clientWidth) row.scrollLeft = left - 16;
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", revealSelectedChips);
  else revealSelectedChips();
})();
