"""Recompute the addressed contrast directly from decimal tokens and PDF panel labels."""
from collections import defaultdict
from decimal import Decimal
from itertools import combinations
import json
from math import fsum
import numpy as np


def printed_counts(plan, readings):
    """No Arena block, alias resolution, winner or eligibility routine is used here."""
    tables = defaultdict(dict)
    for p in plan:
        groups = p.get('datasetGroups')
        if groups is not None and (set(groups) != set(p['rows']) or not all(groups.values())):
            raise ValueError('Each dataset must have a condition group')
        for dataset, methods in p['rows'].items():
            condition = groups[dataset] if groups else None
            # One printed table may span multiple address records.
            key = p['work'], p['table'], p.get('split'), p.get('backbone'), condition
            if dataset in tables[key]:
                raise ValueError('Repeated dataset in a printed table and condition')
            values = {}
            for name, (first, second) in methods.items():
                values[name] = tuple(Decimal(readings[p['url']][f'{line}:{column}'])
                                     for line,column in (first,second))
            tables[key][dataset] = values
    counts = defaultdict(lambda: [0,0,0])
    for key, datasets in tables.items():
        for left,right in combinations(datasets.values(), 2):
            for m,n in combinations(sorted(left.keys() & right.keys()), 2):
                signs = [a.compare(b) for row in (left,right) for a,b in zip(row[m],row[n])]
                if 0 in signs:
                    continue
                x,y,z,t = signs
                row = counts[key[0]]
                row[0] += 1
                row[1] += (x != z) + (y != t)
                row[2] += (x != y) + (z != t)
    return dict(counts)


def author_groups(counts, manifest, seed=42, draws=5000):
    """Weight observed author components equally. Missing author lists cannot show isolation."""
    authors = {}
    from www_author_links import author_records
    for item, keys in author_records(manifest):
        work = 'arxiv:' + item['arxivId']
        if work in counts:
            authors[work] = keys
    groups = []
    missing = []
    for work in sorted(counts):
        names = authors.get(work)
        if not names:
            missing.append(work)
            continue
        members = {work}
        rest = []
        for other, previous in groups:
            if other & names:
                members.update(previous)
                names = names | other
            else:
                rest.append((other,previous))
        groups = rest + [(names,members)]
    parts = sorted(sorted(works) for _,works in groups)
    def gap(w):
        total, by_dataset, by_cutoff = counts[w]
        return (by_dataset-by_cutoff)/(2*total)
    means = [fsum(map(gap,p))/len(p) for p in parts]
    result = dict(components=parts, groups=len(parts), works=len(counts)-len(missing),
                  missing=missing, difference=fsum(means)/len(parts) if parts else None,
                  draws=draws, seed=seed, group95=None)
    if len(parts)>1:
        sample = np.random.default_rng(seed).choice(means, size=(draws,len(parts))).mean(axis=1)
        result['group95'] = np.quantile(sample, [.025,.975]).tolist()
    return result
