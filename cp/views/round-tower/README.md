# Round tower

The factory as a round tower. On the roof is your place. Each ring under it is a lab, and each arch in a ring is a stage, from left to right. What is finished goes out to the balcony at the right.

## How to read it

1. **Under the roof.** Each study that waits has a red sheet with its code and how long it waits, and its question if there is room. When nothing waits, the wall is empty and the chair is black.
2. **The red cables.** A cable runs in the ledge under its ring to the left, climbs beside the tower and comes back to its sheet. A thick cable has waited longer: thin under one day, medium under two weeks, thick after that. No two cables cross.
3. **The rings.** A white ring has studies that run or wait. A grey one is at rest. An arch is blue only when the state says that an agent works there.
4. **How far.** The farther right a study stands in its ring, the nearer it is to the balcony. Lines around a study count its rounds at this stage (at most 13 are drawn).
5. **The black band in the base** carries all labs: the runner, the tasks (filled can start, empty is on hold), runs and data sets. If the factory is stopped, the wheel is crossed out and the band is no longer black.

## How it grows

- Labs: one ring each, in the order of the state. A ring gets the height at which most of its names can be read. No labs: one dashed ring with room for a lab.
- Stages: an arch is as wide as its name and its studies need. If names do not fit, arches without a study become narrow and lose theirs first. An arch with a waiting or running study always keeps its name.
- With many labs the roof gets low, the base gets one line, and studies from outside of the labs move from the ground to a shelf at the right.
- Questions: with many of them the sheets hang in rows and show only code and time.
- If nothing fits, the whole tower gets smaller.
- On a phone each ring has two or more rows of arches, the last stage is an arch too, and all cables go up in one line at the left.

## What is weak

- A tower is tall and a window is wide. In a small window with 6 or more labs, some arches without a study have no name, and the questions are not written out.
- 9 labs with 12 questions in a small window are at the limit. With about 14 or more questions there, text falls under 12 px.
- The state of a lab in words at the left is left out when its ring is low.
- It does not show the cost of a study, its rounds at earlier stages, or which study took the place of an old one.
- The sheets hang in the order of their cables, not by importance.

`draw.ts` holds the tower, `parts.ts` the small parts and the furniture, `style.css` the paint.
