// The theme of this browser, set before the first paint. It follows the setting of the system until the reader chooses with the switch, and the
// choice stays. Dark is the look of a browser that says nothing. This file stands in the head and blocks for a moment on purpose.
(() => {
  const root = document.documentElement, light = matchMedia("(prefers-color-scheme: light)"), read = () => { try { return localStorage.getItem("theme"); } catch { return null; } };
  let mine = read();   // "light", "dark", or nothing: then the system decides
  const show = () => { if (mine === "light" || (mine !== "dark" && light.matches)) delete root.dataset.theme; else root.dataset.theme = "dark"; };
  show(); light.addEventListener("change", show);
  document.addEventListener("click", (e) => { if (!e.target.closest("[data-theme-switch]")) return; mine = root.dataset.theme === "dark" ? "light" : "dark"; show(); try { localStorage.setItem("theme", mine); } catch { /* private window */ } });
  addEventListener("storage", (e) => { if (e.key === "theme" || e.key === null) { mine = read(); show(); } });   // the other tabs follow
})();
