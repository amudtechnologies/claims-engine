(function () {
  "use strict";

  // The detail page's tabs: the two scopes (judicial_deposits/_scope.html)
  // and, inside each, the chart cards (_chart_tabs.html). Without this
  // script every panel shows, one under the other, under its own heading;
  // with it, the panels become tabs (arrow keys move between them). A block
  // only drives its own tabs, never those of a block nested inside it.
  // `data-jdr-initial` names the tab that opens first (default: the first).
  function own(block, selector) {
    return Array.prototype.filter.call(block.querySelectorAll(selector), function (node) {
      return node.closest("[data-jdr-tabs]") === block;
    });
  }

  function init() {
    document.querySelectorAll("[data-jdr-tabs]").forEach(function (block) {
      var tablist = own(block, "[data-jdr-tablist]")[0];
      var tabs = own(block, "[data-jdr-tab]");
      var panels = own(block, "[data-jdr-panel]");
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

      var initial = parseInt(block.getAttribute("data-jdr-initial") || "0", 10);
      block.classList.add("is-tabbed");
      tablist.hidden = false;
      select(initial >= 0 && initial < tabs.length ? initial : 0, false);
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

    // A link to "#jd-publicaciones" lands on the list, now visible again.
    if (window.location.hash) {
      var target = document.getElementById(window.location.hash.slice(1));
      if (target) target.scrollIntoView();
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
