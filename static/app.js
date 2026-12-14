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
