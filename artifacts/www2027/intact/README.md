# Complete panels from a separate sample

One agent read ten new arXiv PDFs, with the Arena results hidden. The draw fixed four ranked studies per domain and two negative controls. The reference covers every public effectiveness column of the first eligible panel per paper. Read [the rules](design.md), [the versioned PDF links](plan.json), [the printed scores and coordinates](reference.json) and [matching notes](matching.md). Freezing the reference before alignment and hiding graph scores during alignment limits value-based matching. It cannot remove shared errors between extraction and checking.

## What was recovered

Across eight panels the graph matched 459 of 459 printed values in 43 columns and recovered 2,676 of 2,676 within-column outcomes, including 11 ties. Equal-work fractions were also 1.0. Neither control had an eligible table or a graph entry. The [counts by work](scores.json) keep missing rows and pairs in the denominators. A cell must be numerically equal to its printed decimal. An outcome must have the same ordering including ties. Pair counts do not measure independent replications. The three largest panels account for 2,040 outcomes.

This checks the frozen graph, after earlier repairs elsewhere. The sample excludes previous audit targets and is too small to estimate general accuracy. It does not test all panels, the cross-paper interpretation of a model ID or the full protocol. In [G09](https://arxiv.org/pdf/2604.09492v3#page=8) the authors trained baseline methods on DL-19 topics. The temporal split label omits this qualification. Use the other benchmarks for held-out comparisons.

## Reproduce from the archive root

```sh
python3 scripts/www_intact.py . > draw.json
python3 scripts/www_intact_score.py . > reproduced.json
```

The second command recomputes the draw, verifies snapshot digests, checks the frozen [mapping](alignment.json), and compares recomputed results with the stored scores. Python 3.11 suffices. No network, PDF or model calls are required for scoring. To check the transcription separately, obtain the ten PDFs in plan.json as G01.pdf through G10.pdf. Use Poppler 26.04.0 and run the following command. PDF hashes and one-based page and line locators are in reference.json. A later regenerated PDF or a different text layout may require manual verification.

```sh
python3 scripts/www_intact_reference.py /path/to/pdfs > reference-check.json
diff -u artifacts/www2027/intact/reference.json reference-check.json
```
