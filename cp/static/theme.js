// The theme of this browser, set before the first paint: this file stands in the head and blocks for a moment on purpose.
(() => {
  const root = document.documentElement, read = () => { try { return localStorage.getItem("theme") === "dark"; } catch { return false; } }, set = (dark) => { if (dark) root.dataset.theme = "dark"; else delete root.dataset.theme; };
  set(read());
  document.addEventListener("click", (e) => { if (!e.target.closest("[data-theme-switch]")) return; const dark = root.dataset.theme !== "dark"; set(dark); try { localStorage.setItem("theme", dark ? "dark" : "light"); } catch { /* private window */ } });
  addEventListener("storage", (e) => { if (e.key === "theme") set(e.newValue === "dark"); });   // the other tabs follow
})();
