// The interface of the visualizations, and the only file a visualization may import (README.md in this folder).
// A visualization is one function: it gets the state of the factory and a size, and gives back a drawing with marks.
// It knows no lab and no stage by name: all names come with the state.
import { wide } from "../lib/type.ts";
import type { Leg } from "./teams.ts";
export { wide };
export * from "./forms.ts";   // room, name plate, bar, hatching and legend, drawn as docs/IDENTITY.md says
export * from "./grid.ts";    // rows of labs and columns that they share
export * from "./teams.ts";   // the mark of a project on which more than one team works
export * from "./lines.ts";   // projects as plates on lines or in rooms, for the two start views

// ---------- what a visualization gets ----------
// Where a word is "" or a number is null, the ledger does not say. Times are seconds since 1970, money is US dollars.
export type State = {
  now: number;            // use this as the time, never the clock
  stopped: boolean;       // the owner has stopped the factory: nothing new starts. This must be visible
  labs: Lab[];            // the order never changes for another reason than a new lab
  outside: Study[];       // made by hand, outside the factory and in no lab: all of them are finished
  waiting: string[];      // the ids of the studies that wait for the owner, the most important first
  running: string[];      // the ids of the studies on which an agent works now
  queue: { ready: number; held: number };       // tasks that can start now, and tasks that wait for something else
  record: { runs: number; data: number | null; days: number[]; month: number };   // runs ever, data sets, dollars of the last seven days (the last one is today), dollars of this month
};
export type Lab = {
  key: string; name: string;
  note: string;           // what tells it from a lab with the same name, such as "Experiments"
  kind?: string;          // what kind of lab it is, such as "Research": labs of one kind go through the same stages
  busy: boolean;          // the lab works on ideas of its own, without a study
  project?: string;       // the lab was made for one project: the name of its team
  stages: Stage[];        // in their order; the last one is where finished studies stand. Any number, any names
  studies: Study[];
};
export type Stage = { name: string; sign: Sign };
// What a stage is about, for furniture and symbols. A new lab kind may use "" everywhere, and a view must hold for that.
export const SIGNS = ["desk", "shelf", "cabinets", "board", "door", "screen", "cards", "scales", "typewriter", "table", "flask", "racks", "paper", "tubes", "crane", "open door", "rest"] as const;
export type Sign = (typeof SIGNS)[number] | "";
export type Study = {
  id: string;             // the name of the study for marks and data-for; never shown
  code: string;           // "M30", at most 6 letters
  short: string;          // its topic, at most 24 letters, or ""
  title: string;
  state: "wait" | "run" | "rest" | "done" | "ended";   // waits for the owner, an agent works, nothing happens, finished, ended early or replaced
  stage: number;          // its place in lab.stages
  rounds: number[];       // for each stage: how often reviewers sent it back there
  cost: number | null;
  question: Question | null;   // set exactly when state is "wait"
  since: number;          // since when it waits or runs; 0 when not known
  last: number;           // its last run or the day it finished; 0 when not known
  answer: string;         // of a finished study, or of a small test that is done: "Yes", "No difference". At most 24 letters
  after: string;          // of a replaced study: the code of the one that took its place
  tight?: boolean;        // its drawing has no room for a tile for each team (teams.ts): one tile with their number stands there
  teams?: Leg[];          // only when more than one team works on it, in their order. Its lab and its stages are those of the present team. codeText() draws them
};
export type Question = { text: string; kind: "decision" | "fault" | "signature" | "start" };

// ---------- what it gives back ----------
export type Size = { name: "broad" | "wide" | "mid" | "slim" | "large"; w: number; h: number; phone: boolean; id: string };   // every id in the drawing starts with id
export const SIZES: Omit<Size, "id">[] = [
  { name: "broad", w: 1240, h: 780, phone: false },  // a window of 1920 x 1080
  { name: "wide", w: 928, h: 704, phone: false },    // a window of 1440 x 900, scaled up with a larger one
  { name: "mid", w: 820, h: 690, phone: false },     // a window of 1280 x 800
  { name: "slim", w: 350, h: 0, phone: true },       // a phone: any height
  { name: "large", w: 1600, h: 900, phone: false }]; // the picture to keep; it comes without topics, questions and answers
