# Visualizations

Each folder here is one picture of the whole factory. All of them get the same state and follow the same interface, so the owner can
switch between them. Click, keyboard, selection, focus, details and answers belong to the page, never to a picture.

A picture shows where each project is, and its own one claim. It does not have to carry every fact: the strip above it says all of them for the
project under the pointer or the focus ([facts.ts](../lib/facts.ts)). Do not add texts for the pointer (`<title>`) that repeat the strip.

## Add one

1. Make a folder `cp/views/<name>/` (small letters, digits and `-`). It is found by its folder; there is no list.
2. Put four files in it. `cp/test/plain-view/` is the smallest example that passes.
   - `view.toml`: `name` (at most 20 letters), `what` (one sentence: what stands for what), `shows`, `lacks` (what it does not show).
     `carries` and `room`: the kinds of information it tells always, and only when there is room. They are measured, not chosen: the test
     changes one kind in the state and looks whether the drawing changes ([carries.ts](../lib/carries.ts)). When they are wrong, it prints the right ones.
     `/views` shows them below each picture and as a table.
   - `draw.ts`: `export default draw`, a function of the type `Draw` in [kit.ts](kit.ts).
   - `style.css` (optional): only paint. It holds inside this drawing alone.
   - `README.md`: the idea, how it grows, what is weak.
3. Look at it: `node cp/views/try.ts <name> [folder]` writes all cases in all sizes as `light.html` and `dark.html` and prints complaints.
4. Test it: `node --test cp/test/views.test.ts`. It checks every folder. For one view, `try.ts` prints the same complaints.
5. It then stands in the catalog (`/views`). Its preview there is drawn with the state of now. The owner chooses which view
   Home starts with and which ones are tabs, up to five, and the browser keeps that in the cookies `cp_view` and `cp_tabs`.

## Shown and taken out

A picture has its place in the catalog when it answers a question that no other one answers. These are shown:

| View | Its question |
| --- | --- |
| Tracks (the start) | How far is each project, what does it do there, and what waits for you? |
| House | At which stage is each project, with all labs in shared columns? |
| Stage rooms | The same as House, with the own stages of each lab. New, and one of the two may be taken out |
| Metro map | At which stages did reviewers send the work back? |
| Ground floor | At which stages does the open work of all labs pile up? |
| Theatre | What is finished, and what is nearest to its end? |
| Harbour | Which projects stand still, and for how long? |

A picture that says the same as another, or that cannot be made very good, is taken out: `shown = "no"` in its `view.toml`, and beside it
`reason`, one or two sentences. It is then not in the catalog, not in the tabs and not on `/views`. Its folder stays, its test still runs and
`try.ts` still draws it. To bring it back, take both lines away. Taken out now, still in their old forms:

- `rooms`: The size of a room said what a project has cost, and the stage was only a small word. Tracks shows the stage at once and prints the cost.
- `cloisters`: It answers the same as House, at which stage each project is. A walk around a garden is harder to read than a row of stages, and the way to the next lab is long.
- `lifted-floors`: It answers the same as House, with the same floors and rooms. Drawn flat, as the identity asks, nothing is left that sets it apart.
- `one-deck`: It answers the same as House, turned by a quarter: labs side by side and stages from the ground up. Stage names have less room that way.
- `street`: How far each project has grown is what Theatre shows, and the stage itself is what House shows. A floor for each stage leaves no room for text.
- `exchange`: How often a project was sent back at each stage is what Metro map shows, with fewer lines. How long a question waits is what Harbour shows.
- `cabinets`: It answers the same as House: a lab is a cabinet and a stage a drawer. Without its sides and depth it is the same table.
- `open-roof`: It answers the same as House, and rooms seen from above are what Ground floor shows already.
- `round-tower`: It answers the same as House. Rings and arches need slanted text and curves, which the identity does not have.
- `shipyard`: It answers the same as House, with steps to the water for the stages. Harbour keeps the ships and uses them for a question of its own.

## The shared forms

`docs/IDENTITY.md` says how the forms look, and `kit.ts` gives them ready to use, so that a room is the same room in each picture.

