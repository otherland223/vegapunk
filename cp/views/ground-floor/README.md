# Ground floor

The factory as an exact floor plan of one building. In the middle is the hall with your desk. Left and right are the wings, one for each lab. A wing has one room for each stage of the lab, in reading order: first the upper row, then the lower row. The last room holds the finished studies.

## How to read it

1. **Your desk.** Each study that waits has a red sheet on the desk with its code and how long it waits, and its question if there is room. With nothing to answer the desk is free, and the places for sheets are empty.
2. **The red lines.** A line leads from the sheet through the corridor into the room where the study stands. A thick line has waited longer: thin under one day, medium under two weeks, thick after that. No two lines cross.
3. **Blue rooms.** A run is going on there. Only studies that the state calls running are blue. If the factory is stopped, the runner is crossed out.
4. **The wings.** The place of a study shows how far it is. Rings around a study count its rounds at this stage; many rings mean that it goes back again and again (at most 13 are drawn). Grey: rests. White: finished. Dashed: ended.
5. **The shared rooms.** Data sets, runs and money of the last seven days, the runner, and the tasks: a filled square can start, an empty one is on hold.

## How it grows

- Any number of labs: they fill the left side first, then the right. With few labs the rest of the ground shows the outline of a wing that is not built.
- Any number of stages: the plan tries every way to cut them into two rows and keeps the one where most names can be read. If there is no room for all names, empty rooms lose theirs first. A room with a waiting or running study always keeps its name.
- Any number of questions: large text for few, small text for more, then only code and time. The most important ones keep their words longest. If one column is full there are two.
- If a plan cannot fit, the whole drawing gets a little smaller. With nine labs this starts at about twenty questions in a small window; then the text falls just under 12 px.
- On a phone the wings lie one under the other, and one main corridor at the side leads all lines up to the desk.

## What it does not show

The cost of one study, its rounds at earlier stages, which study took the place of an old one, and the topic where there is no room for it. The sheets lie in the order in which the lines arrive, not by importance.

`draw.ts` holds the plan, `furniture.ts` the furniture, `style.css` the paint.
