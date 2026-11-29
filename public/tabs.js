/* Tabs: show one panel at a time in a box that has several (the comparison with the paper).

   In the page, a tab list is a <div role="tablist" hidden> of <button role="tab" aria-controls="ID">,
   and each panel is an element with that id and role="tabpanel". Without JavaScript the tab list
   stays hidden and every panel shows, one after another. With it, the tab list appears, the first
   tab's panel shows and the others are hidden. Click a tab, or use the arrow keys (and Home / End)
   on a focused tab, to switch. code/test_orr.py runs this file in a pretend page.
*/

var Tabs = (function () {
  "use strict";

  function setUp(list, doc) {
    var tabs = Array.prototype.slice.call(list.querySelectorAll('[role="tab"]'));
    var panels = tabs.map(function (tab) { return doc.getElementById(tab.getAttribute("aria-controls")); });
    if (!tabs.length || panels.some(function (p) { return !p; })) return null;   // leave a broken box as it is: everything shows

    function select(index, focus) {
      tabs.forEach(function (tab, n) {
        var on = n === index;
        tab.setAttribute("aria-selected", on ? "true" : "false");
        tab.tabIndex = on ? 0 : -1;               // only the chosen tab is in the Tab-key order; arrows move between tabs
        panels[n].hidden = !on;
      });
      if (focus) tabs[index].focus();
    }

    tabs.forEach(function (tab, n) {
      tab.addEventListener("click", function () { select(n, false); });
      tab.addEventListener("keydown", function (e) {
        var to = e.key === "ArrowRight" ? (n + 1) % tabs.length
               : e.key === "ArrowLeft" ? (n - 1 + tabs.length) % tabs.length
               : e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : -1;
        if (to < 0) return;
        e.preventDefault();
        select(to, true);
      });
    });
    list.hidden = false;
    select(0, false);
    return { select: select };
  }

  function start(doc) {
    return Array.prototype.map.call(doc.querySelectorAll('[role="tablist"]'), function (list) { return setUp(list, doc); });
  }

  if (typeof document !== "undefined") start(document);
  return { start: start };
})();
