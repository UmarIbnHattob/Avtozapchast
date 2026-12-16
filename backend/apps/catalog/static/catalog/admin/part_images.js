/* Admin: qism rasmlari qatori — "asosiy rasm" faqat bitta (radio kabi) va yangi tanlangan fayl darhol ko'rinadi. */
(function () {
  'use strict';

  function rowOf(el) { return el.closest('tr, .inline-related'); }

  document.addEventListener('change', function (event) {
    var el = event.target;
    if (!(el instanceof HTMLInputElement)) return;

    if (el.type === 'checkbox' && /-is_primary$/.test(el.name) && el.checked) {
      document.querySelectorAll('input[type="checkbox"][name$="-is_primary"]').forEach(function (other) {
        if (other !== el && other.name.indexOf('images') !== -1) other.checked = false;
      });
    }

    if (el.type === 'file' && /-image$/.test(el.name) && el.files && el.files[0]) {
      var row = rowOf(el);
      var cell = row && row.querySelector('td.field-preview p, td.field-preview, .field-preview .readonly');
      if (!cell) return;
      var img = cell.querySelector('img');
      if (!img) {
        cell.textContent = '';
        img = document.createElement('img');
        img.width = 96; img.height = 96; img.alt = '';
        img.style.cssText = 'width:96px;height:96px;object-fit:contain;border-radius:8px;background:#EAF0FA;display:block';
        cell.appendChild(img);
      }
      var url = URL.createObjectURL(el.files[0]);
      img.onload = function () { URL.revokeObjectURL(url); };
      img.src = url;
    }
  });
})();
