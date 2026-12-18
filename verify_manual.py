"""Rebuild the manual sample and check its recorded results against v1.0.2."""
import argparse
import csv
import hashlib
import json
import re
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

ROOT = "v1.0.2-www2027/"
ARCHIVE_SHA256 = "bfd87d4d6361993b11e061241c8229999cbf31e08a8478d3ed9e004eb74ed2ce"
SEED = "recsearch-20261218-author-check-v1"
LOG = Path(__file__).with_name("coauthor-check.csv")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def select(ids, count, level, parent):
    def priority(item):
        key = "|".join((SEED, level, parent, item))
        return hashlib.sha256(key.encode()).digest()

    return sorted(ids, key=priority)[:count]


def sample(archive):
    def records(table):
        with archive.open(ROOT + "data/" + table + ".jsonl") as stream:
            for line in stream:
                yield json.loads(line, parse_float=Decimal)

    exclude = set()
    for path in ("data/source-first/plan.json", "artifacts/www2027/intact/plan.json"):
        plan = json.loads(archive.read(ROOT + path))
        exclude.update(target["work"] for target in plan["targets"])
    works = {w["work_id"] for w in records("works")
             if len(w["domains"]) == 1 and w["work_id"] not in exclude}
    blocks = {
        e["experiment_id"]: e for e in records("experiments")
        if e["work_id"] in works and e["source_id"] == e["work_id"]
        and re.fullmatch(r"https://arxiv\.org/pdf/\d{4}\.\d+v1#page=\d+", e["source_url"] or "")
        and re.fullmatch(r"Table (?:[0-9]+|[IVXL]+)", e["source_table"] or "")
    }
    methods = defaultdict(dict)
    for result in records("results"):
        block = result["experiment_id"]
        if block in blocks:
            model = result["model_id"]
            require(model not in methods[block], "Duplicate result in " + block)
            methods[block][model] = result

    for domain, size in (("Recommendation", 191), ("Search", 108)):
        eligible = defaultdict(list)
        for block, exp in blocks.items():
            if exp["domain"] == domain and len(methods[block]) >= 2:
                eligible[exp["work_id"]].append(block)
        require(len(eligible) == size, f"{domain} frame size was {len(eligible)}")
        for work in select(eligible, 10, "work", domain):
            block, = select(eligible[work], 1, "block", work)
            pair = select(methods[block], 2, "method", block)
            yield blocks[block], {model: methods[block][model] for model in pair}


def winner(values, direction):
    a, b = values
    require(direction in ("higher", "lower"), "Unknown direction")
    if a == b:
        return "tie"
    return "a" if (a > b) == (direction == "higher") else "b"


def check(row, exp, methods):
    def match(field, value):
        require(row[field] == value, f"{row['id']} differs in {field}, expected {value}")

    for field in ("work_id", "domain", "experiment_id", "source_url", "source_table", "direction"):
        match(field, exp[field])
    match("dataset", exp["reported_dataset"])
    match("metric", exp["reported_metric"])
    match("panel", exp["panel_value"] or "")
    require(re.fullmatch("[0-9a-f]{64}", row["pdf_sha256"]), "Invalid PDF digest")
    ids = [row["model_a_id"], row["model_b_id"]]
    require(set(ids) == set(methods), "Unexpected method pair in " + row["id"])
    for side, model in zip("ab", ids):
        match("label_" + side, methods[model]["label"])
    arena = [methods[model]["value"] for model in ids]
    require(arena == [Decimal(row["arena_" + s]) for s in "ab"], "Wrong score in " + row["id"])
    manual = [Decimal(row["manual_" + s]) for s in "ab"]
    for who, scores in (("manual", manual), ("arena", arena)):
        match(who + "_winner", winner(scores, exp["direction"]))
    exact = manual == arena
    agrees = row["manual_winner"] == row["arena_winner"]
    match("exact_values", str(int(exact)))
    match("same_winner", str(int(agrees)))
    match("verified", str(int(row["comparable"] == "yes" and exact and agrees)))
    if not exact:
        require(row["source_recheck"].strip(), "Missing explanation in " + row["id"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Path to v1.0.2-www2027.zip")
    args = parser.parse_args()
    require(hashlib.sha256(args.archive.read_bytes()).hexdigest() == ARCHIVE_SHA256,
            "Expected the full study archive v1.0.2-www2027.zip")
    with LOG.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    by_work = {r["work_id"]: r for r in rows}
    require(len(rows) == len(by_work) == len({r["id"] for r in rows}) == 20,
            "Expected 20 distinct IDs and papers")
    with ZipFile(args.archive) as archive:
        for exp, methods in sample(archive):
            work = exp["work_id"]
            require(work in by_work, "Missing sampled paper " + work)
            check(by_work.pop(work), exp, methods)
    require(not by_work, "Unexpected papers in the log")

    print("Domain          Pairs  Comparable  Both scores  Winner  Confirmed after review")
    for domain, target in (("Recommendation", (10, 10, 8, 9, 10)), ("Search", (10, 10, 7, 9, 10)),
                           ("Total", (20, 20, 15, 18, 20))):
        group = [r for r in rows if domain == "Total" or r["domain"] == domain]
        counts = (len(group), sum(r["comparable"] == "yes" for r in group),
                  *(sum(int(r[field]) for r in group)
                    for field in ("exact_values", "same_winner", "confirmed_after_review")))
        print(f"{domain:<15} {counts[0]:5} {counts[1]:11} {counts[2]:12} {counts[3]:7} {counts[4]:23}")
        require(counts == target, "Unexpected totals for " + domain)
    print("The PDF readings and follow-up judgments are supplied by the co-author.")


if __name__ == "__main__":
    main()
