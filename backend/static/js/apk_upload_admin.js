/* Admin: APK yuklash jarayoni (foizda). Katta fayl (150 MB gacha) sekin internetda bir necha daqiqa yuklanadi —
   oddiy forma yuborishda brauzer hech narsa ko'rsatmaydi va foydalanuvchi sahifani yopib qo'yishi mumkin.
   Forma XHR bilan yuboriladi (upload.onprogress); javob: qayta yo'naltirish — shu manzilga o'tiladi,
   aks holda (forma xatolari) javob sahifasi ko'rsatiladi. XHR/FormData bo'lmasa — oddiy yuborish. */
(function () {
  "use strict";

  function init() {
    var input = document.querySelector("input[type=file][data-apk-upload]");
    if (!input || !input.form || !window.FormData || !window.XMLHttpRequest) return;
    var form = input.form;
    var t = function (name) { return input.getAttribute("data-i18n-" + name) || ""; };

    var box = document.createElement("div");
    box.setAttribute("role", "status");
    box.setAttribute("aria-live", "polite");
    box.style.cssText = "margin-top:8px;display:grid;gap:4px;max-width:420px";
    var bar = document.createElement("progress");
    bar.max = 100;
    bar.value = 0;
    bar.style.cssText = "width:100%;height:12px";
    bar.hidden = true;
    var text = document.createElement("span");
    box.appendChild(bar);
    box.appendChild(text);
    input.parentNode.appendChild(box);

    input.addEventListener("change", function () {
      var file = input.files && input.files[0];
      bar.hidden = true;
      text.textContent = file ? t("selected").replace("%(mb)s", (file.size / 1048576).toFixed(1)) : "";
    });

    var submitter = null;
    form.addEventListener("click", function (e) {
      var btn = e.target.closest && e.target.closest("input[type=submit], button[type=submit], button:not([type])");
      if (btn) submitter = btn;
    });

    form.addEventListener("submit", function (e) {
      if (!input.files || !input.files.length) return; // fayl tanlanmagan — oddiy yuborish (forma xatosi chiqadi)
      e.preventDefault();
      var data = new FormData(form);
      var btn = e.submitter || submitter;
      if (btn && btn.name) data.append(btn.name, btn.value || "1");
      var url = form.getAttribute("action") || window.location.href;
      var buttons = form.querySelectorAll("input[type=submit], button");
      Array.prototype.forEach.call(buttons, function (b) { b.disabled = true; });
      bar.hidden = false;
      bar.value = 0;
      text.textContent = t("progress").replace("%(percent)s", "0").replace("%%", "%");

      var xhr = new XMLHttpRequest();
      xhr.open("POST", url);
      xhr.upload.onprogress = function (ev) {
        if (!ev.lengthComputable) return;
        var pct = Math.floor((ev.loaded / ev.total) * 100);
        bar.value = pct;
        text.textContent = t("progress").replace("%(percent)s", String(pct)).replace("%%", "%");
      };
      xhr.upload.onload = function () {
        bar.removeAttribute("value"); // noaniq holat: server faylni tekshiryapti
        text.textContent = t("processing");
      };
      xhr.onload = function () {
        var target = new URL(url, window.location.href);
        var final = xhr.responseURL ? new URL(xhr.responseURL) : target;
        if (xhr.status < 400 && (final.pathname !== target.pathname || final.search !== target.search)) {
          window.location.assign(final.href); // saqlandi — Django qayta yo'naltirdi
          return;
        }
        // Forma xatolari (yoki "Saqlash va yana qo'shish") — javob sahifasini ko'rsatamiz
        document.open();
        document.write(xhr.responseText);
        document.close();
      };
      xhr.onerror = function () {
        Array.prototype.forEach.call(buttons, function (b) { b.disabled = false; });
        bar.hidden = true;
        text.textContent = t("failed");
      };
      xhr.send(data);
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
