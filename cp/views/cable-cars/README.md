# Cable cars

A range of mountains with your station in the valley. Each lab is a mountain. A cable goes up on each one, with a mast for each stage, and each study is a cabin on it. Everything is drawn with thin lines.

## How to read it

1. **The mountain** is a lab. More stages make it higher. Its name stands above the summit.
2. **The masts** are the stages, from the foot to the last one before the summit. The name stands beside the mast.
3. **The cabins** are the studies. Several at one stage hang side by side on a rail. A filled cabin waits for you or is at work, a white one rests, a dashed one ended early. `3× back` says how often reviewers sent it back, at all stages together.
4. **The flags** on the summit are the finished studies, with the answer when there is room.
5. **The coloured cable** is stopped, and you hold it: it goes from the waiting cabin to its wheel in the station and to a ticket with the question. A thicker cable is held for longer: under one day, under two weeks, more. Cabins below on the same cable stand still in the picture too, but only the coloured one waits for you.
6. **Several cabins held on one cable:** each has a strand of its own, and a number that stands on the cabin and on its ticket. 1 is the most important one.
7. **A dashed piece of cable** pulls a cabin on which an agent works. When the factory is stopped, all wheels are blocked with a bar.

## How it grows

- Each mountain finds the richest words that fit: topic, stage and rounds first, then no names at empty masts, then no topics.
- With many labs the mountains stand in two or more rows. The cables of the upper ones go down between the lower ones.
- With many questions the tickets show only code and time and stand in two rows.
- On a phone the station is on top, the mountains stand one under the other, and all held cables go up at the left.
- The lines of the mountains stop before each word, cabin and flag (`cut` in `parts.ts`), so no line runs through a word.
- When there is more than the picture can hold, it shows the most urgent questions and the newest studies of each lab, and says `and 31 more` where the others belong. The headline still counts all (`fold.ts`).

## What is weak

- On a phone all held cables share one line at the left. The numbers and codes tell them apart.
- With 9 labs in a small window most empty masts have no name.
- At which stage a study was sent back, and what it cost, is not there.

`draw.ts` holds the range and the station, `parts.ts` the small parts and the tickets, `style.css` the paint.
