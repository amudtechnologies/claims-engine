/* The header (templates/base.html): its border once the page scrolls, the
   «Soluciones» dropdown and the phone menu. Without this script the footer
   carries the same links. */
(function () {
  "use strict";

  var header = document.querySelector("[data-nav]");
  if (!header) return;

  function onScroll() { header.classList.toggle("is-stuck", window.scrollY > 8); }
  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  // Dropdown: opens on hover with a mouse, on click otherwise.
  var dropdown = header.querySelector("[data-dropdown]");
  var trigger = dropdown.querySelector("button");
  var panel = dropdown.querySelector(".nav-panel");
  var hovered = false;
  function openPanel(open) {
    panel.classList.toggle("is-open", open);
    trigger.setAttribute("aria-expanded", open ? "true" : "false");
  }
  dropdown.addEventListener("pointerenter", function (event) {
    if (event.pointerType === "mouse") { hovered = true; openPanel(true); }
  });
  dropdown.addEventListener("pointerleave", function (event) {
    if (event.pointerType === "mouse") { hovered = false; openPanel(false); }
  });
  trigger.addEventListener("click", function () {
    openPanel(hovered || !panel.classList.contains("is-open"));
  });
  dropdown.addEventListener("focusout", function (event) {
    if (!dropdown.contains(event.relatedTarget)) openPanel(false);
  });

  // Phone menu.
  var burger = header.querySelector("[data-burger]");
  var drawer = document.getElementById("nav-drawer");
  function openDrawer(open) {
    drawer.classList.toggle("is-open", open);
    burger.setAttribute("aria-expanded", open ? "true" : "false");
    burger.setAttribute("aria-label", open ? "Cerrar el menú" : "Abrir el menú");
    document.body.style.overflow = open ? "hidden" : "";
  }
  burger.addEventListener("click", function () {
    openDrawer(!drawer.classList.contains("is-open"));
  });
  drawer.addEventListener("click", function (event) {
    if (event.target.closest("a")) openDrawer(false);
  });
  window.matchMedia("(min-width: 861px)").addEventListener("change", function () { openDrawer(false); });

  document.addEventListener("keydown", function (event) {
    if (event.key !== "Escape") return;
    if (panel.classList.contains("is-open")) openPanel(false);
    if (drawer.classList.contains("is-open")) { openDrawer(false); burger.focus(); }
  });

  // «Consultar» on a page with its own search: go to it and start typing.
  var field = document.querySelector("#buscar input[name=nit]");
  if (field) {
    document.querySelectorAll('a[href="#buscar"]').forEach(function (link) {
      link.addEventListener("click", function () {
        openDrawer(false);
        var still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
        setTimeout(function () { field.focus({ preventScroll: true }); }, still ? 0 : 650);
      });
    });
  }
})();
