// One-time login: the token comes in the URL fragment (never sent to the server in a URL), is posted once,
// and the fragment is removed from the address bar and the history.
(async function () {
  const m = location.hash.match(/t=([0-9a-f]{48})/);
  history.replaceState(null, "", "/login");
  const msg = document.getElementById("msg");
  if (!m) { msg.textContent = "No login token. Run factory-cp open in a terminal."; return; }
  const r = await fetch("/login", { method: "POST", headers: { "Content-Type": "application/json", "X-Factory-CP": "1" },
                                     body: JSON.stringify({ token: m[1] }) });
  if (r.ok) location.replace("/"); else msg.textContent = "The login token is not valid (it works once). Run factory-cp open again.";
})();
