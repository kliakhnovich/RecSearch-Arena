"""Work-level sensitivity of the NDCG contrast to incomplete method rows."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
import math
from pathlib import Path


def envelope(gaps, uncertain):
    """Keep other works fixed. Each flagged work can be absent or score anywhere in [-1,1]."""
    fixed = math.fsum(gaps[w] for w in sorted(gaps.keys() - uncertain))
    n = len(gaps.keys() | uncertain)
    if not n:
        raise ValueError('No works for selection analysis')
    # Adding -1 (or +1) can only decrease (increase) a mean in this range.
    # Thus including every uncertain work attains both worst-case endpoints.
    return dict(affected=sorted(uncertain), retained=len(uncertain & gaps.keys()),
                additional=len(uncertain - gaps.keys()), denominator=n,
                lower=(fixed-len(uncertain))/n, upper=(fixed+len(uncertain))/n)


def analyze(screen, study):
    counts = study['workCounts']
    gaps = {w:(ds-cut)/(2*n) for w,(n,ds,cut) in counts.items()}
    if not gaps or not math.isclose(math.fsum(gaps.values())/len(gaps),study['difference'],abs_tol=1e-12):
        raise ValueError('Inconsistent per-work contrast')
    tables = defaultdict(list)
    for row in screen:
        if row['metric'] not in ('NDCG@10','NDCG@20') or (row['conflict'] and not row['filtered']):
            raise ValueError('Invalid pre-filter record')
        tables[row['work'],row['source'],row['table']].append(row)
    # Deliberately ignore protocol, ties and method overlap. The mask is
    # conservative for edits to rows within the recorded table coordinates.
    eligible = set()
    flagged = {'conflict':set(),'filtered':set()}
    for (work,_,_), rows in tables.items():
        ten, twenty = ({r['dataset'] for r in rows if r['metric']==m} for m in ('NDCG@10','NDCG@20'))
        if len(ten & twenty)<2:
            continue
        eligible.add(work)
        for field in flagged:
            if any(r[field] for r in rows):
                flagged[field].add(work)
    if not gaps.keys() <= eligible:
        raise ValueError('A matched work is absent from the pre-filter screen')
    return dict(works=len(gaps), coordinates=len(screen), opportunityWorks=len(eligible),
                difference=study['difference'], outside=sorted(eligible-gaps.keys()),
                **{k:envelope(gaps, v) for k,v in flagged.items()},
                allOutside=envelope(gaps,eligible-gaps.keys()))


def added_capacity(screen):
    """Upper bound on new rectangles if excluded rows can only add methods.

    Hold table coordinates, retained identities, ties and existing rectangles
    fixed. Each method pair needs four scores. Ignore missing dataset labels
    and strict-winner requirements on the new pairs to err on the high side.
    """
    tables = defaultdict(lambda: defaultdict(list))
    for r in screen:
        names, n = r['accepted'], r['excluded']
        if (type(n) is not int or n < 0 or (n and not r['filtered']) or len(set(names)) != len(names)
                or len(r['protocol']) != 7 or r['direction'] != 'higher'):
            raise ValueError('Invalid recovery screen or unexpected direction for NDCG')
        table = (r['work'], r['source'], r['table'], *r['protocol'])
        tables[table][r['dataset'], r['metric']].append(r)
    capacity = defaultdict(int)
    for (work, *_), slots in tables.items():
        for datasets in combinations(sorted({d for d, _ in slots}), 2):
            corners = [slots.get((d, m), []) for d in datasets for m in ('NDCG@10', 'NDCG@20')]
            if not all(corners) or not any(r['excluded'] for c in corners for r in c):
                continue
            # At most one usable block per coordinate. For multiple possible
            # blocks allow the largest size and subtract no existing pairs.
            maximum = min(max(len(r['accepted']) + r['excluded'] for r in c) for c in corners)
            common = 0
            if all(len(c) == 1 for c in corners):
                common = len(set.intersection(*(set(c[0]['accepted']) for c in corners)))
            # Pairs among common methods cannot be added even when originally
            # tied, since all their scores stay fixed.
            extra = math.comb(maximum, 2) - math.comb(common, 2)
            if extra:
                capacity[work] += extra
    return dict(sorted(capacity.items()))


def addition_bounds(counts, capacity):
    """Relax each new rectangle to an arbitrary signed gap in [-1, 1]."""
    if not counts or any(type(n) is not int or n < 1 for n in capacity.values()):
        raise ValueError('Expected observed works and positive capacities')
    works = sorted(counts.keys() | capacity.keys())
    def endpoint(sign):
        # Taking all possible additions at this endpoint can only move
        # the within-work mean towards sign. New works may also enter at sign.
        values = []
        for work in works:
            n, ds, cut = counts.get(work, (0, 0, 0))
            extra = capacity.get(work, 0)
            values.append(((ds-cut)/2 + sign*extra) / (n+extra))
        return math.fsum(values) / len(values)
    return dict(capacity=capacity, maxAdded=sum(capacity.values()), denominator=len(works),
                additional=len(capacity.keys()-counts.keys()), lower=endpoint(-1), upper=endpoint(1))


def check_screen(screen, blocks):
    """Match the accepted part of the pre-filter inventory to the study coordinates."""
    def key(r, protocol, names):
        return (r['work'], r['source'], r['table'], r['dataset'], r['metric'], r['direction'],
                *protocol, tuple(sorted(names)))

    before = Counter(key(r, r['protocol'], r['accepted']) for r in screen if len(r['accepted']) >= 2)
    fields = ('task', 'candidates', 'split', 'preprocessing', 'language', 'backbone', 'trainingCondition')
    after = Counter(key(b, [b[k] for k in fields], [m for m, _ in b['rows']]) for b in blocks
                    if b['domain']=='Recommendation' and b['metric'] in ('NDCG@10','NDCG@20'))
    if before != after:
        raise ValueError('Pre-filter and ranked coordinates or identities disagree')


def report(screen, statistics, blocks):
    check_screen(screen, blocks)
    study = statistics['matched']['Recommendation']['10-20']['all']
    result = analyze(screen, study)
    result['additions'] = addition_bounds(study['workCounts'], added_capacity(screen))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('audit', type=Path)
    parser.add_argument('statistics', type=Path)
    parser.add_argument('--blocks', type=Path, help='Default is blocks.json beside the audit')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    blocks = args.blocks or args.audit.with_name('blocks.json')
    data = report(json.loads(args.audit.read_bytes())['selection'], json.loads(args.statistics.read_bytes()),
                  json.loads(blocks.read_bytes()))
    args.output.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
