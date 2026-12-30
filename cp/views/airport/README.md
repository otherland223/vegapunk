# Airport

An airport seen from above, drawn with thin lines. The terminal lies in the middle, with your tower on it. Each lab is a pier, each stage a gate, and each study a plane at its gate.

## How to read it

1. **The pier** is a lab. Its gates are the stages, from the terminal outwards, with their names on the roof.
2. **The planes** are the studies. A filled one waits for you or is at work, a white one rests, a dashed one ended early.
3. **The thin line** joins each plane that waits to your tower. A thicker line waits for longer: under one day, under two weeks, more. The questions stand above and below the tower, the most important first.
4. **The loops** behind a tail are the times that reviewers sent it back, at all stages together. More than seven are drawn as seven, and the number stands beside them.
5. **The runway** has the finished studies with their answers. The newest one is the nearest to the threshold.
6. **The small carts** are the tasks. A black one can start, a white one is held.
7. When the factory is stopped, the runway is closed with a cross.

## How it grows

- Each pier takes the richest words that fit: topics, then topics of what waits or works, then only the loops, then nothing.
- When the names of the stages do not fit on the roofs, the gates have numbers, and the name stands under each plane that waits or works.
- With many questions the sheets have only code and time.
- A project of several teams has no code. Its plane carries the first letters of its name, and the name stands under it.
- Each line has its own lane in the terminal, so none crosses another.
- On a phone the tower is on top, the piers follow one under the other, and all lines go up at the left.
- When there is more than the picture can hold, it shows the most urgent questions and the newest studies of each lab, and says `and 31 more` where the others belong. The headline still counts all (`fold.ts`).

## What is weak

- With 9 labs in a small window most answers beside the runway have no room, only the codes.
- At which stage a study was sent back, and what it cost, is not there.

`draw.ts` holds the field, `base.ts` the small parts, `style.css` the paint.
