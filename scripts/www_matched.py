"""Measure rank reversals on matched two-dataset by two-cutoff panels."""
from collections import defaultdict
from itertools import combinations
from math import fsum
import numpy as np
from validate_rankings import specified


def influence(differences):
    """Minimum mean signed contrast after deleting or replacing the largest gaps.

    Each equally weighted outcome difference is bounded by [-1, 1]. Neither
    intervention repeats cohort selection or refits a historical predictor.
    """
    gaps = sorted(map(float, differences), reverse=True)
    n = len(gaps)
    if not n:
        return None
    if not all(-1 <= g <= 1 for g in gaps):
        raise ValueError('Expected paired rates in [-1, 1]')
    # Take the worst assignments to -1. Equality to zero erases a positive sign.
    first = next(k for k in range(n+1) if fsum(gaps[k:]) <= k)
    return dict(positive=sum(g > 0 for g in gaps), negative=sum(g < 0 for g in gaps),
                equal=gaps.count(0), replacementsToNonpositive=first,
                minimumAfterDeletion={str(k):fsum(gaps[k:])/(n-k) for k in (1, 5, 10) if n>k})


def summarize(rows, repeats=5000, seed=42):
    total = sum(v[0] for v in rows.values())
    if not total:
        return {'works': 0, 'panels': 0}
    ordered = np.asarray([rows[k] for k in sorted(rows)], dtype=float)
    means = ordered[:,1:] / (2 * ordered[:,:1])
    gap = (ordered[:,1] - ordered[:,2]) / (2 * ordered[:,0])
    result = dict(works=len(rows), panels=total,
                  datasetSwitch=float(means[:,0].mean()), cutoffSwitch=float(means[:,1].mean()),
                  pooledDatasetSwitch=sum(v[1] for v in rows.values()) / (2 * total),
                  pooledCutoffSwitch=sum(v[2] for v in rows.values()) / (2 * total),
                  difference=float(gap.mean()), work95=None, influence=influence(gap),
                  workCounts={w:rows[w] for w in sorted(rows)})
    if len(rows)>1:
        draws=np.random.default_rng(seed).choice(gap, size=(repeats,len(rows))).mean(axis=1)
        result['work95']=np.quantile(draws,[.025,.975]).tolist()
    return result


def switch_gap(x, y, z, t):
    """Signed gap for two strict winners per dataset in cutoff order."""
    return ((x != z) + (y != t) - (x != y) - (z != t)) / 2


def label_sensitivity(rectangles, counts):
    """Stress the original strict rectangles. Never reselect or impute missing ones."""
    touched = {kind: defaultdict(lambda: defaultdict(lambda: [0, 0]))
               for kind in ('dataset', 'model')}
    # Per-work integer sums avoid floating-point tie breaking by panel order.
    loss = defaultdict(lambda: defaultdict(int))
    joint = defaultdict(lambda: defaultdict(int))
    for w, d1, d2, a, b, x, y, z, t in rectangles:
        gap = int(switch_gap(x,y,z,t))
        for kind, labels in [('dataset', (d1,d2)), ('model', (a,b))]:
            for label in labels:
                row = touched[kind][label][w]
                row[0] += 1
                row[1] += gap
        # If the untouched winner is constant, the worst gap is zero.
        # If it changes, the affected dataset can mirror it for a gap of -1.
        left, right = gap + (z != t), gap + (x != y)
        loss[d1][w] += left
        loss[d2][w] += right
        # When both labels are affected the total loss is gap + 1.
        joint[d1,d2][w] += gap + 1 - left - right

    def weighted(sums):
        return fsum(v / counts[w][0] for w,v in sums.items()) / len(counts)

    def omit(rows):
        remaining = []
        for w,(n,ds,co) in counts.items():
            removed, signed = rows.get(w, (0,0))
            if n > removed:
                remaining.append(((ds-co)/2 - signed) / (n-removed))
        return dict(affectedWorks=len(rows), retainedWorks=len(remaining),
                    removedPanels=sum(v[0] for v in rows.values()),
                    difference=fsum(remaining)/len(remaining) if remaining else None)

    deletions = {kind: {k:omit(group[k]) for k in sorted(group)}
                 for kind,group in touched.items()}
    labels = sorted(loss)
    singles = {d:weighted(loss[d]) for d in labels}
    pairs = {k:weighted(v) for k,v in joint.items()}
    base = weighted({w:(ds-co)/2 for w,(_,ds,co) in counts.items()})
    def floor(keys):
        return base - fsum(singles[d] for d in keys) - fsum(
            pairs.get(pair,0) for pair in combinations(keys,2))

    bounds = {}
    for k in range(1, min(3,len(labels))+1):
        value, keys = min((floor(s),s) for s in combinations(labels,k))
        bounds[str(k)] = dict(labels=list(keys), lower=value)

    # Unlike a per-rectangle bound, this uses one consistent ordering of
    # methods for each affected dataset at a cutoff, even in overlapping panels.
    common = sorted(labels, key=lambda d: (-len(touched['dataset'][d]), d))[:4]
    changed = defaultdict(int)
    for w, d1, d2, a, b, x, y, z, t in rectangles:
        if d1 in common:
            x, y = a < b, a > b
        if d2 in common:
            z, t = a < b, a > b
        changed[w] += switch_gap(x,y,z,t)
    return dict(omitOne=deletions, datasetBounds=bounds,
                reverseOrder=dict(labels=common, difference=weighted(changed)))


