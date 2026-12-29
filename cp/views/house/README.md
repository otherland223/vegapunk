# House

A house cut open. The owner's room is the whole top floor, with a plate on the desk for each study that waits or runs. Below it each lab is
a storey and each stage a room. Under the name of a lab stands its team. A thin line goes from the plate down to the box of the study, and the line of the chosen one is thick. The cellar holds what all labs share.

**What to see first.** The red plates and their questions, the lines, the lit storeys at work. Grey storeys have nothing that waits or runs.

**Reading it.** White box: finished. Grey: idle. Dashed: ended early or replaced. The spring under a box grows each time
reviewers send the study back. Beside a box: topic, returns and cost, or the answer. The lever at the right is down when the factory is stopped.

**How it grows.** `draw.ts` plans from rich to plain and takes the first plan that fits: words in the owner's room, a high or a low cellar,
high or low storeys. Labs with the same stages share one line of stage names. Too many boxes in a room are piled. Where a room gets too
narrow for its name, the name goes, except where a study waits or runs. With many studies the plates show only code and time. If no plan
fits, the house is drawn on a larger sheet and made smaller as a whole.

**Phone** (`phone.ts`): the plates as a list, then the storeys with only those rooms that hold a study. There are no lines there.

**Weak.** Rooms change their width when many studies move. A line may pass behind a box when no gap is left. Furniture appears only for the
signs in `signs.ts`; a stage without a sign is an empty room.
