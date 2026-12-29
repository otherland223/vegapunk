# Under one deck

A section through the factory, from the roof to the ground. On top is the deck with your room. Under it stand the labs, each one as a vaulted house. Work climbs in a house: the first stage is at the left of the ground floor, the last one is under the roof, and there the finished studies stand.

## How to read it

1. **Your room.** Each study that waits has a red sheet with its code and how long it waits, and its question if there is room. When nothing waits, the room is free and the chair is black.
2. **The red cables.** A cable goes from the sheet through the floor of your room, down beside a house, and in the floor under a room to the study. A thick cable has waited longer: thin under one day, medium under two weeks, thick after that. No two cables cross.
3. **The houses.** A white house has studies that run or wait. A grey one is at rest. A room is blue only when the state says that an agent works there.
4. **How high.** The floor on which a study stands shows how far it is. Rings around a study count its rounds at this stage (at most 13 are drawn).
5. **The black line at the bottom** carries all labs: the runner, the tasks (filled can start, empty is on hold), the data sets. If the factory is stopped, the lever in your room is down, the wheel is crossed out and the line is no longer black.

## How it grows

- Labs: the drawing tries grids of houses and keeps the one where most names can be read. The order never changes. A place without a lab is a dashed vault.
- Stages: each house finds its own number of floors. If names do not fit, rooms without a study lose theirs first. A room with a waiting or running study always keeps its name.
- With more than six labs the vaults are squarer, and in a small window the title moves into your room.
- Questions: with many of them the sheets stand in two or three rows and show only code and time.
- If nothing fits, the whole section gets smaller.
- On a phone the houses stand one under the other, and all cables go up in one shaft at the left.

## What is weak

- The 9 labs with 12 questions in a small window are at the limit: many rooms without a study have no name. With about 15 or more questions there, text falls under 12 px.
- It does not show the cost of a study, its rounds at earlier stages, or which study took the place of an old one.
- The sheets lie in the order of their cables, not by importance.

`draw.ts` holds the section, `parts.ts` the small parts and the furniture, `style.css` the paint.
