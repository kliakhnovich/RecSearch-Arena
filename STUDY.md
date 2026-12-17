# Choosing and checking a baseline

Open [Attention versus HyperG (CVAE)](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=Attention&right=HyperG+%28CVAE%29&dataset=MovieLens-10M&metric=NDCG%405). Follow **Source check H051** to Table 2 on page 8. More than one row has the printed name “+HyperG (Ours)”. The CVAE panel gives 0.4995. The first reader found 0.4806 for a different variant. Both beat the attention baseline (0.4492). A correct winner can conceal a row error. Export CSV to retain the panel hint and source URL. See [quality checks](QUALITY.md) for what was verified.

## Can one work change the leader?

Open [LightGCN versus SASRec](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=LightGCN&right=SASRec) and expand **Leave one work out**. Three summaries answer different questions.

* Block wins count every result. A paper with 40 blocks can contribute 40 wins.
* Work majority compares each paper's win and loss counts and gives the leading method one vote. A tie contributes no advantage.
* The paper-weighted score first computes a win share per work, including half credit for each tied block, then averages over works. A narrow lead matters less than a sweep.

LightGCN leads SASRec by 241 to 223 blocks with four ties. [MemRec Tables 2 and 3](https://arxiv.org/pdf/2601.08816v3#page=7) contribute 20 wins for LightGCN with ten candidates. With twenty candidates, [Table 6](https://arxiv.org/pdf/2601.08816v3#page=17) and [Table 7](https://arxiv.org/pdf/2601.08816v3#page=18) add 18 wins and two losses. Removing that one work gives 203 to 221. SASRec wins the work majority by 15 to 10 with five ties and earns 57.0% under equal work weights. Both work summaries favor SASRec in every single deletion. Differences in tasks, candidates and tuning limit what this implies for any specific deployment.

The [influence report](reports/influence.json) starts with every pair supported by at least five works in its domain. It retains this cohort even when deleting one work leaves only four. It uses exact fractions for the share direction. The comparison checks the same pair directly without refitting Bradley–Terry. Each deletion holds the current set of blocks and any repeated-panel exclusions fixed.

| Domain | Pairs | Block wins vs shares | Shares vs majority | Block wins vs majority | Last contrast unchanged after every single deletion |
|---|---:|---:|---:|---:|---:|
| Recommendation | 342 | 16 | 3 | 8 | 0 of 8 |
| Search | 26 | 0 | 1 | 1 | 0 of 1 |

The first three contrasts count strict reversals. In all eight recommendation reversals the equal-work share already favors the work-majority winner. In the search reversal (BM25 versus Contriever), only the conversion to a majority changes direction. For each of these nine pairs, deleting at least one work removes the disagreement or induces a tie. Four of the nine start with just five works. This is a sensitivity check on observed comparisons. It does not show that the influential works contain errors.

The [MemRec record](data/memrec.json) includes a PDF hash, four table locations, one-based header lines in Poppler layout text, dataset and metric labels, and 80 printed scores. This post hoc check covers the selected pair. Replay compares the independent block tallies against every exported work-pair count. With a local copy of the exact source edition and Poppler installed, the following also rebuilds the transcription.

```sh
python3 scripts/www_influence.py data/blocks.json data/memrec.json --export data --pdf 2601.08816v3.pdf --output influence-check.json
```

### Did dropping unidentified variants hide the leading method?

In six tables selected after inspection, the retained rows cover 234 of 396 stored scores in 36 blocks. The [cell ledger](reports/variant-cells.csv) resolves the other 162 scores into 27 configurations. This adds 1,512 observations of 288 distinct method pairs. The [block report](reports/variants.json) compares maxima with and without those rows. **Six maxima increase, all from two papers.** The main ranking and the blind assessment stay fixed. These counts describe the selected grids only.

| Source | What changes when labels are resolved |
|---|---|
| [RecPFN, Tables 3 and 4](https://arxiv.org/pdf/2608.19735v1#page=6) | The wedge replaces item IDs with sentence embeddings. On the six shared datasets, the semantic variant beats the corresponding original in 13 of 36 comparisons at full data and 14 of 36 at 10%. The training budget also changes from 3 to 50 epochs. No maximum increases. |
| [ERA, Tables 6 and 7](https://arxiv.org/pdf/2604.03403v2#page=12) and [8](https://arxiv.org/pdf/2604.03403v2#page=13) | With just the four zero-shot controls Qwen3-8B leads at 57.91. Symmetric ERA on Qwen3-8B takes the lead at all three training fractions. At 5%, 10% and 40%, its margins over the same variant without adaptation are only 0.02, 0.41 and 1.48 NDCG@10 points on the printed percentage scale. Controls recur across settings. |
| [FRESCO, Table 2](https://arxiv.org/pdf/2604.14227v1#page=6) | Pareto Solution 1 on Qwen3-Reranker-8B leads on DEK for MAP, MRR@10 and NDCG@10. The DNEK columns refer to a separate task. Table 6 uses a different re-ranker. |

Each observation compares two printed scores in a single block. Neither the repeated baselines nor the three metrics represent independent replications. Small margins may reflect rounding or run variation. Only the stored part of each table was checked. The RecPFN preprint is a linked edition of the conference record.

To write a comparison file locally, run `python scripts/www_variants.py data rerun --pairs rerun/variant-pairs.csv` after `make reproduce`. Filter on `added=1` and join each side to the [cell ledger](reports/variant-cells.csv) on experiment and model ID.

### When does the winner depend on the table setting?

Within a paper the metric, dataset and model names can be identical even when the population, retriever or agent changes. For example, on Netflix a method that leads on the full test population can trail on the subset of cold users.

<!-- begin across -->

| Domain | Works | Repeated pairs by protocol | Opposite wins | Different settings | Unresolved |
|---|---:|---:|---:|---:|---:|
| Recommendation | 53 | 6,845 | 1,647 | 1,508 | 139 |
| Search | 40 | 4,428 | 987 | 891 | 96 |
| Both | 91 | 11,273 | 2,634 | 2,399 | 235 |

Open each setting to see the underlying rows in Pairwise. Scores follow the method order in the second column. The higher score wins in all three examples.

| Source | Methods | Dataset and metric | First setting | Second setting |
|---|---|---|---|---|
| [FEASE](https://arxiv.org/html/2504.02288v4) | CEASE / DropoutNet | Netflix, HR@20 | [All test users](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=CEASE&right=DropoutNet&dataset=Netflix&metric=HR%4020&preprocessing=Paper-defined%20preprocessing&setting=Users%20%C2%B7%20All%20test%20users) 0.4230 / 0.2915 | [Cold users](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=CEASE&right=DropoutNet&dataset=Netflix&metric=HR%4020&preprocessing=Paper-defined%20preprocessing&setting=Users%20%C2%B7%20Cold%20users) 0.0322 / 0.3625 |
| [QueryGym](https://arxiv.org/html/2604.27421v1) | CSQE / GenQR | TREC DL 2019, NDCG@10 | [BM25](prototype/dist/index.html#pairs?benchmarkDomain=Search&left=CSQE&right=GenQR&dataset=TREC%20DL%202019&metric=NDCG%4010&preprocessing=Not%20reported&setting=Retriever%20%C2%B7%20BM25) 0.690 / 0.548 | [SPLADE++](prototype/dist/index.html#pairs?benchmarkDomain=Search&left=CSQE&right=GenQR&dataset=TREC%20DL%202019&metric=NDCG%4010&preprocessing=Not%20reported&setting=Retriever%20%C2%B7%20SPLADE%2B%2B) 0.694 / 0.707 |
| [Deep research](https://eprints.gla.ac.uk/383313/2/383313.pdf#page=6) | ColBERTv2 / SPLADE-v3 | BrowseComp-Plus, Recall | [gpt-oss-20b](prototype/dist/index.html#pairs?benchmarkDomain=Search&left=ColBERTv2&right=SPLADE-v3&dataset=BrowseComp-Plus&metric=Recall&preprocessing=Passage%20corpus%20%28%E2%89%A4250-word%20canonical%20passages%2C%20prepended%20titles%29&setting=Search%20agent%20%C2%B7%20gpt-oss-20b) 0.552 / 0.545 | [GLM-4.7-Flash (30B)](prototype/dist/index.html#pairs?benchmarkDomain=Search&left=ColBERTv2&right=SPLADE-v3&dataset=BrowseComp-Plus&metric=Recall&preprocessing=Passage%20corpus%20%28%E2%89%A4250-word%20canonical%20passages%2C%20prepended%20titles%29&setting=Search%20agent%20%C2%B7%20GLM-4.7-Flash%20%2830B%29) 0.571 / 0.578 |

<!-- end across -->

The [panel audit](reports/panel-audit.json) groups results by source, domain, task, dataset, metric, direction, preprocessing, split, candidates, language, backbone and training condition. It preserves settings used to separate rows within a table. Count a method pair once per group if it occurs under at least two table labels, including separately named sections. Opposite wins require strict wins in both directions across labels. The total counts a work in both domains only once.

**Different settings** requires every opposing pair of observations to have distinct explicit values on the same axis. We selected settings after seeing the results. The labels come from extraction notes and can be wrong. Missing values may match in the grouping fields. This diagnostic cannot establish which change caused a reversal or how often unrelated papers disagree. No scores or ranking weights are removed.

We checked the displayed examples post hoc against FEASE Tables 2–3, the QueryGym preprint's Table 4 and the deep research paper's Tables 3–4. In the last example the retrievers are held fixed and the agent changes. Filter by **Table setting** to separate the agents, even when the backbone field is blank. See `acrossTables.sourceChecks` for the six experiment IDs.

### Can a repeated result change a work's vote?

In the [withinWork report](reports/metric_consistency.json), **across** matches both stored scores for one method pair within a domain, publication, source, dataset, metric and direction. Task, reported dataset name, preprocessing, split, candidates, language, backbone, training condition and panel labels must also match. Blank labels can coincide. A result appearing twice in one table and three times in another counts three times. Other pairs in the same blocks keep their observations.

The **broad** stress test ignores those additional conditions and table boundaries and keeps one occurrence. It can merge distinct evaluations. In [Table 1](https://arxiv.org/pdf/2602.09829v2#page=6), BaseAgent scores 4.0 and LightGCN 15.0 on Yelp in three separate columns for classic, cold-start user and cold-start item evaluation. Both tests retain every work-pair. They measure sensitivity to weighting. Neither identifies shared runs.

<!-- begin repetition -->

The across-table screen removes 1,315 of 672,616 pair observations (0.20%). It affects 168 of 58,838 work-pairs. Changes in majority or tie status occur in 5 works.

| Domain | Rule | Works affected | Extra observations | Work-pairs affected | Share changed | To/from tie | Winner reversed | Top ten retained |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| Recommendation | across | 23 | 618 | 99 | 32 | 8 | 1 | 10 |
| Recommendation | broad | 44 | 1,127 | 302 | 145 | 10 | 3 | 10 |
| Search | across | 19 | 697 | 69 | 20 | 2 | 1 | 10 |
| Search | broad | 37 | 3,005 | 238 | 120 | 2 | 2 | 10 |

#### Which direct results reverse?

| Dataset | Left vs right | All blocks, W–L–T | Across tables, W–L–T | Repeated columns |
|---|---|---:|---:|---|
| MovieLens-100K | GMF + R-CE vs GMF + UDT | 9–7–0 | 5–7–0 | Recall@5, Recall@20, NDCG@5, NDCG@20 |
| BrowseComp-Plus | BM25 vs Qwen3-Embed-8B | 10–8–0 | 6–8–0 | Recall, Accuracy |

#### Does this change the main contrast?

As a separate test, remove **every recommendation work** touched by a rule, even if the matching pair used another metric. Keep complete rectangles in the remaining works. Each entry gives the work-mean difference in switch rates (dataset minus rank, percentage points), its 95% work bootstrap interval and the number of works.

| Exclusion | NDCG at 10 vs 20 | NDCG on ranks 1–10 vs 11–20 |
|---|---:|---:|
| None | 11.3 [9.7 to 12.8], n=91 | −4.4 [−8.6 to −1.3], n=32 |
| across | 11.3 [9.8 to 12.9], n=89 | −4.7 [−9.1 to −1.3], n=30 |
| broad | 11.2 [9.7 to 12.7], n=86 | −4.8 [−9.6 to −1.3], n=29 |

<!-- end repetition -->

We checked the repeated columns in both reversals after screening. In [Table 2](https://opus.lib.uts.edu.au/bitstream/10453/191245/2/3705328.3748153.pdf#page=6) and [Table 3](https://opus.lib.uts.edu.au/bitstream/10453/191245/2/3705328.3748153.pdf#page=8), use the GMF rows for R-CE and UDT on MovieLens. In [Table 3](https://eprints.gla.ac.uk/383313/2/383313.pdf#page=6), [Table 8](https://eprints.gla.ac.uk/383313/2/383313.pdf#page=8) and [Table 11](https://eprints.gla.ac.uk/383313/2/383313.pdf#page=9), compare passage retrieval, no re-ranking and raw retrieval. BM25 recall and accuracy agree, while completion is 0.980 in Table 8 and 0.968 elsewhere. The report lists transcribed scores and experiment IDs for these checks. Join the IDs in `matches` to `data/experiments.jsonl` and `data/results.jsonl` for all changes. The released graph retains the original weights.

## Are the same methods compared on common datasets?

<!-- begin domain-support -->

A setting here fixes the task, metric (including cutoff and direction) and dataset label. The first three counts use settings with at least five works. Two frequent methods each appear in five or more works. A frequent pair must occur in the **same block** in five or more distinct works. The last four columns count distinct model pairs at each threshold across **all** settings. Each pair counts once even if it qualifies on several datasets.

| Domain | Settings | Two frequent methods | Frequent pair | Pairs ≥2 works | ≥3 | ≥4 | ≥5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Search | 58 | 2 | 0 | 75 | 2 | 0 | 0 |
| Recommendation | 216 | 114 | 105 | 1106 | 307 | 133 | 75 |

For example, filter [BM25 and Contriever on TREC DL 2019](prototype/dist/index.html#pairs?benchmarkDomain=Search&left=BM25&right=Contriever&task=Ad-hoc+retrieval&metric=NDCG%4010&dataset=TREC+DL+2019) and inspect the source table. Look up the setting in [the support report](reports/domain-support.json). `frequentMethods` gives the separate counts. In `frequentOverlaps`, compare `sameWork` with `sameBlock`. A paper can run different candidate pools for the two methods.

**Corpus size.** In 5,000 uniform subsets of 318 recommendation works drawn without replacement, the median number of pairs meeting the five-work cutoff was 17 (central 95% of draws 8 to 33, 0 empty draws). Each draw keeps all blocks from the selected works. This checks only the number of works. Venue mix, label granularity, publication overlap and task coverage still differ. The range describes these subsets and is not a confidence interval for a domain effect.

**Dataset names.** As a stress test we pooled 15 alternate single-year TREC DL labels into the 2019 or 2020 key, even across passage and document settings. This left 79 search pairs at two works, 3 at three and 0 at five. This deliberately broad pooling applies only to this check.

Run `python scripts/domain_support.py` from the archive root using the Python standard library. The [full report](reports/domain-support.json) lists settings, thresholds, the exact label map and the distribution over draws (seed 2027).

<!-- end domain-support -->

## What if we require the reported model names?

Pairwise can restrict both methods to their recorded labels. **Names only**
normalizes Unicode NFC, ASCII whitespace and case. **Allow citation numbers**
also accepts one trailing numeric reference such as [11] or [11, 12].
Punctuation, sizes, stars and variant suffixes still matter. The test only
removes scored rows. It never groups methods by a shared label such as Base.
The recorded label may itself have been reconstructed during extraction.

<!-- begin names -->

| Domain | Method labels | Works | Scores | Pairs | Lost | Both directions | Reversals | To or from tie |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Recommendation | All mapped names | 591 | 88,834 | 342 | 0 | 198 | 0 | 0 |
| Recommendation | Allow citation numbers | 522 | 68,518 | 267 | 75 | 149 | 0 | 9 |
| Recommendation | Names only | 514 | 67,446 | 259 | 83 | 144 | 1 | 8 |
| Search | All mapped names | 318 | 38,247 | 26 | 0 | 16 | 0 | 0 |
| Search | Allow citation numbers | 228 | 20,536 | 14 | 12 | 11 | 0 | 1 |
| Search | Names only | 227 | 20,506 | 14 | 12 | 11 | 0 | 1 |

| Recommendation | Works | Rectangles | Dataset | Cutoff | Gap in points [95%] |
| --- | ---: | ---: | ---: | ---: | ---: |
| All mapped names | 91 | 28,398 | 14.8% | 3.5% | 11.3 [9.7 to 12.8] |
| Allow citation numbers | 79 | 19,564 | 16.4% | 3.5% | 12.9 [10.7 to 15.4] |
| Names only | 78 | 19,433 | 16.4% | 3.5% | 12.9 [10.6 to 15.5] |

| Pair in the demo | LightGCN wins | NCF wins | Ties |
| --- | ---: | ---: | ---: |
| [All mapped names](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=LightGCN&right=NCF) | 4 | 3 | 0 |
| [Allow citation numbers](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=LightGCN&right=NCF&names=cited) | 3 | 3 | 0 |
| [Names only](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=LightGCN&right=NCF&names=literal) | 2 | 3 | 0 |

<!-- end names -->

Count a score only in a block with at least two surviving methods. The first
table requires five works per pair, including tied works. Lost pairs fell below
that threshold. The Both directions column requires a win in at least one work per side.
A reversal changes the sign of the majority of work outcomes among pairs
still supported. A change to or from a tie has its own column. The second
table reruns the matched NDCG analysis on surviving rows with the same
coordinate ambiguity rule. Confidence intervals resample works.

For LightGCN and NCF the reference suffixes in one paper and the Base Model
annotations in another matter even though both look innocuous. The changing
sample illustrates why a label mismatch alone cannot establish a mapping error.
See [all changed decisions](reports/method-names.json) and the
[analysis code](scripts/www_method_names.py). The Pairwise CSV adds reported
labels, their match type and the selected mode. A leading apostrophe guards
spreadsheet formulas in those label columns. JSONL preserves the original strings.

## How much of the disagreement comes from one dataset?

[Edition review and overlap sensitivity](reports/editions.json) reruns the five-work support threshold after every exclusion. A stratum is a method pair under one exact recorded protocol. We count a work only once. The last column requires at least two works favoring each method. Tied work votes contribute to support and favor neither method.

| Recommendation, strictest match | Supported | Opposing majorities | At least two works each way |
|---|---:|---:|---:|
| All observed comparisons | 23 | 10 | 4 |
| Remove later matches on at least six coordinates | 15 | 7 | 4 |
| Remove later matches on at least four coordinates | 11 | 6 | 2 |

The four original cases involve three pairs in eight works. All are on Amazon Beauty 2014. The detector requires both methods to agree exactly across multiple datasets and metrics or cutoffs. The first screen removes 600 block–pair observations. A post hoc sensitivity check lowers the minimum from six to four coordinates and removes 640. We exclude only matched cells in the later table under the year and source ID ordering. We recompute work votes and allow groups to lose support. Both surviving cases concern BERT4Rec versus SASRec, at NDCG cutoffs 10 and 20.

[UniGRec, Table 2](https://arxiv.org/pdf/2601.17438v1#page=8) reports cutoffs 5 and 10. [SODA, Table 2](https://arxiv.org/pdf/2603.00700v2#page=4) reports 10 and 20. Both papers give the same five baseline scores for Recall@10 and NDCG@10 on Beauty and Pet Supplies. Those 20 numbers generate 10 overlapping pairs on four coordinates. The papers have authors in common. This exploratory check cannot establish where the scores came from. The principal analysis keeps both works.

Run `python examples/overlap.py` for the scores. For a source check, put those two PDFs in a directory under their versioned arXiv filenames and append `--pdf-dir DIRECTORY`. The script checks hashes, method order, metric labels and values at recorded line addresses in Poppler layout text. The dataset assignment uses the printed group headings inspected when recording the addresses. The SODA source is a linked preprint with a matching DOI. Its agreement does not certify the proceedings PDF.

[PRISM](https://arxiv.org/pdf/2601.16556v1#page=7) and [MIRAGE](https://arxiv.org/pdf/2607.23762v2#page=7) illustrate a longer overlap. After converting MIRAGE percentages to fractions, 16 scores for SASRec and BERT4Rec agree across four categories and two NDCG cutoffs. This match passes the original threshold.

### What if protocols differ or are missing in repeated panels?

The [post hoc screen](reports/cross_protocol.json) asks whether another paper
prints the same scores for two methods even when the recorded settings differ.
Within a domain, the exact screen requires both values to match for the same
two methods at four or more distinct dataset and metric coordinates spanning
at least two datasets and two metric labels (cutoffs included). It skips
unspecified datasets, ambiguous coordinates, ties and values of zero or one.
It uses only the existing scale conversions. Each side fixes its own table,
task, split, preprocessing, candidate policy, language, backbone and training
condition. Matching does not require the two sides to agree on these fields.

For a deliberately conservative sensitivity analysis we exclude **both entire
works** in every flagged pair, even for comparisons with no score overlap.
We reapply the five-work support threshold. The gap subtracts the NDCG cutoff
switch rate from the dataset switch rate on the remaining recommendation
rectangles. The interval resamples surviving works with the exclusions fixed.

<!-- begin cross -->

| Recommendation | Work pairs flagged | Works set aside | Supported strata | Both directions | Two wins each way | Works with rectangles | Rectangles | Gap in points [95%] |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Original | 0 | 0 | 23 | 10 | 4 | 91 | 28,398 | 11.3 [9.7 to 12.8] |
| Exact labels | 36 | 42 | 5 | 2 | 0 | 77 | 23,396 | 11.9 [10.2 to 13.7] |
| Expanded warnings | 68 | 52 | 5 | 2 | 0 | 77 | 23,396 | 11.9 [10.2 to 13.7] |

Remaining work counts for the original strata with two wins each way, after removing both works in each exact-label match, in ascending order — 2, 3, 3, 3.

<!-- end cross -->

Run `python examples/protocol_overlap.py` from the archive root for an
independent check. It rebuilds the exact-label flags and both gap estimates
from `experiments.jsonl` and `results.jsonl` using only the Python standard
library. It indexes ordered pairs of scores, while the main analysis looks
up each method separately. The example uses representative publication IDs
to match the report's work keys.

The original strong disagreements lose support. That does not establish a
consensus. The expanded screen also looks for hit rate versus recall at the
same cutoff and Amazon names with an edition on only one side. It retains
the exact matches and never matches two different explicit editions. These
are warnings only. Neither screen changes any label or establishes a common
experimental origin.

**An example for review.** Compare [STARCRS, Table 2](https://arxiv.org/html/2601.13505v1)
with [SMTPO, Table 1](https://arxiv.org/html/2604.03671v1). Both use ReDial
and INSPIRED for conversational recommendation. The snapshot labels the first
task as top-N and the second as conversational. The full-catalog label for the
first paper is inferred. The second describes its own retrieval stage without
specifying every baseline pool. Flag the task labels and candidate sets for
review before interpreting the shared baseline numbers as independent tests.

### Can a reported rerun yield the same numbers?

A post hoc check connects [Su et al., BRIGHT Table 2](https://arxiv.org/pdf/2407.12883v4#page=7) to [Abdallah et al., Table 3 and Section 4](https://arxiv.org/pdf/2604.03676v1#page=4). The latter authors describe evaluating released checkpoints against the official benchmark. The publication record in Arena is [SIGIR 2026](https://doi.org/10.1145/3805712.3808566). The linked preprint is the source checked here. We have no execution logs and cannot verify run independence.

The check first matches 14 methods by name, 12 task columns and the printed average in the linked preprint against the graph. All 182 scores agree. It keeps the separate reported-average column out of the graph. The original paper’s Appendix A.1 and the reproduction’s model table identify eight shared retrievers. The [crosswalk](scripts/www_bright.py) uses these names and the dataset headers, with no numerical nearest-neighbor matching.

Across the eight shared methods, all eight nDCG@10 means agree at printed precision. Four of the 96 task scores differ. SFR-Mistral leads Instructor-XL on Sustainable Living by 19.2 to 19.1 in the original. The rerun reports a 19.1 tie. The other 335 pair directions agree, including unchanged ties. The mean is excluded from all 336 pair comparisons.

For six method pairs both scores coincide on all twelve tasks, for seventeen on eleven tasks and for five on ten. A rule requiring just six matching tasks could flag every pair even though the authors describe a rerun. The Arena screen also requires multiple metrics or cutoffs. The original table is used for this check only and contributes no votes. These observations cannot establish either reuse or independence.

The [reference rows](data/bright.json) preserve the eight benchmark rows, edition hashes and a digest over the rerun matrix. The [report](reports/bright.json) records every discrepancy. Offline replay verifies the publication values against that digest. To independently re-read both papers, install Poppler and place 2407.12883v4.pdf and 2604.03676v1.pdf in one folder. The optional command verifies exact PDF hashes, checks both headers, reads fixed rows and verifies the reported means separately. Changes in text layout can fail the address check.

```sh
python3 scripts/www_bright.py data/blocks.json data/bright.json --pdf-dir /path/to/pdfs --output bright-check.json
```

### Dataset editions

The [source register](data/editions/amazon.json) links the checked PDF versions, page numbers and before/after labels. We used the [RecSys Summer code list](https://github.com/YuFan-Microsoft/RecSysSummer/blob/7c1a0e1e1fd8c20f0f95dc2320d322ef584256ad/docs/Amazon-2023_Code.md) to find candidates for inspection. We looked up the version used by Arena or the DOI-bearing preprint. The external list selects works with code and supplies no independent ground truth. The [Amazon Reviews 2023 project](https://amazon-reviews-2023.github.io/) identifies the corresponding paper by Hou et al.

We inspected eight works. Seven supplied 21 revised labels covering 124 blocks. In 26 the year is explicit. Another 98 depend on a release citation or a preprint linked to the published version. The latter carry the `datasetEdition` inference flag. We left two externally preprocessed categories in [AlphaFree](https://arxiv.org/pdf/2603.02653v1#page=10) undated. The original source labels remain in the export. To verify the PDF hashes, run the following command using local copies named by the version IDs in the register.

```sh
python scripts/www_editions.py data/blocks.json data/editions/amazon.json --pdf-dir DIRECTORY --output editions.json
```

At the dataset matching step the number of conflicting strata moves from 294 to 296 of 595. The strictest row is unchanged. Dropping every dataset label beginning with the word Amazon leaves four supported strict strata, all on Yelp. None has two wins each way. The within-table dataset versus cutoff gap remains 14.3 points in 41 works (95% work bootstrap 11.5 to 17.2). This tests label sensitivity. Some bare category names may still refer to Amazon.

## Who enters the evaluation?

The same dataset label, candidate catalog and split can hide different evaluation samples.
We screened setup notes for differences across methods, then checked three flagged settings against the linked PDFs.
The screen is exploratory. Other blocks can still have unreported or missed differences.

| Setting | Flagged blocks | What changes across methods |
| --- | ---: | --- |
| [Candidate users, Table 3](https://arxiv.org/pdf/2603.13253v1#page=11) | 18 | Algorithms can select different users even with equal group sizes. Table 2 covers everyone. |
| [Profile denoising, Table 3](https://arxiv.org/pdf/2601.18009v1#page=10) | 27 | Each method is evaluated only on the users whose profiles it changed. Table 2 covers everyone. |
| [TEMPO, Table 4](https://arxiv.org/pdf/2601.09523v1#page=6) | 1 | Only NDCG given full temporal coverage depends on which queries the retriever covers in full, as defined in [Equation 5](https://arxiv.org/pdf/2601.09523v1#page=15). We retain the other three metrics. |

Omitting these 46 blocks removes 1,450 individual score comparisons across 110 work-pairs.
All 110 retain evidence. Four change winner, one moves into or out of a tie and 105 retain their direction.
These are within-work counts. The outcome of a pair across all works may differ.

For example, the **few-shot-2** rows of the denoising study report percentage changes relative to the original profiles.
In Table 2 DeepSeek leads Mistral on 14 of 27 measures, trails on 10 and ties on three.
Including Table 3 yields 23 wins, 27 losses and four ties. We selected this reversal after seeing
the outcomes and checked the 108 scores against PDF pages 9 and 10. Several measures use
the same rankings and users. They do not provide independent replications.

In Rankings and Pairwise, **Evaluation population** can omit or isolate flagged blocks.
The default keeps all published evidence. Each view filters its own data. The graph and the
paper's main counts keep the original snapshot. The Pairwise CSV records the selection and flag.

Run `python scripts/population.py --save filtered.jsonl` from the release. The command writes
a new comparisons file, rebuilding pair outcomes and weights from retained blocks. The
[report](reports/population.json) lists all reversals, source hashes and experiment IDs.
To verify local PDF editions, add `--pdf-dir PATH` with files named `2601.09523v1.pdf`,
`2601.18009v1.pdf` and `2603.13253v1.pdf`. No PDFs or network calls are required for replay.

## Which changes coincide with a different winner?

In [statistics.json](reports/statistics.json), inspect `matched.Recommendation.10-20.all`. Fix a work, publication, table, domain, task, candidates, split, preprocessing, language, backbone and training condition. For each model pair and each pair of distinct named datasets require one unique block per dataset and NDCG cutoff, with both methods present at both cutoffs. Duplicated coordinates are ambiguous. A missing result or tie removes the entire rectangle. Unknown protocol fields can match each other.

Compare winners across datasets at fixed cutoff and across cutoffs at fixed dataset. Each rectangle provides two opportunities in each direction. Within each work divide the respective counts by twice the number of rectangles. Average each rate equally across works. The three entries in each `workCounts` row are rectangles, dataset switches and cutoff switches. Sample works with replacement 5,000 times for the paired percentile interval on the difference. Rectangles can overlap and are never treated as independent.

The 91 recommendation works contribute 28,398 rectangles. The dataset and cutoff switch rates are 14.8% and 3.5%. Check `specified` for the subset with meaningful task and protocol fields and no flagged inferences, `withoutPanelMatches` for exclusion of works flagged by the repeated-panel detector, and `5-10` for the other cutoff contrast. These exploratory contrasts do not identify a causal effect. Cutoffs share ranked items and datasets may differ in tuning, users or labels. Search has little support at these cutoffs.

### How much evidence survives the screens together?

This post hoc check follows only the original recommendation rectangles for NDCG at 10 and 20.
Each line adds one restriction. Removing a conflicting row can never resolve a duplicate slot.
The order affects the intermediate counts. The work intervals are conditional on selection and
do not correct for trying several screens.

<!-- begin joint -->

| Cumulative step | Works | Rectangles | Dataset % | Cutoff % | Gap in points (95%) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 91 | 28,398 | 14.8 | 3.5 | 11.3 (9.7 to 12.8) |
| Protocol labels | 30 | 12,509 | 15.7 | 3.2 | 12.5 (10.4 to 14.8) |
| Same page and panel | 30 | 12,509 | 15.7 | 3.2 | 12.5 (10.4 to 14.8) |
| Complete score agreement | 23 | 10,060 | 15.4 | 3.2 | 12.1 (9.8 to 14.5) |
| Method labels | 22 | 7,180 | 18.2 | 3.3 | 14.9 (10.4 to 21.2) |
| No overlap flags | 19 | 6,190 | 19.7 | 3.7 | 16.0 (11.0 to 23.2) |
| No metric flags | 10 | 1,651 | 22.6 | 4.2 | 18.4 (8.7 to 31.3) |
| At least 5% apart | 10 | 1,096 | 5.9 | 0.2 | 5.8 (1.4 to 11.5) |

Of 30 works passing the protocol screen, 30 use full-catalog labels throughout their surviving rectangles. Before any exclusions the final 10 works contributed 2,037 rectangles with a 10.1 point gap. The other 81 works averaged 11.4 points. Within the final works the gap moves to 5.8 after filtering. 6 works have a positive gap, 4 zero and 0 negative. The surviving rectangles contain 1 cutoff switch across 2,192 opportunities before work weighting.

**Source follow-up.** The final rectangles use 556 distinct method scores. After dropping [Table 3](https://arxiv.org/pdf/2603.13253v1#page=11) we retain 1,080 rectangles from 10 works and 532 distinct scores. The gap is 6.0 points (1.4 to 12.0), with 0 cutoff switches. Dropping just that table from the original sample leaves 28,370 rectangles in 91 works and a gap of 11.30 points.

<!-- end joint -->

1. Require labels for task, candidates, split and preprocessing. Reject empty labels, unspecified, not reported and paper-defined fields, and any inferred fields. Generic descriptions can still pass. Full catalog can include exclusions of training items. These estimates cannot describe sampled candidates.
2. Require the same source URL, including its page fragment, and the same supplementary panel axis and value across all four corners. Absent panel metadata can match.
3. Keep a work only if every original rectangle agrees numerically with the addressed version in [the arXiv audit](reports/headercheck.json) or [a linked preprint](reports/counterparts.json). An unavailable counterpart fails this screen. Agreement with a preprint does not verify the publisher edition.
4. Match all eight reported method labels to their graph names, allowing case, spacing, Unicode normalization and trailing numeric citations. Shared naming errors can survive.
5. Drop both works in each exact or expanded [overlap flag](reports/cross_protocol.json). Identical scores can arise independently.
6. Drop whole works with any [metric warning](reports/metric_consistency.json) for HR or Recall versus NDCG, prefix consistency, or incompatible joint rank distributions at 10 and 20. This includes flags outside the retained rectangles. Some works lack testable metrics, so absence of a flag gives no guarantee.
7. Require each pair of scores to differ by at least 5% of the larger absolute score in all four corners. Removing close contests can itself suppress switches.

Recreate [joint.json](reports/joint.json) with `python scripts/www_joint.py data reports --output joint.json`.
Each `workCounts` entry gives rectangle count, dataset switches and cutoff switches, in that order.
The retained and excluded work summaries use the original rectangles to separate changes in work
composition from filtering within a work.

We checked the sole remaining cutoff switch after seeing the results.
In [Table 3 on page 11](https://arxiv.org/pdf/2603.13253v1#page=11), Antidote trails
ACFR-Useru on MovieLens-1M at NDCG@10 (0.0444 vs 0.0559) and leads at NDCG@20
(0.0599 vs 0.0562). The paragraph above the table says that the algorithms select
equally many users but can select different people. Full catalog describes items,
and leaves the evaluation population unspecified. The graph preserves the published comparison. For a common
population analysis omit the experiment IDs in `populationFollowup.experimentIds`
before aggregating. The follow-up drops affected rectangles without reopening duplicate
coordinates or removing the overall-user table. The other tables have not undergone
a systematic check for method-specific users, so this is a targeted sensitivity check.

### Does this also happen outside the graph?

The [readings](data/transfer.json) and [analysis](reports/transfer.json) cover two convenience samples from versioned arXiv preprints. Neither group contributes votes to the graph. The original effect was known. One agent read the sources before calculating these estimates. The agent could see the scores. The sampling rules were fixed locally before calculation. The published starting point is each fixed list of candidates with its decisions and observations. The replay does not rediscover candidates or require PDFs, HTML files or a model.

* PDF. A search for decimal scores and NDCG at both cutoffs identified 38 candidates among 396 conference-linked papers after five prior inspections were set aside. The first 24 in hash order were inspected using rendered pages and layout text. Two lacked a qualifying pair of public datasets.
* PDF follow-up. We fixed all remaining IDs in the same hash order after observing the initial estimate. We used the same reading rules. One repository PDF had only an ablation at both cutoffs on the screened page and one arXiv paper concerned scientific retrieval. Neither contributed observations. The remaining papers came from the same convenience sample. Results do not cover unreadable layouts, absent downloads or unrecognized headers.
* HTML. Of 2,029 archived records from 2025, 161 lacked a pinned HTML edition. We set aside 114 potential overlaps with the graph or conference sources. The table reader rejected 51 files with malformed spans. It found the required headers and two complete methods in 49 of the remaining files. We inspected 30 in hash order, including records without draft scores. The first pass accepted 19. A later check of the [FreqRec caption](https://arxiv.org/html/2511.06285v3#Sx4.T1) showed that the six selected baseline rows came from BSARec. We preserve the first result and drop that work from the retained analysis.

Within the first qualifying table use the first two eligible datasets and up to six complete methods in printed order. Check that N denotes NDCG. Compare winners as above at 10 and 20. The estimates have different coverage and method limits from the full graph. The bootstrap resamples works within each group. Its intervals describe variation among observed works, without adjusting for the selection procedure or shared experiments.

<!-- begin transfer -->

| Scope | Works | Strict pairs | Dataset | Cutoff | Gap in points [95% interval] |
| --- | ---: | ---: | ---: | ---: | ---: |
| PDF, retained | 22 | 275 | 20.14% | 2.35% | 17.79 [10.44, 26.52] |
| PDF, excluding flagged panels | 19 | 232 | 21.11% | 2.72% | 18.39 [9.82, 28.04] |
| HTML, initial | 19 | 243 | 23.50% | 3.75% | 19.75 [10.18, 31.68] |
| HTML, retained | 18 | 228 | 24.43% | 3.96% | 20.48 [10.37, 33.33] |
| HTML, excluding flagged panels | 17 | 213 | 25.87% | 4.19% | 21.68 [10.98, 34.12] |
| PDF, remaining hits | 12 | 161 | 12.85% | 4.57% | 8.27 [1.59, 15.79] |
| PDF, entire screen | 34 | 436 | 17.56% | 3.13% | 14.43 [8.81, 20.82] |
| PDF, entire screen excluding within-PDF matches | 32 | 408 | 17.77% | 3.33% | 14.44 [8.42, 21.24] |
| PDF, entire screen excluding the attack study | 33 | 424 | 17.21% | 3.10% | 14.11 [8.32, 20.61] |
| PDF, excluding HR alerts | 20 | 254 | 21.32% | 2.59% | 18.73 [10.60, 28.08] |
| PDF, excluding HR alerts and panel matches | 17 | 211 | 22.61% | 3.04% | 19.57 [10.28, 30.66] |
| PDF, excluding all mapped Hit pages | 15 | 191 | 17.52% | 3.00% | 14.51 [7.59, 22.60] |

Of the remaining 14 hits, 12 qualified. Dataset switches were more frequent in 6 works and less frequent in 2. The remaining 4 had equal rates. We omitted 5 rectangles with a printed tie.

Matched explicit Hit columns on 7 of 22 original PDF pages. Of 44 profiles checked in 4 works, 14 triggered an alert in 2 works.

| Edition | Setup | Profiles checked | Alerts |
| --- | --- | ---: | ---: |
| [2508.05352v1](https://arxiv.org/pdf/2508.05352v1#page=7) | Single target | 12 | 11 |
| [2408.12153v1](https://arxiv.org/pdf/2408.12153v1#page=8) | Insufficient evidence of one target | 0 | 0 |
| [2501.15087v2](https://arxiv.org/pdf/2501.15087v2#page=5) | Insufficient evidence of one target | 0 | 0 |
| [2510.04239v1](https://arxiv.org/pdf/2510.04239v1#page=6) | Single target | 8 | 3 |
| [2509.02017v1](https://arxiv.org/pdf/2509.02017v1#page=6) | Single target | 12 | 0 |
| [2411.01457v2](https://arxiv.org/pdf/2411.01457v2#page=5) | Single target | 12 | 0 |
| [2412.18170v1](https://arxiv.org/pdf/2412.18170v1#page=6) | Insufficient evidence of one target | 0 | 0 |

#### Disjoint ranks in the full PDF sample

Across 34 retained PDFs we mapped 13 tables with auxiliary scores. In 9 single-target studies, 15 of 96 profiles were incompatible with the ranking assumptions. Removing all 3 affected works from the original nested contrast leaves 14.64 points in 31 works.

| Study and protocol | Auxiliary metric | Profiles checked | Incompatible |
| --- | --- | ---: | ---: |
| [2508.05352v1](https://arxiv.org/pdf/2508.05352v1#page=7) | HR | 12 | 11 |
| [2408.12153v1](https://arxiv.org/pdf/2408.12153v1#page=8) | HR | 0 | 0 |
| [2501.15087v2](https://arxiv.org/pdf/2501.15087v2#page=5) | HR | 0 | 0 |
| [2510.04239v1](https://arxiv.org/pdf/2510.04239v1#page=6) | HR | 8 | 3 |
| [2505.13974v1](https://arxiv.org/pdf/2505.13974v1#page=6) | Recall | 12 | 0 |
| [2508.13670v1](https://arxiv.org/pdf/2508.13670v1#page=6) | Recall | 12 | 0 |
| [2509.02017v1](https://arxiv.org/pdf/2509.02017v1#page=6) | HR | 12 | 0 |
| [2411.01457v2](https://arxiv.org/pdf/2411.01457v2#page=5) | HR | 12 | 0 |
| [2412.18170v1](https://arxiv.org/pdf/2412.18170v1#page=6) | HR | 0 | 0 |
| [2508.19507v2](https://arxiv.org/pdf/2508.19507v2#page=7) | HR | 0 | 0 |
| [2504.04843v3](https://arxiv.org/pdf/2504.04843v3#page=6) | HR | 12 | 1 |
| [2504.06586v1](https://arxiv.org/pdf/2504.06586v1#page=7) | HR | 12 | 0 |
| [2406.02048v3](https://arxiv.org/pdf/2406.02048v3#page=2) | Recall | 4 | 0 |

| Selection | Works | Rectangles | Nested gap | Disjoint gap | Change [95%] |
| --- | ---: | ---: | ---: | ---: | ---: |
| Matched | 7 | 75 | 14.18 | -25.16 | -39.34 [-62.73, -21.95] |
| Stable to rounding | 5 | 48 | 12.53 | -17.12 | -29.65 [-44.09, -12.22] |
| Exclude flagged works and within-PDF matches | 6 | 66 | 12.84 | -31.20 | -44.04 [-67.86, -26.26] |
| More than one retained rectangle per study | 6 | 74 | 16.54 | -12.68 | -29.23 [-38.80, -19.29] |

#### What if we chose other datasets from the same tables?

After examining the influential examples we read 256 more HR, Recall and NDCG values. We retained the original methods, tables, backbones and auxiliary metric. Each extra dataset must have all four scores for the same methods. We screened each unordered pair of datasets with the same compatibility, tie and rounding checks as before. No new papers were sampled.

Fixed holds the original supported papers for that row's rounding rule. Expanded admits any of the nine single-target panels with a supported dataset pair. Average all eligible rectangles within paper for the two gap columns. The next column instead weights dataset pairs equally within paper. Each paper always gets one vote. Gaps are in percentage points.

| Selection | Works | Dataset pairs | Rectangles | Nested | Disjoint | Equal pairs, disjoint |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Matched, fixed | 7 | 39 | 386 | 25.26 | -14.35 | -14.45 |
| Matched, expanded | 8 | 40 | 388 | 22.11 | -25.06 | -25.14 |
| Stable, fixed | 5 | 26 | 268 | 15.41 | -11.82 | -10.63 |
| Stable, expanded | 8 | 31 | 274 | 30.46 | -15.72 | -14.98 |

Now choose exactly one supported dataset pair per paper. We count the sign of the mean disjoint gap for every such selection, retaining ties and repeated values. This describes the space of choices in the observed panels. It assigns no probabilities to researcher decisions.

| Selection | Choices | Negative | Zero | Positive | Minimum | Maximum |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Matched, fixed | 32,400 | 30,202 | 0 | 2,198 | -38.82 | 14.05 |
| Matched, expanded | 32,400 | 32,400 | 0 | 0 | -46.47 | -0.21 |
| Stable, fixed | 1,080 | 1,005 | 15 | 60 | -27.88 | 5.33 |
| Stable, expanded | 3,240 | 3,165 | 15 | 60 | -29.92 | 3.33 |

The additional supported study is [IADSR, Table 2](https://arxiv.org/pdf/2510.04239v1#page=7). Only two matched rectangles qualify there. Its gap of −100 points receives a full work vote. This explains why the expanded mean can differ substantially from the fixed mean.

Inspect `datasetChoice.choices` in [transfer.json](reports/transfer.json) for every panel, including unsupported pairs. Each count vector gives the number of rectangles followed by the two nested and two disjoint switch counts in dataset then rank order. [The script](scripts/www_dataset_choice.py) locates the additional cells using the same physical PDF pages. Values in `extraDatasets` in the [readings](data/transfer.json) follow the original method order, with Hit or Recall at 10 and 20 then NDCG at 10 and 20. This check leaves table selection, method selection and dependence between papers unresolved.

Potential dependence, measured on the retained sample

- [2504.04452v2](https://arxiv.org/abs/2504.04452v2) and [2503.04406v3](https://arxiv.org/abs/2503.04406v3) share 8 identical printed scores of 8 with the same method, dataset and cutoff labels.
- [2412.14978v1](https://arxiv.org/abs/2412.14978v1) and [2509.09114v1](https://arxiv.org/abs/2509.09114v1) share 23 identical printed scores of 24 with the same method, dataset and cutoff labels.

<!-- end transfer -->

The two negative gaps in the follow-up are [MEMBER, Table 3](https://arxiv.org/pdf/2508.19507v2#page=8) and [TCM-HEDPR, Table 1](https://arxiv.org/pdf/2509.23560v1#page=7). In the latter we skipped the clinical dataset and used the two public datasets. In [DDSP, Table 2](https://arxiv.org/pdf/2504.06586v1#page=8) we compared recommendation quality for the same victim model across attacks with a fixed budget. The table gives a sensitivity analysis removing this study.

To check all retained PDF scores, name each PDF by its versioned arXiv ID followed by `.pdf`. Run `python scripts/www_transfer.py data/transfer.json replay-pdf.json --works data/works.jsonl --pdf-dir /path/to/pdfs`. The optional step uses Poppler layout text and checks the edition digest, physical page and every stored decimal by zero-based line and decimal ordinal. It does not check the semantic reading of the headings.

The original sensitivity analysis omits all works involved in any match of at least eight literal scores with identical method names and the same two ordered dataset labels. The original PDF and HTML samples enter that matching step. The entire-screen sensitivity instead searches the union of original and additional PDFs for within-PDF matches. Shared implementations or benchmarks can yield identical results. This check can miss renaming, changes of scale or reuse in other tables. Neither disjoint identifiers nor the absence of a match establishes independence.

**Conditional Hit check.** After a discrepancy surfaced in [M³BSR, Table 2](https://arxiv.org/pdf/2508.05352v1#page=7), we screened the physical page used in every retained PDF from the original draw. We required explicit HR or Hit labels at both cutoffs and mapped the same methods and datasets. The first example prompted this analysis and is included. This is a post hoc sensitivity check. We did not substitute Recall for Hit or apply it to HTML.

Only a described last test item or leave-one-out evaluation qualified. With one binary target and identical lists and query weights across metrics, a hit by rank k contributes at least 1/log₂(k+1) and at most one. For each additional hit from 11 to 20 the contribution is between 1/log₂(21) and 1/log₂(12). We check these necessary bounds, including monotonicity and half a last printed unit of rounding on every score. One profile is a method and dataset in a work. A violation may reflect a different implementation or sample. It cannot identify an extraction error by itself.

For GRU4Rec on Kuaishou, 0.0853 HR@10 implies NDCG@10 of at least 0.0246 after rounding allowances. The table prints 0.0021. In [IADSR, Table 2](https://arxiv.org/pdf/2510.04239v1#page=7) the Sports GRU4Rec base row reports 0.0940 HR@10 and 0.0150 HR@20. All original decimals stay fixed. Sensitivities remove whole works and recompute equal-work estimates and intervals.

`hitFollowUp` in [the observations](data/transfer.json) follows the method and dataset order in `pdf.sample`. Each row has Hit at 10 and 20 on the first dataset followed by the same two cutoffs on the second. DimeRec prints percentages with standard deviations. The reader selects only the means. [The report](reports/transfer.json) includes the setup page and line, the zero-based layout line and decimal column of each score, and the tests per profile. To verify the original Hit check, including PDF hashes, page inventory and decimals, run `python scripts/www_transfer_hits.py data/transfer.json /path/to/pdfs` using the retained versions named `<arXiv ID>v<version>.pdf`. Offline reproduction uses the stored readings.

The follow-up extends the original Hit check across both PDF draws. We rechecked
each selected page for explicit Hit headers at 10 and 20 and inspected train/test
descriptions for additional single-target tables with Recall. The six new grids in
`extraRankReadings` follow the same order as `hitFollowUp`. One maps Hit but has
insufficient evidence for a single target. We used the Rec columns for SASRec in
[Table 2 of DDSP](https://arxiv.org/pdf/2504.06586v1#page=8). Dashes in the
adjacent attack columns change the decimal offsets across rows. The PDF command
above verifies both sets of readings. The report records the selected coordinates.

For one relevant item, Recall at k equals the probability of a hit by rank k.
The follow-up applies the graph study's joint feasibility check to both metrics.
One distribution over target ranks must explain each method's auxiliary and
NDCG scores at both cutoffs, within rounding. In [Table 1](https://arxiv.org/pdf/2504.04843v3#page=3)
the GRU4Rec **+ Mask** row on Beauty has a Hit increase of 0.0256. Standard
discount implies at most 0.00717 added NDCG even after rounding Hit, below
the smallest compatible printed gain of 0.0072. Table 1 refers to the general
evaluation setup in Section 5.1. The check assumes that setup applies.
This small discrepancy could reflect different rounding or evaluation rules.

The nested gap subtracts switches between NDCG@10 and NDCG@20 from switches
between datasets. The disjoint gap instead compares NDCG@10 with the increment
from ranks 11 through 20, recomputing both axes on the same rectangles. Each
method must be compatible on both datasets. A tie at either cutoff or on the
increment excludes the pair. Stability additionally requires that no rounding
interval can change any of the six pairwise signs. The table gives percentage
points, weighting studies equally. The interval uses 5,000 paired resamples
of studies. See `rankFollowUp` in [the report](reports/transfer.json) for the
per-study counts, exclusions and both individual intervals.

This is an exploratory check on selected tables outside the ranking. The
disjoint estimate is sensitive to small studies. The attention study with
two methods contributes just one rectangle and receives the same weight as a
larger study. Dropping that study leaves the direction of the change intact,
but the interval for the disjoint gap then includes zero. A larger switch
rate in the later ranks can also reflect small increments and measurement noise.

### Which change most often alters the winner?

Run `python examples/switches.py`. This example uses SQLite to reconstruct the strict comparisons from the experiments and results tables. It checks every work against `axes` in [panel-audit.json](reports/panel-audit.json). The SQL groups by `work_id` and verifies a one-to-one mapping to the report's representative `publication_id`. It never reads the browser graph.

This exploratory extension uses the table settings described in the schema. Hold the source, table, task, method pair, recorded conditions and table setting fixed. Require two datasets with both NDCG and Recall at both cutoffs. Do not substitute Hit Rate for Recall. Drop a dataset if a metric and cutoff have multiple blocks. Require both methods and a strict winner at all eight positions.

There are four ways to change just the dataset, one at each combination of metric and cutoff. Repeat for metric and cutoff. The report lists each work's group count and counts of switches across datasets, metrics and cutoffs, in that order. Divide the three counts by four times the group count. Give each work equal weight. For paired percentile intervals, resample works with replacement 5,000 times using seed 42. Groups overlap within works, and different works can reuse experiments.

<!-- begin switches -->

| Cutoffs | Selection | Works | Groups | Dataset | Metric | Cutoff |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 10, 20 | Strict | 62 | 15,767 | 14.2% | 6.5% | 4.5% |
| 10, 20 | Count a tie as a third outcome | 62 | 16,311 | 15.8% | 7.7% | 5.6% |
| 10, 20 | Strict, specified protocol | 13 | 3,461 | 13.0% | 5.9% | 3.9% |
| 5, 10 | Strict | 61 | 15,468 | 15.5% | 6.6% | 5.8% |
| 5, 10 | Count a tie as a third outcome | 61 | 16,058 | 16.7% | 7.6% | 6.8% |
| 5, 10 | Strict, specified protocol | 20 | 5,358 | 13.5% | 7.0% | 5.9% |

At 10 and 20 the dataset minus metric gap is 7.7 points (95% interval 6.1 to 9.4). The metric minus cutoff gap is 2.0 points (95% interval 1.1 to 3.1). At 5 and 10 the corresponding metric minus cutoff gap is 0.8 points (95% interval −0.3 to 1.8). The cohorts differ. The intervals are descriptive and unadjusted for multiple comparisons.

### Do nested lists hide changes in the winner?

The next check uses Recall in the same complete, strict groups as above. For a fixed ranking, relevance set, query weights and normalization, Recall@2k minus Recall@k measures the contribution of ranks k+1 through 2k. These assumptions can fail. Separate ranks can still be statistically dependent. We cannot measure uncertainty from the original test queries or random seeds.

Each row uses the same groups for both designs. Compare the first k positions with the first 2k (prefix) or with the next k alone (bands). A reversal between prefixes requires a reversal between bands because the two contributions add. A small late advantage can be hidden by an earlier lead. A larger switch rate for bands is therefore mechanically possible. Its size and the comparison with dataset switches are empirical.

| k | Filter | Works | Groups | Prefix dataset | Prefix cutoff | Band dataset | Band rank | Band dataset minus rank [95%] | Change in gap [95%] |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | Matched | 62 | 15,399 | 14.4% | 5.4% | 20.0% | 22.4% | −2.5 [−6.1 to 0.8] | −11.5 [−14.1 to −9.2] |
| 10 | Stable to rounding | 62 | 12,699 | 12.3% | 5.1% | 17.5% | 19.5% | −2.0 [−6.0 to 1.6] | −9.2 [−12.2 to −6.6] |
| 10 | Specified protocol | 13 | 3,405 | 11.7% | 4.2% | 16.8% | 19.0% | −2.2 [−6.0 to 1.3] | −9.7 [−13.0 to −7.2] |
| 10 | Drop works with decreases | 61 | 15,327 | 13.9% | 5.4% | 19.6% | 22.5% | −2.9 [−6.5 to 0.4] | −11.4 [−14.1 to −9.1] |
| 5 | Matched | 61 | 14,830 | 16.7% | 6.7% | 21.7% | 25.1% | −3.4 [−6.7 to −0.3] | −13.4 [−17.5 to −10.1] |
| 5 | Stable to rounding | 61 | 11,774 | 14.5% | 5.7% | 19.0% | 22.4% | −3.3 [−6.7 to −0.2] | −12.2 [−16.4 to −8.6] |
| 5 | Specified protocol | 20 | 5,129 | 13.5% | 7.0% | 18.7% | 22.0% | −3.3 [−7.4 to −0.2] | −9.8 [−13.5 to −6.5] |
| 5 | Drop works with decreases | 58 | 14,273 | 15.2% | 6.7% | 21.1% | 24.7% | −3.6 [−7.1 to −0.3] | −12.0 [−14.9 to −9.5] |

At 10-20 we dropped 73 groups for scale, 12 for decreasing recall and 283 for a tied increment. At 5-10 we dropped 98 groups for scale, 117 for decreasing recall and 423 for a tied increment.

Exclusions apply in that order. We skip groups with values outside 0 to 100 or spanning both sides of the scale boundary (at most one and above one). This can also exclude valid percentages. Decreases are diagnostic flags and may reflect a changed protocol. The rounding analysis requires all within-pair Recall margins, including differences of increments, to exceed the sum of half-units at the last stored decimal of each input. Trimmed trailing zeros can make this conservative. Filters apply separately.

Rates average two contrasts per axis within a group, then groups within works and finally works equally. Gaps are in percentage points. Change subtracts the prefix gap from the band gap, with the same 5,000 paired work resamples for all contrasts. These exploratory intervals do not account for multiple testing. In panel-audit.json each workCounts vector gives group count followed by switch counts in the four rate columns in table order.

<!-- end switches -->

The specified subset requires task, candidate policy, split and preprocessing to pass the study's text completeness check, with no flagged inferences. Matching labels can conceal differences in tuning or populations. The cutoffs share ranked items and the metrics depend on the same lists. These frequencies describe complete reported comparisons. They cannot establish a causal effect.

### Can the reported metrics come from one ranking?

Assume one relevant item, the same ranked lists and query weights at both
cutoffs, and NDCG using the usual base-two log discount. An additional hit
between cutoffs k and l contributes between 1/log2(l+1) and 1/log2(k+2) to
the change in NDCG. Thus the NDCG increase must lie between those two
factors times the hit-rate increase. With a single target, recall equals
hit rate. We check nondecreasing scores and NDCG no larger than hit rate too.

The [post hoc screen](scripts/www_metric_consistency.py) looks for leave-one-out
splits or a candidate description mentioning one positive, without flagged
inferences. It holds source, table, page, method, dataset, panel setting and
recorded protocol fixed. It considers every pair of common cutoffs and skips
ambiguous coordinates. Values must all be positive fractions or all above one
and at most 100. Each interval allows half a unit in the last serialized place.
Omitted trailing zeros can widen this allowance. The
[ledger](reports/metric_consistency.json) lists scores in the order H@k,
H@l, NDCG@k, NDCG@l, substituting Recall for H where indicated.

<!-- begin consistency -->

The screen flags 375 of 5,010 method and cutoff combinations in 55 of 94 tested works. It skips 13 combinations for scale or zero values. Only 29 tested works also enter the switch analysis.

| Recommendation | Works | Rectangles | Dataset | Cutoff | Gap in points [95%] |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original | 91 | 28,398 | 14.8% | 3.5% | 11.3 [9.7 to 12.8] |
| Remove HR warnings | 79 | 19,852 | 14.6% | 3.6% | 11.0 [9.4 to 12.8] |
| Remove HR and Recall warnings | 73 | 18,126 | 14.8% | 3.6% | 11.2 [9.4 to 13.1] |
| Tested works with no warning | 11 | 3,470 | 12.5% | 2.0% | 10.4 [7.7 to 13.0] |

| Evidence for a flagged check | Works | Tables | Checks | All four equal | Distinct cells |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cited arXiv version | 30 | 33 | 251 | 251 | 986 |
| Linked preprint only | 4 | 4 | 46 | 46 | 172 |
| No reading | 21 | 22 | 78 | — | — |

<!-- end consistency -->

Each removal drops every comparison from a flagged work. Intervals resample
the retained works. The last row requires at least one test in a work. It
does not require a test on every row used in that work. Several cutoffs can
reuse a score. These counts cannot estimate the extraction error rate.

For the source follow-up we assigned row and column coordinates using the
headers of each accessible table. A script then read the four numbers at
those positions. This targeted audit used known warnings. It measures
numeric agreement at assigned cells. It cannot certify the model mapping,
protocol, source edition used at ingestion or correctness of the published
experiment. A linked preprint is separate evidence for a conference paper.
The ledger retains the original method labels and experiment IDs in score
order. Check variants such as `HGNN + Side [40]` before using a canonical name.

[Addresses](data/metric-sources/addresses.json) list graph publication,
source table and versioned PDF with SHA-256. Rows give reported dataset,
panel axis and value, canonical method and coordinates by metric. Count
physical page lines and decimal tokens starting at one in the output of
`pdftotext -layout -f PAGE -l PAGE`. Repeated cutoffs can reuse a cell.
The offline reproduction compares [readings](data/metric-sources/observations.json)
against the graph. To re-read the PDFs, place the pinned files named
`<id>v<version>.pdf` in a directory and run
`python scripts/www_metric_sources.py data/metric-sources/addresses.json /path/to/pdfs`.
Use the recorded edition and check the text layout if Poppler versions differ.

Two source checks illustrate the distinction. In
[TADA, Table 6](https://arxiv.org/html/2601.10933v1), the overall Yelp row for
CMRSI with GRU4Rec prints H@10 of 0.0199 and N@10 of 0.0990. In
[MB-DGT, Table III](https://arxiv.org/html/2602.10493v1), the MGNN-SPred row
on Taobao gains 0.106 in HR from 5 to 10 and 0.086 in NDCG. Even if every
additional hit were at rank six, the latter gain could reach only about 0.038.
These values match the published tables. Multiple targets, nonstandard
discounts, different lists or weighting, transcription and reporting errors
can all warrant investigation. We keep the printed numbers.

### How much does overlap matter for NDCG itself?

The main study compares nested prefixes. We repeat the contrast with disjoint rank ranges, under stronger assumptions. We use the same pairs, tables, datasets, settings and methods on both sides of this new comparison. This selection differs from the original NDCG cohort and the eight-coordinate Recall check.

For one target, a hit at rank r contributes 1/log₂(r+1) if r is within the cutoff and zero otherwise ([Krichene and Rendle](https://ijcai.org/proceedings/2021/0651.pdf)). With fixed rankings and query weights, NDCG@2k minus NDCG@k isolates the discounted contribution from ranks k+1 through 2k. A reversal between cumulative scores requires one between bands. The increase in rank switches thus has a mechanical direction. The size of the increase and the relative frequency of switches across datasets are empirical.

We match source, table, URL, panel setting and task, preprocessing, split, candidates, language, backbone and training condition. We require leave-one-out or an explicit single-positive candidate label and exclude inferred fields. Each dataset must have a unique block for each metric and cutoff with matching source labels for the dataset. Use HR if complete on both datasets for both methods. Otherwise use Recall, which coincides with HR under this assumption. Never switch metrics to rescue an incompatible profile.

For each method on each dataset we test whether **one distribution over target ranks** could produce all four rounded scores. Let x and y be the hit probabilities at k and 2k. The early discounted mean must lie between x/log₂(k+1) and x. The increment lies between (y−x)/log₂(2k+1) and (y−x)/log₂(k+2). We require simultaneous feasibility with 0 ≤ x ≤ y ≤ 1 and the rounding intervals on both hit rates and both NDCG scores. This is stronger than the preceding warning screen. Compatibility alone cannot establish that the authors used one target or the same test queries. Missing trailing zeros can widen intervals.

Run [the MovieLens example](examples/discounted.py) with `python3 examples/discounted.py`. In [TD3, Table 2](https://arxiv.org/pdf/2502.02854v2#page=6), compare the Full-Data and TD3 columns for ML-1M. On the authors' percentage scale, Full-Data leads at both cutoffs (58.82 versus 45.93 at 10 and 60.93 versus 48.97 at 20). Subtracting gives 2.11 versus 3.04 for ranks 11–20. The latter is a discounted contribution to the original ranking. It says nothing about statistical significance or the effect of reranking the lower positions by themselves.

The optional cross-check fits nonnegative masses at every rank from 1 to 2k plus a miss, with their sum constrained to one. It verifies the analytic decision for every distinct tested profile (including failed checks) using SciPy linear programming. Run from the unpacked release.

```sh
python3 scripts/www_metric_consistency.py data --verify-ranks --output verified-ranks.json
```

### Can rounding or thin evidence explain the contrast?

Only the joint distribution check and the discounted band analysis below restore trailing zeros. The earlier warning screen retains the precision in the frozen graph. We require the cited arXiv edition and page, a unique table and condition, the source dataset label, metric, method, address and the same numeric value. We use the archived page readings from the header and metric checks. A linked preprint cannot supply precision for a conference edition. Elsewhere we retain the stored precision, which can still give wider intervals.

For example, [Table 3, Office](https://arxiv.org/pdf/2604.05379v2#page=8) reports CoSeRec at 0.0500 and 0.0611 NDCG, with hit rates 0.0811 and 0.1346. Using 0.05 allows a rounding error of 0.005. Using 0.0500 allows only 0.00005. The latter rules out the joint rank distribution. MCLRec on Sports in the same table and [MBGCN in Table 3](https://arxiv.org/pdf/2602.23132v1#page=7) also change status. Incompatibility concerns our assumptions. We retain all published values.

To separate rounding from selection, keep every matched rectangle and its weight. On each dataset, subtract the two methods' NDCG intervals at each cutoff (half a unit of the last place per cell). Intersect each margin interval with each strict sign. The late margin is the longer minus the shorter prefix margin. It can be positive if the upper endpoint of the former exceeds the lower endpoint of the latter, and negative under the reverse inequality on the opposite endpoints. Enumerate these sign triples on both datasets and average rectangle minima and maxima within works, then equally across works. Bound the change jointly within each rectangle.

These are outer bounds conditional on strict winners. They allow different rounding errors for a cell shared by several rectangles and relax the hit-rate constraints after selection. An endpoint need not be attainable. The bounds have no confidence level. We separately vary the minimum support per work because a single surviving rectangle can carry the weight of an entire table. This changes the sample and gives a sensitivity analysis only. The report retains the original results under `scorePrecision.storedOnly` and the cell-level changes under `scorePrecision.changes`.

<!-- begin discounted -->

| k | Filter | Works | Rectangles | Prefix dataset | Prefix cutoff | Band dataset | Band rank | Prefix gap | Band gap [95%] | Change [95%] |
| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | Compatible | 32 | 12,513 | 13.3% | 2.5% | 20.0% | 24.4% | 10.9 | −4.4 [−8.6 to −1.3] | −15.3 [−19.9 to −11.5] |
| 10 | Stable to rounding | 32 | 8,719 | 9.9% | 2.0% | 15.1% | 20.2% | 7.9 | −5.1 [−12.4 to −0.6] | −13.0 [−20.2 to −7.8] |
| 10 | Drop incompatible works | 14 | 6,504 | 12.3% | 2.0% | 16.4% | 19.2% | 10.3 | −2.8 [−6.7 to 0.7] | −13.1 [−18.2 to −8.6] |
| 10 | Drop overlaps | 29 | 11,792 | 13.6% | 2.6% | 20.7% | 25.6% | 11.0 | −4.9 [−9.7 to −1.5] | −15.9 [−21.1 to −11.6] |
| 10 | Drop both | 12 | 6,084 | 12.5% | 2.2% | 17.1% | 20.6% | 10.4 | −3.5 [−7.8 to 0.3] | −13.9 [−19.5 to −8.7] |
| 5 | Compatible | 56 | 12,976 | 14.0% | 3.9% | 20.5% | 27.0% | 10.1 | −6.5 [−9.9 to −3.5] | −16.6 [−20.7 to −13.0] |
| 5 | Stable to rounding | 55 | 8,595 | 10.6% | 2.8% | 15.5% | 21.2% | 7.8 | −5.7 [−9.1 to −2.8] | −13.5 [−17.5 to −10.0] |
| 5 | Drop incompatible works | 21 | 3,430 | 15.0% | 4.8% | 23.0% | 29.4% | 10.2 | −6.5 [−11.0 to −2.0] | −16.7 [−22.3 to −11.0] |
| 5 | Drop overlaps | 44 | 9,995 | 14.3% | 3.7% | 22.3% | 27.5% | 10.6 | −5.2 [−9.2 to −1.8] | −15.8 [−20.7 to −11.7] |
| 5 | Drop both | 18 | 2,711 | 15.1% | 4.8% | 24.2% | 29.1% | 10.3 | −4.9 [−9.5 to −0.3] | −15.2 [−21.0 to −9.2] |

At 10-20, 17,826 candidate rectangles lose 293 to a prefix tie, 324 to missing common hit evidence, 205 to scale or zero values, 3,668 to incompatible rank distributions, 75 to mixed scales, 0 to decreasing NDCG and 748 to tied increments. Of the retained rectangles, 9,444 use HR and 3,069 use Recall.

At 5-10, 18,709 candidate rectangles lose 322 to a prefix tie, 1,539 to missing common hit evidence, 116 to scale or zero values, 2,963 to incompatible rank distributions, 0 to mixed scales, 0 to decreasing NDCG and 793 to tied increments. Of the retained rectangles, 6,534 use HR and 6,442 use Recall.

Of 4,838 distinct score cells on 86 cited pages, 405 had more decimal places in the PDF. These counts cover the source checks, including cells outside the retained comparisons.

| k | Precision | Works | Matched | Stable | Disjoint gap | Positive to negative |
| ---: | --- | ---: | ---: | ---: | ---: | ---: |
| 10 | Stored | 32 | 12,583 | 8,097 | −4.46 | 21 |
| 10 | With PDF precision | 32 | 12,513 | 8,719 | −4.40 | 20 |
| 5 | Stored | 56 | 12,993 | 8,529 | −6.50 | 32 |
| 5 | With PDF precision | 56 | 12,976 | 8,595 | −6.51 | 32 |

Outer bounds under rounding, in percentage points, with the matched sample fixed.

| k | Nested | Disjoint | Change |
| ---: | ---: | ---: | ---: |
| 10 | 10.31 to 11.10 | −9.72 to 0.30 | −20.46 to −10.62 |
| 5 | 8.66 to 10.78 | −14.67 to −0.74 | −24.68 to −11.41 |

Sensitivity to the minimum number of rectangles per work. Each column applies the minimum after its own filter. Gaps are in points.

| k | Minimum per work | Matched works | Gap | Stable works | Gap |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 10 | 1 | 32 | −4.40 | 32 | −5.10 |
| 10 | 2 | 31 | −4.54 | 29 | −2.18 |
| 10 | 5 | 30 | −4.69 | 29 | −2.18 |
| 10 | 10 | 30 | −4.69 | 29 | −2.18 |
| 10 | 50 | 24 | −2.95 | 22 | −2.49 |
| 10 | 100 | 21 | −2.49 | 19 | −1.80 |
| 5 | 1 | 56 | −6.51 | 55 | −5.73 |
| 5 | 2 | 56 | −6.51 | 54 | −5.84 |
| 5 | 5 | 55 | −6.62 | 51 | −6.18 |
| 5 | 10 | 52 | −7.01 | 49 | −6.84 |
| 5 | 50 | 43 | −6.87 | 39 | −7.39 |
| 5 | 100 | 35 | −6.01 | 29 | −6.91 |

<!-- end discounted -->

Each row compares the same retained rectangles under both definitions. Rates average the two edges per axis, then rectangles within work, then works equally. Gaps subtract the rank switch rate from the dataset switch rate in percentage points. Change subtracts the prefix gap from the disjoint gap. The intervals use 5,000 paired work resamples with seed 42. The filters are exploratory. They condition on available scores and exclude ties, and do not account for uncertainty within the original experiments.

Stable means that all three pair margins per dataset (both prefixes and the increment) exceed the rounding allowances. The incompatible-work filter drops any work with a tested rectangle rejected by the joint rank constraint. The overlap filter drops both ends of all exact and expanded cross-protocol matches. These checks do not prove independence. [Machine-readable counts](reports/metric_consistency.json) are under `ndcgBands`.

#### What follows from nesting alone?

A rectangle compares two methods on two datasets. Each corner has one strict winner. The gap is the fraction of changes across datasets minus the fraction across rank ranges. Both axes have two edges. Keep the early winners fixed and replace the total scores by the increments for later ranks.

* If the early winners differ, the gap is +1 when neither dataset switches across ranks. With one or two such switches, the gap is zero.
* If the early winners agree, the gap is −1 when both datasets switch across ranks. With zero or one switch, the gap is zero.

For either dataset, the total margin equals the early margin plus the late margin. Whenever the total reverses the early winner, the late margin must also reverse it. Replacing totals with increments can therefore only add switches across ranks. This proves that a single rectangle’s gap stays fixed or falls by exactly one. A positive gap can become negative only after aggregation. The magnitude of the fall and the final sign depend on the observations. These statements require the same strict rectangles with unchanged weights throughout.

For a concrete example see [MUFFIN, Table 2](https://arxiv.org/pdf/2508.13670v1#page=6). DuoRec leads FMLPRec at 10 and 20 on Beauty and Toys. FMLPRec leads on positions 11–20 for both. The gap moves from 0 to −1.

<!-- begin transitions -->

#### How many papers reverse the ordering?

A crossing requires a positive nested gap and a negative disjoint gap in the same paper. Zeros on either side are excluded from the crossing count. Columns +1 → 0 and 0 → −1 count rectangles. The drop is their combined share averaged over papers, in percentage points. The last column reports the range of disjoint gaps after removing each paper in turn.

| Sample (10 and 20) | Papers | Crossings | Rectangles | +1 → 0 | 0 → −1 | Drop | Omit one paper |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Graph NDCG | 32 | 20 | 12,513 | 919 | 654 | 15.27 | -4.75 to -2.72 |
| Stable to rounding | 32 | 14 | 8,719 | 508 | 358 | 13.03 | -5.53 to -2.04 |
| No incompatible works or flagged matches | 12 | 7 | 6,084 | 319 | 257 | 13.89 | -4.36 to -2.11 |
| External PDF NDCG | 7 | 2 | 75 | 10 | 13 | 39.34 | -31.20 to -12.68 |
| Stable external | 5 | 1 | 48 | 6 | 10 | 29.65 | -21.40 to -10.98 |
| External with multiple rectangles | 6 | 2 | 74 | 10 | 12 | 29.23 | -17.44 to -8.08 |
| Graph Recall | 62 | 21 | 15,399 | 720 | 754 | 11.47 | -3.00 to -1.60 |
| Stable Recall | 62 | 15 | 12,699 | 445 | 524 | 9.22 | -2.58 to -1.06 |

External studies with a strict crossing within paper — [2504.06586v1](https://arxiv.org/abs/2504.06586v1), [2509.02017v1](https://arxiv.org/abs/2509.02017v1).

<!-- end transitions -->

Inspect `transitions` beside each `workCounts` entry in [the graph NDCG report](reports/metric_consistency.json), [external report](reports/transfer.json) and [Recall report](reports/panel-audit.json). The order field lists the five possible nested and disjoint gap pairs. Each row of `byWork` follows that order. For an independent check, the first two cells minus the last cell give the total nested gap in that work. The first cell minus the last two gives the total disjoint gap. Divide by the work’s number of rectangles before averaging across papers. The deletion range describes sensitivity within this selected sample. It has no confidence level.

### Could a recurring dataset error reverse the gap?

See `matched.Recommendation.10-20.labelSensitivity` in [statistics.json](reports/statistics.json). First remove all rectangles involving one label and recompute each work's rates, dropping works with no surviving rectangles. Across 124 single dataset deletions the gap ranges from 10.6 to 11.6 percentage points. Removing Yelp gives the smallest gap, leaving 24,070 rectangles in 90 works. Across 546 single model deletions it ranges from 11.1 to 11.7 points. The `omitOne` entries report the remaining support and the new gap for every label.

Now keep all original rectangles and change any strict winners on a selected set of dataset labels, in every work. We count each normalized dataset string separately. Different editions and categories can have different strings. For each rectangle take the number of dataset switches minus the number of cutoff switches, divided by two. This contribution can be −1, 0 or +1.

* With neither label affected, keep the observed contribution.
* With one affected label, the minimum is −1 if the winner on the other dataset changes across cutoffs. Copy that ordering. If the other winner stays the same, copying gives zero and no smaller value is possible. Any switch on the affected side would also create a dataset switch.
* With both labels affected, assign the same winner to both datasets at the first cutoff and the opposite winner at the second. The contribution is −1.

Average these minima within each work, then across works. The minima can disagree on a shared corner, so this gives a conservative lower bound. To enumerate sets efficiently the code sums the losses for each selected label, then corrects the double counting for each pair of selected labels. This covers all possibilities because every rectangle contains exactly two datasets.

| Number of affected labels | Set giving the lowest bound | Lower bound in percentage points |
|---:|---|---:|
| 1 | Yelp | 8.78 |
| 2 | Amazon Sports and Outdoors, Yelp | 6.14 |
| 3 | Amazon Beauty, Amazon Sports and Outdoors, Yelp | 1.92 |

The last row considers all 310,124 triples. A consistent artificial ordering shows why the guarantee stops at three labels. Select the four labels occurring in the most distinct works, breaking ties by name. These are the triple above and MovieLens-1M. At NDCG@10 let the lexicographically earlier model name win, and at NDCG@20 let the later name win. This gives −0.46 points (`reverseOrder`). These are stress tests on the observed comparison graph. They give no estimate of the prevalence of mistakes and do not cover errors that add or remove rectangles, change ties, or affect entire dataset families at once.

## Does earlier evidence help select one method?

Use `shortlist.domainTask` in the same report. The evaluation uses dated canonical arXiv sources, distinct from the strict condition-matched pair test under `forward`. At each 2026 quarter boundary, train on works updated strictly earlier. Test on works first posted during that quarter, using the extracted edition. Require known authors on both sides. For each target discard prior works sharing normalized author names, the target work or its experiment cluster, including links suggested by matching panels. Name matching can miss and conflate people. Test works can be related to each other.

For each test block retain methods with prior comparisons in its domain and task. Require at least three. Choose one by prior number of works, weighted win rate against all opponents, or Bradley–Terry posterior mode with prior standard deviation 1.5. Average each pair within each work, then give that work total weight one in its context. The prior anchors disconnected components. See `connectedCandidates` for a sensitivity analysis excluding such choices. The browser's uncertainty-penalized ranking is a different decision rule.

Score each choice by the fraction of alternatives it beats in the test block. Award half credit for outcome ties and average uniformly across tied choices. Average blocks within works and then works equally. Paired 95% percentile intervals use 5,000 held-out work draws with fixed training fits. They omit uncertainty from training, author matching and dependence between test works.

<!-- begin shortlist -->

Of 482 dated works, 170 had prior training data and 78 contributed 1,002 scorable blocks. The Bradley–Terry advantage in percentage points was 22.5 (12.8 to 31.6) over frequency and 1.3 (−2.8 to 5.8) over prior win rate. Matching the dataset as well retained 28 works and gave 12.5 (−8.5 to 31.2) against frequency. Parentheses show paired work intervals.

**Uniform choice.** Every unordered pair awards one point across the two methods, including ties. Choosing uniformly among the same candidates therefore scores 50% in expectation. The work-averaged gains in points over this expectation were 15.0 (9.0 to 20.6) for Bradley–Terry, 13.7 (7.5 to 19.7) for win rate and −7.5 (−13.6 to −1.1) for frequency.

**First versions.** Later revisions can introduce results unavailable during the test quarter. Restrict both sides of each split to works with only v1 links and identical posting and update dates. Refit all rules and retain the same exclusion links. Of 321 dated works, 119 had a prior training quarter and 48 were scorable (594 blocks). Bradley–Terry scored 65.4%, win rate 64.6% and frequency 45.5%. The gain over win rate was 0.9 (−3.0 to 4.8) points. Revision status is known retrospectively. Manifest links can differ from the actual extraction version.

<!-- end shortlist -->

Run `make reproduce` to regenerate the nested reports and compare them with the frozen outputs. The analyses use the default graph. The optional Terra preview contributes no training or test scores.

<!-- begin dependence -->

### What can we infer from the appearance of a method alone?

Frequency picks the most commonly reported method, a potentially weak comparator if authors select familiar baselines to improve on. Two post hoc rules use the same candidates and training exclusions. **Rare** chooses the fewest distinct prior works. **Recent** chooses the latest first observation. For each method take the earliest update date among its retained works, then maximize this date. Backdating a revised work to its first submission could expose a method that only appears in a later revision. This proxy depends on coverage and revisions. It cannot date a model's introduction.

| Test set | Works | Blocks | Frequency | Rare | Recent | Win rate | BT |
|---|---:|---:|---:|---:|---:|---:|---:|
| All | 78 | 1002 | 42.5 | 57.3 | 56.9 | 63.7 | 65.0 |
| Recommendation | 48 | 714 | 43.8 | 60.5 | 57.2 | 61.4 | 62.1 |
| Search | 30 | 288 | 40.4 | 52.2 | 56.5 | 67.5 | 69.7 |
| Connected | 70 | 909 | 43.4 | 56.8 | 55.6 | 65.9 | 67.0 |
| v1 links | 48 | 594 | 45.5 | 55.6 | 56.0 | 64.6 | 65.4 |
| Same dataset | 28 | 248 | 54.8 | 52.6 | 51.4 | 66.5 | 67.3 |

Scores are work means of the percentage of familiar rivals beaten. The last three restrictions apply separately. For recommendation, the difference between BT and Rare is 1.6 points. For search it is 17.5 points. Domain comparisons are descriptive. Neither these differences nor performance on unreported candidates can be attributed to method age.

Run `python examples/exposure.py --work arxiv:2604.01417` to replay all three rules that ignore historical scores. It checks the dates, exclusions, counts and outcomes against the report for every scored work, then prints the first scorable block for the requested identifier. The example uses the released panel links and direct shared-name links between works. These scores are conditional on candidates and metadata from the observed studies. Training outcomes can still affect which comparisons pass the upstream eligibility checks.

### Can a group of related papers explain the gains?

We connected scored test works that share a normalized author name or an experiment cluster, taking transitive closure. The 78 works form 65 components. The largest contains 6 works. These are proxies for dependence. Author names can collide, and even disjoint groups can share implementations or training data.

| Difference in points | Work mean | Group bootstrap, 95% | Equal group weight | Omit one group | Omit one dataset |
|---|---:|---:|---:|---:|---:|
| BT − frequency | 22.5 | 13.0 to 32.2 | 21.7 | 21.4 to 24.1 | 21.5 to 24.0 |
| Win rate − frequency | 21.2 | 11.1 to 31.4 | 21.5 | 20.1 to 23.2 | 20.2 to 22.7 |
| BT − win rate | 1.3 | −3.0 to 5.4 | 0.2 | 0.0 to 2.1 | 0.5 to 1.7 |
| BT − rare | 7.7 | −0.1 to 15.2 | 7.3 | 6.3 to 8.9 | 6.6 to 8.7 |
| BT − recent | 8.1 | 0.0 to 15.9 | 7.7 | 6.9 to 9.3 | 7.0 to 9.2 |
| Win rate − rare | 6.4 | −0.1 to 13.1 | 7.1 | 5.3 to 7.6 | 5.3 to 7.4 |
| Win rate − recent | 6.8 | −0.8 to 14.9 | 7.5 | 5.6 to 8.0 | 5.7 to 7.9 |

The paper uses 5,000 paired resamples of whole components, retaining the work weights within each draw. Equal group weight instead averages each component first. The last two columns give ranges over separate deletions of each group or each of 176 normalized dataset labels from the test set. Recompute the work mean from surviving blocks and drop empty works. Training fits remain fixed throughout. The exploratory intervals are marginal and unadjusted for multiple testing. The lower bounds for the BT differences against Rare and Recent are both close to zero. See `shortlist.domainTask.testDependence` for component membership and all deletion results.

<!-- end dependence -->

### What if the alternative appears equally often?

<!-- begin pick-controls -->

To isolate comparisons at the same publication count, take a rule's pick, then draw uniformly from that block's candidates with the same number of earlier works, including the pick itself. The stricter check requires the same **set** of prior works. A singleton group keeps the pick unchanged. For tied picks, average over the tied methods and then over each method's own group.

**This is a diagnostic conditional on the original choice.** It uses that choice to define the group and cannot serve as a standalone baseline. Even equal counts can hide differences in method age, opponents and training protocols.

| Domain | Rule | Match | Original | Redraw | Gap [95%] | Works with peers | Blocks with peers | Gap with peers [95%] |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Both | BT | Count | 65.0 | 61.8 | 3.2 [−0.1 to 6.5] | 36/78 | 392/1002 | 7.7 [0.4 to 14.5] |
| Both | BT | Same works | 65.0 | 63.0 | 2.1 [0.5 to 3.6] | 14/78 | 159/1002 | 12.3 [5.4 to 18.3] |
| Both | Win | Count | 63.7 | 60.3 | 3.5 [0.1 to 6.7] | 39/78 | 416/1002 | 7.4 [0.6 to 13.5] |
| Both | Win | Same works | 63.7 | 61.1 | 2.6 [1.0 to 4.4] | 18/78 | 189/1002 | 12.2 [6.0 to 18.1] |
| Search | BT | Count | 69.7 | 66.1 | 3.6 [−2.6 to 9.9] | 16/30 | 155/288 | 6.8 [−5.3 to 17.8] |
| Search | BT | Same works | 69.7 | 66.7 | 3.0 [−0.6 to 6.8] | 7/30 | 57/288 | 12.7 [−2.3 to 22.9] |
| Search | Win | Count | 67.5 | 62.1 | 5.4 [−1.3 to 12.2] | 18/30 | 166/288 | 9.0 [−2.2 to 19.0] |
| Search | Win | Same works | 67.5 | 63.4 | 4.2 [0.0 to 8.5] | 8/30 | 59/288 | 15.6 [1.6 to 25.8] |
| Recommendation | BT | Count | 62.1 | 59.1 | 3.0 [−0.4 to 6.7] | 20/48 | 237/714 | 8.4 [−0.2 to 16.7] |
| Recommendation | BT | Same works | 62.1 | 60.6 | 1.5 [0.3 to 3.0] | 7/48 | 102/714 | 12.0 [4.1 to 19.0] |
| Recommendation | Win | Count | 61.4 | 59.1 | 2.2 [−0.9 to 5.7] | 21/48 | 250/714 | 6.0 [−1.7 to 13.8] |
| Recommendation | Win | Same works | 61.4 | 59.7 | 1.7 [0.4 to 3.2] | 10/48 | 130/714 | 9.5 [3.7 to 15.4] |

Scores are percentages of familiar rivals beaten in the original block, with half credit for ties. Gaps are original minus expected redraw in percentage points. The last column keeps only blocks where at least one picked method has a peer, then averages blocks within works and works equally again. The subset depends on the rule and match.

Intervals resample groups of test works linked by author names or panels (5,000 draws, fixed fits). These are exploratory comparisons. The [report](reports/pick-controls.json) lists the earlier works per candidate and the held-out scores. Join `experiment_id` to [the experiments](data/experiments.jsonl) for the source table. Run `python scripts/www_pick_controls.py` from the archive root to repeat the checks.

<!-- end pick-controls -->

## Do the rules actually choose different baselines?

Run `python examples/picks.py` from the extracted archive. The example joins the [held-out choices](reports/refit.json) under `testChoices.observations` to the experiment, model and result tables by ID. Every block records the eligible pool, all tied picks and the credit earned by each rule. Equal scores can mask different choices. We compare sets of maximizers before looking at outcomes. Count a work if the sets differ in any block, then compare the scores averaged over **all** its scorable blocks. The published means retain every work, including those where the rules always agree.

The **neutral** control asks whether fitting opponent strengths adds information beyond regularizing a win rate. For a method with weighted wins W and total comparison weight T, solve `W − T × logistic(x) − x / 1.5² = 0`. Treat every opponent as having strength zero. Use the same historical matches, per-work weights, Gaussian prior, tie tolerance, eligibility rules and test blocks as the joint fit. No tuning uses test outcomes. We added this comparison after inspecting the original results. The intervals in `testChoices.btMinus` use the same paired group resampling as above, conditional on the fitted choices.

The largest positive BT versus win-rate difference comes from [MIRAGE, Table 2](https://arxiv.org/pdf/2607.23762v2#page=7). Among the eligible methods, DiffuRec leads and DreamRec trails in every column. BT and the neutral control choose DiffuRec. Win rate chooses DreamRec. [PRISM](https://arxiv.org/pdf/2601.16556v1#page=7), flagged for overlapping numbers, is excluded from that history. Removing MIRAGE only from the test average leaves almost no gap between BT and win rate. This is a post hoc influence diagnostic. It does not imply a transcription error, establish that other studies are independent or justify dropping this work.

With a local copy of that exact MIRAGE PDF and Poppler, run `python examples/picks.py --pdf 2607.23762v2.pdf`. The optional check compares the reported means in the eligible rows with the released results, preserving the percentage scale. It does not evaluate implementation quality or whether the methods were tuned equally.

## Does the choice depend on method aliases?

This post hoc check reruns the full quarterly experiment. Keep a row only if its recorded label equals the method name after Unicode NFC normalization, lowercasing and collapsing whitespace. Keep punctuation, checkpoint sizes and citations. Apply this rule to both training and test rows. Rebuild historical pairs and redistribute each retained training paper's unit weight. Keep dates, author exclusions and the original panel links fixed. At least three eligible methods must remain.

The middle row uses the original fits to rerank the same surviving candidates as the last row. Comparing those two rows isolates the effect of changing the training evidence and its weights. Comparing the first two also changes the test population. Scores are percentages of eligible rivals beaten. Differences are percentage points. The paired intervals use 5,000 resamples of the original author and panel groups restricted to contributing test papers, holding fits fixed.

<!-- begin choice-labels -->

| Training labels | Test candidates | Papers | Blocks | BT | Frequency | Win | BT − Freq. [95%] | BT − Win [95%] |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| All | Original | 78 | 1002 | 65.0 | 42.5 | 63.7 | +22.5 [13.0, 32.2] | +1.3 [-3.0, 5.4] |
| All | Strict | 53 | 780 | 62.6 | 39.8 | 63.1 | +22.8 [10.3, 35.2] | -0.5 [-7.0, 4.9] |
| Strict | Strict | 53 | 780 | 59.2 | 40.6 | 61.8 | +18.6 [7.2, 29.9] | -2.7 [-10.0, 3.6] |

Of the retained blocks, 278 had fewer candidates. On identical strict pools, refitting changed the set of top choices in 252 blocks for BT, 97 for Win and 32 for Frequency.

The paired shift in BT minus Frequency was -4.2 points (95% interval [-10.2, 1.8]).
The paired shift in BT minus Win was -2.2 points (95% interval [-7.1, 3.1]).

<!-- end choice-labels -->

This restriction can discard correct matches. See the [checkpoint example](SCHEMA.md#reported-labels-and-checkpoints). A recorded label can already be normalized, and identical strings can refer to different checkpoints. Treat these shifts as sensitivity to a naming rule. They cannot estimate the error rate of the underlying identities.

From the release directory run `python scripts/www_pick_labels.py .` to recreate [the report](reports/choice-labels.json). The script checks the original eligible pools, picks and scores against the archived decisions before filtering.

## Can a single earlier paper change the chosen baseline?

Run \`python scripts/www_refit.py .\` from the extracted archive to see a summary. The [full deletion report](reports/refit.json) preserves the work identifiers for every refit. This post hoc test changes the training evidence, whereas the uncertainty intervals above hold training fixed. We remove each distinct contributing work from all later histories where it appeared. We keep its own earlier test observations and freeze the author and panel exclusions. The original task, domain, calendar boundaries and eligibility rules apply. We refit Bradley–Terry (BT) and recompute frequency and weighted win rate from the same surviving comparisons. Every work's original scores must match the published benchmark before any sensitivity result is reported.

* In \`deletions\`, removing the only support for a method can shrink the shortlist or leave fewer than three eligible methods. We average over eligible blocks within each remaining work. Both the choice set and its denominator can change. Counts of blocks ever lost and ever reduced can overlap across deletions.
* In \`fixedPool\`, keep only blocks where every familiar method survives every deletion. The test works, blocks and candidates are then identical across all fits. A change means the set of tied maximizers differs from the original in at least one refit. \`uniqueChanges\` requires two distinct single winners. The same block counts once even if many deletions change the choice. This restricted subset favors frequent baselines.
* Each range spans the smallest and largest paired mean differences in percentage points over single removals. These are sensitivity ranges. They do not measure sampling uncertainty. A stable aggregate advantage can coexist with unstable individual choices.

## What if we choose before seeing the new paper?

The additional historical simulation under `historicalPool` makes a single nomination per rule, quarter and context from the full training pool of at least three models. Choices depend only on older observations. Exact top ties within 1e-8 use the smallest SHA-256 digest of the UTF-8 model name. Contexts are domain plus task, then domain plus task plus dataset, or the strict fields of the June split. The output includes a digest of sorted nominations. The quarters include contexts with no later outcomes.

Discard test blocks with shared authors or a linked experiment in that context after nomination. At least three historical candidates must appear in a later block, including the nominated method. Never replace a missing nomination with an observed runner-up. For each policy the observable work count is in `observed`. Compare outcomes across policies only on `common` blocks that contain all three nominations. Missing results are unknown and can be systematically selected.

<!-- begin single -->

Among 170 later works, the task-level nominations were observable in 4 works for Bradley–Terry, 35 for frequency and 1 for prior win rate. Jointly observable work counts were 0 for task, 1 for dataset and 0 for strict matching. These counts give little basis for selecting an unrestricted policy.

<!-- end single -->

### Choosing three baselines in advance

This exploratory follow-up asks whether a list of three methods would retrieve at least one of the strongest familiar methods in a later published table. We defined this query after examining the one-choice analysis. The later works have informed earlier analyses of this resource.

At the start of each quarter, rank all methods with previous arXiv evidence for the domain and task, using the same selectors and deterministic tie handling as for a single nomination. For the primary lists restrict nominations to established methods with at least three prior works and three distinct opponents in context. The scores still use all training comparisons. The comparison lists allow every historical method. Freeze both lists before testing. With the author and panel exclusions above, require three established methods in the historical pool and at least three familiar methods in the later block. The published rows do not have to include any nominated method.

For example, the October 2026 next-item context has 732 historical methods and 63 established ones. On the established pool frequency selects SASRec, GRU4Rec and BERT4Rec. Bradley–Terry selects MiniOneRec, MB-STR and LRURec. Run `python examples/history.py` to see the support behind those choices. With `--domain Search --task "Ad-hoc retrieval"` the example prints the retrieval lists. The subsequent check covers all study contexts.

<!-- begin lists -->

Among 170 later works, 51 contribute 643 blocks. **Present** means at least one listed method appeared in the block. **Best** means at least one matched the best printed score among all familiar methods present, including ties and respecting metric direction. Average indicators over blocks within each work, then equally across works. An absent method provides no recorded hit. Its performance remains unknown.

| Three choices per rule | Present, established pool | Best, established pool | Best, unrestricted pool |
|---|---:|---:|---:|
| Frequency | 74.5% | 16.4% | 16.4% |
| Bradley–Terry | 31.4% | 14.8% | 7.5% |
| Prior win rate | 29.4% | 14.8% | 2.0% |
| Uniform expectation | 32.9% | 9.3% | 0.9% |

For established lists, Bradley–Terry minus frequency was −43.1 (−59.7 to −26.1) points for presence and −1.6 (−13.1 to 10.4) for retrieving a top score. Restricting the pool changed the Bradley–Terry hit rate by 7.3 (1.4 to 14.7) points. Parentheses show 95% paired work intervals with fixed choices. For N eligible choices, h matching methods and budget k, the uniform expectation is 1 − C(N−h,k)/C(N,k) under sampling without replacement.

<!-- end lists -->

Inspect `historicalPool.task.lists` in [statistics.json](reports/statistics.json). Each entry of `choices` gives the start date, context, pool sizes and ordered nominations. The `groups` section includes results for each domain and both together, budgets of one and three on identical blocks, and counts per work. The one-choice comparison here uses a narrower set of eligible blocks than the original unrestricted study above. The [example](examples/history.py) uses the frozen nominations, checks the historical support and recomputes both events from the dated export. Full replay also refits the rules.

## Could excluded rows reverse the result?

[Selection sensitivity](reports/selection.json) asks how much the work-weighted difference between dataset and cutoff switch rates could change if filtered rows altered an entire work's result. The estimate is 11.3 percentage points across 91 recommendation works. The paper also gives a bootstrap interval for sampling variability among these observed works. The scenarios below address a different question about selection.

The browser audit scans 2,890 stored NDCG@10 or NDCG@20 blocks in the default recommendation source pool **before** requiring two surviving methods. Require both metrics on at least two common dataset labels within one work, edition and table. Ignore ties, protocol differences and method overlap at this stage. This broad screen finds 111 works, including all 91 used for the estimate. The other 20 may lack a comparable pair even with perfect transcription.

| What can change | Included works at risk | Additional works | Worst-case range in percentage points |
|---|---:|---:|---:|
| Conflicting values under one method name | 0 | 3 | 7.7 to 14.1 |
| Any filtered row, including those conflicts | 7 | 6 | −3.4 to 23.4 |
| Admit any of the 20 other works, holding the original 91 fixed | 0 | 20 | −8.8 to 27.3 |

Flag the whole work if any NDCG@10 or NDCG@20 block in a qualifying table triggers the rule. A conflict requires distinct eligible scores assigned to the same canonical method within one block. The broader rule includes rows with missing identities, non-finite values, explicit exclusions and blocks with invalid direction. Some exclusions are intentional, such as controls. Identical repeated scores for an eligible method do not by themselves trigger the rule.

Each work contributes a difference of two rates between −1 and 1. Keep the sum S and count n of unflagged observed works fixed. Each of the k flagged works may disappear or take any value in that range. The lowest mean is (S − k)/(n + k). Assigning every flagged work −1 can only decrease the mean, even compared with omitting it. Replace −1 with +1 for the upper endpoint. A work counts once even if several tables trigger the rule.

These are deliberately extreme scenarios. The sign survives the conflict-only scenario. The broader scenario allows a reversal. These bounds cannot address absent tables, incorrect dataset labels, undiscovered sources or missing cells with no recorded row. The range is conditional on the frozen publication links, domains and table coordinates.

### Returning excluded rows while preserving existing evidence

Suppose we can restore rows that were present in the input but filtered before ranking. Keep every accepted score and method identity, every existing rectangle, the table coordinates and all protocol fields fixed. Allow up to one more method per excluded row. An omitted method may already be present in other corners. Restoring a missing table, merging two accepted names, changing a reported value or introducing a duplicate block that invalidates a previous comparison violates these assumptions.

1. Split each table by the exact stored protocol. For every pair of datasets consider the four corners formed by those datasets and the two cutoffs. If a corner has no input block, no rectangle can be added.
2. At each corner add the number of excluded rows to the number of distinct accepted methods. Let m be the smallest of these four sizes and k the number of methods accepted at every corner. At most m methods could occur in all four corners after recovery. Pairs among the original k cannot supply new strict winners, even if they were tied. The number of additional rectangles is bounded by m(m−1)/2 − k(k−1)/2. For duplicate coordinates use the largest block size and set k to zero. This permits extra possibilities. No outcomes are imputed in the graph.
3. Sum these capacities within each work. If the current n rectangles have a total signed gap S and capacity is c, the new work mean lies between (S−c)/(n+c) and (S+c)/(n+c). Each new gap lies in [−1,1]. Giving all c additions the same extreme value makes the interval at least as wide as adding fewer. Allow an extra work with positive capacity to enter at either extreme. Average over works at each endpoint.

The resulting outer bound is **4.6 to 16.9 percentage points**. Up to 507 additional rectangles could enter across seven previously included works and three additional works. The capacities can overstate what a jointly consistent set of scores could achieve. This is a deterministic stress test conditional on the stored rows. The bootstrap in the paper instead measures variation across the observed works.

`make reproduce` rebuilds the screen from the bundled demo, checks its accepted coordinates and method lists against the study blocks and writes `rerun/selection.json`. Inspect `additions.capacity` for the per-work limits, and `conflict.affected` or `filtered.affected` for the two whole-work scenarios. To inspect the inputs, run `node scripts/audit_evidence.js audit.json` and select `selection`.

## How concentrated is the result?

Inspect `influence` in each matched slice and the paired differences under `shortlist`. Here each work has the same weight. For a signed contrast between two rates the smallest possible mean after deleting k works comes from removing the k largest contrasts. For arbitrary replacement of k scores, set those same k contrasts to −1 and keep the original denominator. `replacementsToNonpositive` reports the first k at which this bound reaches zero or below. The exercise holds membership and historical fits fixed. It cannot detect a systematic error affecting all works or account for missing studies.

The main gap is positive in 86 works, zero in 4 and negative in 1. Dropping the ten largest gaps still leaves 9.6 percentage points. 9 arbitrary replacements could erase the sign. To suppress small differences, require the absolute score gap at **each** corner to reach 1% or 5% of the larger absolute score. These cutoffs preserve 25,739 and 19,347 rectangles respectively. The gaps are 10.1 and 6.3 points. These are exploratory restrictions on the observed margins. They do not measure statistical significance in the underlying experiments.

<!-- begin influence -->

Bradley–Terry beats frequency in 54 works, loses in 17 and ties in 7. Against prior win rate the counts are 8, 9 and 61. Ties concern the average score, even when choices differ. Removing the ten largest gains leaves 13.5 points over frequency.

<!-- end influence -->

## Locating the same numbers in the source files

The cross-check in [rowcheck.json](reports/rowcheck.json) targets the canonical arXiv subset of the recommendation study at cutoffs 10 and 20. The input [row-pages.json](data/row-pages.json) contains page URLs, SHA-256 digests, matching caption identifiers and numeric vectors keyed by unambiguous method names. It includes no full PDF or page prose. Each decimal vector uses one-based line numbers from a single page of Poppler layout text. For methods across columns, `column` identifies the method in the header after dropping generic heading tokens. The parallel `lines` and `cutoffs` arrays locate the metric rows. For methods down rows, `line` identifies the row and positions count extracted decimal tokens.

For each eligible rectangle, remove both test methods from column calibration. At least two **other** methods must support the same four positions with exact, unique scores. Use the unique modal mapping with the same vector width as the target rows and read the withheld values there. Reject unknown layouts, duplicate model labels, ambiguous mappings and missing captions. The test only covers complete rectangles with strict winners in Arena. `eligible` counts those before consulting the PDF. `tested` retains those with a mapping. `exact` requires all eight values to match. All three summaries use the original graph to compute the rate gap. `cells` counts distinct printed coordinates. `outcomes` counts distinct pair comparisons within recorded table contexts. A reused cell or comparison must pass at every occurrence. As a negative control swap the two scores at the first corner of every tested rectangle and repeat the comparison against the same PDF observations.

This is a check for local transcription errors. Calibration relies on surviving rows in the graph and can propagate any shared header error. It cannot establish recall, the evaluation protocol or the semantic identity of a variant. Agreement on the readable subset cannot be extrapolated to other layouts. No review statuses change.

To audit the frozen input against PDFs, obtain the exact versions in `data/row-pages.json` independently. Name each file by its versioned arXiv ID followed by `.pdf`. Check their hashes. Then run the following from the extracted archive with Poppler on the path. PDF text layout can change across Poppler versions.

```sh
python scripts/www_rowcheck.py data/blocks.json local-pages.json --extract /path/to/pdfs --output local-check.json
cmp local-pages.json data/row-pages.json
```

The standard offline replay uses frozen numeric vectors and needs no PDF reader.

These checks used Poppler 26.04.0 on 65 cited pages from 47 PDFs. Of 12,078 eligible rectangles in 46 works, 4,435 in 19 works were readable under this rule. The check recovered 1,428 of 1,428 distinct numeric cells and 7,766 of 7,766 distinct comparison outcomes. It accepted 0 swapped rectangles. The dataset-minus-cutoff gap was 10.6 points in the full arXiv subset and 12.1 points in the 4,435 exactly matching rectangles. The latter subset is selected by layout and agreement.

## Checking the headings in every arXiv work

The automated procedure above needed two additional methods. It could not locate a rectangle in 27 works, including two-method comparisons and tables with several panels labelled Base. A separate [address check](reports/headercheck.json) covers every table contributing an eligible rectangle in the original 47 canonical arXiv works. This targeted study used the same graph as the automated check. The two samples overlap.

A single agent read layout text with decimal scores masked, mapped dataset names, model labels and NDCG cutoffs to [addresses](data/headers/addresses.json), and then read the [values](data/headers/observations.json) by code. The agent knew the graph's labels, observed missingness and results of the prior automatic checks. This is a targeted transcription check, with no independent human annotation. We mapped the 27 previously inaccessible layouts first, then the other 20. We started with the first contributing table in export order, then mapped the other 551 rectangles in ten works by the same procedure. In total the check spans 61 tables on 57 pages. The files retain the URL, PDF hash and header lines. Each address is a one-based page line and decimal-token index. Each pair of addresses is ordered by cutoff, first 10 then 20. The split field disambiguates two cold-start panels of the same table. OOM markers are missing observations.

Of 12,078 eligible rectangles, 12,078 were addressed (100.0%). All 3,922 addressed cells and 21,346 distinct within-block outcomes agreed. The switch-rate gap in the exactly matching rectangles is 10.6 points. This verifies numbers at the chosen coordinates. It cannot certify completeness, all model aliases, the reported protocol, or the choice of coordinates itself. No conference results were evaluated in this check. Do not use it as an estimate of global extraction accuracy.

During this audit we found that Stresa Table 2 placed the Qwen encoder size in the dataset name. KuaiLive Tables 3 and 4 also used dataset labels to encode whether an item was a persistent streamer or a session-specific room. The normalized graph now records the encoder in `backbone` and the item universe in `training_condition`, retaining both original labels. Comparing different encoders or different item definitions no longer counts as varying only the dataset. The original 93 works yielded 28,410 rectangles before these corrections. After those two corrections, 92 works contributed 28,362 rectangles.

A further source check found a different failure in [PLR, Table 2](https://arxiv.org/pdf/2601.03153v1#page=8). All 180 scores had been transcribed. Four methods each occurred under three backbones, and pooling the sections suppressed 144 scores as conflicting. The remaining three base rows had been compared across sections. The current record splits each of the 12 dataset and metric combinations by backbone. [Compare PLR with ReaRec-ERL](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=PLR&right=ReaRec-ERL&metric=NDCG%4010) and inspect the backbone in each condition. Each section supplies ten pairs. No numeric value changed.

Correcting the grouping replaced nine eligible rectangles by 86 in this work. The mean gap across 92 works went from 12.2 to 11.6 percentage points. The held-out sample excludes this paper and is scored on its frozen snapshot. This is a targeted repair after inspection. It does not measure how often this error occurs elsewhere.

### Reconstructing the contrast from addressed scores

Replaying the printed decimals exposed a further issue in [SA-CAISR, pp. 12–13](https://arxiv.org/pdf/2602.08678v2#page=12). The extraction recorded the details but the broad labels used for matching hid them. DIGINETICA has weekly stages and YOOCHOOSE daily stages. The other two datasets use five temporal blocks but apply different minimum session lengths (10 for Gowalla and 3 for Amazon Sports). All 24 blocks keep their scores. No two datasets in the table have the same recorded protocol after correction. The 41 previously matched rectangles drop out. The PDF readings for this work remain among the 3,922 cells checked. It contributes no vote to the 46-work arXiv contrast or the 91-work combined estimate.

[The second implementation](scripts/www_printed.py) uses the frozen addresses, printed decimals and panel conditions. It never loads graph scores or canonical dataset names. It joins sections of the same table with the same split and backbone. The `datasetGroups` field separates the filter groups in [Table 2 of arXiv 2601.08275](https://arxiv.org/pdf/2601.08275v1#page=5), the SA-CAISR protocols and the two encoders in [Stresa](https://arxiv.org/pdf/2607.10909v1#page=6). Within each work the counts of rectangles and switches on both axes agree with the corrected graph. This check uses shared labels and post-inspection corrections. It cannot detect all protocol differences.

The `addressOnly.groups` entry in [headercheck.json](reports/headercheck.json) tests dependence on prolific author groups. For the 44 of 46 eligible works with author lists, connect works with a shared normalized author name, taking transitive closure. The largest of 31 components has seven works. Average work gaps within each component and give each component one vote. The gap is 10.9 percentage points (95% percentile interval 8.7 to 13.3 from 5,000 component resamples, seed 42). This changes both the population and the weights. Name variants can split groups and homonyms can join unrelated works. Different groups can reuse experiments.

To repeat the PDF lookup against matching copies, install Poppler 26.04.0 and run the following command. The reader verifies each PDF's SHA-256 and compares all tokens with the frozen observations. The standard offline replay needs only the supplied files.

```sh
python scripts/www_headercheck.py data/blocks.json data/headers --manifest data/dates.jsonl --extract /path/to/pdfs --output local-headers.json
```

## Do a paper's versions give the same answer?

The [edition comparison](reports/counterparts.json) covers a separate population of 45 conference works with 16,320 rectangles. We did not have the publisher PDFs for this follow-up. For 26 works, the index links a versioned arXiv counterpart. We checked titles and mapped shared rows using layout text with scores masked. The other 19 works remain in the denominator of coverage. The two sets of 46 and 45 works partition the 91-work study. No preprint contributes an extra vote.

| Linked copy | Works | Exact scores / addressed | Same outcome / compared | Rectangles checked / eligible |
|---|---:|---:|---:|---:|
| Conference DOI on the first PDF page | 18 | 1,404 / 1,404 | 6,804 / 6,804 | 4,781 / 4,781 |
| DOI absent from first-page text | 8 | 646 / 652 | 5,227 / 5,228 | 3,294 / 3,429 |
| All linked copies | 26 | 2,050 / 2,056 | 12,031 / 12,032 | 8,075 / 8,210 |

Every compared pair has four mapped corners with both methods. We count the pair's outcome once per distinct block, even when it participates in many rectangles. `tested` uses graph scores on the mapped subset. `preprintStrict` recomputes the switch rates from the corresponding printed decimals, excluding ties at any corner. `exact` requires all eight values to agree. No scaling, tolerance or automatic replacement was used.

All six differing values belong to MLLMRec. The [linked preprint, Table 3 on page 8](https://arxiv.org/pdf/2508.15304v3#page=8) reports 0.0454 for MLLMRec and 0.0457 for ModalSync on Sports at NDCG@10. Arena's [conference record, Table 2](https://doi.org/10.1145/3805712.3809749) contains 0.0553 and 0.0457. It also includes methods missing from this preprint. The ranking of this pair flips. Excluding the entire work leaves an 11.4 point gap across 90 works. This check is conditional on matching labels, access and the existing extraction. It is not a publisher-edition accuracy estimate.

**What changed between preprints?** We followed up the discordant work after seeing the result. [Table 2 of v2](https://arxiv.org/pdf/2508.15304v2#page=8) matches all 204 scores stored for the conference record, across 17 methods, three datasets and four metrics. The publisher copy remains unverified. Of 168 scores shared by both preprints, all 12 in the MLLMRec row changed. The other 13 shared methods retained their values. One of 1,092 unordered within-block comparisons changed winner, the Sports comparison above.

The reported backbone in Section 5.1.4 changed from Gemma3-27b to Qwen2.5vl-7b. In the [v2 ablation, Table 4](https://arxiv.org/pdf/2508.15304v2#page=9), the Gemma row reproduces v2's main row. The Qwen row gives 0.0614 on Sports and differs from v3 on all 12 scores. Holding the model label fixed does not establish that the runs were identical. The change in backbone alone cannot identify the cause of the reversal.

Replay the [stored observations](data/counterparts/edition-history.json) with `python scripts/www_edition_history.py data`. To reread both physical PDFs, add `--pdf-dir /path/to/pdfs` with `2508.15304v2.pdf` and `2508.15304v3.pdf`. The reader validates hashes, setup labels, headers, rows and the overlap with the original 84 mapped NDCG cells. This targeted comparison of two revisions leaves the 26-work study and all graph votes unchanged.

To inspect the individual cases in the unpacked archive, run

```python
import json
from pathlib import Path

study = json.loads(Path("reports/counterparts.json").read_text())
for change in study["linked"]["changedOutcomes"]:
    print(change["work"], change["dataset"], change["metric"])
    for row in zip(change["methods"], change["graph"], change["preprint"]):
        print(*row)
```

[Addresses](data/counterparts/addresses.json) carry the conference `graphUrl` and `table` alongside the preprint `url`, `sourceTable` and PDF hash. Addresses have the same definition as in the header check above. The open copy is a different edition, so its [observations](data/counterparts/observations.json) are kept separate from `results`. Replay checks that every link belongs to the exported work. To verify the decimals against local versioned PDFs with Poppler 26.04.0, run

```sh
python scripts/www_headercheck.py data/blocks.json data/counterparts --conference --extract /path/to/pdfs --output local-editions.json
```
