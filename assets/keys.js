// Keyboard shortcuts. In the Mac app the menu bar handles ⌘1–9 and ⌘R as well
// (it runs the same clicks), so these matter mostly in a browser.
//
//   ⌘1 … ⌘8   the tabs, in sidebar order        (Ctrl+1 … 8 outside a Mac)
//   ⌘9        Connection
//   ⌘R        refresh your data                 (⇧⌘R reloads the page)
//   Esc       back, on a detail page
//   ← →       the day before / after (Habits)
//   ?         the list of shortcuts
// Holding ⌘ (Ctrl) shows the keys next to the tabs.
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

  // Holding ⌘ (or Ctrl) shows each tab's key in the sidebar; letting go hides them.
  const root = document.documentElement;
  function showKeys(on) { root.classList.toggle("pa-mod", !!on); }
  window.personalAgentKeys = showKeys;               // the Mac app reports ⌘/Ctrl itself (always right)
  document.addEventListener("keydown", function (e) {
    if (e.key === "Meta" || e.key === "Control") showKeys(true);
  }, true);
  document.addEventListener("keyup", function (e) {
    if (e.key === "Meta" || e.key === "Control" || !(e.metaKey || e.ctrlKey)) showKeys(false);
  }, true);
  // a missed key-up (⌘-Tab to another app, a menu taking the key) must not leave them showing
  window.addEventListener("blur", function () { showKeys(false); });
  document.addEventListener("visibilitychange", function () { showKeys(false); });
  document.addEventListener("mousemove", function (e) { if (!(e.metaKey || e.ctrlKey)) showKeys(false); });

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
    } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      if (document.querySelector("[role=dialog]")) return;
      const b = document.getElementById(e.key === "ArrowLeft" ? "pa-prev-day" : "pa-next-day");
      if (b && !b.disabled) { b.click(); e.preventDefault(); }
    } else if (e.key === "?") {
      if (click("pa-shortcuts")) e.preventDefault();
    }
  });

  // On a phone the app stays open for days: coming back to it after a while refreshes the data.
  let seen = Date.now();
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState !== "visible") { seen = Date.now(); return; }
    if (window.matchMedia("(pointer: coarse)").matches && Date.now() - seen > 15 * 60 * 1000)
      setTimeout(window.personalAgentRefresh, 1500);          // once the page has reconnected
  });
})();
