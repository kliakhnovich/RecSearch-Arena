"""Measure selection of reported scores inside ranked blocks in a packaged release."""
import argparse
from collections import Counter, defaultdict
import csv
from itertools import combinations
import json
from math import isfinite
from pathlib import Path


def records(data, name):
    with (data / (name + ".jsonl")).open("rb") as f:
        yield from map(json.loads, f)


def literal(path, prefix):
    with path.open(encoding="utf-8") as f:
        for line in f:
            if line.startswith(prefix) and line.rstrip().endswith(";"):
                return json.loads(line[len(prefix) :].rstrip()[:-1])
    raise ValueError(f"Cannot locate {prefix} in {path.name}")


def stored_rows(data, selected):
    """Include the table labels suppressed by the ranker's identity checks."""
    demo = data.parent/'prototype/dist'
    ids = literal(demo/'paper-index.js', 'window.arenaExperimentKeys=')
    papers = literal(demo/'data.js', 'const published = ')
    rows = {}
    for paper in papers:
        for i, eid in ids.get(paper['id'], {}).items():
            if eid not in selected:
                continue
            if eid in rows:
                raise ValueError('Duplicate experiment '+eid)
            rows[eid] = [r for r in paper['experiments'][int(i)]['results']
                         if type(r.get('value')) in (int,float)]
    if set(rows)!=selected:
        raise ValueError('Missing stored results')
    return rows


def compare_rows(stored, ranked, direction):
    """Match as multisets, with labels. A tie at the old maximum preserves the value."""
    if direction not in ("higher", "lower") or len(ranked) < 2:
        raise ValueError("Unknown direction or too few surviving scores")

    def key(r):
        x = r["value"]
        if type(x) not in (int, float) or not isfinite(x):
            raise ValueError("Non-finite score")
        return r.get("label"), x

    raw = Counter(key(r) for r in stored)
    kept = Counter(key(r) for r in ranked)
    if kept - raw:
        raise ValueError("A retained row has no matching label and value")
    best = max if direction == "higher" else min
    a = best(v for _, v in raw)
    b = best(v for _, v in kept)
    leaders = sum(c for (_, v), c in raw.items() if v == a)
    lost_best = sum(c for (_, v), c in (raw - kept).items() if v == a)
    return dict(
        stored=len(stored),
        ranked=len(ranked),
        dropped=len(stored) - len(ranked),
        bestStored=a,
        bestRanked=b,
        topTied=leaders > 1,
        topRowsLost=lost_best,
        strictDrop=a != b,
    )


def ordered_votes(rows, direction):
    values = {r["model_id"]: r["value"] for r in rows}
    if len(values) != len(rows):
        raise ValueError("Multiple results for the same ranked model")
    for l, r in combinations(sorted(values), 2):
        result = (values[l] > values[r]) - (values[l] < values[r])
        yield (l, r), result if direction == "higher" else -result


def check_margins(data, original):
    seen = set()
    for c in records(data, "comparisons"):
        a, b = c["left_id"], c["right_id"]
        pair = tuple(sorted((a, b)))
        key = (c["domain"], pair, c["work_id"])
        counts = (c["left_wins"], c["ties"], c["right_wins"])
        if a > b:
            counts = counts[::-1]
        if (
            key in seen
            or key not in original
            or tuple(original[key]) != counts
            or sum(counts) != c["blocks"]
        ):
            raise ValueError("Published head-to-head counts differ for " + str(key))
        seen.add(key)
    if len(seen) != len(original):
        raise ValueError("Missing work votes")


def sign(x):
    return int(x > 0) - int(x < 0)


def supported(votes, domain):
    totals = defaultdict(Counter)
    for (d, pair, _), (left, _, right) in votes.items():
        if d == domain:
            totals[pair][sign(left - right)] += 1
    return {p: (v[1], v[0], v[-1]) for p, v in totals.items() if sum(v.values()) >= 5}


def contrast(base, other, names):
    def both(v):
        return v[0] > 0 and v[2] > 0

    if not other.keys() <= base.keys():
        raise ValueError("Removal unexpectedly increased pair support")
    changes = []
    for pair, v in sorted(other.items()):
        old = base[pair]
        if v != old:
            changes.append(dict(models=[names[x] for x in pair], before=old, after=v))
    return dict(
        supported=len(other),
        belowFive=len(base) - len(other),
        bothBeforeOnCommon=sum(both(base[p]) for p in other),
        bothAfter=sum(both(v) for v in other.values()),
        newlyBoth=sum(both(v) and not both(base[p]) for p, v in other.items()),
        noLongerBoth=sum(not both(v) and both(base[p]) for p, v in other.items()),
        reversals=sum((v[0] - v[2]) * (base[p][0] - base[p][2]) < 0 for p, v in other.items()),
        changedPairs=changes,
    )


