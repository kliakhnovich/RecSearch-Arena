# RecSearch Arena study checks

[Study archive](https://github.com/kliakhnovich/RecSearch-Arena/releases/tag/v1.0.2-www2027) · [Manual check of 20 comparisons](https://github.com/kliakhnovich/RecSearch-Arena/tree/manual-validation-v1) · [Download these checks](https://github.com/kliakhnovich/RecSearch-Arena/archive/refs/tags/study-checks-v1.zip)

Use this supplement to check the study results against the published v1.0.2 data. It preserves the original study archive, including its analysis code and reports. The live browser can show additional results.

## Run offline

1. Download the [full study ZIP](https://github.com/kliakhnovich/RecSearch-Arena/releases/download/v1.0.2-www2027/v1.0.2-www2027.zip). Keep this file zipped. The smaller tables-only download and GitHub's automatic source archives lack the required layout.
2. Extract [the checks](https://github.com/kliakhnovich/RecSearch-Arena/archive/refs/tags/study-checks-v1.zip). Open a terminal in the folder containing `verify_study.py`.
3. With Python 3.11 or later, run the command below. It uses only the standard library, makes no network requests and requires no model access.

```sh
python3 verify_study.py /path/to/v1.0.2-www2027.zip
```

[The verifier](verify_study.py) checks the study ZIP's SHA-256 before reading the reports and running the archived shortlist example in a temporary directory. The expected digest is `bfd87d4d6361993b11e061241c8229999cbf31e08a8478d3ed9e004eb74ed2ce`. To regenerate the original reports from the graph, follow the instructions inside the full ZIP and run `make reproduce examples` from its extracted root.

## What to look for

**Extraction coverage.** The original table audit matched 1,162 of 1,599 reference cells in 17 tables. Values and metric directions agree for every matched cell. In a separate audit of outcomes, the initial count was 603/696. Excluding 44 pairs involving modules or different test samples leaves 585/652. Rechecking the backbone in one table brings that to 621/652 on the same sample. Only the initial count precedes these corrections. See `QUALITY.md` and `reports/source-first-pairs.jsonl` in the archive.

**Paper-level disagreement.** Draw two papers with decisive votes for the same method pair without replacement. Average the probability of opposite votes equally across eligible pairs. The result is 23.5% for recommendation and 26.7% for search. To inspect individual pairs, run the following command.

```sh
python3 check_disagreement.py /path/to/v1.0.2-www2027.zip --csv pair-rates.csv
```

**Protocol support.** Count a pair only when both methods occur in the same experiment. Match task, metric including cutoff, direction and dataset within each domain. Count distinct papers per group, then count each qualifying method pair once across groups.

| Minimum papers per group | Recommendation pairs | Search pairs |
| ---: | ---: | ---: |
| 3 | 307 | 2 |
| 4 | 133 | 0 |
| 5 | 75 | 0 |

**Amazon Beauty 2014.** Restrict both cutoffs to the same six papers using full-catalog next-item evaluation, five-core filtering and per-user leave-one-out splits. After converting percentages to fractions, the BERT4Rec and SASRec scores in [PRISM, Table 2](https://arxiv.org/pdf/2601.16556v1#page=7) match [MIRAGE, Table 2](https://arxiv.org/pdf/2607.23762v2#page=7). Omitting either paper preserves the majority reversal. The coincidence alone does not establish a common origin.

| BERT4Rec wins vs SASRec wins | NDCG@10 | NDCG@20 |
| --- | ---: | ---: |
| All six papers | 4–2 | 2–4 |
| Count the matching scores once | 3–2 | 2–3 |

**Choosing three baselines.** The archived `examples/history.py` averages hit rates within each paper and then across 51 papers, giving each paper equal weight regardless of its share of the 643 blocks. Lists based on frequency and Bradley–Terry include a reported method 74.5% and 31.4% of the time. For a top scorer among previously observed methods the rates are 16.4% and 14.8%. An unreported method counts as a miss.

**Manual check.** The [comparison log](coauthor-check.csv) preserves the first reading and the follow-up decision for each pair. The [manual verifier](verify_manual.py) reconstructs the sample and checks scores against the release. With scores hidden the reader matched both values in 15 of 20 pairs and the winner in 18. With scores visible and model assistance the same reader confirmed all 20. This check covers recorded pairs and cannot measure omitted comparisons. See the [sampling procedure and field descriptions](https://github.com/kliakhnovich/RecSearch-Arena/tree/manual-validation-v1).
