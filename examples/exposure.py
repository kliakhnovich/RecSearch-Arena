"""Recompute the three publication-based selectors using only the standard library."""
import argparse
from collections import defaultdict
import json
from math import isclose
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
RULES = ('frequency', 'rare', 'recent')


def select(rows, support):
    """Use names and the retained update days only. Preserve all tied choices."""
    pool = sorted({name for name in rows if name in support})
    if len(pool) < 3:
        return {}
    frequency = {n: len(support[n]) for n in pool}
    first = {n: min(support[n].values()) for n in pool}
    return {rule: [n for n in pool if scores[n] == best(scores.values())]
            for rule, scores, best in [('frequency', frequency, max),
                                        ('rare', frequency, min), ('recent', first, max)]}


def score(choices, values, direction):
    sign = {'higher': 1, 'lower': -1}[direction]
    return mean(.5 if values[n] == other else int(sign * values[n] > sign * other)
                for n in choices for name, other in values.items() if name != n)


def verify(data, study, show=None):
    """Independent check of the dated task pool. Historical score magnitudes are never read."""
    dates = {}
    for d in map(json.loads, (data/'dates.jsonl').read_text().splitlines()):
        if d['authorOverlaps'] is not None and d['published'] and d['updated'] and d['published'][:10] <= d['updated'][:10]:
            dates['arxiv:'+d['arxivId']] = d['published'][:10], d['updated'][:10], set(d['authorOverlaps'])
    blocks = json.loads((data/'blocks.json').read_bytes())
    if any(b['experimentOrigins'] for b in blocks):
        raise ValueError('This example requires a snapshot without additional origin links')
    indexed = defaultdict(list)
    for b in blocks:
        if b['work'] != b['source'] or b['work'] not in dates:
            continue
        key = b['domain'], b['task']
        if all(s and s.strip() and not any(x in s.lower() for x in
               ('unspecified','not reported','paper-defined')) for s in key):
            indexed[key].append(b)

    by_work = defaultdict(list)
    example = None
    for context, group in indexed.items():
        # One vote per work regardless of table width or number of repetitions.
        names = defaultdict(set)
        for b in group:
            if len(b['rows']) > 1:
                names[b['work']].update(n for n, _ in b['rows'])
        histories = {}
        for b in group:
            target = b['work']
            day, _, peers = dates[target]
            if day[:4] != '2026':
                continue
            start = f"2026-{1+3*((int(day[5:7])-1)//3):02d}-01"
            if target not in histories:
                omit = {target}
                while True:
                    before = len(omit)
                    for pair in study['exactPanelOverlapWorkPairs']:
                        if omit.intersection(pair):
                            omit.update(pair)
                    if len(omit) == before:
                        break
                support = defaultdict(dict)
                for work, methods in names.items():
                    _, last, _ = dates[work]
                    if last < start and work not in omit and work not in peers:
                        for method in methods:
                            support[method][work] = last
                histories[target] = support
            support = histories[target]
            values = {n: v for n, v in b['rows'] if n in support}
            picks = select(values, support)
            if not picks:
                continue
            by_work[target].append({r: score(picks[r], values, b['direction']) for r in RULES})
            if target == show and example is None:
                example = dict(work=target, before=start, context=context, url=b['url'],
                               dataset=b['dataset'], metric=b['metric'], direction=b['direction'],
                               choices=picks, candidates=[
                                   dict(name=n, works=len(support[n]), firstUpdate=min(support[n].values()),
                                        testScore=v) for n,v in sorted(values.items())])
    if show and example is None:
        raise ValueError('No scorable block for '+show)
    expected = study['domainTask']
    if (len(by_work) != expected['scoredWorks']
            or set(by_work) != {w['work'] for w in expected['workSupport']}):
        raise ValueError('Different set of scored works')
    totals = defaultdict(list)
    for w in expected['workSupport']:
        values = by_work[w['work']]
        if len(values) != w['scoredBlocks']:
            raise ValueError('Block count changed for '+w['work'])
        for rule in RULES:
            result = mean(row[rule] for row in values)
            if not isclose(result, w['meanFractionalWinRate'][rule], abs_tol=1e-12):
                raise ValueError('Unexpected '+rule+' score for '+w['work'])
            totals[rule].append(result)
    means = {r:mean(results) for r,results in totals.items()}
    for rule, value in means.items():
        if not isclose(value, expected['meanFractionalWinRate'][rule], abs_tol=1e-12):
            raise ValueError('Unexpected overall score for '+rule)
    return dict(works=len(by_work), blocks=sum(map(len,by_work.values())), means=means, example=example)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', help='Show the first scorable block for a canonical arxiv: identifier')
    args = parser.parse_args()
    stats = json.loads((ROOT/'reports/statistics.json').read_bytes())
    print(json.dumps(verify(ROOT/'data', stats['shortlist'], args.work), indent=2))
