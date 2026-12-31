// What a visualization can tell, and what each one really tells. A picture does not get to claim it: one kind of information is changed in the
// state, and when the drawing stays the same to the last letter, the picture does not carry it. The test compares this with view.toml.
import { SIZES, type Draw, type State, type Study } from "../views/kit.ts";
import { fitting } from "./viewcheck.ts";

const DAY = 86400;
const each = (s: State, f: (x: Study) => Study): State => ({ ...s, labs: s.labs.map((l) => ({ ...l, studies: l.studies.map(f) })), outside: s.outside.map(f) });
const live = (x: Study) => x.state === "rest" || x.state === "run" || x.state === "wait";
const sum = (x: Study) => x.rounds.reduce((a, b) => a + b, 0);
// all its returns at one stage, another one than before: the number stays, the place does not
const moved = (x: Study): Study => { const all = sum(x), was = x.rounds.findIndex((r) => r > 0); return all && x.stage > 0 ? { ...x, rounds: x.rounds.map((_, i) => (i === (was === 0 ? Math.min(x.stage, x.rounds.length - 1) : 0) ? all : 0)) } : x; };

export type Kind = { key: string; name: string; what: string; change: (s: State) => State };
export const KINDS: Kind[] = [
  { key: "stage", name: "Stage", what: "at which stage each project is", change: (s) => { let one = false; return each(s, (x) => (!one && x.state === "rest" && x.stage > 0 ? ((one = true), { ...x, stage: x.stage - 1 }) : x)); } },
  { key: "state", name: "State", what: "whether it waits, runs, rests or ended", change: (s) => { let one = false; return each(s, (x) => (!one && x.state === "rest" ? ((one = true), { ...x, state: "ended" as const }) : x)); } },
  { key: "topic", name: "Topic", what: "what the project is about", change: (s) => each(s, (x) => (x.short ? { ...x, short: `${x.short.slice(0, -1)}q` } : x)) },
  { key: "question", name: "Question", what: "what it asks you", change: (s) => each(s, (x) => (x.question ? { ...x, question: { ...x.question, text: "Zebra" } } : x)) },
  { key: "waiting", name: "Waiting time", what: "for how long it waits or runs", change: (s) => each(s, (x) => (x.since ? { ...x, since: x.since - 3 * DAY } : x)) },
  { key: "quiet", name: "Last activity", what: "when something happened there last", change: (s) => each(s, (x) => (x.last ? { ...x, last: x.last - 40 * DAY } : x)) },
  { key: "answer", name: "Answer", what: "what a finished project found", change: (s) => each(s, (x) => (x.answer ? { ...x, answer: "Zebra" } : x)) },
  { key: "returns", name: "Sent back", what: "how often reviewers sent it back", change: (s) => each(s, (x) => (live(x) && sum(x) ? { ...x, rounds: x.rounds.map((r) => (r ? r + 1 : 0)) } : x)) },
  { key: "where", name: "Sent back where", what: "at which stage it was sent back", change: (s) => each(s, (x) => (live(x) ? moved(x) : x)) },
  { key: "cost", name: "Cost", what: "what the project cost", change: (s) => each(s, (x) => (x.cost ? { ...x, cost: x.cost * 3 } : x)) },
  { key: "teams", name: "Teams", what: "which teams work on it together", change: (s) => each(s, ({ teams: _, ...x }) => x) },
  { key: "after", name: "Replaced by", what: "which project took its place", change: (s) => each(s, (x) => (x.after ? { ...x, after: "Z99" } : x)) },
  { key: "queue", name: "Tasks in line", what: "how many tasks can start", change: (s) => ({ ...s, queue: { ready: s.queue.ready + 7, held: s.queue.held + 7 } }) },
  { key: "record", name: "Whole factory", what: "runs, data and money of all labs together", change: (s) => ({ ...s, record: { runs: s.record.runs + 777, data: (s.record.data || 0) + 7, days: s.record.days.map((d) => d * 3 + 7), month: s.record.month * 3 + 7 } }) },
];
// yes: in each case. room: in some, so it goes when the factory is full. no: never. Only cases that hold this information count.
export type Carries = Record<string, "yes" | "room" | "no">;
export function carries(raw: Draw, css: string, cases: State[]): Carries {
  const size = { ...SIZES.find((z) => z.name === "broad")!, id: "c-" }, svg = (s: State) => fitting(raw, s, size, css).svg, plain = cases.map(svg);
  return Object.fromEntries(KINDS.map((k) => { const seen = cases.flatMap((s, i) => { const t = k.change(s); return JSON.stringify(t) === JSON.stringify(s) ? [] : [svg(t) !== plain[i]]; });
    return [k.key, seen.length && seen.every(Boolean) ? "yes" : seen.some(Boolean) ? "room" : "no"]; }));
}
