# Visualizations

Each folder here is one picture of the whole factory. All of them get the same state and follow the same interface, so the owner can
switch between them. Click, keyboard, selection, focus, details and answers belong to the page, never to a picture.

## Add one

1. Make a folder `cp/views/<name>/` (small letters, digits and `-`). It is found by its folder; there is no list.
2. Put four files in it. `cp/test/plain-view/` is the smallest example that passes.
   - `view.toml`: `name` (at most 20 letters), `what` (one sentence: what stands for what), `shows`, `lacks` (what it does not show).
   - `draw.ts`: `export default draw`, a function of the type `Draw` in [kit.ts](kit.ts).
   - `style.css` (optional): only paint. It holds inside this drawing alone.
   - `README.md`: the idea, how it grows, what is weak.
3. Look at it: `node cp/views/try.ts <name> [folder]` writes all cases in all sizes as `light.html` and `dark.html` and prints complaints.
4. Test it: `node --test cp/test/views.test.ts`. It checks every folder. For one view, `try.ts` prints the same complaints.
5. It then stands in the catalog (`/views`). A preview there is drawn only when it comes near the screen. The owner chooses which view
   Home starts with and which ones are tabs, up to five, and the browser keeps that in the cookies `cp_view` and `cp_tabs`.

A view that breaks a code rule, cannot be loaded or stops while it draws does not touch the others. It is left out, and the catalog says why.
The order of `marks` is the way through the studies by keyboard: put what waits first.

## The interface

`draw(state, size)` returns `{ h, label, svg, marks }`. All types with their meaning stand in [kit.ts](kit.ts).

- **State:** labs with their own stages in order, studies (stage, state, question and since when, rounds at each stage, cost, topic,
  answer), what waits in its order, what runs, the queue and the record. It is frozen: do not change it.
- **Size:** `wide` 928 x 704, `mid` 820 x 560, `slim` 350 wide and any height (phone), `large` 1600 x 900 (the picture to keep, without
  topics, questions and answers). Lay out for the size you get; the page does not scale text down for you.
- **Marks:** a rectangle for each study at its place (`what: "study"`), and one more at the question of each study that waits
  (`what: "question"`). The page puts the link on it, draws the selection and the focus around it, and reaches it by keyboard.
- **`data-for="<study id>"`** on a group says that this part belongs to a study: its box, its line, its flag. The page sets `.sel` on
  these groups when the study is chosen, so `style.css` can make them stronger.
- **Classes:** a part of a waiting study has the class `need`, a part of a running one `run`. Nothing else may have them.
  Both set `--c` to their colour. For movement: `turns`, `flows` (dashes that run, use a pattern of 20) and `beats`.
  Name every other class as you like: the frame puts `d-` before it, in the drawing and in `style.css`, so no rule of the page meets it
  (`lib/inside.ts`). `try.ts` draws with the styles of the site.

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
