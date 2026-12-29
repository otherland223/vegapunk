// A visualization that breaks the rules on purpose. test/views.test.ts must find every fault in it. Do not copy it.
import { readFileSync } from "node:fs";
import type { Draw } from "../kit.ts";

let calls = 0;
const draw: Draw = (s, size) => {
  if (false) { fetch("/api/action"); readFileSync("/etc/hostname"); }
  const xs = s.labs.flatMap((l) => l.studies), seen = xs.slice(1);
  return { h: size.phone ? 900 : size.h + 200, label: "", marks: seen.map((x, i) => ({ id: x.id, what: "study" as const, x: 10 + i * 4, y: 10, w: 30, h: 20 })),
    svg: `<text x="5" y="20" font-size="9" font-weight="500">Is it new?</text><text x="8" y="22" font-size="13" font-weight="500">Analysis of ${calls++ % 2}…</text><g id="same" onclick="alert(1)" fill="#ff0000">${seen.map((x) => `<g data-for="${x.id}" class="need"><a href="/project/${x.id}"><rect x="1" y="1" width="9" height="9"/></a></g>`).join("")}</g><text x="${size.w - 10}" y="60" font-size="13" font-weight="500">Runs out of the picture</text>` };
};
export default draw;
