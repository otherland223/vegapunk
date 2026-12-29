// Ways beside each other without a crossing. Each comes at its x and leaves at its to, both in the same order; lane 0 is the first to turn.
export function lanes(xs: { x: number; to: number }[], gap = 6): number[] {
  const out = xs.map(() => 0), right = (i: number) => xs[i].to > xs[i].x + 0.5, left = (i: number) => xs[i].to < xs[i].x - 0.5;
  for (let i = xs.length - 2; i >= 0; i--) if (right(i) && right(i + 1) && xs[i].to + gap > xs[i + 1].x) out[i] = out[i + 1] + 1;
  for (let i = 1; i < xs.length; i++) if (left(i) && left(i - 1) && xs[i].to - gap < xs[i - 1].x) out[i] = out[i - 1] + 1;
  return out;
}
