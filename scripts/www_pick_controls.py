"""Check what happens when we randomize a prior pick within its publication history."""
import json
from collections import defaultdict
from math import isclose
from pathlib import Path
from statistics import mean

import numpy as np

from www_pick_labels import load
from www_refit import histories
from www_shortlist import MIN_CANDIDATES, REPEATS, SEED

RULES = ('bt', 'direct')
MATCHES = ('count', 'sameWorks')


def compare(block, support, ref):
    """Average over tied picks first. A singleton match contributes zero difference."""
    direction = {'higher': 1, 'lower': -1}[block['direction']]
    values = {m: v * direction for m, v in block['rows'] if m in support}
    if (len(values) < MIN_CANDIDATES or sorted(values) != sorted(ref['pool'])
            or ref['work'] != block['work'] or ref['experiment_id'] != block['experiment_id']):
        raise ValueError('Different held-out pool or work')
    points = {m: mean(0.5 if x == y else float(x > y) for n, y in values.items() if m != n)
              for m, x in values.items()}
    row = dict(work=block['work'], domain=block['domain'], experiment_id=block['experiment_id'],
               prior={m: sorted(support[m]) for m in sorted(values)}, points=points)
    for rule in RULES:
        top = ref['picks'][rule]
        if not top or len(set(top)) != len(top) or not set(top) <= values.keys():
            raise ValueError('Invalid pick')
        score = mean(points[m] for m in top)
        if not isclose(score, ref['scores'][rule], rel_tol=0, abs_tol=1e-10):
            raise ValueError('Unexpected original choice score')
        row[rule] = dict(picks=top, score=score)
        for key in MATCHES:
            groups = [[x for x in sorted(values) if (len(support[x]) == len(support[m])
                       if key == 'count' else support[x] == support[m])] for m in top]
            row[rule][key] = dict(alternative=any(len(g) > 1 for g in groups),
                                  control=mean(mean(points[x] for x in g) for g in groups))
    return row


def summarize(rows, rule, match, groups):
    """Equal work weights, resampling whole linked groups with fixed historical fits."""
    if not rows:
        return None
    by_work = defaultdict(list)
    for row in rows:
        by_work[row['work']].append(row[rule])
    parts = [[w for w in group if w in by_work] for group in groups]
    parts = [g for g in parts if g]
    if sorted(w for g in parts for w in g) != sorted(by_work):
        raise ValueError('Held-out dependence groups must partition works')
    observed = {w: mean(r['score'] for r in rs) for w, rs in by_work.items()}
    control = {w: mean(r[match]['control'] for r in rs) for w, rs in by_work.items()}
    delta = {w: observed[w] - control[w] for w in by_work}
    ci = None
    if len(parts) > 1:
        draws = np.random.default_rng(SEED).integers(len(parts), size=(REPEATS, len(parts)))
        masses = np.array([sum(delta[w] for w in g) for g in parts])
        sizes = np.array(list(map(len, parts)))
        ci = np.quantile(masses[draws].sum(1) / sizes[draws].sum(1), [.025, .975]).tolist()
    return dict(blocks=len(rows), works=len(by_work), groups=len(parts), score=mean(observed.values()),
                control=mean(control.values()), difference=mean(delta.values()), clustered95=ci)


def analyze(root):
    blocks, meta, clusters, ref, groups = load(root)
    pending = {row['experiment_id']: row for row in ref['observations']}
    if len(pending) != len(ref['observations']):
        raise ValueError('Duplicate decision')
    rows = []
    for history, indices in histories(blocks, meta, clusters):
        support = defaultdict(set)
        for work, edges in history.items():
            for _, left, right, _, _ in edges:
                support[left].add(work)
                support[right].add(work)
        for i in indices:
            b = blocks[i]
            if sum(m in support for m, _ in b['rows']) < MIN_CANDIDATES:
                continue
            rows.append(compare(b, support, pending.pop(b['experiment_id'])))
    if pending or not rows:
        raise ValueError('Incomplete block coverage')
    rows.sort(key=lambda r: r['experiment_id'])
    summary = {}
    for domain in ('Both', 'Search', 'Recommendation'):
        sample = [r for r in rows if domain == 'Both' or r['domain'] == domain]
        summary[domain] = {}
        for rule in RULES:
            summary[domain][rule] = {}
            for key in MATCHES:
                subset = [r for r in sample if r[rule][key]['alternative']]
                summary[domain][rule][key] = dict(
                    all=summarize(sample, rule, key, groups),
                    withAlternative=summarize(subset, rule, key, groups))
    return dict(seed=SEED, draws=REPEATS, summary=summary, observations=rows)


if __name__ == '__main__':
    print(json.dumps(analyze(Path('.'))['summary'], indent=2))
