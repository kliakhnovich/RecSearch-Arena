"""Re-estimate RQ3 from relational exports and the frozen panel exclusion list.

Audit the primary task-level shortlist analysis of the WWW candidate. This
implementation deliberately avoids the production ranker and its dependencies.
Use a release directory as the sole argument. Inspect the JSON for uncertainty
estimates from a second random stream. The paper uses the primary intervals.
"""
import argparse
import json
import math
import random
from pathlib import Path
from collections import defaultdict, Counter
from itertools import combinations
from functools import lru_cache
from statistics import mean, quantiles

RULES = ("bt", "direct", "frequency", "rare", "recent")
CONTRASTS = {a + "Minus" + b.capitalize(): (a, b)
             for a in ("bt", "direct") for b in ("frequency", "rare", "recent")}
CONTRASTS["btMinusDirect"] = ("bt", "direct")


def lines(base, name):
    with (base / "data" / (name + ".jsonl")).open("rb") as f:
        yield from map(json.loads, f)


def solve(graph):
    # Coordinate Newton updates to stationarity, initialized at the prior mean.
    theta = {m: 0.0 for m in graph}
    for _ in range(500):
        err = 0.0
        for m, adj in graph.items():
            gradient, curvature = theta[m] / 2.25, 1 / 2.25
            for other, (wins, weight) in adj.items():
                p = 1 / (1 + math.exp(theta[other] - theta[m]))
                gradient += p * weight - wins
                curvature += p * (1 - p) * weight
            err = max(err, abs(gradient))
            theta[m] -= gradient / curvature
        if err < 1e-12:
            return theta
    raise RuntimeError("stationarity not reached")


def read_tables(base):
    works = {}
    scores = defaultdict(dict)
    for r in lines(base, "dates"):
        w = "arxiv:" + r["arxivId"]
        if r["published"] and r["updated"] and r["authorOverlaps"] is not None and r["updated"] >= r["published"]:
            works[w] = r["published"][:10], r["updated"][:10], set(r["authorOverlaps"])
    blocks = {
        r["experiment_id"]: r
        for r in lines(base, "experiments")
        if r["publication_id"] == r["source_id"]
        and r["publication_id"] in works
        and r["task"]
        and not any(
            k in r["task"].lower() for k in ("unspecified", "not reported", "paper-defined")
        )
    }
    for r in lines(base, "results"):
        eid = r["experiment_id"]
        if eid in blocks:
            b = blocks[eid]
            if b["direction"] not in ("higher", "lower") or r["model_id"] in scores[eid]:
                raise ValueError(f"Bad direction or repeated method in {eid}")
            scores[eid][r["model_id"]] = r["value"] * (1 if b["direction"] == "higher" else -1)
    return works, blocks, scores


