// One row for each study: the question, the answer and what is known about it, for finished, open, ended, replaced and outside
// studies. What the ledger does not say stays unknown, and words that no longer fit their state are not used.
import { test } from "node:test";
import assert from "node:assert/strict";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { figure, squares, strength } from "../lib/figure.ts";
import { days } from "../lib/home.ts";
import { stateWord } from "../lib/lab.ts";
import { successors } from "../lib/model.ts";
import { resultSide } from "../lib/results.ts";
import { outsideRow, questionOf, row, rows, splitAnswer } from "../lib/rows.ts";

const EVIL = `<img src=x onerror=alert(1)>"'`;
const dir = mkdtempSync(join(tmpdir(), "cp-rows-"));
const proj = (id: string, o: any = {}): any => ({ id, code: id.toUpperCase(), title: "A title", full: "", ask: "", lab: "L", kind: "project", belt: "r", state: "done", at: 9, count: "", words: {}, fresh: true, cost: { known: 40, unknown: 0, open: 0, n: 3 }, runs: 3, failed: 0, last: 50, reported: 60, ...o });
const model = (reports: Record<string, string> = {}): any => { for (const [id, t] of Object.entries(reports)) writeFileSync(join(dir, id), t); return { labName: () => "Moss Lab", reportFile: (id: string) => join(dir, id), reportSha: (id: string) => (reports[id] === undefined ? "" : `sha-${id}`), solved: (_: string, d: string) => (d === "empty" ? { ok: 0, n: 0 } : { ok: 2, n: 4 }), one: () => undefined, mainRun: () => "", all: () => [], words: { labs: {}, projects: {}, others: {} } }; };

test("the question of a study is a question whenever one is written", () => {
  assert.equal(questionOf({ title: "Does it rain?", ask: "Other?", full: "" }), "Does it rain?");
  assert.equal(questionOf({ title: "Rain study", ask: "Does it rain?", full: "" }), "Does it rain?");
  assert.equal(questionOf({ title: "A very long…", ask: "", full: "A very long title to its end" }), "A very long title to its end");
  assert.equal(questionOf({ title: "Rain study", ask: "", full: "" }), "Rain study");
  assert.deepEqual(splitAnswer("No. It predicted worse."), ["No.", "It predicted worse."]); assert.deepEqual(splitAnswer("About 1.5 times more."), ["About 1.5 times more.", ""]); assert.deepEqual(splitAnswer(""), ["", ""]);
});

test("a finished study: answer, outcome, evidence and figures hold only while the report is the one they were written for", () => {
  const words = (id: string, answer: string) => ({ answer, why: "Because.", evidence: "moderate", check: "all matched", report: `sha-${id}`, figure: { type: "x" }, caption: "C" }), m = model({ a: "# T", b: "# T", c: "# T", d: "# T" }), of = (id: string, answer: string) => row(m, proj(id, { words: words(id, answer) }), 5);
  const y = of("a", "Yes. It works."); assert.deepEqual([y.outcome, y.verdict, y.rest, y.why, y.evidence, y.checked, y.started, y.finished], ["yes", "Yes.", "It works.", "Because.", "moderate", true, 5, 60]);
  assert.equal(of("b", "No, not here.").outcome, "no"); assert.equal(of("c", "No difference larger than 1.5 times.").outcome, "answered", "no difference is not a no"); assert.equal(of("d", "Could not be tested. Too noisy.").outcome, "untested"); { const d = of("d", "Could not be tested. Too noisy."); assert.deepEqual([d.verdict, d.evidence], ["No answer.", ""], "no answer has no grade"); }
  const old = row(m, proj("a", { words: { ...words("a", "Yes. It works."), report: "older" } })); assert.deepEqual([old.checked, old.why, old.evidence, old.figure, old.checkNote, old.outcome], [false, "", "", null, "", "unknown"]); assert.ok(!old.answer.includes("It works"));
  const none = row(m, proj("zz")); assert.equal(none.outcome, "unknown"); assert.equal(none.evidence, "");
});