- `forms.ts`: the room with its words in order of weight, the name plate, the door, the small stage bar, the board of all labs and the legend.
  `roomWide` and `roomHigh` say how much room the words need, before anything is drawn.
- `lines.ts`: the name plate with its counts, the low rows and the ring sign of Tracks and Stage rooms.
- `grid.ts`: a row for each lab and columns that all share. House uses it.
- `forms.css`: the paint of these forms. Copy it to the head of the `style.css` of your view and put your own lines below, because the
  test reads only the file of the view.

A lab is never told by its colour alone. A room without a plate beside it says the short name of its lab, and a small one its number.
A picture may give `doors`, the places where the start page lets the line from a question end. Give one only where a hall is free all the way
from the left edge, so that no line crosses a room or a text.

## When something breaks

A view that breaks a code rule, cannot be loaded or stops while it draws does not touch the others. It is left out, and the catalog says why.
The order of `marks` is the way through the studies by keyboard: put what waits first.

## The interface

`draw(state, size)` returns `{ h, label, svg, marks }`. All types with their meaning stand in [kit.ts](kit.ts).

- **State:** labs with their own stages in order, studies (stage, state, question and since when, rounds at each stage, cost, topic,
  answer), what waits in its order, what runs, the queue and the record. It is frozen: do not change it.
- **Size:** `broad` 1240 x 780 (window from 1500), `wide` 928 x 704, `mid` 820 x 690, `slim` 350 wide and any height (phone), `large` 1600 x 900 (the picture to keep, without
  topics, questions and answers). Lay out for the size you get; the page does not scale text down for you.
- **Marks:** a rectangle for each study at its place (`what: "study"`), and one more at the question of each study that waits
  (`what: "question"`). The page puts the link on it, draws the selection and the focus around it, and reaches it by keyboard.
- **`data-for="<study id>"`** on a group says that this part belongs to a study: its box, its line, its flag. The page sets `.sel` on
  these groups when the study is chosen, so `style.css` can make them stronger.
- **Classes:** a part of a waiting study has the class `need`, a part of a running one `run`. Nothing else may have them.
  Both set `--c` to their colour. For movement: `turns`, `flows` (dashes that run, use a pattern of 20) and `beats`.
  Name every other class as you like: the frame puts `d-` before it, in the drawing and in `style.css`, so no rule of the page meets it
  (`lib/inside.ts`). `try.ts` draws with the styles of the site.

- **More than one team:** a study with `teams` shows their tiles. Write the code of a study with `codeText()` and measure it with `codeWide()`,
  then they come by themselves. In a round thing use `codeOver()` and `codeHalf()` ([teams.ts](teams.ts)). When a full drawing has no room for them, the page
  draws it again with one tile that holds the number of teams, and then with the code alone.

## Rules, checked by the test

- Every study and every waiting question is there. Lab names, and the stages where something waits or runs, can be read.
- No lab or stage by name in the code. `stage.sign` says what a stage is about; it can be `""`, and a stage can have any name.
- Nothing overlaps, is cut or ends in `…`. No text below 12. All text goes through `text()`, not in turned groups.
- Names have air. Two texts on one line are at least a third of their size apart (4 px at size 12): a space between two words is a quarter,
  and two names as close as that read as one. A text is at least a sixth of its size (2 px at size 12) away from each edge of its box: two
  letters of a word are a twelfth apart, and an edge as close as that sticks to the word. No edge of a box runs through a text. This counts
  for upright boxes with a line or a strong fill. The test does not see slanted shapes and single lines, so look at those yourself.
- Colours are variables of `static/tokens.css`, or `color-mix` of them. So light and dark both hold.
- The same state gives the same drawing. No clock (use `state.now`), no chance, no network, no page, no other import than `kit.ts`.
- Stuck, healthy and stopped look different. Every `id` starts with `size.id`.
- It holds in the fixed cases of [cases.ts](cases.ts): today, a worn factory where five wait and most stages had rounds, nothing waits, 12 waiting and 5 running, 9 labs with 60 studies, stages
  that nobody knows, no labs.

The test cannot see beauty. Look at every case with your own eyes, light and dark.
