# Cloisters

Each lab is a cloister in plan: a walk around a garden, with thick black walls and buttresses. Every stage is one bay of the walk. They follow each other clockwise
from the porch, so a study walks around the garden once. The last stage is the garden itself: what is finished stands there. A bay without a study shows the tool of its stage.
Your hall is in the middle, with the towers of the runner and the record at its ends.

- **What waits for you.** A red way leads from the study along the outer wall, out of the porch and into your hall, to a card with the code, how long it has
  waited and, when there is room, the question. Ways never cross. Nothing waits: no card in the hall.
- **What runs.** A blue study, and a dashed blue line that moves around the walk.
- **How often a study came back.** The walk wears out: one line around it for each time, red, blue or grey like the study.
- **In the garden.** The name of the lab, its topics with "back 9×" when there is room, and the finished studies with an answer.
- White is finished, grey rests, a broken line ended early. A lab with nothing that waits or runs has a grey walk. The tower of the runner is hatched when the factory is stopped.

## How it grows

Cloisters stand in rows of three (four from ten labs, five from 17), on both sides of the hall. For each one `ring()` tries every way to spread the bays over the four sides and takes the
one with the most air. Every number of stages works, from one to more than 14. A row that needs more height gets it, a cloister that needs more width takes it from its
neighbours. When there is little height everything stands closer, and the last stage and its studies share a line. As the last step an empty bay loses its name.

On a phone each lab is a cloister over the full width, and its questions lie in front of its porch.

## Weak

- The place where the walk begins is not the same in every lab, because the bays are spread by need. The porch is always the start.
- With more than six waiting the cards have no question, only code and wait ("46 h").
- With nine labs on 820 x 560 the lines of the walk are partly under names and studies. They say "often" or "seldom", not a number.
- The names of stages cover the lines, and studies of a full bay stand in two rows.

`draw.ts` is the site and your hall, `ring.ts` one cloister, `ways.ts` the ways without a crossing, `eye.ts` the tools for each sign, `pen.ts` the lines.
