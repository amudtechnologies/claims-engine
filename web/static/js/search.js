(function () {
  "use strict";

  // Visual progress for the (server-rendered) lookup: the form still submits
  // normally; this only shows that work is under way and guards double submits.
  document.querySelectorAll("[data-search-form]").forEach(function (form) {
    var status = form.querySelector("[data-search-status]");
    var button = form.querySelector("button[type=submit]");

    form.addEventListener("submit", function () {
      if (!form.checkValidity() || form.classList.contains("is-loading")) return;
      form.classList.add("is-loading");
      button.setAttribute("aria-busy", "true");
      if (status) status.textContent = "Consultando…";
    });
  });

  // Scope selector of a search (home/_search_again.html): the checked radio
  // sets the form's destination and the lead above it. Hidden until wired,
  // so without this script the search keeps its default destination.
  document.querySelectorAll("[data-search-scope]").forEach(function (group) {
    var form = document.getElementById(group.getAttribute("data-search-scope"));
    if (!form) return;
    var lead = group.closest("section") && group.closest("section").querySelector("[data-scope-lead]");
    group.querySelectorAll("input[type=radio]").forEach(function (radio) {
      radio.addEventListener("change", function () {
        if (!radio.checked) return;
        form.setAttribute("action", radio.getAttribute("data-action"));
        if (lead) lead.textContent = radio.getAttribute("data-lead");
      });
    });
    group.hidden = false;
  });

  // Consent checkboxes under a search (home/_search_consent.html): the
  // browser's own "required" message, in our words.
  document.querySelectorAll(".search-consent input[type=checkbox]").forEach(function (box) {
    box.addEventListener("invalid", function () {
      box.setCustomValidity(box.checked ? "" : "Marque esta casilla si desea continuar.");
    });
    box.addEventListener("change", function () { box.setCustomValidity(""); });
  });

  // Back/forward cache restores the page in its loading state.
  window.addEventListener("pageshow", function (event) {
    if (!event.persisted) return;
    document.querySelectorAll("[data-search-form].is-loading").forEach(function (form) {
      form.classList.remove("is-loading");
      var button = form.querySelector("button[type=submit]");
      if (button) button.removeAttribute("aria-busy");
    });
  });
})();
