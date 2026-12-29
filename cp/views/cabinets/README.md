# Cabinets

Each lab is a cabinet with drawers, and each drawer is a stage. Work climbs: the first stage is the lowest drawer, and what is finished lies on the open shelf at the top. In front of the cabinets is your desk.

## How to read it

1. **Your desk.** Each study that waits has a red sheet with its code and how long it waits, and its question if there is room. When nothing waits, the desk is free and the chair is black.
2. **The red cables.** A cable leaves the front of a drawer, goes down beside the cabinet and over the floor to its sheet. A thick cable has waited longer: thin under one day, medium under two weeks, thick after that. No two cables cross.
3. **The drawers.** A drawer is pulled out when a study in it waits, runs or rests. It is blue only when the state says that an agent works there. In a cabinet at rest all drawers are grey.
4. **The papers in an open drawer.** One line for each time that reviewers sent the study back to this stage (at most 13 are drawn), in the colour of the study. No line: it was never sent back there.
5. **The shelf.** Finished studies, with their answers if there is room.
6. **The black edge of the desk** carries all labs: the runner, the tasks (filled can start, empty is on hold), data sets and runs. If the factory is stopped, the wheel is crossed out and the edge is no longer black. The screen on the desk shows the cost of the last seven days.

## How it grows

- Labs: one cabinet each, side by side, in the order of the state. Free places are dashed.
- Stages: the drawers share the height. If it is not enough, drawers without a study become flat and lose their names first. A drawer with a waiting or running study always keeps its name.
- In a small window a cabinet with little to show gives some of its width to one with much.
- Questions: with many of them the sheets lie in rows and show only code and time, and the screen leaves the desk.
- If nothing fits, the whole room gets smaller.
- On a phone the desk is at the top, the cabinets stand two in a row, and all cables climb between them.

## What is weak

- 9 labs with 12 questions in a small window are at the limit: some drawers have no name, and answers are not written out. With about 17 or more questions there, text falls under 12 px.
- When a drawer is flat, its papers stand side by side as short lines. They are harder to count.
- It does not show the cost of a study, its rounds at earlier stages, or which study took the place of an old one.
- The sheets lie in the order of their cables, not by importance.

`draw.ts` holds the room, `parts.ts` the small parts, `style.css` the paint.
