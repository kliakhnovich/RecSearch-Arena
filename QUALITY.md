# Reading the source audit

The default graph is a corpus of reported outcomes. The audit measures extraction agreement on accessible sources. It cannot certify every score, verify a rerun or identify causal differences between protocols.

## Which comparisons did the graph miss?

Two agents read one prespecified column per paper before matching it to the graph. The original column below is the primary estimate for these 16 papers. Each fraction counts correctly recovered winners or ties over all reference pairs, including missing pairs. The last two estimates revisit the same papers after seeing the errors. They measure what specific changes would fix on this sample.

| Domain | Original | Comparable only | With settings | Still missed |
|---|---:|---:|---:|---:|
| Search | 171/219 | 171/219 | 207/219 | 12 |
| Recommendation | 432/477 | 414/433 | 414/433 | 19 |
| Both | 603/696 | 585/652 | 621/652 | 31 |

**Comparable only.** Exclude 25 pairs involving module rows in [S11, Table II](https://arxiv.org/pdf/2602.18288v1#page=8) and 19 involving AgentRec in [S17, Table 2](https://arxiv.org/pdf/2603.03761v2#page=7). The latter method used a smaller test sample, despite the shared candidate count. Of these 44 pairs, 26 were missing and 18 had the right numerical order but compared different test samples. The released graph already excludes those AgentRec scores.

**With settings.** The denominator stays fixed. All 36 recovered outcomes come from [S08, Table 1](https://arxiv.org/pdf/2602.03422v2#page=6). Identifying the first backbone among three selects nine rows for TREC DL 2020. A single annotation therefore recovers 36 pairs, all from one paper. After both changes the rate is 95.2% by pair and 88.1% giving each work equal weight. Neither is an independent validation estimate.

**Still missed.** The 31 remaining omissions involve a Transformer variant in [S03](https://arxiv.org/pdf/2602.20704v1#page=8) (1), fusion rows in [S13](https://arxiv.org/pdf/2604.00731v1#page=9) (12) and GenRec in S17 (18). All other comparable pairs match the reference order, including ties.

Download [all 696 decisions](reports/source-first-pairs.jsonl). Each JSON line records a source page, the two printed values and cell addresses, the expected winner and both alignments. Read `left` and `right` in source order. The `winner` field is `left`, `right`, `tie`, `missing` or `excluded`. To reproduce the middle column, discard entries with a nonempty `exclusion` and compare `original.winner` to `expected`. For the next column use `annotated.winner` on those same entries. Method and experiment IDs refer to the audit snapshot. See [the sampling and matching rules](#can-a-reader-recover-a-column-starting-from-a-paper) for what changed before release.

## Sampling and access

[The fixed packet](data/quality/sample.json) names a base revision, a SHA-256 digest of the original venue-stratified packet, and the original source URLs. The 50 targets include one numeric matrix printed as Figure 2 and three known cases T01–T03 reported separately. We kept each target even when no PDF was obtainable. The 10 additional full papers were drawn independently of this list by sorting unlinked, single-version arXiv 2026 records in each extraction stratum by a seeded SHA-256 digest. The five positive records indicate that an extraction exists. They need not be eligible for a particular ranking.

[Observations](data/quality/reads.json) include source hashes, page numbers and readings. A hash identifies the file read during the audit. It does not prove which version an earlier extractor used. A matching source requires the frozen arXiv locator or the same publication DOI and page, including author-hosted copies. Preprints substituted for conference editions are identified separately. The audit does not use them to score the target publication. Page numbers start at one. Some papers require publisher access. We do not redistribute their PDFs. T08 points to the original unavailable URL in the packet. Its updated author copy is a separate edition and the release uses the working URL.

## Readers and decisions

A and B used isolated sessions of the same requested model, without the Arena extraction or the other answer. A used rendered pages, B used page text. For a table, both received limited setup excerpts. They reconstructed printed row and column labels, scores, directions and conditions. Full-work checks used the full document and recorded an inventory of tables and eligibility decisions. The third reader saw both representations and both readings. We extended adjudication from the planned disagreements and control subset to every available case. The judge was not blind. Requested model, effort, prompt version, input fingerprints and aggregate token counts are in [calls.json](data/quality/calls.json). A null resolved model means the execution service did not return this identifier. Cached input tokens are part of input, and reasoning tokens are part of output.

The scorer uses the adjudicated matrix when the layout resolves. It records disagreements with either blind view. An ambiguous or missing matrix does not count as an accurate table. It contributes to the unresolved or inaccessible inventory. [The scorer](scripts/www_quality.py) makes source-specific label equivalences explicit. No score values are used to choose a model, dataset or column. Dataset, metric including cutoff, and relevant within-table axes such as language, k-core filtering, evaluation split or training language locate the comparison. The protocol descriptions remain available for inspection. This check does not independently validate all free-text experiment metadata, cross-paper alias assignments or original model publications.

Specific eligibility choices include excluding the no-mask control in LangSAE, Grevo no-evolution ablations, the private Meituan collection in S³-Rec, and the detection columns unrelated to correspondence retrieval in T30. T45 excludes the NACER row because Section 4.1.1 explicitly attributes its results to reference 39. In CCExpand the two retrievers define separate strata for scoring the extracted within-backbone contrasts. The graph also allows direct comparisons across the two named backbones. In FinDeCrowd the four base rankers and their fitted corrections are distinct systems evaluated on the fixed candidate bank. Whole-work checks distinguish source extraction from admission to a ranking. For instance, RAGTIME Table 11 reports team run IDs without sufficient model provenance to identify a reusable method. Its results are available only in the library.

## Complete panels from a separate sample

[The source-first follow-up](artifacts/www2027/intact/README.md) scores all effectiveness columns of one panel per eligible paper. Its agent, scope, draw and snapshot differ from the earlier audits. Keep the denominators separate. See [the work-level counts](reports/intact.json) and [mapping caveats](artifacts/www2027/intact/matching.md). In particular the DL-19 columns in G09 include topics used to train baselines. Do not treat those rows as a held-out test.

### How much does a perfect panel audit tell us?

A work passes this check only if the graph recovers **every** reference outcome in the chosen column or panel, including ties. One omission fails the work. We use the original column scores before any scope or matching changes. The independent unit of sampling is a work. For example, the three largest panels contribute 2,040 of 2,676 pairs but only three of eight draws.

| Slice | Domain | All outcomes recovered | Lower count / eligible works | Lower share |
|---|---|---:|---:|---:|
| Column | Search | 6/8 | 55/134 | 41.0% |
| Column | Recommendation | 5/8 | 52/173 | 30.1% |
| Column | Both | 11/16 | 138/307 | 45.0% |
| Panel | Search | 4/4 | 59/123 | 48.0% |
| Panel | Recommendation | 4/4 | 65/135 | 48.1% |
| Panel | Both | 8/8 | 179/258 | 69.4% |

These exploratory, one-sided 95% lower confidence limits concern each draw's own finite list of eligible ranked works. Each row has its own limit. The two samples use different snapshots, reference procedures and targets. Differences between their results cannot measure improvement over time.

We treat the fixed hash orders as independent uniform draws without replacement within domains and assume a fixed pass or fail result per work under the audit procedure. For each possible total number of passing works we compute the probability of observing at least as many complete works as we did. For both domains together we sum two independent hypergeometric counts, maximizing the tail probability over every allocation of the total between domains. The lower limit is the smallest total whose maximum exceeds 0.05. For eight complete panels, 178 passing works out of 258 give at most a 4.96% chance of seeing all eight pass. At 179 it reaches 5.19%.

This calculation measures sampling uncertainty only. Reader errors, missing tables elsewhere in a paper, and the selection of works already in the graph remain outside it. Run `python3 scripts/www_audit_limits.py` from the archive root for the [passing work IDs, sample sizes and boundary probabilities](reports/audit-limits.json). Each allocation lists Search first.

## Metrics and replay

[The report](reports/quality.json) compares [the frozen pre-correction subset](data/quality/before.json) and the [current ranking blocks](data/blocks.json) with the same readings. The original source rows are keyed by source and printed table. All comparisons are unordered pairs within a block. Ties are a separate outcome.

| Key | Numerator | Denominator |
|---|---|---|
| value | identical central estimates | aligned cells |
| direction | identical metric directions | aligned cells |
| model | cells with matching method and column identity | all reference cells |
| modelPrecision | same | graph cells |
| coverage | pairs with both methods present | reference pairs |
| winner | identical win, loss or tie | reference pairs including omissions |
| winnerOnShared | identical win, loss or tie | aligned pairs |
| pairPrecision | aligned pairs | graph pairs |

Micro rates pool counts. Macro rates average per-work rates, omitting only works with a zero denominator for the metric. Intervals use 500 draws of works with replacement and seed 42. A denominator can be small even when there are thousands of comparisons. Printed scores may have been rounded. These are exact comparisons of reported values, without a significance test.

The four corruption tests alter a copy of T04 by swapping metric columns, merging methods, reversing a direction or dropping one score. They exercise the comparison code against a known reference. They do not measure whether an LLM detects the corruption unaided. The two initial readings can share mistakes and the corrections use the evaluated examples. Only the pre-correction estimates describe the initial snapshot. The corrected rates are in-sample checks.

Run `make reproduce` to recalculate scores from the observations and the graph. The original PDFs, prompt contexts, response prose and private extraction logs are not needed.

## Score-hidden lookup checks

This separate traceability experiment starts from the frozen default graph. It excludes the earlier audit works, directed regression cases and two pairs used for repeated-panel development. Eligibility requires a versioned arXiv source, a ranked block and no unresolved publication link. The [frozen manifest](data/holdout/sample.json) records the seed, eligible counts, snapshot hash, ordered targets and editions. Within each cohort, select by a seeded hash of work, then table, block and model pair, using a distinct work for each check. This balances domains and gives one vote to each selected work. It does not sample all published tables or weight by the number of pairs.

A Terra reader (requested gpt-6.1-terra, medium) received a rendered page or crop, printed method labels, metric, dataset and available condition hints, without Arena values. The [readings](data/holdout/observations.json) retain the two values in prompt order and direction or an abstention. Compare both values and direction exactly. Score winner agreement separately using the sign after applying direction. An unresolved row remains in the denominator of exact matches.

| Source checked | Pairs | Exact first pass | Unresolved | Different numbers, same winner |
|---|---:|---:|---:|---:|
| Canonical arXiv | 100 | 71 | 27 | 2 |
| Linked preprint for SIGIR | 20 | 17 | 3 | 0 |

All 32 non-exact cases received [post hoc locators](data/holdout/locators.json) based on review of headings and study metadata. A separate Sol reader (requested gpt-6.2-sol, low) saw these locators and the pages without scores or first answers. A systematic control sample H001, H011, …, H111 includes one discrepancy and eleven additional exact pairs. All 43 second readings matched the graph. The combined result reuses first readings for initially exact pairs. It measures recovery with additional context and is unsuitable as an independent accuracy estimate. No scores were changed. The two readers may share biases. Model names identify requested routes.

The linked preprints cannot certify the SIGIR editions. H076 required a different page in the preprint. H112 preserves a label discrepancy between the stored “Yahoo C14B” and the paper's “Yahoo C14!” Set 1. Matching the two numbers does not verify that alias. These checks do not validate model grouping, conditions or recall. See [checks.json](reports/checks.json) for separate initial, repeat-control and combined results by cohort. Replaying a different block snapshot fails by design.

## Whole-work follow-up

We froze a further [50 whole works](data/next-audit/reader.json), with five extracted and five negative records per venue-year group. The [coordinator file](data/next-audit/coordinator.json) records the historical selection hash, sampling seed, strata and populations. The strata are RecSys 2025 and 2026, SIGIR 2026, WSDM 2026 and arXiv 2026. Prior audit works and cases used during development were excluded. The readers had source locators, no extraction labels or scores. No replacement was made for failed access.

An image-assisted reader inspected page thumbnails and layout text. A second reader independently inspected layout text. We used Terra (gpt-6.1-terra, medium) and Sol (gpt-6.2-sol, low) for the first role, Sol for the second. W050 was available to both readers only through indexed publisher text. The coordinator adjudicated panel scope from source material before comparing the inventories with Arena. This is a separate exploratory check. The readers share text extraction, some model routes and possible errors. None of the judgments are human annotations.

We required an offline recommendation or retrieval comparison on a common task with identifiable methods and explicitly reported numbers. Keep named method configurations distinct. Exclude parameter sweeps, component-removal studies, private production data, diagnostic plots without precise labels, unranked prediction and generation-only metrics. Retrieval Hits@1 and end-task answer F1 in a single table can have different eligibility. Image hashing is recorded as a boundary task. Inspect [both readings and final decisions](data/next-audit/readings.json) before interpreting a disagreement.

| Edition | Works | Exact agreement on initial panel sets | Panels after adjudication | Extracted separately | In graph |
|---|---:|---:|---:|---:|---:|
| Pinned arXiv | 10 | 7 | 7 | 6 | 4 |
| Repository or author copy with proceedings DOI | 5 | 5 | 2 | 2 | 1 |
| Linked preprint | 17 | 15 | 11 | 8 | 8 |
| Publisher text only | 1 | 1 | 1 | 1 | 1 |

A DOI on a deposited copy does not establish byte identity with the publisher PDF. We could not assess 17 works. W018 had an unrelated PDF at one indexed location. The 17 linked preprints and one text-only check remain separate. The numbers are descriptive within availability strata. We make no corpus-wide accuracy or recall claim. The first two groups contain eight records originally marked negative. No qualifying panel was found in those eight works.

### Can this check detect missed works?

The denominator here is the **1,123 works originally marked negative** in the eligible frame. A miss means that at least one qualifying panel exists in such a work. A pair recall calculation would need a different denominator. We drew five negatives from each venue and year group. Only 8 of 25 met the primary edition requirement. Seven had linked preprints and ten had no reading. Alternate versions can differ in their experiments.

| Negative records | Frame | Drawn | Primary edition checked | Unknown |
|---|---:|---:|---:|---:|
| RecSys 2025 | 99 | 5 | 1 | 4 |
| RecSys 2026 | 109 | 5 | 0 | 5 |
| SIGIR 2026 | 237 | 5 | 2 | 3 |
| WSDM 2026 | 121 | 5 | 0 | 5 |
| arXiv 2026 | 557 | 5 | 5 | 0 |

Give each sampled work weight equal to its frame count divided by five. Holding the eight agent decisions fixed, treating every unknown as clear or every unknown as missed moves the **weighted sample** share of misses from 0 to 40.2%. This is a sensitivity range for missing editions. It excludes sampling uncertainty and reader error. No bound on true corpus recall follows.

**Design check for a future audit.** Suppose 57 works (5% rounded up) actually contain a missed panel. Assume all selected editions are accessible, readers identify every miss and the salted ordering behaves like independent uniform sampling without replacement within strata. For a stratum with N works, d misses and n draws, the probability of zero hits is C(N−d,n) / C(N,n). Multiply across strata. The next miss multiplies this product by (N−d−n) / (N−d) until it reaches zero. This factor decreases as d grows, so assigning each miss to the largest remaining factor maximizes the chance of no hits.

The least favorable placement puts all 57 misses in arXiv. Detection probability is then **41.8%**. A simple random draw of 25 from the entire negative frame gives **73.2%** for any placement. The smallest such draw reaching 95% is **57** works. These figures describe a hypothetical fully observed draw. They give no assurance for the eight observed works. Equal counts per venue serve venue comparisons, while simple random sampling can improve detection of a corpus-wide problem.

### Recreate the draw offline

Run `python3 scripts/www_next_audit.py data rerun-draw` from the archive root with a fresh destination. Compare both JSON files with the [frozen packets](data/next-audit/). Full replay performs the comparison automatically. The draw uses the work table, previous samples, explicit investigation exclusions and [arXiv edition pins](data/next-audit/pins.json). Every eligible arXiv work needs a pin before sampling. The pins specify the audit targets. They cannot establish which PDF the original extractor saw. See `negativeScreen` in [the access report](reports/access.json) for the actual keys and the hypothetical design calculation.

### Masked scope check with positive controls

We separately screened titles in the 2026 arXiv negative stratum after removing the five earlier targets. The [frozen query and ordering](data/targeted-audit/plan.json) select 20 of 54 title matches. These are deliberately concentrated on recommendation and retrieval. All 20 versioned URLs returned PDFs. The version string was readable on 18 first pages. For N05 and N15 the URL, title and PDF digest identify the edition. N05 also occurred in the earlier pilot. This diagnostic cannot estimate the population miss rate.

The coordinator knew the titles and negative status. A text screen with selected visual checks preceded inspection of the original extraction rationales. The [initial screen](data/targeted-audit/screen.json) marked 12 works outside the task, four on custom data, two with plots lacking printed points, one online-only and one boundary case. In [N11 Table 1](https://arxiv.org/pdf/2602.10739v3#page=8) solvers optimize the same allocation objective with fixed relevance estimates. The original extraction explicitly excluded those solvers. [N07](https://arxiv.org/pdf/2601.20848v1#page=6) shows why the other distinctions matter. Distinct models have curves without point labels, while the numerical accuracy table compares component ablations.

We mixed the 20 PDFs with ten recommendation works previously giving exact arXiv lookups. A fresh Terra reader (GPT-6.1 Terra, low) received only reordered PDFs, instructions and neutral codes. It could see the papers' content. The rule specified offline quality comparisons of distinct methods on public data. It excluded classification, ablations, private-only tests, timing, copied-only evidence and charts without printed scores. A text preparation pass produced no answers. The same reader then returned three groups of ten. Example score strings were converted to numbers when combined. The unit of the check was recognition of **any** eligible comparison in a work. Examples could come from a different panel than the original lookup.

| First masked decisions | Eligible | Excluded | Uncertain |
|---|---:|---:|---:|
| Title-screened negatives | 0 | 15 | 5 |
| Known positives | 8 | 2 | 0 |

The [source resolutions](data/targeted-audit/resolutions.json) retain the five uncertain records as excluded. Both missed controls were public AUC comparisons. In [H081 Table 2](https://arxiv.org/pdf/2605.24986v1#page=9) a private column sits beside public click benchmarks. [H084 Table 1](https://arxiv.org/pdf/2602.08559v1#page=6) evaluates recommendation on Amazon Book. Both were already present in the graph. The error concerns the reader's screening decision.

**Post hoc prompt check.** We explicitly included click and conversion prediction and excluded unrelated classification. A new Terra session received the [revised rule](data/targeted-audit/scope.txt), reordered sources and no earlier decisions. The deliberately selected eight cases included both missed controls, a previously recognized control and five negatives. All three controls were recognized. Three of the negatives were excluded and two deferred for uncertain public access or absent point labels. The six example values agreed with the respective Criteo, Douban-Book and Amazon Book columns. Selection after error inspection and the change of session preclude attributing the difference to the instruction alone.

The [report](reports/screen.json) separates the first decisions, resolutions and repeat. Full replay reconstructs the title screen, control selection and both orderings. With separately obtained PDFs named by [masked code](data/targeted-audit/mapping.json), run `python3 scripts/www_screen.py data reports/checks.json --pdf-dir /path/to/editions --output verification.json` to rehash all 30 sources. The archive includes the reader decisions and no source PDFs. The recheck used related models and is independent of the original 50-work availability calculation.

### Panel examples

One example pair per retained panel was aligned to the original row and column headers after inventory. The first reader's example was used when available, otherwise the second reader's. The [frozen extraction records](data/next-audit/inventory.json) retain labels and numeric examples, and the [report](reports/inventory.json) scores both values and direction. An exact example does not validate the rest of the table or the full protocol. Repeated ESConv values in W013 Table 6 were intentionally kept out of a separate block. Three extracted panels in W013, W034 and W046 remain outside the default task taxonomy.

### W013 before and after

In Papers, search for `2604.23336`, then open **Source audit**. Figure 6 on physical page 8 has 11 printed bar labels. The old block used only the two values discussed in the text on page 7. Both were correct. Independent visual readings recovered nine additional scores, separating the 7B and 13B RankLLaMA versions. The 11 choices produce 55 unordered comparisons instead of one. No value was estimated from a bar height. The change affects one block and adds 40 distinct work–pairs.

The current study uses the corrected block. The independent 120-pair check uses its original snapshot. A [reversible record](data/holdout/correction.json) identifies the corrected chart and two later protocol corrections outside the 120 works. Replay verifies the successive digests, restores the reported dataset strings in the 32 affected blocks, reverses the chart repair in memory and verifies the entire historical snapshot against the original SHA-256. Other changes fail verification. Neither the post-correction readings nor the new inventory replace the original 50-table audit.

## Whole-paper inventory of the 2025 pilot

We revisited the 20 remaining papers from a 25-paper GLM extraction pilot after excluding papers in previous WWW audits. All 20 PDF digests matched the files used for extraction. Nine records had no eligible comparisons. This convenience sample overlaps the separate blank human packet. Keep its answers away from blind readers. No human labels are reported.

Two isolated agents inventoried the papers without seeing Arena results, table hints or one another's decisions. One used layout-preserving PDF text with selected visual checks (requested gpt-6.1-terra, medium), the other plain text (gpt-6.2-sol, low). They agreed on the eligible set in 15 of 20 works. Across the union with extracted panels, 112 of 128 labels had the same page and the same definite classification. A third agent (Sol, medium) received source locators for 51 panels without the labels assigned by either reader. This covered differences, uncertainty, discrepancies with intake and 12 hash-sampled agreements, with overlap. Model names describe requests. The readers can share blind spots.

The broad inventory allowed separately named variants, private benchmarks and numerical charts. Of 48 panels deemed eligible, 28 had a ranked block and 20 did not. The latter include 17 deliberate exclusions at intake, one deferred table and two figures outside the inventory. Fourteen other panels remained uncertain. Three of the nine original negative records had broadly eligible panels. These counts measure the presence of a panel, even if it is incomplete. They cannot establish accuracy of its cells or corpus recall.

### What changes under the original extraction rule?

As a separate post hoc check, a fourth agent (Sol, low) saw the 93 numbered table locators without the earlier decisions. The rule admits offline comparisons between distinct methods on public datasets for recommendation or retrieval quality. It excludes copied-only, private-only, efficiency, classification, ablation-only and qualitative results. It retains eligible parts of mixed tables. The denominators and reader differ from the broad inventory.

| Intake decision | Eligible on reread | Excluded on reread | Uncertain |
|---|---:|---:|---:|
| Extracted | 25 | 2 | 1 |
| Excluded | 4 | 59 | 0 |
| Deferred | 0 | 2 | 0 |

The seven flagged decisions illustrate how inclusion depends on protocol. We retained the original readings for replay. These source checks by the coordinator do not change the graph.

* [Tricolore, p. 10, VII](https://arxiv.org/pdf/2505.02120v1#page=10) compares MC-BPR and Tricolore across smoothness settings. The intake rationale mentions only sensitivity. The table measures average popularity, which has no universal relevance direction.
* [RecLM, p. 8, 3](https://arxiv.org/pdf/2505.03336v2#page=8) includes HR and NDCG for distinct recommendation mechanisms alongside control scores. [Table 10, p. 17](https://arxiv.org/pdf/2505.03336v2#page=17) compares zero- and five-shot Llama with trained RecLM. The second reader treated these as variants. Intake retained recommendation metrics.
* [GLoSS, p. 6, 2 and 3](https://arxiv.org/pdf/2506.01910v2#page=6) repeats the GLoSS rows from Table 1 alongside published baselines in Table 2. Table 3 changes the retriever within a fixed GLoSS backbone. Counting either as a fresh comparison of standalone systems risks misattribution.
* [LLM4FairRec, p. 7, 1](https://arxiv.org/pdf/2512.03439v1#page=7) uses custom samples. The paper describes 1,000 top-15 lists per recommender. The [linked code](https://github.com/Arlene036/LLM4FairRec/tree/7ed37f0c4167f4feeaca78ddf63f07b658e92969/dataset/movielens_1M) includes a top-10 sample. Availability of the exact test lists remains unresolved.
* [UserSimCRS, p. 11, 2](https://arxiv.org/pdf/2512.04588v3#page=11) reports judged relevance over 100 synthetic dialogues per system and simulator. Intake separated this from direct offline retrieval metrics.

Inspect [reader inputs and decisions](data/pilot-inventory/) and the [per-work report](reports/pilot-inventory.json). Replay with `python3 scripts/www_whole_score.py data/blocks.json data/pilot-inventory --output inventory-check.json`. The replay compares frozen readings. It needs no source PDFs and cannot find panels that every reader missed.

## Second search for the original 50 works

This supplementary check preserves every target and all initial decisions, including failures. See the [access report](reports/access.json) and [source records](data/source-followup/). We recovered two DOI-bearing PDFs after the initial round. Together with the original 10 pinned arXiv editions and five DOI-bearing conference copies, they bring coverage under this rule to 17/50. That is 10/10 arXiv works and 7/40 proceedings records. Another 17 have only linked preprints and 16 lack a checked source. A printed DOI identifies the publication but does not guarantee byte identity with the original extraction file.

* **W017, ARROW.** The [first author](https://yunwooseong.github.io/) linked a [five-page manuscript](https://drive.google.com/file/d/1w_3K_XB5Mp21gHbz7cys-RciBIzRzI5j/view?usp=drive_link) bearing DOI 10.1145/3773966.3779396. Two separate Terra agents saw all pages, one as images and one as plain text. Both selected Table 2 on physical page 4 and recovered all 54 values. This fixes 216 within-block pair outcomes across six metric and dataset combinations. We stripped citation suffixes and mapped Arrow to ARROW and CoLLM (MF) to the paper's CoLLM entry. This study-specific mapping does not resolve family identity in other sources. The readers disagreed about Figures 3 and 4. A visual check found a reference score but no exact pair of printed scores for the parameter sweep and no numeric bar labels for the variant comparison. Neither contributed scored cells. No NDCG cutoff was inferred.
* **W050, RicciFlowRec.** The [Kent copy](https://kar.kent.ac.uk/112606/1/3705328.3759312.pdf#page=7) supplements the text-only reading. Physical page 7 corresponds to paper page 5 after two front pages. With the graph visible, the coordinator verified the six methods and both recorded metrics in Table 1, including the lower-is-better volatility column. The attribution column has a different applicability rule and is outside this comparison.

Each stratum contributed five sampled works. The access report includes the stratum population divided by five as its weight. Weighting gives 61.5% estimated availability for the original 2,279-work frame, heavily influenced by its 1,229 arXiv works. This calculation concerns access alone. Three of the ten strata still lack any qualifying copy. Neither the new readings nor the weighted fraction establish extraction accuracy.

Offline replay verifies the stored responses and aligns the scores to the release. To check hashes against independently obtained PDFs, name each file by key (for example W017.pdf) and run `python3 scripts/www_access.py . --pdf-dir /path/to/editions`. Supply all 34 PDFs including the alternate versions. Repeat the directory argument if needed. This optional mode requires Poppler. No PDFs are bundled.

## Candidate policy follow-up

For the ranked corpus, the review added flags to 819 blocks from 42 sources. These come from extraction caveats and a targeted check of a sequential prediction task. They include eight blocks with an inherited split as well as an inherited pool. Together with 144 previously flagged blocks, 963 had at least one reported inference at that stage. The [edition review](STUDY.md#dataset-editions) added 98, bringing the total to 1,061. The total counts blocks once each. Assumptions can remain unflagged. An inferred protocol is a reason to run a sensitivity analysis, independent of whether the numeric scores agree with the source.

The [MovieLens example](examples/movielens.json) is a score-visible follow-up. We checked the headers and numbers for the eight arXiv SASRec rows in an earlier filtered query. This convenience sample cannot estimate extraction accuracy. Four papers explicitly described the evaluation pool for SASRec. The other four observations retain the candidate label with a flag. Applying the same filter to the full query removes seven SASRec scores overall, including three conference observations.

The lookup sample and the whole-paper pilot predate these flags. Replay reverses only the recorded array additions and checks the previous snapshot hash before scoring the original readings. The correction log in `data/holdout/correction.json` indexes blocks from zero. The prospective and protocol-filtered analyses use the updated flags.

## A random check of negative arXiv records

We continued the [original random ordering](scripts/www_next_audit.py) within each arXiv stratum, without a new title filter. After the five initial records per stratum, 552 negatives and 667 extractions remained. We took the next 56 negatives and 12 extractions and masked their status in a separate order. The [plan](data/random-screen/plan.json) predates the readings. Three negative works also appeared in the earlier directed check. We kept these overlaps and used fresh reader sessions. No target was replaced.

All 68 pinned PDF files were available, spanning 1,219 physical pages. [Source hashes](data/random-screen/access.json) identify the exact bytes inspected. A first-page version string was detected in 59. The other nine files were fetched at versioned URLs without a machine-readable version match on the first page. Two isolated agents screened for any eligible panel using the [clarified scope](data/targeted-audit/scope.txt). One used layout-preserving text and selected visual checks, the other plain text. Both used Poppler and could share its errors. They scanned for relevant results and consulted selected passages. This was a work-level screen, not an exhaustive cell audit.

| Original status | Layout reader, eligible / unclear / excluded | Text reader, eligible / unclear / excluded | Same decision | After review, eligible / unclear / excluded |
|---|---:|---:|---:|---:|
| Negative | 1 / 10 / 45 | 5 / 6 / 45 | 43/56 | 1 / 3 / 52 |
| Extracted | 10 / 0 / 2 | 10 / 1 / 1 | 11/12 | 10 / 0 / 2 |

The [first readings](data/random-screen/readings.json) remain separate from [32 follow-ups](data/random-screen/resolutions.json). The coordinator inspected flagged cases, including all controls and every tenth joint exclusion in masked order. The remaining joint exclusions stood at this stage. The coordinator knew the sampling design. The two extracted works outside scope measure answer correctness. They already had library records outside the ranking. The control stratum therefore cannot serve as a set of known true positives.

* **Missed comparison.** [X56, Figure 1](https://arxiv.org/pdf/2604.12099v1#page=5) prints precision at 20 and recall at 1,000 for eight retrieval methods on all 50 TREC-COVID queries. The original extraction rejected graphical evidence. A subsequent visual transcription matched the coordinator on all 16 labels. The chart uses only the highest relevance grade. The separate topic study on a 15-query subset is outside scope.
* **Shared reader error.** Both readers accepted [X42](https://arxiv.org/pdf/2601.19121v3#page=5). Its Baselines paragraph defines Single Population as removing agent specialization. The same component ablations recur on page 6.
* **Unresolved scope.** [X06](https://arxiv.org/pdf/2601.00912v1#page=8) measures product visibility. Access to the labeled evaluation subsets in [X07](https://arxiv.org/pdf/2603.07050v1#page=10) is unclear. [X63](https://arxiv.org/pdf/2602.01686v1#page=6) has a [public bibliographic lookup benchmark](https://doi.org/10.5281/zenodo.17688073) but its perfect-match outcome also requires correct metadata. None of these cases supplied additional ranking evidence.

The initial finding of one definite miss and three unresolved cases gives a sample sensitivity range of 1/56 to 4/56 if the other decisions stand. Assuming a uniform draw without replacement and correct classification of every resolved case, treating all four as misses yields a one-sided 95% upper limit of 83 affected works among 552. [Replay](scripts/www_random_screen.py) inverts the hypergeometric lower tail. The calculation does not account for shared reader errors. It cannot establish recall of pairs or describe other venues.

The [repair record](data/random-screen/repair.json) preserves both readings of the printed labels and the original negative work record. The current graph includes the correction. To reconstruct sampling and historical scoring, replay reverses only this addition and checks the earlier SHA-256 digests. Run `python scripts/www_random_screen.py data` from the archive root for the [report](reports/random-screen.json). Optionally add `--pdf-dir DIRECTORY` containing X01.pdf through X68.pdf to check the source bytes.

### Could both readers have missed the same comparison?

One agent rechecked all 36 joint exclusions without a previous follow-up. The agent knew the selection and aggregate results. Prior item rationales and existing extractions were withheld until decisions were recorded. The [ledger](data/random-screen/followup.json) contains the protocol, input hashes, page locations and reasons. PDFium supplied text for all 673 pages. The agent screened that text and inspected at least one rendered page per work. This targeted check cannot rule out shared interpretation errors.

The agent upheld 35 exclusions. In 25 works the measured outcome concerned a different task, six lacked a qualifying comparison and four used restricted data. [SchemaRAG, Table 12](https://arxiv.org/pdf/2607.00008v1#page=14) reports retrieval of schema fields at five cutoffs. The adjacent figure names Nursing, but the table and discussion leave the evaluation set unspecified. The [data section](https://arxiv.org/pdf/2607.00008v1#page=4) and [ethics statement](https://arxiv.org/pdf/2607.00008v1#page=7) describe proprietary nursing records and an internal evaluation on a subset of Amazon products. We left both task scope and access to the evaluation data unresolved. No additional scores entered the graph.

The original 56 negatives now have **one confirmed miss, four unresolved cases and 51 exclusions**. Counting all four unresolved cases as misses raises the sensitivity range to 1–5 of 56. Under the same assumptions, the one-sided 95% upper limit becomes 96 of 552. This limit describes the original negative records before the chart repair. It excludes other strata and does not measure pair recall. The first-pass decisions and scores remain in the report.

**Physical pages.** The original access log counted 1,222 form-feed-delimited text fragments. Extra separators on page 15 of X14 and page 1 of X59 explain the difference. Use physical pages [19](https://arxiv.org/pdf/2603.22528v1#page=19) and [20](https://arxiv.org/pdf/2603.22528v1#page=20) for Tables 3 and 4 of X14 and [7](https://arxiv.org/pdf/2603.08655v1#page=7) for Table 1 of X59. Original reader locations are preserved for provenance.

For an optional local check with `pypdfium2==5.13.0` (PDFium 153.0.7999.0), add `--pdf-dir DIRECTORY --verify-physical` to the command above. It checks the hashes and physical lengths of all 68 PDFs, then compares each additional decision’s cited page text and ordered full-document text digests. Text is UTF-8 with CRLF normalized to LF. The document digest hashes the concatenated lowercase hexadecimal page digests. Other engine builds may extract different text. Offline replay needs neither the PDFs nor this package.

## Do extracted controls reach the graph?

The [source-level reconciliation](reports/retrieval.json) joins the screened work to the graph by the exact paper identifier. A hit means at least one ranked block from that source. This test cannot establish that the specific panel, every model or the right column made it through. The initial five arXiv controls (W) used whole-paper inventories. The twelve later controls (X) used a masked eligibility screen. The two designs are reported separately.

| Extracted stratum | Screened | Eligible in screen | Ranked before | Ranked after |
|---|---:|---:|---:|---:|
| Initial arXiv sample | 5 | 3 | 2 | 2 |
| Masked extension | 12 | 10 | 6 | 7 |

The extension identified one definite routing error. RoutIR (X62) Table 2 reported ad-hoc retrieval under a cross-lingual task label. A search of the remaining task vocabulary then found another missing column in NeuCLIRTech Table 1, outside the draw. We admitted the two explicit ad-hoc labels, kept first-stage retrieval separate from re-ranking and distinguished document translation (BM25-DT) from query translation (BM25-QT). Chinese and English refer to the original query. The two Fusion values lack individual method identities and stay outside the graph.

The [correction record](data/retrieval-audit/repair.json) preserves printed row labels, scores, method IDs and PDF hashes. Replay checks all 48 retained scores and reverses the correction to recover the prior graph hash before scoring earlier studies. To check all 50 printed nDCG values against local source copies, install Poppler and put 2601.10644v1.pdf and 2602.05334v1.pdf in one folder. The optional command checks PDF hashes, headers and fixed line and column addresses. Changes in text layout can cause a failed address check.

```sh
python3 scripts/www_retrieval.py data/blocks.json data --pdf-dir /path/to/pdfs --output retrieval-check.json
```

Four broadly eligible controls remain outside the finite ranking taxonomy. W034 ranks answer entities for knowledge-graph QA. X25 measures document recall across multi-step RAG runs. X45 measures image-to-text retrieval under contamination. X49 classifies query–product relevance. Each needs its own comparability decision. Treating every unranked work as a missed extraction would conflate these choices with omissions. The figures describe an agent screen of small samples, with no independent human recall estimate.

## Which scores survive filtering?

[Pairwise](prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=DeepFM&right=DCNv2) can restrict evidence to blocks retaining the best stored score or all stored scores. These post hoc checks start with blocks where at least two methods survive. They cannot detect a missing table, a lost block, a swapped score or a method that was never stored. We count each finite numeric row in the library, including unnamed variants, explicitly excluded rows and duplicates. The best value follows the metric direction and survives if any retained row ties it. Filtering can be appropriate, so these counts do not estimate the error rate.

Of 136,198 stored scores in 15,582 ranked blocks, 127,081 reach the graph. Filtering removes at least one row in 2,574 blocks across 196 works. The best score disappears in 846 blocks across 109 works. Another 65 blocks lose a tied row but retain the best value. See the [design](data/row-retention/design.md) and [results](reports/retention.json).

Each work casts one vote by majority. We require at least five works per pair and domain after filtering. The disagreement columns use **the same pairs** on both sides of each filter. A disagreement requires wins for each method in different works. A reversal requires opposite strict majorities before and after filtering.

| Domain | Required scores | Supported pairs | Pairs losing support | Disagreement before | After | Reversals |
|---|---|---:|---:|---:|---:|---:|
| Recommendation | Best | 334 | 8 | 194 | 191 | 0 |
| Search | Best | 26 | 0 | 16 | 16 | 0 |
| Recommendation | All | 306 | 36 | 177 | 173 | 1 |
| Search | All | 19 | 7 | 12 | 12 | 0 |

DeepFM has five work wins, six losses and one tie against DCNv2. Requiring every stored score leaves five wins, three losses and one tie. Each of the three removed works favors DCNv2 in all six of its blocks. See [first study](https://arxiv.org/pdf/2601.10067v1#page=7), [second study](https://arxiv.org/pdf/2607.17473v1#page=7) and [proceedings record](https://doi.org/10.1145/3805712.3809740). Filtering changes the sample of works. It establishes neither a correction to an individual score nor an advantage on a new dataset.

The [offline calculation](scripts/www_row_retention.py) reads numeric rows from the packaged library without executing JavaScript and matches retained values and labels with multiplicity. It checks every work-level outcome against the comparisons table. Run `make reproduce` to compare with the browser-based audit and write `rerun/retention-blocks.csv` with experiment IDs.

### What reviewers found on the page

The [inspection log](reports/inspection.csv) records the original findings before corrections from a separate screen of 120 source pages. It covers the 40 initial alerts and 12 abstentions. Ten alerts fall below threshold after counting filtered annotations. Of the 52 reviewed signals, agents attributed 14 primarily to layout, 14 to excluded or repeated measurements and six to filtering. Fifteen suggest possible gaps and three remain uncertain. Categories describe the main explanation for inspection. Several problems can coexist. This selected group does not measure overall recall.

* In [QARM V2, Table 1](https://arxiv.org/pdf/2602.08559v1#page=6), SIM-hard (67.15) and SIM-soft (69.57) straddle DIN (67.69). The first extraction assigned both rows to SIM, suppressing the comparison. The corrected graph separates them.
* In [Table 3 of the TalkPlay study](https://arxiv.org/pdf/2607.24846v1#page=3), the initial graph stopped at nDCG 0.2165. It now includes the fusion pipeline with LightGBM at 0.2208. Its ID is specific to the study.
* In [PosIR, Table 3](https://arxiv.org/pdf/2601.08363v2#page=11), ten multilingual scores repeat values already recorded from Table 2. Counting them twice would duplicate evidence.

This was a targeted agent review with the graph visible. Three agents requested as Terra reviewed 34 cases. The coordinator reviewed the rest, checked ambiguous cases and revised the notes. These observations are separate from the blind audit. No votes change automatically. Linked SIGIR preprints can differ from the conference edition.

The [screen design](data/row-retention/screen-plan.md) uses decimal counts on adjacent printed lines. Offline replay reconstructs the alerts from [occurrence counts](data/row-retention/regions.json) indexed by the sorted score vocabulary, with −1 pooling unrelated values. The [review records](data/row-retention/review.json) contain hashes and 1-based Poppler line references. Recheck all 52 referenced PDFs using `python3 scripts/www_review_signals.py . review.csv --pdf-dir PDFS` with the exact copies named by key, such as H084.pdf. The check verifies PDF bytes and the selected lines after whitespace normalization with Poppler 26.04.0. It cannot certify the interpretation of a note.

### Configuration repairs after inspection

We revisited **all 15 possible gaps** in the inspection log. Keeping the study-specific names for unnamed baselines, distinguishing model variants and separating experimental conditions changed the graph for these tables from 103 blocks with 383 scores to 110 blocks with 747 scores. The articles reported these values all along. These counts describe the selected cases. They cannot estimate how often the full graph omits methods.

* [Table 14 in the Col-Bandit study](https://arxiv.org/pdf/2602.02827v2#page=22) compares two coverage budgets. Each metric has a full reference at 100%. Using it in each budget adds three repeated references, leaving **744 distinct addressed cells**. The second use of each cell carries a flag.
* [The LongMemEval-S grid](https://arxiv.org/pdf/2605.29630v1#page=19) reports overall session hits alongside two subgroups. The three HR@1 columns are separate blocks. They still share a work and can share observations. Select one population when comparing protocols.
* H018 links a SIGIR extraction to [a preprint](https://arxiv.org/pdf/2604.27306v1#page=7). Its 36 addresses refer to the preprint. The other 14 cases point to versioned arXiv sources. These agent checks followed inspection with the answers visible. They do not contribute additional blinded reads or establish human agreement.

The [cell register](reports/configuration-cells.csv) links the corrected rows to the tables. The [change record](data/row-retention/configurations.json) preserves the previous graph slices, previous experiment IDs and the current IDs. The replay verifies both graph hashes, matches the original probe labels, methods and scores and reconstructs the original alert counts. The three unresolved assessments in the log remain open. No automatic alert promotes a row.

For a separate PDF check, place the 15 exact editions in a local directory named by inspection key, e.g. `PDFS/H084.pdf`. Run `python3 scripts/www_configurations.py . cells.csv --pdf-dir PDFS`. Poppler 26.04.0 must reproduce the line and character offsets. The checker uses each score's full printed token and verifies the PDF hash. Header interpretation remains an agent judgment.

## Can a reader recover a column starting from a paper?

The source-first audit uses a fixed hash draw of eight ranked works in each single-domain arXiv 2026 stratum and four negative controls. Previous audit lists were excluded by recorded IDs. Some unrecorded prior exposure remains possible. See `data/source-first/design.md` and `plan.json` for the selection rule, sampled IDs, editions and frame sizes. The draw applies to this snapshot. No reweighting to the population is intended.

Two isolated agent sessions (requested GPT-6.1 Terra, low effort) read rendered pages and layout text respectively, with graph and stratum hidden. Both use the same model family. Their decisions can share errors and the actual backend and token counts are unavailable. The adjudicator checked the selected source columns, used the image reader's transcription as a starting point, corrected labels, checked numeric addresses and locked the reference before matching graph methods with values masked. Hashes detect changes to the records. They do not prove chronology. The edition checked may differ from the original extraction edition.

* `layout.jsonl` and `pixels.jsonl` preserve both reader decisions, including abstentions. `reference.json` records adjudication. The locked `sources.json` preserves PDF digests and original text fragment counts under `pages`. Use `physical-pages.json` for the physical counts verified with `pdfinfo`. Only S19 differs. Embedded form-feed characters split its 20 pages into 42 fragments. The selected Table 1 precedes the first spurious boundary and remains on page 9. The verifier requests each selected physical page separately with Poppler 26.04.0. Lines and Unicode character positions start at one. To verify the cells locally, fetch the exact URLs in the plan as S01.pdf through S20.pdf and run `python3 scripts/www_source_first.py data --pdf-dir PATH --output verified.json`. PDFs are omitted.
* `alignment.json` indexes method IDs in reference row order. Nulls represent unresolved or missing identities. Rows explicitly outside a selected backbone are excluded. The initial evaluation uses the original five exported tables. A tie requires equal printed scores. Method coverage counts matched labels. Conditional agreement checks exact values among matches. Outcome recall includes every unordered reference pair, even in unmatched panels. Precision uses emitted within-slice pairs. Individual rows need not be reusable model identities.
* `reports/source-first.json` gives counts and 95% percentile intervals from 2,000 within-stratum work resamples. Micro rates pool pairs or cells. Macro rates average over works with nonzero denominators. A missed column contributes zero recall. The four controls are diagnostic. `matchedOnly` excludes ambiguous panels. These estimates concern one column per selected paper and cannot establish table discovery or corpus-wide accuracy.
* The initial reference included FO and TPSC in S11 and AgentRec in S17. A post-match check identified module-only rows (S11, pp. 3, 6–8) and a different test sample for AgentRec (S17, Appendix F, p. 19). The shared 1,000-candidate policy is distinct from the 1,000-example subsample. `scopeCheck` removes these rows and their pairs from both sides. Retain the original estimates when interpreting this correction.
* `conditions.json` adds experiment-keyed annotations. They recover the indexer in S03 and backbone in S08 from the source extraction setup and document the test-sample exclusion in S17. Pairwise and its CSV expose the settings. `withNotes` measures the effect of this extra metadata on the same inspected rows after the scope check. The remaining gaps include a collapsed method variant in S03 and source-specific systems in S13 and S17. Improved in-sample coverage is exploratory.


### Comparing methods on the same test examples

AgentSelect Table 2 uses 1,000 candidates per query for every method. [Appendix F, p. 19](https://arxiv.org/pdf/2603.03761v2#page=19) specifies a separate restriction for AgentRec. The authors evaluated it on 1,000 sampled instances. Comparing those scores with full-test scores would attribute both method and test-set differences to the methods.

The current graph excludes the 15 AgentRec measurements from this table, removing 270 within-block observations and 18 work-level pairs. The remaining pairs receive their share of the same single work vote. The [correction record](data/source-first/sample-correction.json) retains the excluded values, experiment IDs, source hash and both graph hashes. For the original blind audit only, the replay restores those scores and checks the exact pre-correction digest. This keeps the original measured omissions visible. The same-sample scope and configuration checks remain exploratory.

## Rechecking source locations

[DTL-NS Table 5](https://arxiv.org/pdf/2602.18249v2#page=9) spans twelve graph blocks. A page correction moved all twelve links from the discussion on page 10 to the table on page 9. In RankSteer, the [pointwise rows](https://arxiv.org/pdf/2602.03422v2#page=6) and [other ranking methods](https://arxiv.org/pdf/2602.03422v2#page=15) have separate score links. The FiQA comparison joins [two baselines in the text](https://arxiv.org/pdf/2605.29630v1#page=26) to [a hybrid result](https://arxiv.org/pdf/2605.29630v1#page=28).

Save those three versioned PDFs as `2602.18249v2.pdf`, `2602.03422v2.pdf` and `2605.29630v1.pdf` in one folder. Run `python scripts/check_score_pages.py data --pdf-dir /path/to/folder` with Poppler installed. This optional diagnostic checks file hashes, the number of scores per table and the presence of all 429 reported numbers on the indicated pages. Repeated numbers can yield false matches. The diagnostic gives no independent estimate of model, column or protocol accuracy.

The separate [conference counterpart](https://arxiv.org/pdf/2604.22195v1#page=8) check locates 42 previously addressed cells on physical page 8. Splitting extracted text on form feeds had produced a link to page 17 in an 11-page PDF. The printed readings are unchanged.

## When scores look inconsistent

The default graph preserves published values. **Pairwise → Recall and HR checks** offers two sensitivity views for an affected pair. One keeps only comparisons touching a flagged score. The other drops those comparisons, leaving other methods in the same table untouched. Both endpoints get a flag because the inequality cannot identify which value needs checking. The check runs before metric filtering. The CSV includes the inequalities in `recall_hr_flags` and the selected mode in `recall_hr_filter`. Terra drafts are outside the check.

For example, the stored SGL row in [FHCL Table 2](https://doi.org/10.1145/3805712.3809562) has Recall of 0.5 at 10, 0.0785 at 20 and 0.1383 at 50, with HR of 0.092 at 10 on Yelp. Three inequalities involve four cells. The extraction notes already question the first value. The proceedings PDF has yet to be verified in this audit. We leave all four scores unchanged.

### Conditional checks

With fixed targets, weights and denominators, extending a ranked list cannot reduce Recall or hit rate (HR). When Recall averages fractions of targets found per query, it cannot exceed the mean indicator of at least one hit on the same queries with the same weights. Per-cutoff training, changing denominators or different definitions of HR can break these assumptions. Multi-target NDCG has no such monotonicity requirement.

The screen pairs all distinct cutoffs of the same metric and checks Recall against HR at the same cutoff. It matches work, source, table URL and name, domain, task, both dataset labels, split, candidate policy, preprocessing, backbone, language, training condition and panel setting. It excludes ambiguous blocks, unknown directions, scores outside [0,100] and pairs spanning the boundary between values at most one and values above one. Passing this heuristic does not establish a common unit. The rounding allowance is half the last stored digit per cell using `blocks.json`. Trailing zeros may be lost. Missing protocol fields can match.

| Check | Tests | Flags |
| --- | ---: | ---: |
| Recall decreases | 12,164 | 167 |
| HR decreases | 9,809 | 10 |
| Recall exceeds HR | 872 | 9 |

The [prefix section of the report](reports/metric_consistency.json) covers 378 works. It records 186 flags involving 179 distinct scores in 14 works. Tests share cells, with 146 flags in [LiveGraph Table 3](https://arxiv.org/pdf/2602.17036v5#page=9) alone. Dropping every flagged work removes three of 91 works in the NDCG recommendation study. The dataset minus cutoff gap changes from 11.29 to 11.13 percentage points (88 works, 27,381 rectangles, 95% work bootstrap interval 9.68 to 12.62 points).

### Check the printed scores

A single agent assigned page and decimal-token coordinates after seeing the alerts. The 168 checks in seven cited arXiv versions involve 145 distinct cells across eight tables. Every addressed value matches the printed number. The other 18 checks in seven proceedings papers remain unresolved. These targeted checks test numerical transcription. They do not measure extraction accuracy on a random sample or verify the protocols. In [TF-LLMER Table 1](https://arxiv.org/pdf/2604.20490v1#page=7), for example, the small decrease occurs only for the GRU4Rec backbone on Sports.

For optional source verification, download the seven versioned PDFs listed in [addresses.json](data/prefix-sources/addresses.json). Save each as its versioned arXiv ID followed by `.pdf`. With Poppler installed, run `python scripts/www_metric_sources.py data/prefix-sources/addresses.json /path/to/pdfs`. It checks each file hash and reads the one-based decimal positions on the physical pages. The offline replay uses the saved [observations](data/prefix-sources/observations.json).
