# Open roof

The factory from straight above, with its roof off. One eye stands over the middle, so walls and piles lean away from it as they do in a photograph. Black is
the cut through a wall. Each lab is a room with its name on the outer wall. A bench runs along that wall with one tool for each stage, in their order, and the
name of the stage below it. Your room is in the middle, with two desks.

- **What waits for you.** A red way leads from the study through the door of its lab to a card on your desk. The card has the code, how long it has waited and,
  when there is room, the question. Ways never cross. Nothing waits: "Your desk is clear".
- **What runs.** A blue study with a person at it.
- **Studies.** A pile that is as high as it came back often. Beside it, where there is room: the topic, "back 9×", or the answer. Grey rests, white is finished, a
  broken line ended early. A lab with nothing that waits or runs has a grey floor.
- **The ends of your room.** The runner with the tasks (hatched when the factory is stopped), and the record.

## How it grows

Rooms stand in rows of three (four from ten labs, five from 17), half of the rows on each side of your room. A row that does not touch your room opens on a corridor, and its ways go
through a passage between the rooms. Inside a row, a room that needs more width takes it from the others. Stages where studies stand get their width first. Studies of one
stage stand behind each other, and beside each other when the room is not deep enough. A very full room gives up its bench before it gives up a study.

On a phone each lab is a room over the full width, and its questions lie in front of its door.

## Weak

- With nine labs on 820 x 560 some rooms have no bench, and a few empty stages have no name.
- With more than six waiting the cards have no question, only code and wait ("46 h").
- Two studies that wait at the same stage stand behind each other. The way of the rear one goes under the front one.
- The height of a pile is for a first look. It cannot be read as a number; the number stands beside it only where there is room.

`draw.ts` is the layout, `eye.ts` the view from above and the tools for each sign, `ways.ts` the ways without a crossing, `pen.ts` the lines.
