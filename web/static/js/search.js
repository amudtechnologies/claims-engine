(function () {
  "use strict";

  // Every document-number search (home/_search_form.html). The form submits
  // normally to the server; with this script the number is grouped as it is
  // typed, what is missing is said inside the form, and the button shows
  // progress. Without it, the browser's own `required` checks apply.
  var MIN = 5, MAX = 15; // as home/contact.py and the numbers in the data

  function group(digits) { return digits.replace(/\B(?=(\d{3})+$)/g, "."); }
  function digitsOf(text) { return text.replace(/\D/g, ""); }

  document.querySelectorAll("[data-search-form]").forEach(function (form) {
    var field = form.querySelector("input[name=nit]");
    var button = form.querySelector("button[type=submit]");
    var label = button.querySelector(".btn-label");
    var status = form.querySelector("[data-search-status]");
    var numberMessage = form.querySelector("[data-message=number]");
    var consentMessage = form.querySelector("[data-message=consent]");
    var boxes = Array.prototype.slice.call(form.querySelectorAll("input[type=checkbox]"));
    form.noValidate = true;

    function showNumber(message) {
      form.classList.toggle("is-invalid", !!message);
      numberMessage.textContent = message;
      field.setAttribute("aria-invalid", message ? "true" : "false");
    }
    function numberProblem() {
      var length = digitsOf(field.value).length;
      if (!length) return "Ingrese un NIT o una cédula";
      if (length < MIN) return "El número debe tener al menos " + MIN + " dígitos";
      if (length > MAX) return "El número no puede tener más de " + MAX + " dígitos";
      return "";
    }
    function consentGiven() {
      var left = boxes.filter(function (box) { return !box.checked; }).length;
      form.classList.toggle("is-unaccepted", left > 0);
      consentMessage.textContent = !left ? "" :
        (left > 1 ? "Acepte ambos documentos" : "Falta aceptar un documento") + " para continuar";
      return !left;
    }

    field.addEventListener("input", function () {
      var raw = field.value;
      var before = digitsOf(raw.slice(0, field.selectionStart)).length;
      var letters = /[^\d.\-\s]/.test(raw);
      var digits = digitsOf(raw);
      field.value = group(digits);
      // The caret stays after the same digit.
      var position = 0, seen = 0;
      while (seen < before && position < field.value.length) {
        if (/\d/.test(field.value[position++])) seen++;
      }
      field.setSelectionRange(position, position);
      var recheck = digits.length > MAX || (form.classList.contains("is-invalid") && digits);
      showNumber(letters ? "Escriba solo números" : recheck ? numberProblem() : "");
    });
    field.addEventListener("blur", function () { if (field.value) showNumber(numberProblem()); });
    boxes.forEach(function (box) {
      box.addEventListener("change", function () {
        if (form.classList.contains("is-unaccepted")) consentGiven();
      });
    });

    form.addEventListener("submit", function (event) {
      if (form.classList.contains("is-loading")) { event.preventDefault(); return; }
      var problem = numberProblem();
      var accepted = consentGiven();
      showNumber(problem);
      if (problem || !accepted) {
        event.preventDefault();
        (problem ? field : boxes.filter(function (box) { return !box.checked; })[0]).focus();
        return;
      }
      field.value = digitsOf(field.value); // the address carries only the number
      form.classList.add("is-loading");
      button.setAttribute("aria-busy", "true");
      label.textContent = "Consultando";
      status.textContent = "Consultando…";
    });

    // Coming back with the browser's button finds the form ready again.
    window.addEventListener("pageshow", function () {
      form.classList.remove("is-loading");
      button.removeAttribute("aria-busy");
      label.textContent = "Consultar";
      status.textContent = "";
      field.value = group(digitsOf(field.value));
    });
  });

  // Scope selector of a search: the checked radio sets the form's destination
  // and the lead above it. Hidden until wired, so without this script the
  // search keeps its default destination.
  document.querySelectorAll("[data-search-scope]").forEach(function (scope) {
    var form = document.getElementById(scope.getAttribute("data-search-scope"));
    if (!form) return;
    var section = scope.closest("section");
    var lead = section && section.querySelector("[data-scope-lead]");
    scope.querySelectorAll("input[type=radio]").forEach(function (radio) {
      radio.addEventListener("change", function () {
        if (!radio.checked) return;
        form.setAttribute("action", radio.getAttribute("data-action"));
        if (lead) lead.textContent = radio.getAttribute("data-lead");
      });
    });
    scope.hidden = false;
  });
})();
