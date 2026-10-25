// Live updates and owner actions. Every action is one POST with a fresh request id. The server and the
// factory CLI decide. Buttons are disabled until the answer arrives.
(function () {
  const live = document.getElementById("live");
  function setLive(t, cls) { if (live) { live.textContent = t; live.className = "live " + (cls || ""); } }
  async function refresh() {
    for (const el of document.querySelectorAll("[data-frag]")) {
      try {
        const r = await fetch(el.getAttribute("data-frag"), { credentials: "same-origin" });
        if (r.ok) el.innerHTML = await r.text();
      } catch (e) { /* the next event retries */ }
    }
  }
  if (window.EventSource) {
    const es = new EventSource("/events");
    es.addEventListener("hello", () => setLive("live", "ok"));
    es.addEventListener("ledger", (e) => {
      const d = JSON.parse(e.data);
      setLive("live, read " + new Date(d.read * 1000).toLocaleTimeString(), "ok");
      refresh();
    });
    es.addEventListener("spec", () => { if (location.pathname === "/spec") location.reload(); });
    es.onerror = () => setLive("disconnected, retrying", "bad");
  }
  document.addEventListener("click", async (ev) => {
    const b = ev.target.closest("button[data-action]");
    if (!b) return;
    const action = b.getAttribute("data-action");
    const args = {};
    for (const k of ["record", "choice", "task", "project"]) if (b.hasAttribute("data-" + k)) args[k] = b.getAttribute("data-" + k);
    if (b.hasAttribute("data-sha")) args.body_sha = b.getAttribute("data-sha");
    const box = b.closest(".point");
    const note = box ? box.querySelector("input.note") : null;
    if (note && note.value) args.note = note.value;
    if (["stop", "cancel", "pause"].includes(action)) {
      const reason = prompt("Reason (it goes into the decision record):", "");
      if (reason === null) return;
      args.reason = reason;
    } else if (["resume", "requeue", "unpause"].includes(action)) {
      args.reason = "from the control plane";
    }
    const all = (box || document).querySelectorAll("button[data-action]");
    all.forEach((x) => (x.disabled = true));
    try {
      const r = await fetch("/api/action", { method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-Factory-CP": "1" },
        body: JSON.stringify({ action, args, request: crypto.randomUUID() }) });
      const d = await r.json();
      const why = (d.out && (d.out.why || d.out.effect)) || d.why || "";
      setLive(action + ": " + d.status + (why ? " (" + why + ")" : ""), d.status === "applied" ? "ok" : "bad");
    } catch (e) {
      setLive(action + ": no answer from the server", "bad");
    }
    all.forEach((x) => (x.disabled = false));
    refresh();
  });
})();
