# Score-masked alignment

The order of labels and columns in alignment.json follows reference.json, with one recorded graph experiment per matched column. Match source-local row labels within a column. Require distinct model IDs. Score printed values directly on their printed scale without tuning rescaling or swapping columns. Use the sign of the difference, including exact ties. A matched row tests preservation of the source distinction within this experiment. It does not certify canonical model identity across papers.

- G01, G05 and G06 use literal printed labels. Autoencoder in G05 cites [19] on p.3, the AutoRec paper.
- G04 encodes the two casing fields in parentheses. BM25-RM3 has one setting. The uncased BERT row uses SPLADE-v2 hyperparameters per p.8. The global model alias merits a separate check.
- G07 joins the backbone and sequence columns. G08 joins first stage and reranker, preserving relevance versus nugget qrels. LSR means MILCO for NeuCLIR and SPLADEv3 for RAG (p.4).
- G09 selects the panel containing MT5, excluding the MT5»DT5 panel. Keep DL-19 (train) as a source coverage check. It includes training topics for baseline RLT methods (p.8) even though the graph calls it a temporal split. Do not interpret it as held-out performance.
- G10 expands dataset names with Amazon. The protocol is in-domain. No competing in-domain panel shares this table number.
- G02 and G03 have no eligible table or graph experiment. Evaluate separately from denominators for numerical recovery.

Inputs are locked to the original graph and these derived JSONL digests. Later corrections need a separate evaluation.

```
cf474a615523d4971b31b12552edc34f2e876ff6f4ed2754f5ba219a23114026  experiments.jsonl
817d9431028a69eb30e9f317218157d0f4a24b8c3f6cfcdc93a2183b74e31a16  results.jsonl
57d9080f91ace733de8e41203d99d02a4fa8dbc941695f00590ce3eda55a5bc6  models.jsonl
```
