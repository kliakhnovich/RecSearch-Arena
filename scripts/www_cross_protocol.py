"""Stress the published analyses by removing both ends of score overlaps.

This screen intentionally ignores differences in recorded setups *between*
tables. It never joins their scores or infers whether a run was shared.
"""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path
import re

from validate_rankings import specified
from www_matched import matched, summarize
from www_panels import indexed_pairs, normalized_values
from www_statistics import conflict_curve

SETUP = ('task', 'candidates', 'split', 'preprocessing', 'language', 'backbone', 'trainingCondition')
PANEL = ('work', 'source', 'table', 'domain', *SETUP)
EDITION = re.compile(r'^Amazon (2014|2018|2023) ')


def coordinate(b, broad):
    dataset, metric = b['dataset'], b['metric']
    if broad:
        dataset = EDITION.sub('Amazon ', dataset)
        metric = re.sub(r'^HR@(?=\d+$)', 'Recall@', metric)
    return dataset, metric, b['direction']


def compatible(x, y):
    a, b = [EDITION.match(t['dataset']) for t in (x, y)]
    return not (a and b and a[1] != b[1])


def policy(label, inferred):
    """Distinguish negative counts from list sizes. No assumed positive count."""
    if {'protocol', 'evalProtocol', 'candidates'} & set(inferred):
        return 'inferred'
    if not specified(label):
        return 'unknown'
    if label in {'Full catalog', 'Full collection', 'Full catalog (full-ranking per user)'}:
        return 'full'
    if label.startswith('Sampled candidates:'):
        m = re.fullmatch(r'Sampled candidates: (\d+) (?:random )?negatives?', label)
        return 'negatives='+m[1] if m else 'sampled'
    return 'other'


def policy_relation(labels):
    a, b = labels
    if set(labels) & {'unknown', 'inferred', 'other'}:
        return 'undetermined'
    if 'full' in labels:
        return 'same type' if a == b else 'full vs sampled'
    if a.startswith('negatives=') and b.startswith('negatives=') and a != b:
        return 'different negative counts'
    return 'both sampled'


def scan(blocks, broad=False):
    """One exact index lookup per nontrivial score. Ambiguous slots abstain."""
    slots = defaultdict(dict)
    for i, b in enumerate(blocks):
        if not specified(b['dataset']):
            continue
        table = slots[tuple(b[k] for k in PANEL)]
        c = coordinate(b, broad)
        table[c] = i if c not in table else None
    index = defaultdict(list)
    for panel, table in slots.items():
        if len(table) < 4:
            continue
        for c, i in table.items():
            if i is None:
                continue
            b = blocks[i]
            scores = normalized_values(b)
            if len(scores) != len(b['rows']):
                raise ValueError('Ambiguous model within a block')
            for model, value in scores.items():
                if value not in (0, 1):
                    index[b['domain'], c, model, value].append((panel, i))

    hits = defaultdict(lambda: defaultdict(dict))
    for (_, c, m, value), group in index.items():
        for (u, i), (v, j) in combinations(sorted(group), 2):
            if u[0] != v[0] and compatible(blocks[i], blocks[j]):
                hits[u, v][c][m] = value, i, j
    result = []
    for (u, v), cells in sorted(hits.items()):
        if len(cells) < 4:
            continue
        evidence = defaultdict(list)
        for c, scores in sorted(cells.items()):
            for x, y in combinations(sorted(scores), 2):
                if scores[x][0] != scores[y][0]:
                    evidence[x, y].append(c)
        supported = {pair: coords for pair, coords in evidence.items()
                     if len(coords) >= 4 and len({c[0] for c in coords}) >= 2
                     and len({c[1] for c in coords}) >= 2}
        if not supported:
            continue
        # Keep a compact ledger of implicated score cells and both printed labels.
        selected = defaultdict(set)
        for pair, coords in supported.items():
            for c in coords:
                selected[c].update(pair)
        coordinates, sources = [], [[], []]
        for c, names in sorted(selected.items()):
            vals = cells[c]
            i, j = vals[min(names)][1:]
            sources[0].append(blocks[i])
            sources[1].append(blocks[j])
            coordinates.append(dict(
                datasets=[blocks[k]['dataset'] for k in (i, j)],
                metrics=[blocks[k]['metric'] for k in (i, j)], direction=c[2],
                scores={m: str(vals[m][0].normalize()) for m in sorted(names)}))
        panels = []
        for key, rows in zip((u, v), sources):
            info = dict(zip(PANEL, key))
            inferred = sorted({field for b in rows for field in b.get('inferredFields', [])})
            panels.append(dict(**info, urls=sorted({b['url'] for b in rows}),
                               inferred=inferred, policy=policy(info['candidates'], inferred)))
        result.append(dict(panels=panels, modelPairs=len(supported), coordinates=coordinates,
                           different=[k for k in SETUP if panels[0][k] != panels[1][k]],
                           policyRelation=policy_relation([p['policy'] for p in panels])))
    return result


def sensitivity(blocks, counts, pairs):
    excluded = {w for pair in pairs for w in pair}
    affected = sorted(excluded & counts.keys())
    remaining = [b for b in blocks if b['work'] not in excluded]
    # The rectangle rule never uses another work. Removing whole works is
    # equivalent to selecting the surviving per-work counts before bootstrapping.
    result = summarize({k:v for k,v in counts.items() if k not in excluded})
    changes = {k:result[k] for k in ('works','panels','datasetSwitch','cutoffSwitch','difference','work95')
               if k in result}
    strict = conflict_curve(remaining, indexed_pairs(remaining))[-1]
    return dict(workPairs=len(pairs), flaggedWorks=len(excluded), affected=affected, switches=changes,
                strict={k:strict[k] for k in ('strata','conflictingStrata','twoWorksPerSide')})


def track_strata(groups, excluded):
    # These are the original strata. Report why they disappear rather than
    # interpreting a support failure as new agreement.
    details = []
    for group in groups:
        def tally(votes):
            return dict(works=len(votes), left=sum(v > 0 for v in votes), right=sum(v < 0 for v in votes))
        margins = group['margins']
        first = tally(list(margins.values()))
        if min(first['left'], first['right']) >= 2:
            later = tally([m for w, m in margins.items() if w not in excluded])
            details.append(dict(pair=group['pair'], protocol=group['protocol'], before=first, after=later))
    return sorted(details, key=lambda x: (x['pair'], sorted(x['protocol'].items())))


def report(blocks):
    domains = {}
    for domain in sorted({b['domain'] for b in blocks}):
        rows = [b for b in blocks if b['domain'] == domain]
        counts = matched(rows)['all'].get('workCounts', {})
        original = sensitivity(rows, counts, set())
        groups = conflict_curve(rows, indexed_pairs(rows))[-1]['groups']
        reports, union = {}, set()
        for name in ('exact', 'expanded'):
            records = scan(rows, name == 'expanded')
            # Broad keys can introduce ambiguous slots. Always include exact hits.
            union.update(tuple(p['work'] for p in rec['panels']) for rec in records)
            tracked = track_strata(groups, {w for pair in union for w in pair})
            reports[name] = dict(**sensitivity(rows, counts, union), matches=records, tracked=tracked,
                                 policyCounts=dict(Counter(r['policyRelation'] for r in records)))
        domains[domain] = dict(original=original, **reports)
    return domains


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('blocks', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = report(json.loads(args.blocks.read_bytes()))
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False, ensure_ascii=False)+'\n',
                           encoding='utf-8')
