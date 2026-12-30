# Station hall

A large station under a roof of glass and iron, drawn with thin lines. The board hangs above, below it is one hall for each lab, and you stand on the platform.

## How to read it

1. **The board** has a row for each study that waits for you, the most important first, then the ones at work. Each row has the topic, lab, stage, how often reviewers sent the study back (at all stages together), the question and the time. The small bar has one part for each stage.
2. **Arrived** has the finished studies with their answers. When there is no room, it says how often each answer came.
3. **The halls** are the labs. The lines across the tracks are the stages, with the first one far away and the last one near.
4. **The trains** are the studies. The nearer a train, the further its study. A filled one waits for you or is at work, a white one rests, a dashed one ended early. The ones at the platform are finished.
5. **The coloured line** joins each train that waits to you. A thicker line waits for longer: under one day, under two weeks, more.
6. **The suitcases** are the tasks. A black one can start, a white one is held. When there are many, only as many as fit are drawn, and the number stands beside them.
7. When the factory is stopped, a barrier closes all tracks.

## How it grows

- The board leaves out columns when there is no room: first the small bar and the questions, then the topics. Code, lab, stage and time always stay.
- More than six labs stand in two rows. The lines of the upper ones go down between the lower ones.
- In a full or low hall the trains stand in rows. The order still holds, but the names of the stages are only on the board.
- On a phone each row of the board is a block, and the halls follow one under the other.
- When there is more than the picture can hold, it shows the most urgent questions and the newest studies of each lab, and says `and 31 more` where the others belong. The headline still counts all (`fold.ts`).

## What is weak

- In a full hall the exact stage of a study that rests cannot be read.
- A line from a far train can go behind a nearer one.
- At which stage a study was sent back, and what it cost, is not there.

`draw.ts` holds the board and the halls, `base.ts` the small parts, `style.css` the paint.
