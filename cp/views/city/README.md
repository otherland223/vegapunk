# City

A city as an architect draws it: an elevation of the streets with thin lines, the ground cut through, and your room under the street.

## How to read it

1. **The towers** are the studies. Each one grows one storey for each stage. The dotted outline shows how high it will be, so the empty part is the way that is left.
2. **The blocks** are the labs, with the name on the sign under the street. Each lab has its own kind of windows. In a block the towers stand in the order of their stages.
3. **The top storey** of an open tower is a bare frame with a crane. A crane in the signal colour stands still and waits for you, one in blue works, a black one rests. A tower with a dashed and broken edge ended early.
4. **A crown** stands on each finished tower, with the answer above it. The same answer has the same crown.
5. **The slabs at the foot** are floors that were pulled down: how often reviewers sent the study back, at all stages together. At most twelve are drawn, on a low tower fewer. The number stands under the street or on the sheet.
6. **The coloured line** goes from the tower down to the sheet with the question in your room. A thicker line waits for longer: under one day, under two weeks, more.
7. When the factory is stopped, the hooks of the blue cranes have a cross.

## How it grows

- The labs stand in as many streets as give the best balance of wide and high towers.
- The lines from the upper streets go down at the sides, each in its own lane.
- In low streets the answers are left out first, then the names of stages that do not fit. A stage where something waits or works always has its name.
- With many questions the sheets have code, time and stage, and stand in two or more rows.
- On a phone your room is on top, and each lab is a street of its own.
- When there is more than the picture can hold, it shows the most urgent questions and the newest studies of each lab, and says `and 31 more` where the others belong. The headline still counts all (`fold.ts`).

## What is weak

- With 9 labs in a small window the towers are low, and windows and answers are gone.
- A line can go behind the sign of its lab.
- At which stage a study was sent back, and what it cost, is not there.

`draw.ts` holds the streets and your room, `parts.ts` the parts of a tower, `base.ts` the small parts, `style.css` the paint.