export type Drawing = {
  h: number;              // the height it needs: at most size.h, on a phone as much as it wants. The width is size.w
  label: string;          // one sentence for people who do not see the drawing
  svg: string;            // the content of an <svg>, without the <svg> itself
  marks: Mark[];          // where each study is. The frame puts click, keyboard, focus and selection there
  doors?: Door[];         // where a line from a question beside the drawing may come in. Without them the start page draws no lines
};
export type Door = { id: string; x: number; y: number; lane: number };   // the line comes from the left at the height lane, turns at x and ends at y
export type Mark = { id: string; what: "study" | "question" | "lab"; x: number; y: number; w: number; h: number };
export type Draw = (s: State, size: Size) => Drawing;

// ---------- helpers ----------
export const esc = (s: unknown) => String(s ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
export const n = (v: number) => String(Math.round(v * 10) / 10);
export type Weight = 500 | 600 | 700;
export type Type = { size?: number; weight?: Weight; anchor?: "start" | "middle" | "end"; cls?: string };
// all text goes through here: the test measures it by the numbers that stand on it
export const text = (x: number, y: number, s: string, o: Type = {}) => `<text x="${n(x)}" y="${n(y)}" font-size="${o.size || 13}" font-weight="${o.weight || 500}"${o.anchor && o.anchor !== "start" ? ` text-anchor="${o.anchor}"` : ""}${o.cls ? ` class="${o.cls}"` : ""}>${esc(s)}</text>`;
// The colour of a lab, the same in every drawing and on the page: a class that sets --t. A lab that also runs experiments keeps its colour.
const TONES = ["laba", "labb", "labc", "labd", "labe", "labf"];
export const tone = (labs: { name: string }[], name: string) => TONES[Math.max(0, [...new Set(labs.map((l) => l.name))].indexOf(name)) % TONES.length];
export function wrap(s: string, max: number, size = 13, weight: Weight = 500): string[] {   // whole words only; a word that is wider than max stands alone
  const out: string[] = []; for (const w of s.split(/\s+/).filter(Boolean)) { const i = out.length - 1; if (i >= 0 && wide(`${out[i]} ${w}`, size, weight) <= max) out[i] += ` ${w}`; else out.push(w); }
  return out;
}
export const longest = (xs: string[], size = 13, weight: Weight = 500) => Math.max(0, ...xs.map((x) => wide(x, size, weight)));
// Projects that rest need the name of their stage as well: a drawing that names it only for those that wait or work asks this. Many of them would fill the picture
export const resting = (xs: Study[]): Study[] => { const v = xs.filter((x) => x.state === "rest"); return v.length < 4 ? v : []; };
export const studies = (s: State): Study[] => [...s.labs.flatMap((l) => l.studies), ...s.outside];
export const back = (x: Study) => x.rounds.reduce((a, b) => a + b, 0);
export const plural = (k: number, one: string, many = `${one}s`) => `${k.toLocaleString("en-US")} ${k === 1 ? one : many}`;
export { span } from "../lib/html.ts";   // how long something waits, in the words of the pages
export const money = (v: number | null) => (v === null ? "cost not known" : v > 0 && v < 1 ? "under $1" : `$${Math.round(v).toLocaleString("en-US")}`);
const WORD = ["No", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve"];
export const count = (k: number) => WORD[k] || k.toLocaleString("en-US");
// "Four studies wait for you. One runs."
export function headline(s: State): { waits: string; runs: string } {
  const w = s.waiting.length, r = s.running.length;
  return { waits: w ? `${count(w)} ${w === 1 ? "waits" : "wait"} for you` : "Nothing waits for you", runs: s.stopped ? "The factory is stopped" : r ? `${count(r)} ${r === 1 ? "runs" : "run"}` : "Nothing runs" };
}