test("an open or ended study has no outcome, and its old words are not used", () => {
  const m = model(), run = row(m, proj("a", { state: "run", at: 3, reported: 0, words: { state: "Under way.", answer: "Yes." } })); assert.deepEqual([run.outcome, run.answer, run.finished, run.note, run.stage, run.of], ["", "", 0, "Under way.", "Design", 10]);
  const exp = proj("c1", { belt: "e", state: "pause", at: 2, reported: 0, count: "1/2", words: { answer: "In a small test yes.", groups: [{ label: "one", design: "d", cells: [] }, { label: "two", design: "empty", cells: [] }] } }), r = row(m, exp); assert.deepEqual([r.outcome, r.answer, r.squares], ["", "In a small test yes.", [{ label: "one", ok: 2, n: 4 }]]);
  assert.equal(row(m, { ...exp, fresh: false }).answer, "");
  assert.equal(row(m, proj("b", { state: "stop", words: { end: { head: "Too noisy." } } })).why, "Too noisy."); assert.equal(row(m, proj("b", { state: "stop", fresh: false, words: { end: { head: "Too noisy." } } })).why, "");
});

test("replaced studies name the one that took their place, and only one that exists", () => {
  const m = model(), of = (state: string, o: any = {}) => proj("k42", { state: "stop", words: { state, ...o } }), look = (p: any) => rows([{ m, projects: [p, proj("k44")] }]).find((r) => r.id === "k42")!.replacedBy;
  assert.equal(look(of("Small test done. Replaced by K44.")), "k44"); assert.equal(look(of("", { replaced: "K44" })), "k44"); assert.equal(look(of("Replaced by K99.")), ""); assert.equal(look(of("Replaced by K42.")), ""); assert.equal(look(of("Continues as K44")), "", "a study that goes on under a new code is still open");
});

test("every page says replaced only when that project exists", () => {
  const of = (id: string, state: string) => proj(id, { state: "stop", words: { state } }), ps = [of("k42", "Replaced by K44."), of("k43", "Replaced by K99."), of("k45", "Replaced by K45."), of("k46", "Replaced by B07."), proj("k44")]; successors(ps, ["b07", "B07"]);
  assert.deepEqual(ps.map(stateWord), ["replaced", "ended early", "ended early", "replaced", "finished"]);
});

test("the display area says the reason of an ended project once", () => {
  const r = { ...row(model(), proj("b", { state: "stop", words: { end: { head: "Too noisy." } } })) }; assert.ok(!resultSide(r).includes("Too noisy.")); assert.ok(resultSide({ ...r, state: "done", answer: "Yes." }).includes("Yes."));
});

test("a study from outside the factory: what nobody recorded stays unknown", () => {
  const r = outsideRow("b07", { code: "B07", title: "Knots", ask: "Do knots hold?", answer: "No. Not here.", evidence: "weak", date: "3 May" } as any);
  assert.deepEqual([r.href, r.outside, r.question, r.outcome, r.costText, r.cost, r.check, r.finished, r.dateText], ["/study/b07", true, "Do knots hold?", "no", "not known", null, null, 0, "3 May"]);
  assert.equal(outsideRow("x", {} as any).outcome, "unknown"); assert.equal(rows([], { b07: {} as any }).length, 1);
});

test("figures name no colour, and broken data draws nothing", () => {
  assert.equal(squares([{ label: "none", ok: 0, n: 0 }]), ""); assert.equal((squares([{ label: EVIL, ok: 2, n: 5 }]).match(/<i/g) || []).length, 5); assert.ok(!squares([{ label: EVIL, ok: 2, n: 5 }]).includes("<img"));
  assert.equal(strength("huge"), "Not rated"); assert.match(strength("moderate"), /Moderate/); assert.equal(figure(null), ""); assert.ok(!/#[0-9A-F]{6}/i.test(figure({ type: "ci", lo: -1, hi: 1, min: -2, max: 2, ref: 0, point: 0 } as any)));
});

test("what each of the last days cost has seven days", () => { assert.equal(days([{ stats: { runsSince: () => [] } } as any]).length, 7); });
