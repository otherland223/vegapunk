# Lifted floors

The building, taken apart: each lab is one floor, lifted off the next. Its rooms are the stages in their order, the last room is where
finished studies stand. You are at the bottom, on a floor of your own.

- **What waits for you.** A red wire falls straight from the study through every floor below and ends on a board on your floor. The board has
  the code, how long it has waited and, when there is room, the question. Nothing waits: no wire, an empty floor.
- **What runs.** A blue plate with a person beside it.
- **Studies.** A plate on a pile. The pile has one sheet for each time reviewers sent the study back, by one measure on a floor. Grey rests, white is
  finished, a broken line ended early. A lab with nothing that waits or runs is a grey floor.
- **The black edge** at the bottom is what all labs share: the runner, the tasks, the record and the money of the month. It is hatched when the factory is stopped.

## How it grows

Every floor first gets the height its plates need, the rest is shared out. So more labs make flatter floors with smaller furniture. A room is as wide as its
name or its studies. When a row is full, studies stand in two rows; when that is not enough, a stage where nobody stands becomes a narrow bay without a name.
Wires never share a line: each plate offers nine places, and the free one is taken. Boards stand in the order of the wires, so wires do not cross.
With many boards the question is left out and the wait is short ("46 h").

On a phone each lab has its own floors, one below the other, and each question stands directly under its floor.

## Weak

- With 12 waiting the boards have no question, only code and wait. The question is one click away.
- With nine labs on 820 x 560 the piles are nearly flat and the furniture is small.
- A wire can pass behind a plate on a lower floor when no free place is left.
- `large` has no questions, because that state has none.

`draw.ts` is the layout, `tools.ts` the furniture for each sign, `pen.ts` the lines.
