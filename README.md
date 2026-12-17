# RecSearch-Arena

**WWW 2027 resource · v1.0.2-www2027**

Explore head-to-head comparisons from published recommendation and search experiments. Select a task and protocol, trace unexpected results back to their tables, and download the comparisons used for a baseline shortlist.

[Resource](<https://recsearch-arena.com/>) · [Live demo](<https://recsearch-arena.com/v1.0.2-www2027/prototype/dist/explore.html>) · [Rights and attribution](RIGHTS.md). [Release metadata](release.json) lists table sizes and any missing inputs.

[Source on GitHub](https://github.com/kliakhnovich/RecSearch-Arena) · [English dataset](https://github.com/kliakhnovich/RecSearch-Arena/releases/download/v1.0.2-www2027/RecSearch-Arena-v1.0.2-www2027.zip) · [Original dataset on Hugging Face](https://huggingface.co/datasets/fotol1304/recsearch-arena) · [Original dataset DOI](https://doi.org/10.57967/hf/12534)

## Comparing two methods

In **Rankings**, choose a task and metric, then check a model. The second model
picker lists methods tested alongside it, ordered by the number of shared papers.
Choose **Compare models** to see how individual results and paper votes differ.
Use **See source rows** to inspect the scores behind the counts.

This edition updates the interface. All research inputs, analysis scripts and
reports are unchanged from v1.0.1. The public main branch can receive newer
interface updates. For the exact version used here, use the
[versioned release](https://github.com/kliakhnovich/RecSearch-Arena/releases/tag/v1.0.2-www2027).

## English edition

Version 1.0.1 translated protocol labels and model descriptions. It preserves all experiment IDs,
scores, work-level comparisons and numerical results in the paper. The five tables in `data/`
are sufficient for the graph. The browser loads additional library rows separately for inspection
and for audits of coverage. These rows receive no votes in the study.

## Try it in a browser

Open [the bundled demo](prototype/dist/index.html) directly, or run `make demo` and visit [the local server](http://127.0.0.1:8000/). All filters and rankings run locally. External paper links need a network connection.

### Search

[How often are the same baselines compared?](STUDY.md#are-the-same-methods-compared-on-common-datasets) Check the five-work cutoff, inspect overlapping methods and repeat the size-matched analysis with `python scripts/domain_support.py` from the archive root.

1. Open [Ad-hoc retrieval](prototype/dist/index.html#rankings?benchmarkDomain=Search&task=Ad-hoc+retrieval) and inspect how many papers support each model.
2. Switch to [BM25 vs Contriever](prototype/dist/index.html#pairs?benchmarkDomain=Search&left=BM25&right=Contriever). Follow a table link to the original page. In **Papers**, search by DOI or arXiv identifier to find related versions.
3. In BrowseComp-Plus Table 3, keep the agent and metric fixed. Switch from [passages](prototype/dist/index.html#pairs?benchmarkDomain=Search&left=BM25&right=Qwen3-Embed-8B&dataset=BrowseComp-Plus&setting=Search+agent+%C2%B7+gpt-oss-20b&metric=Recall&preprocessing=Passage+corpus+%28%E2%89%A4250-word+canonical+passages%2C+prepended+titles%29) to [truncated documents](prototype/dist/index.html#pairs?benchmarkDomain=Search&left=BM25&right=Qwen3-Embed-8B&dataset=BrowseComp-Plus&setting=Search+agent+%C2%B7+gpt-oss-20b&metric=Recall&preprocessing=Document+truncation+to+first+512+tokens). BM25 leads Qwen3-Embed-8B on passages and trails on documents.

### Recommendation

1. In [Recommendation](prototype/dist/index.html#rankings?benchmarkDomain=Recommendation), choose Next-item recommendation and NDCG@10. Inspect both the score and the number of sources.
2. Open [LightGCN vs SASRec](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=LightGCN&right=SASRec). Expand **Leave one work out**. Find MemRec and compare the block leader with both equal-work summaries. See the [deletion analysis](STUDY.md#can-one-work-change-the-leader). Restrict to one task, inspect individual data points and export a CSV.
3. Check the same SASRec contrast in [MusicRec Table VI](https://arxiv.org/pdf/2606.00125v2#page=8) for [LLaMA-2-13B](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=E4SRec+%28SASRec%29&right=MusicRec+%28SASRec%29&metric=Recall%405&setting=Backbone+%C2%B7+LLaMA-2-13B) and [Qwen2.5-7B-Instruct](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=E4SRec+%28SASRec%29&right=MusicRec+%28SASRec%29&metric=Recall%405&setting=Backbone+%C2%B7+Qwen2.5-7B-Instruct). Use **Table setting** to switch between them. The effect of including audio, lyrics and metadata changes sign.

### Additional protocol checks

1. Reproduce the next-item NDCG@10 example for SASRec and BERT4Rec with [full catalog](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=SASRec&right=BERT4Rec&task=Next-item+recommendation&metric=NDCG%4010&protocol=Full+catalog+%28all+variants%29) and [sampled candidates](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=SASRec&right=BERT4Rec&task=Next-item+recommendation&metric=NDCG%4010&protocol=Sampled+candidates+%28all+variants%29). Read **Paper outcomes**. The two groups include all policy labels starting with the corresponding phrase, ignoring case. Select a single exact policy to narrow the comparison further.
2. Open [MLLMRec vs ModalSync](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=MLLMRec&right=ModalSync&metric=NDCG%4010&dataset=Amazon+Sports+and+Outdoors). Under **Direct evidence**, compare the conference record with the linked preprint. The two sources give different winners. Expand **Compare preprint revisions** to inspect both tables on page 8. The publisher PDF still needs checking. The ranking uses the original record once.
3. Follow [SKNN vs Pop on Books](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=SKNN&right=Pop&task=Next-item+recommendation&metric=NDCG%4010&dataset=Books) from Pairwise to the two printed scores using the instructions below.
4. Compare [DeepFM and DCNv2](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=DeepFM&right=DCNv2) in Recommendation. Choose **All scores retained** in **Stored scores** and press **Compare**, or open [the filtered view](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=DeepFM&right=DCNv2&retention=allRows). The work count changes from 12 to 9. See [the source review](QUALITY.md#which-scores-survive-filtering) for interpretation.
5. Open [SASRec vs SASRecF on MovieLens-1M](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=SASRec&right=SASRecF&dataset=MovieLens-1M&ranges=1). Under **Recall by rank range**, find [LLMAR, Table 2](https://arxiv.org/pdf/2604.16379v3#page=6). SASRecF leads at both cutoffs. Subtracting Recall@10 from Recall@20 gives 0.0975 for SASRec and 0.0968 for SASRecF. The interpretation as ranks 11–20 requires nested lists, fixed targets, queries, weights and denominators. Download the rank ranges CSV to join both experiment IDs to `data/experiments.jsonl`.
6. Inspect [SGL vs FHCL on Yelp](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=SGL&right=FHCL&dataset=Yelp). In **Recall and HR checks**, choose **Omit flagged scores** and press **Compare**. The slice shrinks from nine blocks to five. [Check the assumptions](QUALITY.md#when-scores-look-inconsistent) before drawing conclusions.
7. Compare [DeepSeek and Mistral on profile denoising](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=DeepSeek+few-shot-2&right=Mistral+few-shot-2). Under **Evaluation population**, choose **Omit flagged blocks** and click **Compare**. The all-user table favors DeepSeek. Combining it with scores on each method’s own user subset favors Mistral. See the [source check](STUDY.md#who-enters-the-evaluation).

The optional Terra preview is off by default. It adds machine-extracted evidence awaiting source review. The analytical tables and study results use the default corpus. The broader paper index includes unprocessed and evidence-only records.

See [Choosing and checking a baseline](STUDY.md) for a worked source check, a matched comparison across datasets and a retrospective test of three selection rules.

[How much does frequency explain?](STUDY.md#what-if-the-alternative-appears-equally-often) Compare the chosen method with a uniform draw among candidates with the same prior work count, then require exactly the same earlier works. The [block records](reports/pick-controls.json) include the publication lists and scores for each candidate.

[Could excluded rows reverse the result?](STUDY.md#could-excluded-rows-reverse-the-result) gives worst-case bounds for the matched comparison and lists the assumptions behind them.

To inspect extraction quality, search **Papers** for `3773966.3779396` and expand **Source audit · W017**. In **Pairwise** select ARROW against SASRec on AUC. The link to the checked author copy sits beside the publisher link. For a lookup that needed a second reading, follow [the H051 example](STUDY.md). The [CSV schema](SCHEMA.md#pair-level-source-checks) distinguishes the two readings, matched PDF cells and alternate editions.

## From one CSV row to two printed scores

Open the Books link above and download the Pairwise CSV. Find experiment `e_767cf0f61ee00d60bd970d49`. Its linked work has a conference DOI, but the scores come from [arXiv 2603.08341v1, page 10, Table 4](https://arxiv.org/pdf/2603.08341v1#page=10). In the Books section read the first nDCG column, at cutoff 10. SKNN scores 1.21 and Pop 0.27 on the printed percentage scale. Higher wins. This observation alone says nothing about a method's average over other datasets.

Run `python examples/trace.py` offline. It joins that experiment to both results and checks their decimal tokens against the stored readings. Lines 28 and 26 count blank lines in Poppler layout text. Each uses decimal token 1. To re-read a local copy with Poppler 26.04.0, add `--pdf /path/to/2603.08341v1.pdf`. The script checks the audit file hash first. The audit verifies the addressed scores in that edition. The original extraction version was inferred from the manifest.

For the Sports example run `python examples/trace.py --experiment e_6541ca7ee99d52fe7656dfb1 --left MLLMRec --right ModalSync`. The script prints separate outcomes for the two preprints, then the original graph outcome. Add `--pdf` with either checked file to read its scores locally. One linked copy can agree with the stored scores while another changes the winner. See the [revision check](STUDY.md#do-a-papers-versions-give-the-same-answer) for the controls and limitations.

## Use the data

[Inspect the missed comparisons](QUALITY.md#which-comparisons-did-the-graph-miss) in the source audit. The [pair decisions](reports/source-first-pairs.jsonl) distinguish missing rows, noncomparable test samples and outcomes recovered by matching the backbone.

Each table in [data](data/) has equivalent UTF-8 JSON Lines and Zstandard-compressed Parquet versions. Learn the join keys in the [schema](SCHEMA.md), inspect collection and quality limits in the [data card](DATA_CARD.md) and run `make examples` with Python 3.11. The examples run offline. The switch analysis uses the SQLite library included with Python.

| Question | Example |
|---|---|
| How often does the winner change across datasets, metrics, nested cutoffs or disjoint ranks? | [Recall increments in SQLite](examples/switches.py), [NDCG on MovieLens](examples/discounted.py) and [interpretation](STUDY.md#which-change-most-often-alters-the-winner) |
| Does a result depend on name mapping? | [Reported labels](STUDY.md#what-if-we-require-the-reported-model-names) and [LightGCN vs NCF](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=LightGCN&right=NCF&names=literal) |
| Can the reported metrics come from one ranking? | [Conditional check and exclusions](STUDY.md#can-the-reported-metrics-come-from-one-ranking) and [flagged rows](reports/metric_consistency.json) with [PDF coordinates](data/metric-sources/addresses.json) |
| Do repeated scores explain dataset switches? | [Independent two-table replay](examples/protocol_overlap.py) and [both-work exclusions](STUDY.md#what-if-protocols-differ-or-are-missing-in-repeated-panels) |
| Can the winner change with the backbone? | [Table settings](examples/setting.py) |
| How do I verify a specific outcome? | [Trace](examples/trace.py) |
| Which models have direct support for this protocol? | [Shortlist](examples/shortlist.py) |
| Which three baselines would each rule have selected before seeing a later paper? | [Historical choices](examples/history.py) |
| Does counting blocks or studies change the winner? | [Pair](examples/pair.py) |
| How often do different works disagree? | [Conflicting evidence](examples/contradictions.py) |
| Can the overlap threshold change a conclusion? | [Matched score panels](examples/overlap.py) and [sensitivity analysis](STUDY.md#how-much-of-the-disagreement-comes-from-one-dataset) |

Try `python examples/shortlist.py --dataset MovieLens-1M --exclude-inferred` to narrow the next-item NDCG@10 full-catalog example. The script rebuilds pairs after filtering and reports distinct works, opponents and setting counts for the ten most frequently compared methods. Each work spreads one vote across its pairs. Two methods can face different opponents. Use Pairwise for a head-to-head comparison. Skipping flagged inferences leaves some unknown settings. For any proposed baseline, inspect its opponents and source tables before drawing conclusions. The example uses the full snapshot. The [historical study](STUDY.md#does-earlier-evidence-help-select-one-method) uses only earlier training evidence.

To see which scores support a single method, run

```sh
python examples/shortlist.py --dataset MovieLens-1M --exclude-inferred --trace SASRec
```

The first query retains nine SASRec scores from eight works against 53 opponents. The trace shows `4/4/9`. Four scores matched the cited PDF, including two additional score-visible follow-ups. Five still lack that check. A linked preprint is shown separately. A manifest link identifies the edition inspected here. It cannot certify which edition was originally extracted.

The trace separates seven settings. One work reports active and inactive users separately. Another leaves the split unspecified. To compare like settings, filter to a single split and preprocessing label.

```sh
python examples/shortlist.py --dataset MovieLens-1M --exclude-inferred --trace SASRec --split "Per-user leave-one-out" --preprocessing "5-core filtering"
```

This leaves **26.6% across three works and 40 opponents**. For a sensitivity check, add `--pool` to the unfiltered SASRec trace. The pooled rate across seven settings is 76.9%. Opponents and weights also change between these samples. The difference cannot establish the effect of the split. Use the exact labels printed in the trace. Blocks sharing a label may still differ in undocumented details.

Run `python examples/movielens.py` to see why some rows disappear. The [eight targeted checks](examples/movielens.json) cover the arXiv scores from an earlier version of this query. All eight numbers match, but only four papers explicitly describe full-catalog scoring for SASRec. The other four retain their scores with an inference flag. One table reports percentages. Another prints 0.1728 twice, so the record specifies the backbone and task as well as the decimal position. See [field definitions](SCHEMA.md#finding-a-checked-value-in-a-pdf).

To repeat the PDF checks locally, put the specified editions in one directory named by version, e.g. `2604.16379v3.pdf`, and pass `--pdf-dir DIRECTORY`. This optional step needs Poppler. It checks file hashes, table and header anchors, decimal tokens and the positive candidate-pool references. Assessing what the paper omits still requires reading the paper. These targeted checks are outside the accuracy sample.

Run `python examples/history.py --quarter 2026-04-01` for the next-item lists based on earlier arXiv evidence. Each method comes with its prior work and opponent counts. The example then verifies the [recorded hit rates](STUDY.md#choosing-three-baselines-in-advance) across all eligible quarters and tasks. A method that never appears in the later table has unknown performance.

Run `python examples/exposure.py --work arxiv:2604.01417` to [compare three choices without historical scores](STUDY.md#what-can-we-infer-from-the-appearance-of-a-method-alone). The example shows who was eligible, how often each method appeared and when it first appeared in the retained history. It verifies all scored works using the Python standard library.

## Reproduce the study

Use Python 3.11, Node.js 24 and Make. Run the commands from the archive root.

```sh
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
make reproduce
```

Dependency installation may need network access. Replay uses no downloads, LLM calls, credentials or GPUs.

- `make verify` checks SHA-256 digests and both table encodings. It joins each score to its model and experiment, checks the label, value, protocol and recorded source coordinates against the demo, checks the audit links and recomputes within-work outcomes. It runs the browser analysis with Terra off and on. These checks detect inconsistent exports, including a score swap present in both JSONL and Parquet. A shared error in the original extraction can still pass. See [source checks](QUALITY.md) for what was compared against papers.
- `make reproduce` includes those checks, refits the statistical analyses, scores the frozen quality evidence and regenerates the manuscript values in `rerun/`. All published inputs and reference reports stay unchanged.
- `python scripts/check_www_shortlist.py .` rechecks all five baseline choices from the relational tables with the Python standard library. The check uses the reported panel exclusions, a separate optimizer and 50,000 bootstrap draws. `make reproduce` saves its output in `rerun/shortlist-check.json`.

For development builds, `missingInputs` in [release metadata](release.json) lists outstanding inputs. Both commands require a complete bundle.

Please cite the [versioned resource](CITATION.cff) and the original papers behind your analysis. Read the [contribution guide](CONTRIBUTING.md) to submit a correction.

### Inspect a source correction

Search Papers for `2604.23336`. Expand **Source audit** to see how individual examples relate to the source edition, including the repeated ESConv scores and the repaired MS MARCO chart. [Audit methodology and coverage](QUALITY.md) separates confirmed figures from preprint-only checks. The [standalone inventory report](reports/inventory.json) includes unresolved source availability.

The [random arXiv check](QUALITY.md#a-random-check-of-negative-arxiv-records) traces a previously excluded figure through the first readings and the correction. The graph now includes its 16 scores. Run `python scripts/www_random_screen.py data` to verify the draw and inspect the decisions by original status.

Trace repaired methods with the [configuration cell register](reports/configuration-cells.csv). The [inspection notes](QUALITY.md#configuration-repairs-after-inspection) explain which PDF edition and population each check covers.
