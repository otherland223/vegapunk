# Are genes near the end of a chromosome less active?

*Demo report. The study, the data and every number are invented.*

In plain words: Genes near the end of a chromosome were about half as active as genes in the middle. The gap stayed when genes of the same length and kind were compared.

## Question

The ends of chromosomes are packed more tightly than the rest. We asked if the genes there are less active, how large the difference is, and if it stays when the genes are otherwise alike.

## Method

We used the activity of all genes of a model plant in 40 tissues. Each of 300 genes near an end was paired with a gene of the same length and kind in the middle, which gave 300 pairs. For each gene we took the mean activity over all tissues, in steps of log2. A difference of 1 means half as active.

The main number is the mean difference within the pairs. To see what chance alone would give, we swapped the labels end and middle at random within each pair, 10,000 times. The plan was fixed before anyone looked at the activity.

## Results

Genes near the end had a mean activity of 4.0, genes in the middle 4.9 [C1]. The difference is 0.9, with a 95 percent interval from 0.5 to 1.3 [C1]. None of the 10,000 random swaps gave a difference that large [C2].

| Genes compared | Pairs | Difference, log2 | 95 percent interval |
|---|---|---|---|
| All | 300 | 0.9 | 0.5 to 1.3 |
| Without the outermost genes | 241 | 0.6 | 0.2 to 1.0 |
| Only chromosomes 9 to 11 | 75 | 1.5 | 0.7 to 2.3 |

The gap was largest on chromosomes 9 to 11. On chromosomes 6 and 7 it was small [C3].

## What this means

A study that compares the activity of genes should also say where on the chromosome they are.

## Limits

- Genes near the end differ in other ways too, and the study cannot tell if the place itself makes them less active.
- Without the outermost genes the difference is smaller. Part of the gap comes from them [C4].
- All data come from one plant. Other species may give another result.

## Appendix

### Claims

| Claim | Strength | What it says |
|---|---|---|
| C1 | moderate | Genes near the end were less active by 0.9 steps of log2. |
| C2 | strong | Chance alone rarely gives a difference that large. |
| C3 | moderate | The gap is largest on chromosomes 9 to 11. |
| C4 | weak | Part of the gap comes from the outermost genes. |

### Second calculation

A second agent calculated all eleven key numbers again, from the raw table and without seeing the first script. All eleven matched.

### Costs

The study cost about 112 dollars.
