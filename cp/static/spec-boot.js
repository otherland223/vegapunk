// Render the spec's diagrams with the pinned local Mermaid copy. A diagram that fails shows its source.
(function () {
  if (!window.mermaid) return;
  const dark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  window.mermaid.initialize({ startOnLoad: false, securityLevel: "strict", theme: dark ? "dark" : "default" });
  window.mermaid.run({ querySelector: "pre.mermaid", suppressErrors: true });
})();
