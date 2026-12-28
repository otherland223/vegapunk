# Shipyard

A river with a yard at each lab, seen from above. The hulls lie parallel to the shore and move sideways on rails, one step for each stage, from the shed inland to the water. Along the
left side of a yard stands the tool of each stage. Behind the last step comes the water: what is finished lies there at the quay, moored with two lines. Your pier is in the
middle of the river, with the runner and the record beside it.

- **What waits for you.** A red hull, and a red line from it along its step, over the shore and across the water to a card on your pier. The card has the code, how long it has
  waited and, when there is room, the question. Lines never cross. Nothing waits: no line and no card.
- **What runs.** A blue hull under a crane.
- **How far a study is.** Its distance to the water. A bow with open ribs is still being built, a closed bow is finished.
- **How often it came back.** Spare plates in front of the bow, one for each time, with the number where there is room.
- White is finished, grey rests, a broken line ended early. A yard with nothing that waits or runs has grey ground. The runner is hatched when the factory is stopped.

## How it grows

Half of the labs stand on each shore. Each shore starts with narrow yards. Width then goes, piece by piece, to the yard that needs the most height, until both shores and the
river fit. If they do not fit, hulls get smaller first, and then the steps where nobody stands lose their names, on the fuller shore first. Every number of stages works.

On a phone each yard has the full width, and its questions lie in the water in front of it.

## Weak

- A narrow yard with many studies at one stage is close to a list.
- With more than six waiting the cards have no question, only code and wait ("46 h").
- With nine labs on 820 x 560 only the stages with studies have a name, and the yards have no tools.
- Spare plates and numbers are left out where hulls stand close.

`draw.ts` is the river and your pier, `yard.ts` one yard, `ways.ts` the lines without a crossing, `eye.ts` the tools for each sign, `pen.ts` the drawing pen.