def count(rows):
    return dict(
        blocks=len(rows),
        works=len({x["work"] for x in rows}),
        stored=sum(x["stored"] for x in rows),
        ranked=sum(x["ranked"] for x in rows),
        dropped=sum(x["dropped"] for x in rows),
        topTied=sum(x["topTied"] for x in rows),
        topRowsLost=sum(x["topRowsLost"] for x in rows),
    )


def calculate(release):
    data = release / "data"
    demo = release / "prototype/dist"
    papers = literal(demo / "data.js", "const published = ")
    ids = literal(demo / "paper-index.js", "window.arenaExperimentKeys=")
    experiments = {e["experiment_id"]: e for e in records(data, "experiments")}
    names = {m["model_id"]: m["name"] for m in records(data, "models")}
    results = defaultdict(list)
    for r in records(data, "results"):
        results[r["experiment_id"]].append(r)
    if set(experiments) != set(results):
        raise ValueError("Missing experiment or result")
    details = []
    pairs = []
    for paper in papers:
        source = paper["id"]
        for pos, eid in ids.pop(source, {}).items():
            b = paper["experiments"][int(pos)]
            e = experiments.pop(eid)
            if (source, b["table"], b["page"], b["direction"]) != (
                e["source_id"],
                e["source_table"],
                e["pdf_page"],
                e["direction"],
            ):
                raise ValueError("Mismatched experiment " + eid)
            stored = [
                r
                for r in b["results"]
                if type(r.get("value")) in (int, float) and isfinite(r["value"])
            ]
            ranked = results.pop(eid)
            info = compare_rows(stored, ranked, e["direction"])
            d, w = e["domain"], e["work_id"]
            details.append(
                dict(
                    domain=d,
                    work=w,
                    source=source,
                    table=e["source_table"],
                    page=e["pdf_page"],
                    dataset=e["dataset"],
                    metric=e["metric"],
                    direction=e["direction"],
                    experiment=eid,
                    **info,
                )
            )
            pairs.append(ranked)
    if experiments or results or ids:
        raise ValueError("Unlinked ranked evidence")
    return summarize(details, pairs, names, data), details


def from_audit(folder):
    # The source-tree build precedes packaging. It uses JS counts and block
    # rows. Offline replay derives both independently from the packaged data.
    import hashlib

    blocks = json.loads((folder / "blocks.json").read_bytes())
    counts = json.loads((folder / "audit.json").read_bytes())["retention"]
    names = {}
    details = []
    pairs = []
    for b, item in zip(blocks, counts, strict=True):
        if item["ranked"] != len(b["rows"]) or item["dropped"] != item["stored"] - item["ranked"]:
            raise ValueError("Row counts do not match ranked block")
        details.append(dict(domain=b["domain"], work=b["work"], direction=b["direction"], **item))
        rows = []
        for name, value in b["rows"]:
            code = json.dumps([name], ensure_ascii=False, separators=(",", ":")).encode()
            mid = "m_" + hashlib.sha256(code).hexdigest()[:24]
            names[mid] = name
            rows.append(dict(model_id=mid, value=value))
        pairs.append(rows)
    return summarize(details, pairs, names)


def summarize(details, pairs, names, data=None):
    votes = {k: defaultdict(lambda: [0, 0, 0]) for k in ("original", "keepBest", "keepAllRows")}
    for info, ranked in zip(details, pairs, strict=True):
        d, w = info["domain"], info["work"]
        include = ["original"]
        if not info["strictDrop"]:
            include.append("keepBest")
        if not info["dropped"]:
            include.append("keepAllRows")
        for pair, outcome in ordered_votes(ranked, info["direction"]):
            for k in include:
                votes[k][d, pair, w][1 - outcome] += 1
    if data is not None:
        check_margins(data, votes["original"])
    summary = {}
    for domain in ["all", "Recommendation", "Search"]:
        rows = [x for x in details if domain == "all" or x["domain"] == domain]
        summary[domain] = dict(
            all=count(rows),
            lost=count([x for x in rows if x["dropped"]]),
            strict=count([x for x in rows if x["strictDrop"]]),
            partialTopTie=count([x for x in rows if x["topRowsLost"] and not x["strictDrop"]]),
        )
        if domain != "all":
            base = supported(votes["original"], domain)
            summary[domain]["sensitivity"] = {
                name: contrast(base, supported(v, domain), names) for name, v in votes.items()
            }
    return summary


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("release", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument(
        "--audit", action="store_true", help="Use the source-tree JS audit before packaging"
    )
    args = cli.parse_args()
    if args.audit:
        summary = from_audit(args.release)
        details = None
    else:
        summary, details = calculate(args.release)
    args.output.mkdir(exist_ok=True, parents=True)
    (args.output / "retention.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    if details is None:
        raise SystemExit(0)
    with (args.output / "retention-blocks.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(details[0]))
        writer.writeheader()
        writer.writerows(details)
    print(json.dumps(summary["all"]))
