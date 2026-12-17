// Keyboard shortcuts. In the Mac app the menu bar handles ⌘1–9 and ⌘R as well
// (it runs the same clicks), so these matter mostly in a browser.
//
//   ⌘1 … ⌘8   the tabs, in sidebar order        (Ctrl+1 … 8 outside a Mac)
//   ⌘9        Connection
//   ⌘R        refresh your data                 (⇧⌘R reloads the page)
//   Esc       back, on a detail page
//   ?         the list of shortcuts
(function () {
  const TABS = ["home", "review", "work", "hobbies", "people", "habits", "chat", "about"];

  function click(id) {
    const el = document.getElementById(id);
    if (el) { el.click(); return true; }
    return false;
  }
  window.personalAgentGo = function (n) {           // used by the Mac app's menu
    return click(n === 9 ? "nav-connection" : "nav-" + TABS[n - 1]);
  };
  window.personalAgentRefresh = function () { return click("pa-refresh"); };

  document.addEventListener("keydown", function (e) {
    const t = e.target;
    const typing = t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable);
    const mod = e.metaKey || e.ctrlKey;
    if (mod && !e.altKey && !e.shiftKey && /^[1-9]$/.test(e.key)) {
      if (window.personalAgentGo(Number(e.key))) e.preventDefault();
      return;
    }
    if (mod && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "r") {
      if (window.personalAgentRefresh()) e.preventDefault();
      return;
    }
    if (typing || mod || e.altKey) return;
    if (e.key === "Escape") {
      if (document.querySelector("[role=dialog]")) return;   // a dialog closes itself
      if (click("pa-back")) e.preventDefault();
    } else if (e.key === "?") {
      if (click("pa-shortcuts")) e.preventDefault();
    }
  });
})();
