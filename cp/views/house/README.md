# House

A house cut open, drawn flat. Each lab is a storey behind its name plate, and each stage of its work is a room. Labs that work through the
same stages stand one above the other and share one line of stage names. A dark room is empty. A light room holds a project.

**What it answers:** where does every project stand on its way, and which stages are empty or crowded.

**What a room says:** code and cost, topic, state, and how often reviewers sent the work back. What waits for you has the signal colour
and a door to the hall below its storey. On the start page a line leads from the question through the hall to that door. A storey where
nothing waits has no hall.

**The cellar** holds what all labs share: tasks, runs, data sets, money, and the work that was made outside of the factory.

**How it grows.** `plan.ts` goes from rich to plain (`MODES`) and takes the first plan that fits. First the state goes, because the place, the
door and the hatching say it too. Then the cost moves below the topic, then the topic goes, and in the end only the code stays. A stage that
nobody is in may lose its name. A stage gets places side by side where that makes the house lower.

**On a phone** a storey is a list: one row for each stage where a project is, with its number ("7 of 11"). Empty stages are left out.

**Weak:** the widths of the rooms have no meaning. With more than five questions in one storey the hall gets high. If two projects of one
lab wait at the same stage and have no place side by side, the upper one has no door.
