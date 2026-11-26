(function () {
  "use strict";

  // The detail page's chart tabs (judicial_deposits/_chart_tabs.html).
  // Without this script every panel shows, one under the other, under its
  // own title; with it, the panels become tabs (arrow keys move between them).
  function init() {
    document.querySelectorAll("[data-jdr-tabs]").forEach(function (block) {
      var tablist = block.querySelector("[data-jdr-tablist]");
      var tabs = Array.prototype.slice.call(block.querySelectorAll("[data-jdr-tab]"));
      var panels = Array.prototype.slice.call(block.querySelectorAll("[data-jdr-panel]"));
      if (!tablist || tabs.length < 2 || tabs.length !== panels.length) return;

      function select(index, focus) {
        tabs.forEach(function (tab, i) {
          var on = i === index;
          tab.setAttribute("aria-selected", on ? "true" : "false");
          tab.tabIndex = on ? 0 : -1;
          panels[i].hidden = !on;
        });
        if (focus) tabs[index].focus();
      }

      block.classList.add("is-tabbed");
      tablist.hidden = false;
      select(0, false);
      tabs.forEach(function (tab, i) {
        tab.addEventListener("click", function () { select(i, false); });
        tab.addEventListener("keydown", function (event) {
          var next = null;
          if (event.key === "ArrowRight") next = (i + 1) % tabs.length;
          if (event.key === "ArrowLeft") next = (i - 1 + tabs.length) % tabs.length;
          if (event.key === "Home") next = 0;
          if (event.key === "End") next = tabs.length - 1;
          if (next !== null) {
            event.preventDefault();
            select(next, true);
          }
        });
      });
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
