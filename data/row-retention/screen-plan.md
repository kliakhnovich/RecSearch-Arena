# Exploratory coverage screen

Design after inspecting known audit failures. Freeze before computing any flag rates. No human labels. Do not select thresholds after observing the rates.

* Group printed lines with at least two decimal tokens, bridging at most one intervening line, including subheaders. Exclude uncertainty terms after ±. Ignore signed + change columns. Count duplicate values with multiplicity, use exact equality of decimal values. Keep lines in original order.
* Select a unique region by maximum number of matching decimal occurrences. Require at least two rows and four matched values. Otherwise abstain. No method, column, task or table interpretation.
* Flag for inspection if at least one third of the region and at least four values are unexplained. A signal can arise from valid exclusions, changes, ablations or another table.
* Report performance on the 17 scored non-regression matrices before corrections, separately on the three regression cases, then on the same samples after correction. Use the existing adjudicated cell score to define missing cells. Include abstentions in sensitivity denominators.
* Treat the separate 120 holdout tables as unlabeled for coverage. Simulate missing halves of cells by masking every second method in each block (deterministic sorted model IDs), plus deleting every second block within each source table (sorted stable experiment IDs). Compare flags on the same page before and after each mask. Keep initial alerts and abstentions separate. No claim about true accuracy on these 120 tables.
* Keep the corpus, known study reports, paper and prior selection fixed.
