// The fixed cases that every visualization must hold. All names are invented. try.ts shows them, test/views.test.ts checks them.
import type { Lab, Leg, Sign, Stage, State, Study, TeamKind } from "./kit.ts";

const NOW = 1_800_000_000, H = 3600, D = 86400;
const st = (...xs: (string | [string, Sign])[]): Stage[] => xs.map((x) => (typeof x === "string" ? { name: x, sign: "" } : { name: x[0], sign: x[1] }));
const LONG = st(["Question", "desk"], ["Is it new?", "shelf"], ["Data", "cabinets"], ["Design", "board"], ["Data access", "door"], ["Analysis", "screen"], ["Claims", "cards"], ["Check", "scales"], ["Writing", "typewriter"], ["Review", "table"], ["Reported", "rest"]);
const TEST = st(["Small test review", "board"], ["Small test runs", "flask"], ["Main study review", "desk"], ["Main study runs", "racks"], ["Export", "paper"], ["Finished", "rest"]);
const SOFT = st(["Requirements", "paper"], ["Design", "board"], ["Tests", "tubes"], ["Build", "crane"], ["Verify", "scales"], ["Release", "open door"], ["Released", "rest"]);
type Bit = Partial<Study> & { code: string };
const study = (n: number, b: Bit): Study => ({ id: `lab-${b.code.toLowerCase()}`, short: "", title: `A longer title of ${b.code} that no drawing needs to show`, state: "rest", stage: n, rounds: [], cost: 12, question: null, since: 0, last: NOW - n * D, answer: "", after: "", ...b });
const lab = (name: string, stages: Stage[], xs: [number, Bit][], o: Partial<Lab> = {}): Lab => ({ key: `${name}/${o.note || ""}`, name, note: "", busy: false, stages, studies: xs.map(([n, b]) => { const s = study(n, b); s.rounds = stages.map((_, i) => s.rounds[i] || 0); return s; }).sort((a, b) => a.stage - b.stage), ...o });
const at = (i: number, k: number) => { const r: number[] = []; r[i] = k; return r; };
const ask = (text: string, hours: number, kind: "decision" | "fault" | "signature" | "start" = "decision"): Partial<Study> => ({ state: "wait", question: { text, kind }, since: NOW - hours * H });
function state(labs: Lab[], o: Partial<State> = {}): State {
  const xs = labs.flatMap((l) => l.studies), out = study(0, { code: "B07", short: "Knots by hand", state: "done", answer: "Yes" });
  return { now: NOW, stopped: false, labs, outside: [out], waiting: xs.filter((x) => x.state === "wait").sort((a, b) => a.since - b.since).map((x) => x.id), running: xs.filter((x) => x.state === "run").map((x) => x.id), queue: { ready: 9, held: 14 }, record: { runs: 730, data: 11, days: [22, 35, 0, 18, 47, 12, 30], month: 145 }, ...o };
}
const today = (): Lab[] => [
  lab("Wandering Moss Lab", LONG, [[6, { code: "W21", short: "Slow moss", rounds: [0, 0, 2, 1, 0, 3, 2], cost: 54, ...ask("Does W21 claim too much? Keep the claim, or make it smaller?", 31) }], [3, { code: "W24", short: "Colour of shade", rounds: at(3, 2), cost: 17 }], [10, { code: "W09", short: "A wall in winter", state: "done", answer: "Yes", rounds: at(9, 4), cost: 122 }]]),
  lab("Paper Boats Lab", LONG, [[8, { code: "P03", short: "Which fold floats", state: "run", since: NOW - 4100, rounds: at(5, 4), cost: 88 }], [1, { code: "P05", short: "Boats in rain", cost: 3 }], [10, { code: "P07", short: "Big sheets, small sheets", state: "done", answer: "No" }], [3, { code: "P08", short: "Two folds at once", state: "ended" }], [10, { code: "P11", short: "The last metre", state: "done", answer: "Answered" }]]),
  lab("Paper Boats Lab", TEST, [[1, { code: "P20", short: "Wax or no wax", state: "run", since: NOW - 900, rounds: at(0, 3), cost: 7 }], [3, { code: "P22", short: "One crew or three", rounds: at(0, 5), cost: 24, ...ask("Start the main study of P22?", 11, "signature") }], [2, { code: "P23", short: "Long or short keel", state: "ended", cost: 41 }]], { note: "Experiments" }),
  lab("Night Train Lab", LONG, [[4, { code: "N31", short: "Sleep between towns", rounds: at(3, 4), cost: 21, ...ask("The archive wants a contract for N31. Sign it, or take other data?", 200) }], [5, { code: "N33", short: "Late trains", rounds: at(5, 2), cost: 45 }], [10, { code: "N35", short: "Window or aisle", state: "done", answer: "Could not be tested" }], [7, { code: "N36", short: "A quiet carriage", state: "ended", after: "N33" }], [2, { code: "Y41", short: "Bees and corners", rounds: at(1, 2), cost: 9 }], [0, { code: "Y42" }]]),
  lab("Kettle Tools Lab", SOFT, [[4, { code: "R51", short: "Kettle timer", rounds: at(3, 12), cost: 310 }]])];
