// Reports are Markdown written by agents. This turns the small part of Markdown they use into HTML. All text is escaped
// first and only the tags below are ever written, so a report cannot put markup, a script or a remote picture on the page.
import { esc } from "./html.ts";

function inline(s: string): string {
  const code: string[] = [];
  let t = s.replace(/`([^`]+)`/g, (_, c) => { code.push(`<code>${esc(c)}</code>`); return `\u0001${code.length - 1}\u0001`; });
  t = esc(t).replace(/!\[([^\]]*)\]\([^)]*\)/g, "[picture: $1]")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, '<a href="$2" rel="noreferrer noopener" target="_blank">$1</a>')
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>").replace(/(^|[^*\w])\*([^*\s][^*]*)\*(?![*\w])/g, "$1<em>$2</em>");
  return t.replace(/\u0001(\d+)\u0001/g, (_, i) => code[Number(i)] ?? "");
}

export function markdown(src: string): string {
  const lines = src.replace(/\u0001/g, "").replace(/\r/g, "").split("\n"), out: string[] = [];
  const cells = (l: string) => l.trim().replace(/^\||\|$/g, "").split("|").map((c) => c.trim());
  for (let i = 0; i < lines.length;) {
    const l = lines[i];
    let m: RegExpMatchArray | null;
    if (!l.trim()) { i++; continue; }
    if (/^\s*```/.test(l)) {
      const buf: string[] = [];
      for (i++; i < lines.length && !/^\s*```/.test(lines[i]); i++) buf.push(lines[i]);
      i++; out.push(`<pre>${esc(buf.join("\n"))}</pre>`); continue;
    }
    if ((m = l.match(/^(#{1,6})\s+(.*)$/))) { const n = Math.min(4, m[1].length); out.push(`<h${n}>${inline(m[2])}</h${n}>`); i++; continue; }
    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(l)) { out.push("<hr>"); i++; continue; }
    if (l.includes("|") && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1] || "")) {
      const head = cells(l), rows: string[][] = [];
      for (i += 2; i < lines.length && lines[i].includes("|") && lines[i].trim(); i++) rows.push(cells(lines[i]));
      out.push(`<div class="wide" tabindex="0" role="group" aria-label="Table"><table><thead><tr>${head.map((c) => `<th>${inline(c)}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c) => `<td>${inline(c)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
      continue;
    }
    if ((m = l.match(/^\s*([-*+]|\d+[.)])\s+/))) {
      const tag = /\d/.test(m[1]) ? "ol" : "ul", items: string[] = [];
      for (; i < lines.length && lines[i].trim(); i++) {
        const k = lines[i].match(/^\s*(?:[-*+]|\d+[.)])\s+(.*)$/);
        if (k) items.push(k[1]); else items[items.length - 1] += " " + lines[i].trim();
      }
      out.push(`<${tag}>${items.map((x) => `<li>${inline(x)}</li>`).join("")}</${tag}>`); continue;
    }
    const buf: string[] = [], quote = /^\s*>/.test(l);
    for (; i < lines.length && lines[i].trim() && (buf.length === 0 || !/^(#{1,6}\s|\s*```|\s*([-*+]|\d+[.)])\s)/.test(lines[i])); i++) buf.push(lines[i].replace(/^\s*>\s?/, "").trim());
    out.push(quote ? `<blockquote>${inline(buf.join(" "))}</blockquote>` : `<p>${inline(buf.join(" "))}</p>`);
  }
  return out.join("\n");
}
