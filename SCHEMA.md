# Data dictionary

Both formats contain equivalent records in the same order. JSONL has one object per line. Parquet uses nested lists for labels, versions and provenance. All text is UTF-8. Missing coordinates and provenance use null. An empty string for language, backbone or training condition can mean unreported or inapplicable. Unknown protocol descriptions such as `Not reported` remain distinct from an explicitly identified protocol.

| Table | Primary key | Contents |
|---|---|---|
| works | work_id | Linked work, display title, ranked domains and list of versions |
| models | model_id | Canonical name, observed labels, family, origin status and verified URL where available |
| experiments | experiment_id | One result block, work, source, table, task, dataset, metric, direction and conditions |
| results | experiment_id + model_id | Eligible score, printed method label and optional row, column and address |
| comparisons | work_id + domain + left_id + right_id | Counts, fractional outcome and model-fit weight |

## Identity and joins

Join `comparisons.left_id` and `right_id` to `models.model_id`. To inspect both scores, restrict `experiments` to the same `work_id` and `domain`, then join two copies of `results` on the same `experiment_id` for the two model IDs. Recompute the work outcome if filtering by task or protocol.

The bundled Pairwise CSV uses the same `source_id`, `work_id` and `experiment_id` as the experiments table. The first is a publication identifier, which can include a DOI or arXiv ID. The optional Terra preview has no rows in these analytical tables and leaves the experiment key blank.

The **Direct evidence** rows show the available checks and protocol gaps. The CSV keeps these fields for every comparison.

| Field | Interpretation |
|---|---|
| `source_version`, `version_basis` | arXiv version on the linked table URL and its origin. A manifest link can point to a later edition than the one extracted. Blank values mean there is no version on the link. |
| `pair_check` | `scores_match` or `scores_differ` compares both scores to an addressed copy. See `checked_pdf` and `check_method`. A `probe_` value refers to the first reading, a `preprint_` value to a linked preprint. `not_recorded` means no pair-level check is linked in this view. `terra_needs_review` identifies preview evidence. |
| `underspecified_fields` | Empty, unspecified, unreported or paper-defined candidate, split or preprocessing labels. |
| `inferred_fields` | Tagged assumptions, including `datasetEdition`. These last two fields use a vertical bar between entries. CSV `candidates` and `split` correspond to `protocol` and `evalProtocol` in the JSON flags. |
| `stored_scores`, `ranked_scores` | Numeric occurrences before and after the graph filters in this block. Identical repetitions can collapse. |
| `best_stored_score`, `best_ranked_score` | Best numeric value according to the metric direction, across all stored or all ranked rows in this block, including methods outside the displayed pair. |
| `best_score_retained` | True when any ranked row matches the best stored value, even if a tied row was dropped. |

These indicators describe the selected evidence. A value match does not establish that the models, protocol or extraction coverage are correct.

- **works** uses the linked index key. Each member of `versions` contains `id`, title, venue, year, status, URL, optional library ID and pending-version or partial-review flags. Common prefixes include `doi:` and `arxiv:`. Empty domains indicate that the work contributes no eligible block.
- **models** hashes the exact canonical name. Aliases preserve their spelling in `labels`. An unverified origin has status `pending`. Family information can be incomplete.
- **experiments** hashes the source ID, table label, PDF page, domain, task, dataset, metric, direction, preprocessing, split, candidate policy, language, backbone, training condition and occurrence number for repeated keys. Model and experiment hashes use the first 24 hexadecimal characters of SHA-256 over a compact UTF-8 JSON array, prefixed with `m_` or `e_`. Numeric corrections preserve IDs. A corrected identity or protocol can change its ID.
- The [dataset correction log](data/editions/metric-labels.json) maps six original experiment IDs to their replacements. For example, the frozen lookup H031 uses the original GenCI ID. Join the sample to the current table on `probe_key` or map `previousId` to `currentId` before using experiment IDs. The source, metric, models and scores are unchanged.
- **publication_id** is the representative publication used by the browser for the work. **source_id** identifies the version containing this block. **source_url**, **source_table** and **pdf_page** locate it. PDF pages start at one. **source_version** and **version_basis** distinguish manifest-derived links from pinned extractions and explicit PDF checks. **pdf_sha256** is available for some inspected sources.
- **audit_key** points to a specific sampled table, **audit_state** records whether that target was assessed, and **audit_pdf_sha256** identifies the matching copy read in this audit. Alternate editions never supply this hash. Assessment is at the level of a table, and it may reveal disagreements. Whole-paper inventory checks are reported separately in [the source audit](QUALITY.md).
- **status** records source curation state, and **extractor** records a resolved extraction model if available. **reported_dataset**, **reported_task** and **reported_metric** are pre-normalization labels. **inferred_fields** lists automatically supplied dimensions and known assumptions in extraction notes. Here `protocol` refers to `candidates` and `evalProtocol` to `split`. The new `datasetEdition` flag marks a year inferred from a reference or a linked edition in the [Amazon audit](data/editions/amazon.json). An empty list means no inference was flagged. It does not certify the protocol. The full-catalog tag describes the item pool. Generative methods may use constrained decoding while other methods score each item. **experiment_origins** lists recorded links to confirmed shared runs. An empty list leaves independence unknown.
- **results** stores the central value on the published scale and an original label. Optional source coordinates include a raw heading path or an address. Retain the difference between percentages and fractions. Compare only scores within a block.
- **comparisons** orders methods lexicographically by canonical name. `left_point = (left_wins + 0.5 * ties) / blocks`. Higher and lower directions are evaluated in the block. Each distinct pair has `weight = 1 / number_of_pairs` within its work and domain. A majority outcome compares left wins to right wins. The study also analyzes the unrounded fractional point.