def run(base):
    trial = json.loads((base / "reports/statistics.json").read_bytes())["shortlist"]
    reference = trial["domainTask"]
    works, blocks, scores = read_tables(base)
    neighbours = defaultdict(set)
    for a, b in trial["exactPanelOverlapWorkPairs"]:
        neighbours[a].add(b)
        neighbours[b].add(a)
    for e in blocks.values():
        assert not e["experiment_origins"], "add experiment links"

    def links(w):
        seen = {w}
        queue = [w]
        while queue:
            for v in neighbours[queue.pop()] - seen:
                queue.append(v)
                seen.add(v)
        return seen

    by_context = defaultdict(lambda: defaultdict(list))
    for k, b in blocks.items():
        by_context[b["domain"], b["task"]][b["publication_id"]].append(k)
    output = defaultdict(list)
    # Training evidence is shared by test rows with the same task and
    # identical eligible paper IDs after the author and panel exclusions.
    for group in by_context.values():

        @lru_cache(None)
        def training(ids):
            totals = defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))
            uses = Counter()
            first = {}
            for work in ids:
                pairs = defaultdict(list)
                for k in group[work]:
                    values = scores[k]
                    for left, right in combinations(sorted(values), 2):
                        pairs[left, right].append(
                            0.5
                            if values[left] == values[right]
                            else float(values[left] > values[right])
                        )
                models = {m for pair in pairs for m in pair}
                uses.update(models)
                for model in models:
                    first[model] = min(first.get(model, works[work][1]), works[work][1])
                for (a, b), outcomes in pairs.items():
                    p = mean(outcomes)
                    for m, o, y in [(a, b, p), (b, a, 1 - p)]:
                        totals[m][o][0] += y / len(pairs)
                        totals[m][o][1] += 1 / len(pairs)
            rates = {
                m: sum(r[0] for r in adj.values()) / sum(r[1] for r in adj.values())
                for m, adj in totals.items()
            }
            # Higher scores are preferred. Recent means the latest first
            # appearance among retained works, independent of later uses.
            return {"bt": solve(totals), "frequency": uses, "direct": rates,
                    "rare": {m: -n for m, n in uses.items()},
                    "recent": {m: int(day.replace("-", "")) for m, day in first.items()}}

        for target in group:
            ymd, _, peers = works[target]
            if not ymd.startswith("2026"):
                continue
            cutoff = f"2026-{1+(int(ymd[5:7])-1)//3*3:02}-01"
            exclusion = links(target)
            ids = tuple(
                sorted(
                    w
                    for w in group
                    if works[w][1] < cutoff
                    and w not in exclusion
                    and w not in peers
                )
            )
            if not ids:
                continue
            history = training(ids)
            for k in group[target]:
                candidates = scores[k].keys() & history["bt"].keys()
                if len(candidates) < 3:
                    continue
                results = {}
                for rule, ranking in history.items():
                    best = max(ranking[m] for m in candidates)
                    winners = [a for a in candidates if best - ranking[a] <= 1e-8]
                    r = scores[k]
                    results[rule] = mean(
                        0.5 if r[a] == r[b] else float(r[a] > r[b])
                        for a in winners
                        for b in candidates - {a}
                    )
                output[target].append((blocks[k]["dataset"], results))
    expected = {x["work"]: x for x in reference["workSupport"]}
    assert output.keys() == expected.keys()
    for w, rows in output.items():
        assert len(rows) == expected[w]["scoredBlocks"]
        assert set(expected[w]["meanFractionalWinRate"]) == set(RULES)
        for selector, score in expected[w]["meanFractionalWinRate"].items():
            actual = mean(v[selector] for _, v in rows)
            if abs(score - actual) > 1e-10:
                raise ValueError(f"Work mismatch {w} {selector} {score} {actual}")

    def gap(omit=(), dataset=None):
        keep = {}
        for w, rows in output.items():
            values = [v for d, v in rows if d != dataset]
            if w not in omit and values:
                keep[w] = [mean(x[m] for x in values) for m in RULES]
        means = dict(zip(RULES, map(mean, zip(*keep.values())), strict=True))
        return len(keep), {name: means[a] - means[b] for name, (a, b) in CONTRASTS.items()}

    members = []
    left = set(output)
    while left:
        group = {left.pop()}
        while True:
            adjacent = {
                w for w in left if any(w in works[g][2] or w in links(g) for g in group)
            }
            if not adjacent:
                break
            left -= adjacent
            group.update(adjacent)
        members.append(sorted(group))
    dep = reference["testDependence"]
    assert sorted(members) == [c["omitted"] for c in dep["omitComponent"]]
    labels = {d for values in output.values() for d, _ in values}
    assert sorted(labels) == [o["omitted"] for o in dep["omitDataset"]]
    observed_count, observed = gap()
    assert observed_count == dep["observed"]["works"]
    assert observed.keys() == dep["observed"]["differences"].keys()
    for name, value in observed.items():
        assert abs(value - dep["observed"]["differences"][name]) < 1e-10
    for category in ("omitComponent", "omitDataset"):
        for row in dep[category]:
            n, diffs = (
                gap(omit=row["omitted"])
                if category == "omitComponent"
                else gap(dataset=row["omitted"])
            )
            assert n == row["works"]
            for name, v in diffs.items():
                assert abs(v - row["differences"][name]) < 1e-10, (
                    name,
                    row["omitted"],
                    v,
                    row["differences"][name],
                )
    # Different generator and seed from the primary analysis. Draw whole
    # connected components, pooling work-level contributions within each draw.
    contrasts = tuple(CONTRASTS)
    units = []
    for group in sorted(members):
        count, measures = gap(omit=set(output) - set(group))
        units.append([count] + [count * measures[m] for m in contrasts])
    rng = random.Random(2027)
    simulated = {name: [] for name in contrasts}
    for _ in range(50000):
        totals = list(map(sum, zip(*rng.choices(units, k=len(units)))))
        for name, value in zip(contrasts, totals[1:]):
            simulated[name].append(value / totals[0])
    bounds = {}
    for name in contrasts:
        q = quantiles(simulated[name], n=40, method="inclusive")
        bounds[name] = [q[0], q[-1]]
    print(
        json.dumps(
            dict(
                works=len(output),
                blocks=sum(map(len, output.values())),
                components=len(members),
                datasets=len(labels),
                estimates=gap()[1],
                intervals=bounds,
                primaryIntervals=dep["clusteredPercentile95"],
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required. Run Python without -O.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path, help="Root of the unzipped release")
    run(parser.parse_args().release)
