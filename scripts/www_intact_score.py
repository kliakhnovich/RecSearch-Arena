"""Score frozen printed panels against the original WWW release, using stdlib."""
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
import sys


HERE = Path(__file__).resolve().parents[1] / "artifacts/www2027/intact"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sign(x):
    return int(x > 0) - int(x < 0)


def assess(expected, labels, rows, direction):
    """Match unambiguous rows one to one, before numbers are compared."""
    check(direction in ("higher", "lower"), "Unknown direction")
    check(len(labels) == len(expected) == len(set(labels)), "Invalid row alignment")
    by_label = defaultdict(list)
    ids = Counter()
    for row in rows:
        by_label[row["label"]].append(row)
        ids[row["model_id"]] += 1
    found = {}
    stats = Counter(cells=len(expected), pairs=0, matched=0, exact=0, recovered=0,
                    correct=0, reversed=0, tieChanges=0, sourceTies=0)
    errors = []
    for i, label in enumerate(labels):
        matches = by_label[label]
        if len(matches) != 1 or ids[matches[0]["model_id"]] != 1:
            errors.append(dict(row=i+1, reason="unmatched or ambiguous row"))
            continue
        value = Decimal(str(matches[0]["value"]))
        check(value.is_finite(), "Invalid result")
        found[i] = value
        stats["matched"] += 1
        if value == expected[i]:
            stats["exact"] += 1
        else:
            errors.append(dict(row=i+1, printed=str(expected[i]), graph=str(value)))
    for i, j in combinations(range(len(expected)), 2):
        stats["pairs"] += 1
        outcome = sign(expected[i] - expected[j])
        stats["sourceTies"] += outcome == 0
        if i not in found or j not in found:
            continue
        stats["recovered"] += 1
        result = sign(found[i] - found[j]) * (1 if direction == "higher" else -1)
        if result == outcome:
            stats["correct"] += 1
        elif not outcome or not result:
            stats["tieChanges"] += 1
        else:
            stats["reversed"] += 1
    return stats, errors


def records(data, name):
    with (data / (name + ".jsonl")).open(encoding="utf-8") as handle:
        for line in handle:
            yield json.loads(line, parse_float=Decimal)


def verify_files(data, plan):
    expected = dict((name, digest) for digest, name in re.findall(
        r"^([a-f0-9]{64})  (\w+\.jsonl)$", (HERE / "matching.md").read_text(), re.M))
    check(set(expected) == {"results.jsonl", "experiments.jsonl", "models.jsonl"}, "Bad pins")
    expected["blocks.json"] = plan["blocksSha256"]
    for name, digest in expected.items():
        check(sha256((data / name).read_bytes()).hexdigest() == digest, f"Snapshot changed: {name}")


def replay(root):
    from www_intact import draw
    check(draw(root) == json.loads((HERE / "plan.json").read_bytes()), "Sample frame changed")
    result = score(root)
    check(result == json.loads((HERE / "scores.json").read_bytes()), "Audit result changed")
    return result


def score(root):
    data = root / "data"
    plan, ref, links = [json.loads((HERE / (name + ".json")).read_bytes())
                        for name in ("plan", "reference", "alignment")]
    verify_files(data, plan)
    works = {t["key"]: t["work"] for t in plan["targets"]}
    check(works.keys() == ref.keys(), "Missing sampled paper")
    check(links.keys() == {k for k, s in ref.items() if "rows" in s}, "Missing alignment")
    experiments = {e["experiment_id"]: e for e in records(data, "experiments")
                   if e["work_id"] in works.values()}
    rows = defaultdict(list)
    for row in records(data, "results"):
        if row["experiment_id"] in experiments:
            rows[row["experiment_id"]].append(row)
    report = {}
    controls = {}
    seen = set()
    for key, spec in ref.items():
        if "rows" not in spec:
            controls[key] = sum(e["work_id"] == works[key] for e in experiments.values())
            continue
        check(spec["direction"] == "higher", key)
        link = links[key]
        width = len(spec["columns"])
        check(width == len(link["columns"]) and
              all(len(row["printed"]) == width for row in spec["rows"]), key)
        counts, issues = Counter(columns=width), []
        for j, col in enumerate(link["columns"]):
            eid = col["experiment"]
            if eid is None:
                observed, direction = [], "higher"
            else:
                check(eid not in seen, "Reused graph column")
                seen.add(eid)
                e = experiments[eid]
                check(e["source_id"] == e["work_id"] == works[key]
                      and e["source_table"] == f'Table {spec["table"]}'
                      and int(e["pdf_page"]) == spec["page"]
                      and e["reported_dataset"] == col["dataset"]
                      and e["reported_metric"] == col["metric"], eid)
                observed, direction = rows[eid], e["direction"]
            expected = [Decimal(r["printed"][j]) for r in spec["rows"]]
            stats, errors = assess(expected, link["labels"], observed, direction)
            counts.update(stats)
            if errors or direction != spec["direction"]:
                issues.append(dict(column=j+1, direction=direction, errors=errors))
        report[key] = dict(counts=counts, issues=issues)
    micro = Counter()
    for item in report.values():
        micro.update(item["counts"])
    macro = {name: round(sum(item["counts"][name] / item["counts"][total]
                             for item in report.values()) / len(report), 6)
             for name, total in (("matched", "cells"), ("exact", "cells"),
                                 ("recovered", "pairs"), ("correct", "pairs"))}
    return dict(graph=plan["blocksSha256"], experimentsInControls=controls,
                total=micro, equalWorkFractions=macro, papers=report)


if __name__ == "__main__":
    print(json.dumps(replay(Path(sys.argv[1])), indent=2))