### Evaluation population

`experiments.population_flag` is nullable. `candidate_users` marks different groups at fixed size,
`denoised_users` marks method-specific profile changes and `covered_queries` marks queries selected
by a retriever's own temporal coverage. Null means no recorded flag. A common population may still
be unverified. In Pairwise CSV the equivalent null is empty and `population_filter` records `all`,
`unflagged` or `flagged`. Flagging preserves experiment IDs, printed values and default votes.
See [Who enters the evaluation?](STUDY.md#who-enters-the-evaluation) for the filtered replay.

## Reported labels and checkpoints

Method names alone do not identify a model checkpoint. For example, [Table 2 on page 9](https://arxiv.org/pdf/2604.16576v1#page=9) expands Qwen3 and GTE into Qwen3-Embedding-8B and gte-Qwen2-7B-instruct. Conversely, another study calls [gte-base](https://arxiv.org/pdf/2604.06163v2#page=14) GTE. Use the source and its setup section to resolve ambiguous short names. These examples were inspected after the audit sample was drawn.

## Other files

`data/blocks.json` is the ordered browser evidence projection used as analysis input. Its `work` matches `publication_id`, `source` matches `source_id`, and `rows` contains canonical names and values. `data/dates.jsonl` contains submission and update timestamps where available. Each `authorOverlaps` list contains the sorted, unique IDs of other dated sources sharing at least one author name after case folding and whitespace normalization. An empty list means no match among the included sources. A null means the author list was unavailable. Links are symmetric and direct. Two papers that both link to a third need not share a name with each other. Use connected components only where an analysis explicitly groups related works. These links support exclusion tests, not author counts or identity resolution. `reports/` contains the reference outputs. `SHA256SUMS` covers the files in the download except the checksum list itself.

### Publication history and work identity

For date-based replay join `experiments.publication_id` to `"arxiv:" + dates.arxivId`, keeping only records with `publication_id == source_id`. Keep the linked `work_id` for joining work summaries. These keys differ for six representatives in this release. For example, four experiments have `publication_id = source_id = arxiv:2604.05766` and `work_id = doi:10.1145/3805712.3809901`. Matching dates by the linked DOI instead drops this paper and produces only 117 of the 118 later works under the v1-link filter. All 1,743 blocks in those 118 works have manifest-derived version labels. No extraction PDF hashes are available for this cohort. Separate later cell checks can corroborate some values.

### Pair-level source checks

In `experiments`, an optional `probe_key` links to one pair in [the lookup sample](data/holdout/sample.json). Match both method names, in either order. The optional `probe_locator` supplies additional panel context for the second reading. The URL in `probe_source_url` includes the checked page, and `probe_pdf_sha256` hashes that PDF. These can refer to an alternate edition. The primary source URL is unchanged. The demo displays the check and CSV fields only for the target pair. A check does not confer reviewed status on a block or paper.

The Pairwise CSV adds `probe_first`, `probe_repeat` and `probe_pdf_sha256`. A reading can be `exact` (both numbers and direction agree), `unresolved`, `sameWinner` (values or direction differ but the outcome agrees) or `differentWinner`. A blank repeat means the pair was read once. A nonempty `probe_locator` indicates extra panel context supplied for the repeat. Later agreement does not replace the first reading. See [the full report](reports/checks.json).

## Finding a checked value in a PDF

The demo shows a cell check only when both displayed methods have observations in this experiment. In the Pairwise CSV, `cell_check` is `scores_match` or `scores_differ` and covers only these two values. Empty fields mean no such assessment. `checked_pdf` and `checked_pdf_sha256` identify the inspected copy. Keep `source_url` as the original source. Neither the extraction protocol nor other tables are certified by a cell match.

| CSV check_method | Evidence |
|---|---|
| pdf_coordinates | The source address fields `left_line`, `left_token`, `right_line` and `right_token` follow the displayed method order. See below. |
| blind | Two agent readings of ARROW Table 2 on page 4 with the original extraction hidden. |
| visible | An agent inspected RicciFlowRec Table 1 with the graph visible. Physical page 7 of the repository copy corresponds to page 5 of the paper. |

The latter two checks link to [the second source search](QUALITY.md#second-search-for-the-original-50-works). Line and token fields are blank for these visual and table-level checks. Alternate preprint comparisons remain separate.

For results mapped in the [header check](STUDY.md#checking-the-headings-in-every-arxiv-work), join to `experiments` by `experiment_id`. Fetch the versioned `source_url` and compare the PDF with `results.header_pdf_sha256`. This digest records the copy used in the follow-up audit. The original extraction provenance is unchanged.

Use Poppler 26.04.0 and set `p` to `pdf_page`. Run `pdftotext -layout -f "$p" -l "$p" file.pdf -`. Embedded form feeds can shift the page index in a full-document text dump. In that page choose line `header_line`, counting blank lines, then decimal token `header_token` using the pattern in `scripts/www_headercheck.py`. All three indices start at one. Tokens include printed standard deviations. The boolean `header_agrees` measures equality with the graph value at that address. All four fields are null outside the check. The original `source_address` may use a different convention.

## Scores from multiple pages

For a score with `results.score_url` and `results.score_table`, follow this link to the page and table or section for that individual result. Otherwise use `experiments.source_url` and `experiments.source_table` as the block reference. Missing score links do not establish that all scores came from a single page. Pairwise CSV adds `left_score_url`, `left_score_table` and the corresponding right-hand columns when any selected result has a separate locator.

A location repair need not change an experiment's identifier. The [Table 5 correction](data/source-first/location-correction.json) preserves the original identifiers for DTL-NS and records both graph digests. Always read the current `pdf_page` from the experiment.

## Comparing editions

For the [conference follow-up](STUDY.md#do-a-papers-versions-give-the-same-answer), `results.preprint_url` includes the preprint version and page. Use that page with `preprint_table`, `preprint_pdf_sha256`, `preprint_line` and `preprint_token` under the same numbering convention. The table number can differ from the proceedings record. `preprint_agrees` compares `preprint_value` to `value` on their printed scales. Null means the cell was outside this check. The preprint is a second observation of a related edition. It contributes no extra vote and cannot certify a publisher copy.

When both cells were mapped, the Pairwise CSV adds `preprint_left` and `preprint_right` in the displayed order, the preprint URL, table and winner (including ties), and `preprint_comparison`. The latter is `same_values`, `values_differ` for the same outcome with changed values, or `outcome_differs`. Empty fields indicate an unavailable comparison. The browser shows any pair with both cells mapped. The study counts only pairs in complete matched rectangles.

The [revision history](data/counterparts/edition-history.json) supplements one discordant record. Each version records a SHA-256 digest, a page URL, the main table, the first data line, a setup locator and row vectors. [The reader](scripts/www_edition_history.py) fixes the physical method order and twelve column labels. Within each of Baby, Sports and Clothing the columns are Recall@10, Recall@20, NDCG@10 and NDCG@20. The v2 ablation stores the two matched backbone rows from Table 4. For queries involving the MLLMRec row, the demo adds `edition_v2_*` and `edition_v3_*` only when a revision is available. The suffixes are `url`, `table`, `model` (the MLLMRec backbone), `left`, `right` and `winner`. An absent pair has blank fields. These columns describe a follow-up check. The graph and the original `preprint_*` study population stay fixed.

## Follow-up coordinates

Join [configuration-cells.csv](reports/configuration-cells.csv) to results on `experiment_id` and `model_id`. It covers a targeted inspection of 15 tables. Read `score` as a string to retain printed precision. The `page`, `line` and `character` fields start at 1. Lines and character positions use `pdftotext -layout` on that page alone. A leading apostrophe protects spreadsheet formula characters in `printed_label`. Use the original results table for literal labels.

The source of the address is `pdf` with digest `sha256`. Here `version_basis=same` means a versioned arXiv source matching the corpus edition, and `preprint` denotes a linked version of a proceedings paper. The first occurrence of a printed cell has `shared_reference=False`. A later use in a second configuration has `True`. Count distinct cells using the digest and all three address fields. These addresses document a post hoc agent check and confer no separate eligibility status.

## Post hoc variant study

[Source readings](data/variant-sources.csv) cover the six grids in the [study guide](STUDY.md). The source key is the first four characters of `grid` in the holdout sample. The suffix distinguishes tables. The scores are transcribed in their printed units. The frozen experiment IDs are in `experiment`. Match `label` to the stored result in that block. The locator combines the SHA-256 digest, PDF page fragment, one-based Poppler layout line and one-based numeric token within that line. In H014 count only leading-dot four-place fractions and in H032 and H039 count decimals with at least two fractional digits. The H014 edition is a related preprint.

[Resolved cells](reports/variant-cells.csv) preserve the stored label and model, including empty and ambiguous names. `retained=1` identifies ranked cells. H032 uses its own Table 2 ID for each encoder and variant, expanding “Emb. Adapter” to “Embedding Adapter”. The three RecPFN semantic variants and six FRESCO Qwen configurations have study-only `local:` IDs. FRESCO uses DEK only and MAIR uses the Avg column only. All selected metrics are higher-is-better. Equal printed scores count as ties.

The [summary](reports/variants.json) reports every best-scoring method before and after the supplement. `higherBest` counts strict increases, excluding additions tied with an existing leader. `distinctAddedPairs` counts unordered ID pairs once over the selected grids. No record in this study changes the five primary tables.

## Repeated measurements in the same table

The optional `experiments.panel_axis` and `panel_value` fields are short annotations from the extraction setup. They also appear in the Pairwise CSV. For example, the axis may be “Backbone” and the value “LLaMA-2-13B”. The experiment ID still uses the original key and occurrence number, so existing links continue to work. Group by **both** fields in addition to the prior protocol fields. A null value means this follow-up did not assign a setting. It does not imply a common protocol.

The first set of annotations targets within-table collisions. Start with the experiment key before the occurrence number. Within each group, check whether any model pair appears twice. Assign compact labels to distinguish the recorded settings in those groups. Retain all measured rows and their original identifiers. The labels were derived from the extraction records, with a source spot check in [MusicRec Table VI](https://arxiv.org/pdf/2606.00125v2#page=8). Other labels have no implied independent verification. Source-specific meanings may differ even for identical strings.

[The audit](reports/panel-audit.json) counts a repeated pair once per original group. A change includes a tie versus a strict outcome. A reversal requires a strict win in each direction. These are counts of contrasts across settings, without any claim that a method was mismeasured. The extra labels extend the matched NDCG analysis in a separate sensitivity run. The original study excludes nonunique coordinates and keeps its original denominators. The source-first evaluation records coverage before supplements, with the two targeted configuration follow-ups tabulated separately.

A second pass adds labels across tables, including the search agent, test population and first-stage retriever. The new labels are selected post hoc. They apply to the setting of a block, which may contain fixed baselines alongside the varying methods. Use the same axis and value together when filtering. The [worked examples](STUDY.md#when-does-the-winner-depend-on-the-table-setting) link to both settings. In the panel audit, `labeled` counts blocks in within-table collisions only. The sum of `settings` counts all labeled blocks.

## External NDCG readings

In [transfer.json](data/transfer.json) each of the PDF and HTML groups has a candidate list and a sample ordered by the SHA-256 of a fixed prefix concatenated with the candidate ID. The prefixes and draw sizes are in [www_transfer.py](scripts/www_transfer.py). Each observation records an arXiv version, URL, source SHA-256, title and available DOI. An exclusion has a reason and no scores. A correction retains the original data for replay of the first estimate. Each method row contains four printed numbers in dataset-major order at cutoffs 10 and 20. Use within-column order only. Values may be proportions or percentage points. Dataset or method strings here are local to the source.

For PDF, page is one-based. The layout fragment counts sections separated by form feeds in Poppler layout text, also one-based. The digest of that fragment disambiguates embedded form feeds. Addresses are zero-based line and decimal offsets within the fragment. For HTML, H2.0 denotes table 2 and its first grid. The header, rows and columns are zero-based after expanding spans. The support anchor links the setting or metric definition to the source. The extraction method used the repository's table parser. This does not detect errors shared with that parser.

## English edition

The public IDs of 31 experiments predate the translated labels. The mapping in
`scripts/arena_tables.py` retains those IDs when replaying the graph. Use the published
IDs as join keys. Explanatory model notes are separate from aliases. The browser stores
unranked experiments in `prototype/dist/library-extra.js` at their original paper and row
positions. The main graph and the five dataset tables exclude these rows.
