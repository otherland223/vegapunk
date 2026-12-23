// Loads the 3D floor in the look you picked. The switch is here only while the looks are compared.
(() => {
  const LOOKS = [["", "Workshop"], ["line", "Robot line"], ["works", "Steel works"], ["plant", "Modular plant"]];
  const root = document.getElementById("floor3d"), bar = root && root.querySelector(".bar3"); if (!root) return;
  let now = ""; try { now = localStorage.getItem("look") || ""; } catch { /* private window */ }
  if (!LOOKS.some((l) => l[0] === now)) now = "";
  const s = document.createElement("script"); s.src = `/static/floor3d${now ? "-" + now : ""}.js`; document.body.append(s);
  const g = document.createElement("div"); g.className = bar.firstElementChild.className; g.setAttribute("role", "group"); g.setAttribute("aria-label", "Look");
  for (const [k, name] of LOOKS) { const b = document.createElement("button"); b.type = "button"; b.textContent = name; b.setAttribute("aria-pressed", String(k === now)); b.addEventListener("click", (e) => { e.stopPropagation(); try { localStorage.setItem("look", k); } catch { return; } location.reload(); }); g.append(b); }
  bar.append(g);
})();
