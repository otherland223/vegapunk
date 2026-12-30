# Running track

A running track, seen from above. Each lane is a lab, and one lap is one project: it starts with its question at the start line and ends with its report at the finish line.

## How to read it

1. **The lanes.** The table between the finish and the start names the lab of each lane. Labs with the same stages run side by side, so their stages share one line across.
2. **The stages** stand outside of the track for the largest group of labs, and in the lane or in the field for the others.
3. **The runners.** A plate has the code of the project. Filled: it waits or runs. White: it rests or is finished. Dashed: it ended early. The figure beside it runs, stands, or stands with one arm up because it waits for you. A finished one has both arms up, with its answer.
4. **The number behind a runner** (4×) says how often reviewers sent it back, at all stages together.
5. **You** stand in the middle of the field. A line goes from each runner that waits to its question, and from there to you. A thicker one has waited longer: under one day, under two weeks, more.
6. **The board in the field** shows the costs of the last seven days (today is empty), all runs and the data sets. It comes only when there is a free place.

If the factory is stopped, two bars close the start line.

## How it grows

- More labs make narrow lanes, and the bends become tighter so that the straight parts stay long enough. Under 27 units of width the figures go and the plates stay.
- A stage with many projects gets a longer part of the lap.
- The cards are tried in many arrangements around you, and the one with readable questions, short lines and no crossings wins. With many questions they show only code and time.
- When there is still too much, the most urgent and the newest stay. The name of the lab says how many more there are.
- On a phone the lanes are taken apart: each lab has a small track of its own, and the words stand inside of it.

## What is weak

- Labs do not stand in their usual order, because equal stages stand together. The number in the table is their usual place.
- With 12 questions the text of the questions is gone.
- A lane that is neither the largest group nor the inner one may have no name at a stage where nobody waits or runs.
- Costs of a project and rounds of one stage are not there. In a crowd a number behind a runner can be missing.

`draw.ts` holds the track and the field, `pen.ts` the small parts, `style.css` the paint.
