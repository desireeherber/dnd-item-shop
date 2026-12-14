document.addEventListener("DOMContentLoaded", function () {
  var catSelect = document.getElementById("category_select");
  var catCustom = document.getElementById("category_custom");
  if (catSelect && catCustom) {
    var sync = function () {
      catCustom.style.display = catSelect.value === "__custom__" ? "block" : "none";
    };
    catSelect.addEventListener("change", sync);
    sync();
  }

  var insBtn = document.getElementById("insert-table");
  var desc = document.getElementById("description");
  if (insBtn && desc) {
    insBtn.addEventListener("click", function () {
      var tpl = "\n| Spalte 1 | Spalte 2 |\n| --- | --- |\n| Zelle | Zelle |\n";
      var start = desc.selectionStart, end = desc.selectionEnd;
      desc.value = desc.value.slice(0, start) + tpl + desc.value.slice(end);
      desc.focus();
      desc.selectionStart = desc.selectionEnd = start + tpl.length;
    });
  }

  var linkBtn = document.getElementById("insert-link");
  if (linkBtn && desc) {
    linkBtn.addEventListener("click", function () {
      var start = desc.selectionStart, end = desc.selectionEnd;
      var sel = desc.value.slice(start, end);
      if (!sel) { return; }
      var url = prompt("Link-URL (https://…):", "https://");
      if (!url || !/^https?:\/\//i.test(url)) { return; }
      desc.value = desc.value.slice(0, start) + "[" + sel + "](" + url + ")" + desc.value.slice(end);
      desc.focus();
    });
  }

  var form = document.getElementById("filter-form");
  if (!form) return;

  var debounce = null;
  form.addEventListener("input", function (e) {
    if (e.target.matches("input[type=search]")) {
      clearTimeout(debounce);
      debounce = setTimeout(function () { form.submit(); }, 450);
      return;
    }
    if (e.target.matches("input[type=checkbox], input[type=radio], select")) {
      form.submit();
    }
  });
});
