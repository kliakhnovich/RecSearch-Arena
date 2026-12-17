"""Recompute the exact-label exclusions and switch gap using only two JSONL tables."""
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import combinations
import json
from pathlib import Path
from statistics import mean

FIELDS = ('publication_id','source_id','source_table','task','candidates','split',
          'preprocessing','language','backbone','training_condition')


def read(data, table):
    with (data / (table+'.jsonl')).open('rb') as stream:
        for line in stream:
            yield json.loads(line, parse_float=Decimal)


def tables(data):
    groups, values = defaultdict(dict), defaultdict(dict)
    for e in read(data, 'experiments'):
        name = e['dataset']
        if e['domain'] != 'Recommendation' or not name.strip() or any(
            x in name.lower() for x in ('unspecified','not reported','paper-defined')
        ):
            continue
        table = groups[tuple(e[k] for k in FIELDS)]
        coord = name, e['metric'], e['direction']
        table[coord] = None if coord in table else e['experiment_id']
    for r in read(data,'results'):
        scores = values[r['experiment_id']]
        if r['model_id'] in scores:
            raise ValueError('Repeated method in a block')
        scores[r['model_id']] = r['value']
    for key, group in groups.items():
        yield key, {k:values[e] for k,e in group.items() if e is not None}


def overlaps(groups):
    # Index both models' scores together. No task or candidate field in the
    # fingerprint. The publication and settings still delimit each table.
    seen, common = defaultdict(list), defaultdict(set)
    for table, rows in groups:
        if len(rows) < 4:
            continue
        for coord, scores in rows.items():
            # Declared NDCG percentage columns in MIRAGE, Table 2.
            percent = (table[1:3] == ('arxiv:2607.23762','Table 2')
                       and coord[1] in ('NDCG@10','NDCG@20'))
            items = [(m, v/100 if percent else v) for m,v in sorted(scores.items())]
            for (a,x),(b,y) in combinations(items,2):
                if x == y or x in (0,1) or y in (0,1):
                    continue
                peers = seen[a,b,coord,x,y]
                for peer in peers:
                    if table[0] != peer[0]:
                        common[table,peer,a,b].add(coord)
                peers.append(table)
    return {tuple(sorted((t[0],u[0]))) for (t,u,_,_),coords in common.items()
            if len(coords)>=4 and len({c[0] for c in coords})>=2 and len({c[1] for c in coords})>=2}


def switches(groups):
    # Store only strict outcomes. A rectangle needs the same two methods at
    # both cutoffs on each of two datasets in the same source and setting.
    totals = defaultdict(Counter)
    for table, rows in groups:
        matched = defaultdict(list)
        for d in sorted({k[0] for k in rows}):
            x,y = [rows.get((d,'NDCG@'+str(k),'higher'),{}) for k in (10,20)]
            for a,b in combinations(sorted(x.keys() & y.keys()),2):
                if x[a] != x[b] and y[a] != y[b]:
                    matched[a,b].append((x[a]>x[b],y[a]>y[b]))
        for outcomes in matched.values():
            for (x,y),(z,t) in combinations(outcomes,2):
                totals[table[0]].update(rectangles=1, dataset=(x!=z)+(y!=t), cutoff=(x!=y)+(z!=t))
    return totals


def main():
    root = Path(__file__).resolve().parents[1]
    groups = list(tables(root/'data'))
    flags = overlaps(groups)
    excluded = {w for pair in flags for w in pair}
    counts = switches(groups)
    # The published report is used only after reconstruction.
    report = json.loads((root/'reports/cross_protocol.json').read_bytes())['Recommendation']
    expected = {tuple(p['work'] for p in r['panels']) for r in report['exact']['matches']}
    if flags != expected:
        raise ValueError('Different flagged work pairs')
    print(f'{len(flags)} flagged work pairs involving {len(excluded)} recommendation works')
    for scenario, omit in [('original',set()), ('exact',excluded)]:
        kept = [v for w,v in counts.items() if w not in omit]
        n = sum(v['rectangles'] for v in kept)
        gap = mean((v['dataset']-v['cutoff'])/(2*v['rectangles']) for v in kept)
        ref = report[scenario]['switches']
        if (len(kept), n) != (ref['works'],ref['panels']) or abs(gap-ref['difference']) > 1e-12:
            raise ValueError('Different matched contrast')
        print(f'{scenario:8} {len(kept)} works, {n:,} rectangles, gap {100*gap:.2f} points')


if __name__ == '__main__':
    main()
