document.addEventListener("DOMContentLoaded", function () {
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
