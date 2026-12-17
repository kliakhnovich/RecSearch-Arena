"""Inspect a list fixed before a test quarter and check later hits from the export."""
import argparse
from collections import defaultdict
import json
from math import comb, isclose
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
RULES = ('frequency', 'bt', 'direct')


def report(root, quarter, domain, task):
    study = json.loads((root / 'reports/statistics.json').read_bytes())
    choices = study['historicalPool']['task']['lists']
    dates = {'arxiv:' + d['arxivId']: d for d in
             map(json.loads, (root / 'data/dates.jsonl').read_bytes().splitlines())}
    blocks = json.loads((root / 'data/blocks.json').read_bytes())
    if any(b['experimentOrigins'] for b in blocks):
        raise ValueError('This example requires a snapshot without additional origin links')
    indexed = defaultdict(list)
    for b in blocks:
        if b['work'] == b['source'] and b['work'] in dates:
            indexed[b['domain'], b['task']].append(b)
    outcomes = defaultdict(lambda: defaultdict(list))
    selected = None
    for start, context, pools in choices['choices']:
        history = set()
        support = defaultdict(set)
        opponents = defaultdict(set)
        for b in indexed[tuple(context)]:
            work = b['work']
            d = dates[work]
            if d['authorOverlaps'] is None or not d['updated'] or d['updated'][:10] >= start:
                continue
            history.add(work)
            names = {name for name,_ in b['rows']}
            for name in names:
                support[name].add(work)
                opponents[name].update(names - {name})
        established = {n for n in support if len(support[n]) >= 3 and len(opponents[n]) >= 3}
        size, picks = pools['established']
        if size != len(established) or len(support) != pools['all'][0]:
            raise ValueError('Unexpected training pool size')
        for rule in RULES:
            if len(set(picks[rule]) & established) != 3:
                raise ValueError(f'Unsupported list for {rule}')
        if start == quarter and context == [domain,task]:
            selected = (size,picks,support,opponents)

        # Remove every test work linked to a training work, including transitive links.
        linked = set(history)
        while True:
            prior = len(linked)
            for pair in study['shortlist']['exactPanelOverlapWorkPairs']:
                if linked.intersection(pair):
                    linked.update(pair)
            if len(linked) == prior:
                break
        for b in indexed[tuple(context)]:
            w = b['work']
            d = dates[w]
            if not d['published'] or d['authorOverlaps'] is None or w in linked or history.intersection(d['authorOverlaps']):
                continue
            day = d['published'][:10]
            if day[:4] != start[:4] or (int(day[5:7])-1)//3 != (int(start[5:7])-1)//3:
                continue
            seen = {n:v for n,v in b['rows'] if n in support}
            if len(seen) < 3:
                continue
            best = {'higher':max,'lower':min}[b['direction']](seen.values())
            targets = {'best':{n for n,v in seen.items() if v == best}, 'present':set(seen)}
            for event, target in targets.items():
                for rule in RULES:
                    outcomes[event,rule][w].append(int(bool(target.intersection(picks[rule]))))
                miss = comb(size-len(established & target),3) / comb(size,3)
                outcomes[event,'uniform'][w].append(1-miss)

    if selected is None:
        options = [f'{day} / {d} / {t}' for day,(d,t),_ in choices['choices']]
        raise SystemExit('Available quarter, domain and task combinations\n' + '\n'.join(options))
    size, picks, support, opponents = selected
    print(f'{quarter} / {domain} / {task} / {size} established methods')
    print('Each name is followed by prior works and distinct opponents.')
    for rule in RULES:
        print(rule, ', '.join(f'{n} ({len(support[n])}, {len(opponents[n])})' for n in picks[rule]))
    group = choices['groups']['both']
    print(f"All eligible contexts combined, {group['works']} later works and {group['blocks']} blocks")
    print('Rule       Any listed method present    Best familiar method present in list')
    for rule in (*RULES,'uniform'):
        rates = []
        for event in ('present','best'):
            rows = outcomes[event,rule]
            rate = mean(mean(row) for row in rows.values())
            expected = group['established']['3'][event]['mean'][rule]
            if (len(rows) != group['works'] or sum(map(len,rows.values())) != group['blocks']
                    or not isclose(rate,expected,abs_tol=1e-12)):
                raise ValueError(f'Hit check failed for {event}, {rule}')
            rates.append(rate)
        print(f'{rule:<11}{rates[0]:>7.1%}                      {rates[1]:>7.1%}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--quarter', default='2026-10-01')
    parser.add_argument('--domain', default='Recommendation')
    parser.add_argument('--task', default='Next-item recommendation')
    args = parser.parse_args()
    report(ROOT, args.quarter, args.domain, args.task)
