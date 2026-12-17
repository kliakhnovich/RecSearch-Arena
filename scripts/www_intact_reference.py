"""Rebuild the source-first reading from pinned PDFs, without the release data.

Run with a directory of G01.pdf through G10.pdf (Poppler 26.04.0).
One-based lines use pdftotext -layout. Row and column indices refer to
the selected effectiveness panel, excluding ancillary columns.
"""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def grid(page, table, note, datasets, metrics, methods, lines, pattern=r"\d*\.\d+",
         columns=None):
    if columns is None:
        columns = [(ds, metric) for ds in datasets for metric in metrics]
    return dict(page=page, table=table, note=note, columns=columns, methods=methods,
                lines=lines, pattern=pattern)


def splade():
    for backbone in ("BERT", "DistilBERT"):
        yield f"SPLADE {backbone} uncased / Lowering / Uncased Voc. only"
        for pre in ("None", "Lowering"):
            for post in ("None", "Uncased Voc. only", "Cased Reg."):
                yield f"SPLADE {backbone} cased / {pre} / {post}"


GRIDS = {
    "G01": grid(35, 16, "KuaiLive CTR, class-balanced 80/20 (p.34). Earlier tables concern "
                "explanations and tabular prediction outside RecSys/IR. Ignore significance stars.",
                ["KuaiLive"], ["Accuracy", "F1", "AUC"],
                ["RashomonLLM", "Logistic Regression", "Factorization Machine",
                 "Gradient-Boosted Trees", "LightGBM (tuned)", "Wide & Deep",
                 "FT-Transformer", "DeepFM", "DCNv2"], range(3, 12)),
    "G02": "Tables 1–3 evaluate chord recognition, without a retrieval or recommendation task.",
    "G03": "Table 1 describes the manipulated properties in a human trust study. No system scores.",
    "G04": grid(9, 1, "One header. Preserve backbone, case, pre- and post-processing. Omit FLOPS. "
                "Retain the two printed 67.98 values in the final row.",
                [], [], ["BM25-RM3 / Lowering / Uncased Voc. only", *splade()],
                [7, 11, 14, 16, 19, 22, 24, 27, 31, 34, 36, 39, 42, 44, 47],
                pattern=r"\d{2}\.\d{2}",
                columns=[("MSMarco Dev", "MRR@10"), ("MSMarco Dev", "R@1000"),
                         ("DL-2019", "nDCG@10"), ("DL-2019", "R@1000"),
                         ("DL-2020", "nDCG@10"), ("DL-2020", "R@1000")]),
    "G05": grid(3, 2, "Right column. Random 70/10/20 split (p.3). Table 1 is descriptive.",
                ["ML100k", "ML1M", "Yelp"], ["NDCG@20"],
                ["MF", "Autoencoder", "MultVAE", "LIA"], range(6, 10), pattern=r"\.\d{4}"),
    "G06": grid(9, 6, "ShareGPT subset, 46 conversations, 1,718 retrieval probes (pp.5,9). "
                "T1 describes data. T2–5 concern restored context, QA or judged fact recovery. "
                "T6 first directly evaluates ranked retrieval against the correct entry.",
                ["ShareGPT"], ["Recall@5", "Recall@10"],
                ["Hash (non-neural)", "TF-IDF", "MiniLM-L6-v2 (default)", "MPNet-base-v2"],
                range(15, 19)),
    "G07": grid(6, 2, "First results after dataset statistics. One common header. Five-seed means, "
                "ignore deviations and improvements. User split on KuaiRec, other two temporal (p.5).",
                ["KuaiRec", "KuaiRand", "TAAC-2025"], ["AUC"],
                [f"{model} / {seq}" for model in
                 ("DIN", "Transformer", "OneTrans", "HyFormer", "MixFormer")
                 for seq in ("Pos Seq", "Pos Seq + TAPF", "Mix Seq + PB", "Mix Seq + TAPF")],
                [9, 10, 12, 13, 15, 16, 18, 19, 20, 21, 23, 24, 25, 26, 28, 29, 30, 31, 33, 34],
                pattern=r"\.\d{4}(?=±)"),
    "G08": grid(6, 1, "Common pipeline rows. Distinguish nugget qrels from relevance qrels (R). "
                "All cutoffs 20 per caption. Dash means first stage only.",
                ["NeuCLIR24 Report Generation Pilot Nuggets", "RAG24 Nuggets"],
                ["α-nDCG@20", "nDCG@20", "StRecall@20", "(R) nDCG@20"],
                [f"{stage} / {rerank}" for stage in
                 ("BM25", "PLAID-X", "LSR", "Qwen-8B Embed", "3 Way RRF")
                 for rerank in ("–", "Qwen3-8B", "Rank1-7B")],
                [*range(9, 19), 20, 22, 23, 24, 25]),
    "G09": grid(9, 2, "After dataset statistics. Shared BM25 baseline and first headed panel "
                "BM25»MT5 on top 100, through Gen-PART. Exclude EGR and separately headed "
                "two-stage panel. DL-19 marked train, kept as printed, not a held-out test.",
                [], [], ["1st-stage (BM25)", "No-RLT MT5", "Fixed", "Greedy", "BiCut",
                         "Choppy", "AttnCut", "MtCut", "Gen-PART"], [11, *range(13, 21)],
                pattern=r"\.\d{3}\b",
                columns=[(ds, metric) for ds in ("DL-19 (train)", "DL-20")
                         for metric in ("MAP@100", "nDCG@10")] +
                        [(ds, "nDCG@10") for ds in ("COVID", "SciFact", "Touché", "DBPedia")]),
    "G10": grid(5, 2, "Table 1 compares paradigms. In-domain Amazon Reviews 2023 (p.14), "
                "full-ranking leave-last-out, both cutoffs 10 per p.6.",
                ["Beauty", "Automotive", "Movies & TV", "Video Games", "Electronics"],
                ["HR@10", "NDCG@10"],
                ["BERT4Rec", "SASRec", "LightGCN", "PrepRec", "LLM-RecG", "UniSRec", "ATLAS"],
                [6, 8, 10, 11, 12, 13, 14], pattern=r"\.\d{4}"),
}


def read_grid(filename, spec):
    source = {"sha256": hashlib.sha256(filename.read_bytes()).hexdigest()}
    if isinstance(spec, str):
        return dict(**source, note=spec)
    layout = subprocess.check_output(["pdftotext", "-layout", str(filename), "-"]).decode()
    page = layout.split("\f")[spec["page"] - 1].splitlines()
    cols = spec["columns"]
    rows = []
    for label, line in zip(spec["methods"], spec["lines"], strict=True):
        tokens = re.findall(spec["pattern"], page[line - 1])
        if len(tokens) != len(cols):
            raise ValueError(f"{filename}:{line} {tokens}")
        rows.append(dict(label=label, line=line, printed=tokens))
    return dict(**source, page=spec["page"], table=spec["table"], note=spec["note"],
                direction="higher", columns=cols, rows=rows)


if __name__ == "__main__":
    base = Path(sys.argv[1])
    ref = {key: read_grid(base / (key + ".pdf"), spec) for key, spec in GRIDS.items()}
    print(json.dumps(ref, ensure_ascii=False, indent=2))
