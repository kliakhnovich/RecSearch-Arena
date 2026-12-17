# RecSearch-Arena data card

## Purpose and population

The snapshot records quantitative comparisons reported in scientific papers. It supports protocol-specific baseline selection, checks of published claims and studies of evaluation practice. It cannot certify implementation quality or predict deployment performance.

The discovery index includes RecSys 2025 and 2026, SIGIR 2026, WSDM 2026, an arXiv cs.IR collection, recommendation candidates screened by title and abstract across arXiv categories in 2024–2026, and a small seed library. Search terms were developed with conference preprints. arXiv 2026 is partial. A match in the discovery index means a paper was identified for consideration. Counts of works with ranked evidence and table sizes are in [release.json](release.json).

The [external checks](STUDY.md#does-this-also-happen-outside-the-graph) are separate, version-pinned samples for sensitivity analysis. They do not expand the five graph tables. The packet includes the initial readings, exclusions and a provenance correction. A single agent made these decisions with the earlier results known.

## From papers to evidence

1. Link preprint and conference versions through publication identifiers and title checks. Pending version matches stay outside the ranking. Prefer the primary eligible publication and include a secondary experiment only when explicitly marked additional.
2. Parse public research tables with a mix of legacy curation and automated extraction. Preserve printed labels, published units, scores, metric direction and available context. Resolve dataset editions conservatively and keep substantive model variants distinct. Link each retained outcome to a table and page.
3. Keep at least two identified comparable methods in one block. Conflicting scores for one model in the same block exclude that model. A paper with restricted or ambiguous evidence can remain visible in the library. Unknown metadata stays explicit. A version taken from a discovery manifest has weaker provenance than a pinned extraction.
4. Calculate direct pairs within each block. Aggregate outcomes across a work separately by domain. A paper with many metrics and datasets has total model-fit weight one per domain. The website offers additional filters and a separate experimental Terra layer. All research exports exclude this layer.

The analytical tables cover eligible evidence only. The browser library also retains unranked records for discovery. The two serve different denominators. Private notes, raw paper texts, PDFs, author lists, local paths and LLM conversations are outside the download.

## Quality and interpretation

The [source report](reports/source-audit.json) separates structural checks on the full input inventory from checks on the released blocks. The latter can be recomputed offline. The inventory is a frozen aggregate because the extraction workspace is private. A valid link shape alone does not establish that the PDF is currently accessible.

The [sampling plan](data/quality/sample.json) fixes 50 source tables and ten whole works. Three regression cases are identified separately. The [quality report](reports/quality.json) describes the subset assessed and any omissions or unresolved evidence. Machine readers can share failure modes. Agreement between them cannot establish a human ground truth. Scores computed after corrections on the same examples measure remediation, with limited evidence about unseen papers.

Publication bias, selective baselines, copied results, shared implementations and unreported training budgets can all change the aggregate direction. Identical numeric panels flag possible dependence. Check their origins before treating them as shared experiments. Candidate pools, protocols and sparsity differ across tasks. Restrict comparisons to compatible conditions and inspect the support of each estimate. The [statistical report](reports/statistics.json) includes study-level resampling, protocol restrictions and temporal coverage. Very sparse independent test coverage limits any prediction claim.

Users or queries can differ across methods under matching protocol labels.
The graph retains the reported comparisons. For a sensitivity analysis, omit records
with an `experiments.population_flag` before aggregating. The [study](STUDY.md#who-enters-the-evaluation)
links the source tables, explains the limits of this screen and shows a reversal.

## Privacy and maintenance

The resource describes published research findings. It contains no user interaction logs or participant-level outcomes. The temporal evaluation uses direct links between papers that share normalized author names. The dates file omits individual author identifiers. Namesakes can create false matches, spelling differences can hide links, and outside metadata may identify people. Do not use the corpus to infer author identity, intent, misconduct or research quality.

The maintenance period spans the first year after the conference. Kiryl Liakhnovich and Oleg Lashinin will review correction requests monthly, publish quarterly snapshots when changes are available, preserve prior archives and document changes affecting results. See [CONTRIBUTING.md](CONTRIBUTING.md) for the correction protocol.

For audit decisions, coverage limits, denominators, and directions for replay, see [Reading the source audit](QUALITY.md).
