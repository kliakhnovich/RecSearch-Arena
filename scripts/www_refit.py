"""Delete each earlier work and refit the three selectors on the quarterly benchmark.

The perturbation operates on training data only. It never removes test outcomes
or relaxes author/panel exclusions. A smaller pool cannot make a new block
eligible, so only originally scorable blocks need to be replayed.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import mean

from validate_rankings import cluster_ids, comparisons
from www_shortlist import (METHODS, QUARTERS, SCORE_TOLERANCE, context,
                           evaluate_block, fit_history, load_metadata)


def score(block, fit):
    scores, components = fit
    summary = evaluate_block(block, scores, components)
    if summary is None:
        return None
    pool = frozenset(name for name, _ in block["rows"] if name in scores)
    picks = {}
    for i, method in enumerate(METHODS):
        best = max(scores[x][i] for x in pool)
        picks[method] = frozenset(x for x in pool if best - scores[x][i] <= SCORE_TOLERANCE)
    return pool, picks, dict(zip(METHODS, summary[0], strict=True))


def histories(blocks, meta, clusters):
    """One history per time, task, domain and compatible set of training works."""
    for start, end in zip(QUARTERS, QUARTERS[1:]):
        train, test = defaultdict(list), defaultdict(list)
        for index, block in enumerate(blocks):
            w = block["work"]
            published, updated, authors = meta[w]
            key = context(block, False)
            if not key or not authors:
                continue
            if updated < start:
                train[key].append(block)
            elif start <= published < end:
                test[key].append(index)
        for key in sorted(train.keys() & test.keys()):
            history = defaultdict(list)
            for match in comparisons(train[key]):
                history[match[0]].append(match)
            eligible = defaultdict(list)
            for i in test[key]:
                w = blocks[i]["work"]
                excluded = frozenset(t for t in history if t == w or
                                     clusters[t] == clusters[w] or meta[t][2] & meta[w][2])
                eligible[excluded].append(i)
            for excluded, indices in eligible.items():
                yield {k: v for k, v in history.items() if k not in excluded}, indices


def average(blocks, rows):
    by_work = defaultdict(list)
    for i, (_, _, values) in rows.items():
        by_work[blocks[i]["work"]].append(values)
    summaries = {w: {m: mean(s[m] for s in group) for m in METHODS}
                 for w, group in by_work.items()}
    means = {m: mean(v[m] for v in summaries.values()) for m in METHODS} if rows else {}
    return dict(blocks=len(rows), works=len(summaries), scores=means,
                btMinus={m: means["bt"] - means[m] for m in METHODS[1:]} if rows else {})


def verify_baseline(blocks, original, published):
    groups = defaultdict(list)
    for i, (_, _, values) in original.items():
        groups[blocks[i]["work"]].append(values)
    if (len(groups) != published["scoredWorks"] or len(original) != published["scoredBlocks"]
            or len(published["workSupport"]) != len(groups)
            or {row["work"] for row in published["workSupport"]} != set(groups)):
        raise ValueError("Held-out coverage changed")
    for record in published["workSupport"]:
        group = groups[record["work"]]
        if len(group) != record["scoredBlocks"]:
            raise ValueError("Held-out work support changed")
        for method in METHODS:
            result = mean(row[method] for row in group)
            if abs(result - record["meanFractionalWinRate"][method]) > 1e-10:
                raise ValueError(f"Original benchmark mismatch: {record['work']} {method}")


def analyze(blocks, meta, clusters, published):
    from www_choice_audit import audit, neutral_modes, observe
    decisions = {}
    original, changes, at_risk = {}, defaultdict(dict), defaultdict(set)
    for history, indices in histories(blocks, meta, clusters):
        base = fit_history(history, set())
        scored = {}
        for i in indices:
            outcome = score(blocks[i], base)
            if outcome:
                scored[i] = outcome
                original[i] = outcome
        if not scored:
            continue
        neutral = neutral_modes(history)
        for i, outcome in scored.items():
            decisions[i] = observe(blocks[i], outcome, neutral)
        for dropped in sorted(history):
            at_risk[dropped].update(scored)
            fit = fit_history(history, {dropped})
            for i, before in scored.items():
                after = score(blocks[i], fit)
                if before != after:
                    changes[dropped][i] = after
    verify_baseline(blocks, original, published)
    report = summarize(blocks, original, changes, at_risk)
    if "testDependence" in published and decisions:
        groups = [row["omitted"] for row in published["testDependence"]["omitComponent"]]
        report["testChoices"] = audit([decisions[i] for i in sorted(decisions)], groups)
    return report


def summarize(blocks, original, changes, at_risk):
    unstable, unique_switches = defaultdict(set), defaultdict(set)
    removed, reduced = set(), set()
    trials = {}
    for dropped, indices in sorted(at_risk.items()):
        varied = changes.get(dropped, {})
        survivors = {i: row for i, row in (original | varied).items() if row is not None}
        selected = {i for i in indices if i in survivors and original[i][0] == survivors[i][0]}
        changed = {}
        for method in METHODS:
            diff = {i for i in selected if original[i][1][method] != survivors[i][1][method]}
            unstable[method].update(diff)
            unique_switches[method].update(i for i in diff
                if len(original[i][1][method]) == len(survivors[i][1][method]) == 1)
            changed[method] = len(diff)
        lost = indices - survivors.keys()
        smaller = indices - selected - lost
        removed.update(lost)
        reduced.update(smaller)
        # Reweight the surviving blocks within work, then weight works equally.
        trials[dropped] = dict(exposed=len(indices), unscorable=len(lost), smaller=len(smaller),
                               changed=changed, **average(blocks, survivors))
    # Keep one common, identical pool across *all* deletions. A tied pick is a set.
    common = original.keys() - removed - reduced
    fixed = {i: row for i, row in original.items() if i in common}
    offsets = {w: average(blocks, {i: changes.get(w, {}).get(i, row)
                                  for i, row in fixed.items()}) for w in trials}
    effects = {}
    for method in METHODS:
        affected = common & unstable[method]
        by_work = defaultdict(list)
        for i in common:
            by_work[blocks[i]["work"]].append(i in affected)
        effects[method] = dict(changedBlocks=len(affected),
                               uniqueChanges=len(common & unique_switches[method]),
                               worksWithChanges=sum(any(x) for x in by_work.values()),
                               meanWorkFraction=mean(mean(v) for v in by_work.values()) if by_work else None)
    return dict(baseline=average(blocks, original), trainingWorks=len(trials),
                everUnscorable=len(removed), everSmaller=len(reduced),
                fixedPool=dict(baseline=average(blocks, fixed), sensitivity=effects, deletions=offsets),
                deletions=trials)


def findings(report):
    """Ranges over individual deletions, not sampling intervals."""
    def span(values):
        xs = list(values)
        return [min(xs), max(xs)] if xs else None

    def audit(entry):
        rows = list(entry["deletions"].values())
        return dict(baseline=entry["baseline"], works=span(r["works"] for r in rows),
                    blocks=span(r["blocks"] for r in rows),
                    deltaPoints={m: span(100 * r["btMinus"][m] for r in rows if r["works"])
                                 for m in METHODS[1:]})
    same = report["fixedPool"]
    return dict(trainingWorks=report["trainingWorks"], changingPool=audit(report),
                everUnscorable=report["everUnscorable"], everSmaller=report["everSmaller"],
                fixedPool=audit(same), sensitivity=same["sensitivity"])


def replay(root):
    data = root / "data"
    trial = json.loads((root / "reports/statistics.json").read_bytes())["shortlist"]
    meta = load_metadata(data / "dates.jsonl")
    blocks = json.loads((data / "blocks.json").read_bytes())
    # Freeze all links, even if a removed work connects two others.
    links = [{"work": w, "experimentOrigins": [f"matched-panel:{i}"]}
             for i, pair in enumerate(trial["exactPanelOverlapWorkPairs"]) for w in pair]
    clusters = cluster_ids(blocks + links)
    valid = []
    with (data / "experiments.jsonl").open(encoding="utf-8") as rows:
        for b, exp in zip(blocks, map(json.loads, rows), strict=True):
            if (exp["source_id"] != b["source"] or exp["source_table"] != b["table"]
                    or any(exp[k] != b[k] for k in ("domain", "task", "dataset", "metric", "direction"))):
                raise ValueError("Held-out experiment order changed")
            if b["work"] == b["source"] and b["work"] in meta:
                valid.append(dict(b, experiment_id=exp["experiment_id"]))
    return analyze(valid, meta, clusters, trial["domainTask"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--details", action="store_true", help="Include each historical deletion")
    args = parser.parse_args()
    result = replay(args.archive)
    print(json.dumps(result if args.details else findings(result), indent=2, allow_nan=False))
