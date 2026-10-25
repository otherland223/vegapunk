// The spec page only reloads when the spec file changes. It has no owner actions.
(function () {
  if (!window.EventSource) return;
  const es = new EventSource("/events");
  es.addEventListener("spec", () => location.reload());
})();