// a factory after some months: five wait, nothing runs, finished studies came back at most stages, and one lab of seven stages has many rounds in a row
const worn = (): Lab[] => [
  lab("Wandering Moss Lab", LONG, [[6, { code: "W21", short: "Slow moss", rounds: [1, 0, 2, 1, 0, 3, 7], cost: 97, ...ask("Give W21 four more review rounds at claims, or stop it?", 46) }], [3, { code: "W24", short: "Colour of shade", rounds: [0, 2, 1, 9], cost: 38, ...ask("The design of W24 came back nine times. Change the question, or stop it?", 160) }], [10, { code: "W09", short: "A wall in winter", state: "done", answer: "Yes", rounds: [1, 0, 3, 2, 0, 4, 1, 1, 0, 4], cost: 122 }]]),
  lab("Paper Boats Lab", LONG, [[8, { code: "P03", short: "Which fold floats", rounds: [2, 1, 0, 3, 0, 4, 1, 2, 3], cost: 143 }], [0, { code: "P05", short: "Boats in rain", rounds: [3], cost: 6 }], [10, { code: "P07", short: "Big sheets, small sheets", state: "done", answer: "No", rounds: [0, 1, 2, 5, 0, 2, 3, 0, 1, 7], cost: 185 }], [3, { code: "P08", short: "Two folds at once", state: "ended", rounds: [2, 1, 0, 4] }], [10, { code: "P11", short: "The last metre", state: "done", answer: "A weak sign that it is", rounds: [0, 0, 1, 2, 0, 8, 1, 0, 0, 3], cost: 64 }]]),
  lab("Paper Boats Lab", TEST, [[1, { code: "P20", short: "Wax or no wax", rounds: at(0, 3), cost: 49 }], [4, { code: "P22", short: "One crew or three", rounds: [6, 0, 1], cost: 105, ...ask("Runs of P22 broke off three times. Go on?", 58, "fault") }], [2, { code: "P23", short: "Long or short keel", state: "ended", cost: 41 }]], { note: "Experiments" }),
  lab("Night Train Lab", LONG, [[4, { code: "N31", short: "Sleep between towns", rounds: [1, 2, 1, 4], cost: 26, ...ask("The archive wants a contract for N31. Sign it, or take other data?", 720) }], [5, { code: "N33", short: "Late trains", rounds: [0, 1, 0, 2, 0, 5], cost: 71 }], [10, { code: "N35", short: "Window or aisle", state: "done", answer: "Could not be tested", rounds: [0, 2, 4, 1, 1, 3, 0, 0, 1, 2], cost: 58 }], [7, { code: "N36", short: "A quiet carriage", state: "ended", after: "N33", rounds: [1, 0, 1, 2, 0, 3, 1, 4] }], [2, { code: "Y41", short: "Bees and corners", rounds: [0, 2, 5], cost: 19 }], [0, { code: "Y42", rounds: [2] }]]),
  lab("Kettle Tools Lab", SOFT, [[4, { code: "R51", short: "Kettle timer", rounds: [5, 9, 4, 12], cost: 455, ...ask("How should the kettle timer go on?", 980) }], [1, { code: "R54", short: "Cup counter", rounds: [2, 3], cost: 22 }]])];
// projects with a plan. One team, before the lab has made its job; two teams, the second one works; two teams, you decide between them; three teams, all done
const legs = (now: number, ...ks: TeamKind[]): Leg[] => ks.map((k, i) => ({ name: { d: "Discovery", r: "Research", s: "Software", e: "Experiment" }[k], kind: k, state: i < now ? "past" : i === now ? "now" : "later", cost: i > now ? null : 9 }));
const own = (name: string, stages: Stage[], n: number, b: Bit, team: string) => lab(`${name}, ${team}`, stages, [[n, { title: `${name} and a few more words of the title`, short: name, ...b }]], { project: team });
const FIND = st(["Look around", "shelf"], ["Ideas", "cards"], ["Try out", "flask"], ["Choose", "scales"], ["You decide", "desk"], ["Handed over", "rest"]);
const teams = (): Lab[] => [
  lab("Wandering Moss Lab", LONG, [[6, { code: "W21", short: "Slow moss", rounds: [0, 0, 2, 1, 0, 3, 2], cost: 54, ...ask("Does W21 claim too much? Keep the claim, or make it smaller?", 31) }], [10, { code: "W09", short: "A wall in winter", state: "done", answer: "Yes", rounds: at(9, 4), cost: 122 }]]),
  own("Compare two recipes", [{ name: "Reads the goal", sign: "desk" }, ...SOFT], 0, { code: "RECIPE", state: "run", since: NOW - 300, cost: 0 }, "Software"),
  own("Weigh a small boat", SOFT, 2, { code: "BOAT", state: "run", since: NOW - 1900, rounds: at(1, 3), cost: 31, teams: legs(1, "d", "s") }, "Software"),
  own("Count birds by ear", FIND, 4, { code: "BIRDS", rounds: at(3, 2), cost: 12, teams: legs(0, "d", "s"), ...ask("Go on with the ear trainer, change direction, or stop?", 26) }, "Discovery"),
  own("A clock for tides", SOFT, 6, { code: "TIDES", state: "done", answer: "Works", cost: 88, teams: legs(3, "d", "r", "s") }, "Software")];
