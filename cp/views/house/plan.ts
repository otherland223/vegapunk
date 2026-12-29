// What a room of the house says, from rich to plain. The widths and heights come from grid() in the kit.
import { type GridMode, type Says } from "../kit.ts";

const says = (cost: Says["cost"], topic: number, state: Says["state"], back: boolean): Says => ({ cost, topic, state, back });
const LINES: Says[] = [says(true, 3, true, true), says(true, 3, "answers", true), says("below", 4, "answers", true), says(true, 2, false, true), says(true, 2, "answers", false), says(true, 3, false, false), says("below", 3, false, false), says(false, 3, false, false), says("below", 0, "answers", true), says("below", 0, false, true), says("below", 0, false, false), { ...says(false, 0, false, false), small: true }];
export const MODES: GridMode[] = LINES.flatMap((f) => (f.small ? [{ f, squeeze: true }] : [{ f, squeeze: false }, { f, squeeze: true }]));
