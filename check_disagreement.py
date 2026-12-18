"""Reproduce the paper-level disagreement statistics in Section 5.

Use the comparisons table from the study ZIP or the unpacked release.
All pairs with five or more distinct papers enter the support count. Tied
papers count for support but cannot form a decisive two-paper comparison.
"""
import argparse
from collections import defaultdict
import csv
from fractions import Fraction
import json
from pathlib import Path
from statistics import mean
from zipfile import ZipFile


def comparisons(source):
    name = 'data/comparisons.jsonl'
    if source.is_dir():
        with (source / name).open('rb') as stream:
            yield from map(json.loads, stream)
    else:
        with ZipFile(source) as archive:
            path, = [p for p in archive.namelist() if p.endswith('/' + name) or p == name]
            with archive.open(path) as stream:
                yield from map(json.loads, stream)


def pair_counts(source):
    votes = defaultdict(dict)
    for row in comparisons(source):
        left, right = row['left_id'], row['right_id']
        first, second = sorted((left, right))
        group = votes[row['domain'], first, second]
        if first == second or row['work_id'] in group:
            raise ValueError('Unexpected self-pair or duplicate work')
        margin = row['left_wins'] - row['right_wins']
        group[row['work_id']] = margin if left == first else -margin
    for (domain, first, second), group in sorted(votes.items()):
        if len(group) < 5:
            continue
        w = sum(x > 0 for x in group.values())
        l = sum(x < 0 for x in group.values())
        n = w + l
        yield dict(domain=domain, first=first, second=second, papers=len(group),
                   first_wins=w, second_wins=l, ties=len(group)-n,
                   disagreement=Fraction(2*w*l, n*(n-1)) if n >= 2 else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--csv', type=Path, help='Save the per-pair results as exact fractions')
    args = parser.parse_args()
    pairs = list(pair_counts(args.source))
    if args.csv:
        with args.csv.open('w', encoding='utf-8', newline='') as stream:
            out = csv.DictWriter(stream, fieldnames=list(pairs[0]))
            out.writeheader()
            out.writerows(pairs)
    for domain in sorted({p['domain'] for p in pairs}):
        rows = [p for p in pairs if p['domain'] == domain]
        rates = [p['disagreement'] for p in rows if p['disagreement'] is not None]
        print(domain, dict(supported=len(rows), both_sides=sum(d > 0 for d in rates),
                           eligible=len(rates), mean_pct=round(float(mean(rates))*100, 1)))


if __name__ == '__main__':
    main()
