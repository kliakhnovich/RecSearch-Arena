"""Reproduce the additional study checks from the unmodified v1.0.2 ZIP."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
from itertools import combinations
import json
from pathlib import Path
from statistics import mean
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from check_disagreement import pair_counts
from verify_manual import ARCHIVE_SHA256, ROOT, require

HERE = Path(__file__).resolve().parent


def records(archive, name):
    with archive.open(ROOT + name + ".jsonl") as stream:
        for line in stream:
            yield json.loads(line, parse_float=Decimal)


def extraction(archive):
    details = json.loads(archive.read(ROOT + "reports/quality.json"))["details"]
    tables = [t["before"] for t in details.values()
              if t["cohort"] == "table" and t["status"] == "same"]
    counts = [sum(t[k] for t in tables) for k in ("cells", "aligned", "values", "directions")]
    require(len(tables) == 17 and counts == [1599, 1162, 1162, 1162], "Cell audit differs")
    cells, matched, scores, directions = counts
    print(f"{len(tables)} tables: {matched}/{cells} cells matched ({matched/cells:.1%}), "
          f"{scores} scores and {directions} directions agree")
    pairs = list(records(archive, "reports/source-first-pairs"))
    comparable = [r for r in pairs if not r["exclusion"]]
    for label, rows, key, expected in (
        ("Initial outcome audit", pairs, "original", (603, 696)),
        ("Comparable pairs", comparable, "original", (585, 652)),
        ("Same pairs after reinspection", comparable, "annotated", (621, 652)),
    ):
        correct = sum(r[key]["winner"] == r["expected"] for r in rows)
        require((correct, len(rows)) == expected, label + " differs")
        print(f"{label}: {correct}/{len(rows)} ({correct/len(rows):.1%})")


def disagreement(path):
    pairs = list(pair_counts(path))
    for domain, expected in (("Recommendation", (342, 198, 23.5)), ("Search", (26, 16, 26.7))):
        rates = [row["disagreement"] for row in pairs if row["domain"] == domain]
        require(None not in rates, "Pair with fewer than two decisive votes")
        conflicts = sum(rate > 0 for rate in rates)
        pct = round(float(mean(rates)) * 100, 1)
        require((len(rates), conflicts, pct) == expected, "Unexpected disagreement in " + domain)
        print(f"{domain}: {conflicts}/{len(rates)} pairs have wins on both sides, "
              f"mean disagreement between papers {pct:.1f}%")


def known(label):
    return label and label.strip() and not any(
        item in label.casefold() for item in ("unspecified", "not reported", "paper-defined"))


def support_and_beauty(archive):
    names = {r["model_id"]: r["name"] for r in records(archive, "data/models")}
    scores = defaultdict(dict)
    for result in records(archive, "data/results"):
        block = scores[result["experiment_id"]]
        require(result["model_id"] not in block, "Duplicate method in one block")
        block[result["model_id"]] = result["value"]

    support = defaultdict(set)
    beauty = defaultdict(dict)
    for exp in records(archive, "data/experiments"):
        key = tuple(exp[field] for field in ("domain", "task", "metric", "direction", "dataset"))
        values = scores[exp["experiment_id"]]
        work = exp["work_id"]
        if all(map(known, key)):
            for pair in combinations(sorted(values), 2):
                support[key, pair].add(work)
        if (key[0] == "Recommendation" and key[1] == "Next-item recommendation"
                and key[2] in ("NDCG@10", "NDCG@20") and key[3] == "higher"
                and key[4] == "Amazon 2014 Beauty" and exp["preprocessing"] == "5-core filtering"
                and exp["split"] == "Per-user leave-one-out" and exp["candidates"] == "Full catalog"
                and not exp["inferred_fields"]):
            by_name = {names[m]: v for m, v in values.items()}
            if {"BERT4Rec", "SASRec"} <= by_name.keys():
                require(key[2] not in beauty[work], "Multiple matching blocks in " + work)
                beauty[work][key[2]] = (by_name["BERT4Rec"], by_name["SASRec"])

    for domain, expected in (("Recommendation", [307, 133, 75]), ("Search", [2, 0, 0])):
        totals = [len({pair for (key, pair), works in support.items()
                       if key[0] == domain and len(works) >= minimum}) for minimum in (3, 4, 5)]
        require(totals == expected, "Unexpected support for " + domain)
        print(f"{domain}: distinct pairs supported by 3+, 4+, 5+ papers: {totals}")

    prism, mirage = "arxiv:2601.16556", "arxiv:2607.23762"
    common = {work for work, panel in beauty.items() if len(panel) == 2}
    for metric, expected, once in (("NDCG@10", (4, 2), (3, 2)), ("NDCG@20", (2, 4), (2, 3))):
        converted = tuple(v / Decimal(100) for v in beauty[mirage][metric])
        require(beauty[prism][metric] == converted, "Rescaled scores disagree")
        a, b = expected
        for omit, target in ((None, expected), (prism, once), (mirage, once)):
            votes = Counter()
            for work in common - {omit}:
                left, right = beauty[work][metric]
                votes[(left > right) - (left < right)] += 1
            require((votes[1], votes[-1]) == target and not votes[0], "Unexpected Beauty votes")
        print(f"Beauty {metric}, BERT4Rec vs SASRec: {a}-{b}, "
              f"counting the panel once: {once[0]}-{once[1]}")


def shortlists(archive):
    # Reuse the published replay of per-paper means, including the original eligibility rules.
    with tempfile.TemporaryDirectory() as directory:
        for name in ("examples/history.py", "data/blocks.json", "data/dates.jsonl",
                     "reports/statistics.json"):
            archive.extract(ROOT + name, directory)
        script = Path(directory) / ROOT / "examples/history.py"
        subprocess.run([sys.executable, "-I", str(script)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Full v1.0.2-www2027.zip from the study release")
    path = parser.parse_args().archive.resolve()
    with path.open("rb") as stream:
        require(hashlib.sha256(stream.read()).hexdigest() == ARCHIVE_SHA256,
                "Expected the original study ZIP, including the frozen analysis code")
        with ZipFile(stream) as archive:
            extraction(archive)
            disagreement(path)
            support_and_beauty(archive)
            print("Shortlist hit rates averaged across papers", flush=True)
            shortlists(archive)
    print("Manual check of recorded pairs", flush=True)
    subprocess.run([sys.executable, "-I", str(HERE / "verify_manual.py"), str(path)], check=True)


if __name__ == "__main__":
    main()
