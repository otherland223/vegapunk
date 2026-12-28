# Metro map

Every line is one study. All lines leave the black band, the runner. A line passes its stations, the stages of its lab, and stops where the study is. Each loop on it is one time sent back before that station. A finished line goes on to its answer. From every study that waits, a red line runs down, joins the others and grows broader until it reaches you.

- Labs with the same stages share their stations. Other labs get a map of their own below.
- Blue with a dashed ring: work is being done now. Grey dot: it rests. Small ring with a bar: it has ended early.
- The black band is hollow when the runner is stopped.

## How it grows

The view tries its arrangements from roomy to dense and takes the first that fits.

1. Roomy: one row for each study, code in front, questions written out, answers in a list.
2. Full: codes move to the stops, lines of one lab run close together, answers stand at the right edge.
3. Very full (60 studies on a small screen): only codes stand at the last station. Click one to read its answer.

More than 12 loops at one station, or loops without room, become one loop and the number, such as "35×".
On a phone the lines run down, as on the map inside a train, and the red trunk goes up the right side to you.

## Weak points

- With many studies the questions shrink to code and waiting time.
- On a phone, 60 studies make a long page.
- Labs with many different lists of stages each need their own small map. More than about four such lists do not fit well.
- Cost, data sets and spending are not shown.

## Files

`draw.ts` the two wide arrangements, `net.ts` one network with its lines, `phone.ts` the phone, `parts.ts` small parts, `style.css` the paint.
