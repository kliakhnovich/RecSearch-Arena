# RecSearch-Arena · Manual check of 20 recorded comparisons

[Open the comparison log](coauthor-check.csv) · [Download this supplement](https://github.com/kliakhnovich/RecSearch-Arena/archive/refs/tags/manual-validation-v1.zip) · [Study release](https://github.com/kliakhnovich/RecSearch-Arena/releases/tag/v1.0.2-www2027)

Could a reader locate the same two scores in the paper and identify the same winner? A co-author checked one sampled comparison per paper against the first arXiv version. This supplement records a check conducted after the release of v1.0.2. The frozen study archive is unchanged.

| Domain | Pairs | Judged comparable | Both scores matched | Winner matched | Confirmed after review |
| --- | ---: | ---: | ---: | ---: | ---: |
| Recommendation | 10 | 10 | 8 | 9 | 10 |
| Search | 10 | 10 | 7 | 9 | 10 |
| Total | 20 | 20 | 15 | 18 | 20 |

## What the reader saw

**First pass.** The reader received the source page, table number, dataset, metric, panel where applicable and printed method labels. Arena scores and winners were hidden. We compared the two readings in the printed units and checked the winner separately. The original `verified` flag requires comparable methods, two exact scores and the same winner. All sampled pairs remain in the denominator.

**Follow-up.** With Arena scores visible and assistance from a language model, the same reader revisited the five discrepancies. Two first readings came from other rows, two from other columns and one from a neighboring table. In [S01, page 19](https://arxiv.org/pdf/2604.22436v1#page=19), for example, the reader initially used the task query scores from Table 12. The requested task description scores in Table 11 reverse the winner. The reader confirmed both scores and the winner for all 20 pairs after review.

The final column records these follow-up judgments. Only the first pass measures agreement with the scores hidden. The same person did both passes. Sampling existing comparisons cannot detect missing tables or estimate extraction recall.

## Inspect a pair

Each row retains the first reading (`manual_*`), the recorded result (`arena_*`), the explanation for a discrepancy (`source_recheck`) and the follow-up decision (`confirmed_after_review`). The letters `a` and `b` refer to the two printed method labels. The row IDs are local to this check.

Use `source_url` and `source_table` to locate the evidence. The `pdf_sha256` digest identifies the PDF shown to the reader. Join `experiment_id` and each `model_*_id` to the study's results by experiment and model ID.

## Reproduce the sample and counts

Download the [full study archive](https://github.com/kliakhnovich/RecSearch-Arena/releases/download/v1.0.2-www2027/v1.0.2-www2027.zip) and keep it zipped. From the extracted supplement directory, run the following command using Python 3.9 or later.

```sh
python3 verify_manual.py /path/to/v1.0.2-www2027.zip
```

The [script](verify_manual.py) uses the standard library and runs offline. It verifies the archive digest, rebuilds the sample, checks source locators, labels and scores against the release, and recomputes agreement. It counts the recorded comparability and follow-up judgments. It does not retrieve PDFs or independently verify those judgments.

We excluded papers in the release's source-first and intact audit plans. Eligible papers cover a single domain and have at least one block with matching source and work IDs, two or more methods, a direct arXiv v1 PDF page link and a table label matching `Table (?:[0-9]+|[IVXL]+)` in full. This left 191 recommendation and 108 search papers.

With seed `recsearch-20261218-author-check-v1`, take the lowest SHA-256 digests of these UTF-8 strings without replacement at each step.

1. Select ten papers per domain using `seed|work|domain|work_id`.
2. Select one eligible block per paper using `seed|block|work_id|experiment_id`.
3. Select two methods per block using `seed|method|experiment_id|model_id`.

The SHA-256 digest of [coauthor-check.csv](coauthor-check.csv) is `f85b69c711d2dad71f0acf936939da3518bac35fd88e86f973888ef42b5f6963`.