def matched(blocks, cutoffs=(10,20), omit=(), *, inspect=None, stress=False):
    """Use a complete observed rectangle, holding the table and stored conditions fixed.

    Only evaluation datasets and NDCG cutoffs vary. Duplicated coordinates are
    ambiguous. Ties in any of four corners remove the rectangle on both axes.
    """
    if len(cutoffs)!=2 or cutoffs[0]==cutoffs[1]:
        raise ValueError('Two distinct cutoffs required')
    metrics = tuple('NDCG@'+str(k) for k in cutoffs)
    panels = defaultdict(dict)
    for b in blocks:
        if b['metric'] not in metrics or b['direction']!='higher' or not specified(b['dataset']):
            continue
        key = tuple(b[k] for k in ('work','source','table','domain','task','candidates',
                                    'split','preprocessing','language','backbone','trainingCondition'))
        coord = b['dataset'],b['metric']
        slot = panels[key]
        slot[coord] = None if coord in slot else b

    counts = {k:defaultdict(lambda:[0,0,0]) for k in ('all','specified','withoutPanelMatches',
                                                               'margin1pct','margin5pct')}
    tied = 0
    rectangles = []
    for key, slots in panels.items():
        work = key[0]
        available = {d for d,_ in slots if all(slots.get((d,m)) for m in metrics)}
        for d1,d2 in combinations(sorted(available),2):
            corners = [slots[d,m] for d in (d1,d2) for m in metrics]
            fully_specified = all(specified(v) for v in key[4:8]) and all(not b.get('inferredFields') for b in corners)
            values = [dict(b['rows']) for b in corners]
            for a,b in combinations(sorted(set.intersection(*(set(v) for v in values))),2):
                if any(v[a]==v[b] for v in values):
                    tied += 1
                    continue
                x,y,z,t = (v[a]>v[b] for v in values)
                ds = int(x!=z)+int(y!=t)
                cutoff = int(x!=y)+int(z!=t)
                if stress:
                    rectangles.append((work,d1,d2,a,b,x,y,z,t))
                if inspect is not None:
                    inspect(corners, values, a, b, ds, cutoff)
                # Relative to the larger magnitude in each cell pair. Strict
                # winners ensure a nonzero denominator, even for zero scores.
                margin = min(abs(v[a]-v[b])/max(abs(v[a]),abs(v[b])) for v in values)
                for label, accepted in [('all', True), ('specified', fully_specified),
                                        ('withoutPanelMatches', work not in omit),
                                        ('margin1pct', margin >= .01), ('margin5pct', margin >= .05)]:
                    if accepted:
                        row = counts[label][work]
                        row[0] += 1
                        row[1] += ds
                        row[2] += cutoff
    result = dict(cutoffs=list(cutoffs), tiedPanelsExcluded=tied,
                  **{name:summarize(group) for name,group in counts.items()})
    if stress and rectangles:
        result['labelSensitivity'] = label_sensitivity(rectangles, counts['all'])
    return result