const TOPIC = ["Moss at night", "Rivers and memory", "Which lamp is right", "Slow trains", "Two kinds of rain", "Words for colours", "Maps without north", "Bees in the attic", "How long is short", "Reading a tide"], CASES = ["Yes", "No", "Answered", "No difference", "Could not be tested"];
function crowd(names: [string, Stage[]][], total: number, waits: number, runs: number, seed: number): Lab[] {
  const r = () => (seed = (seed * 16807) % 2147483647) / 2147483647, labs = names.map(([n, s]) => lab(n, s, [])), sum = () => labs.reduce((a, l) => a + l.studies.length, 0);
  const here = ([l, n]: [Lab, number]) => l.studies.filter((x) => x.stage === n).length, open = (k: string) => labs.flatMap((l) => l.studies).filter((x) => x.state === k).length;
  for (let i = 0; sum() < total; i++) { const w = open("wait") < waits, u = !w && open("run") < runs, done = !w && !u && r() < 0.4, k = r();
    // of three random places the emptiest one: a crowd spreads, and only some places are full
    const [l, n] = [0, 1, 2].map((): [Lab, number] => { const l = labs[Math.floor(r() * labs.length)], end = l.stages.length - 1; return [l, done ? end : Math.floor(r() * end)]; }).sort((a, b) => here(a) - here(b))[0];
    l.studies.push(...lab("", l.stages, [[n, { code: `${"DEFGHKLM"[i % 8]}${10 + i}`, short: TOPIC[i % 10], rounds: at(n, Math.floor(k * 10)), cost: Math.round(k * 150), ...(w ? ask(`Which way should ${"DEFGHKLM"[i % 8]}${10 + i} go from here?`, Math.round(4 + k * 500), i % 4 ? "decision" : "fault") : u ? { state: "run", since: NOW - Math.round(k * 9000) } : done ? { state: "done", answer: CASES[i % 5] } : { state: k < 0.2 ? "ended" : "rest" }) }]]).studies); l.studies.sort((a, b) => a.stage - b.stage || (a.code < b.code ? -1 : 1)); }
  return labs;
}
const healthy = today().map((l) => ({ ...l, studies: l.studies.map((x) => (x.state === "wait" ? { ...x, state: "run" as const, question: null, since: NOW - 2 * H } : x)) }));
const SOME: [string, Stage[]][] = [["Wandering Moss Lab", LONG], ["Paper Boats Lab", LONG], ["Paper Boats Lab", TEST], ["Night Train Lab", LONG], ["Kettle Tools Lab", SOFT], ["Cloud Lab", LONG]];
export const CASES_OF: Record<string, State> = {
  "today": state(today()),
  "worn, five wait": state(worn(), { queue: { ready: 23, held: 61 }, record: { runs: 1290, data: 13, days: [31, 0, 44, 26, 9, 0, 15], month: 190 } }),
  "nothing waits": state(healthy),
  "12 wait, 5 run": state(crowd(SOME, 45, 12, 5, 87)),
  "9 labs, 60 studies": state(crowd([...SOME, ["Bridges Lab", LONG], ["Letter Lab", LONG], ["Shadow Lab", LONG]], 60, 6, 3, 199)),
  "projects of teams": state(teams()),
  "unknown stages": state([lab("Glass Workshop", st("Sand", "Fire", "Slow cooling in the oven", "Polish", "Sold"), [[1, { code: "G01", short: "Green bottle", ...ask("Is the fire hot enough?", 30) }], [2, { code: "G02", short: "Window", state: "run", since: NOW - 600 }], [4, { code: "G03", state: "done", answer: "Yes" }]]), lab("One Room Lab", st("Everything", "Finished"), [[0, { code: "R1", state: "run", since: NOW - 60 }]]),
    lab("A Laboratory With A Very Long Name", st(...Array.from({ length: 14 }, (_, i) => `Step ${i + 1}`)), [[6, { code: "V07", short: "A topic as long as it is", ...ask("Who carries the seventh step of the fourteen steps to the next room?", 900, "signature") }], [12, { code: "V13" }]])], { outside: [], record: { runs: 3, data: null, days: [0, 0, 0, 0, 0, 0, 0], month: 0 }, queue: { ready: 0, held: 0 } }),
  "no labs": state([], { outside: [], record: { runs: 0, data: null, days: [0, 0, 0, 0, 0, 0, 0], month: 0 }, queue: { ready: 0, held: 0 } }) };
