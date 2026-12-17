"""Resolve settings within six PDF grids without updating the frozen graph."""
import argparse
from collections import Counter, defaultdict
import csv
from decimal import Decimal
from itertools import combinations, product
import json
from pathlib import Path

from www_row_retention import records, stored_rows

# Table, physical page, panel value, datasets, metrics, ranked / printed rows.
SHARED = ('Appliances', 'Arts', 'Pantry', 'Scientific', 'Dianping', 'Yelp')
ALL = SHARED + ('Games', 'Movies', 'Software')
REC = ('HR@10', 'MRR@10')
GRIDS = {
    'H014b': (3, 6, 'Full target split', ALL, REC, 7, 10),
    'H014c': (4, 6, '10% of target split', SHARED, REC, 7, 10),
    'H032b': (6, 12, '5%', ('MAIR',), ('NDCG@10',), 4, 22),
    'H032c': (7, 12, '10%', ('MAIR',), ('NDCG@10',), 4, 22),
    'H032d': (8, 13, '40%', ('MAIR',), ('NDCG@10',), 4, 22),
    'H039a': (2, 6, 'Qwen3-Reranker-8B', ('FRESCO',), ('MAP', 'MRR@10', 'NDCG@10'), 4, 10),
}
SEMANTIC = {'BERT ∧': 'BERT4Rec', 'GRU ∧': 'GRU4Rec', 'SAS ∧': 'SASRec'}
FRESCO = {'Point-wise Finetuning': 'point', 'List-wise Finetuning': 'list',
          **{f'Pareto Solution {n}': f'pareto{n}' for n in range(1, 5)}}


def resolve(grid, label, reference):
    """Match only within a source. The ERA reference is its own 20% MAIR table."""
    if grid in ('H014b', 'H014c') and label in SEMANTIC:
        base = SEMANTIC[label]
        return 'local:H014:semantic:' + base, base + ' (RecPFN sentence embeddings)'
    if grid == 'H039a' and label in FRESCO:
        return 'local:H039:Qwen3-8B:' + FRESCO[label], label + ' (FRESCO, Qwen3-Reranker-8B)'
    if grid in ('H032b', 'H032c', 'H032d'):
        key = label.replace('Emb. Adapter (', 'Embedding Adapter (')
        if key in reference and not key.startswith('Zero-shot'):
            return reference[key]
    raise ValueError(f'Unrecognized variant in {grid}: {label}')


def unique(rows, key):
    result = {}
    for row in rows:
        k = row[key]
        if k in result:
            raise ValueError('Duplicate ' + key + ' ' + k)
        result[k] = row
    return result


def expand(grid, cells, ranked, raw, names, reference):
    labels = unique(cells, 'label')
    retained = unique(ranked, 'label')
    stored = unique(raw, 'label')
    if (stored.keys() != labels.keys() or not retained.keys() < labels.keys()
            or (len(retained), len(labels)) != GRIDS[grid][-2:]):
        raise ValueError('Unexpected label inventory in ' + grid)
    result = []
    for label, cell in sorted(labels.items()):
        score = Decimal(cell['printed'])
        if not score.is_finite() or score != Decimal(str(stored[label]['value'])):
            raise ValueError('Source score mismatch for ' + label)
        if label in retained:
            mid = retained[label]['model_id']
            name = names[mid]
            if score != Decimal(str(retained[label]['value'])):
                raise ValueError('Ranked score mismatch for ' + label)
            if grid.startswith('H032') and (not label.startswith('Zero-shot (')
                                            or (mid, name) != reference.get(label)):
                raise ValueError('Unexpected ERA control')
        else:
            mid, name = resolve(grid, label, reference)
        result.append(dict(**cell, model_id=mid, name=name, retained=int(label in retained),
                           stored_model=stored[label].get('model') or ''))
    for field in ('model_id', 'name'):
        unique(result, field)
    return result


def outcomes(rows):
    for a, b in combinations(sorted(rows, key=lambda x: x['model_id']), 2):
        x, y = Decimal(a['printed']), Decimal(b['printed'])
        yield dict(experiment=a['experiment'], left=a['model_id'], right=b['model_id'],
                   left_score=a['printed'], right_score=b['printed'],
                   winner=a['model_id'] if x > y else b['model_id'] if y > x else 'tie',
                   added=int(not (a['retained'] and b['retained'])))


def study(data):
    sample = {p['key']: p for p in json.loads((data/'holdout/sample.json').read_bytes())['sample']}
    pins = json.loads((data/'holdout/observations.json').read_bytes())
    grouped = defaultdict(list)
    addresses = set()
    with (data/'variant-sources.csv').open(encoding='utf-8', newline='') as stream:
        for cell in csv.DictReader(stream):
            grid = cell['grid']
            key = grid[:4]
            url = sample[key]['pdf'] + '#page=' + str(GRIDS[grid][1])
            pos = (url, int(cell['line']), int(cell['column']))
            if (cell['pdf'] != url or cell['sha256'] != pins[key]['sha256']
                    or pos in addresses or min(pos[1:]) < 1):
                raise ValueError('Invalid or duplicate source coordinates ' + str(pos))
            addresses.add(pos)
            grouped[cell['experiment']].append(cell)
    exps = {}
    refs = []
    for e in records(data, 'experiments'):
        if (e['source_id'] == sample['H032']['source'] and e['source_table'] == 'Table 2'
                and e['dataset'] == 'MAIR' and e['metric'] == 'NDCG@10'
                and e['direction'] == 'higher' and e['panel_value'] == '20%'):
            refs.append(e['experiment_id'])
        if e['experiment_id'] in grouped:
            exps[e['experiment_id']] = e
    anchor, = refs
    models = {r['model_id']: r['name'] for r in records(data, 'models')}
    ranked = defaultdict(list)
    for r in records(data, 'results'):
        if r['experiment_id'] in grouped or r['experiment_id'] == anchor:
            ranked[r['experiment_id']].append(r)
    reference = {label: (r['model_id'], models[r['model_id']])
                 for label, r in unique(ranked[anchor], 'label').items()}
    if len(set(reference.values())) != 22:
        raise ValueError('Incomplete MAIR reference')
    raw = stored_rows(data, set(grouped))
    pending = {(g, ds, m) for g, (_, _, _, sets, metrics, _, _) in GRIDS.items()
               for ds, m in product(sets, metrics)}
    rows, pairs, blocks = [], [], []
    for eid, cells in sorted(grouped.items()):
        e = exps[eid]
        grid, = {r['grid'] for r in cells}
        number, page, setting = GRIDS[grid][:3]
        ds, metric = e['dataset'], e['metric']
        if ((grid, ds, metric) not in pending or e['source_id'] != sample[grid[:4]]['source']
                or e['source_table'] != f'Table {number}' or e['panel_value'] != setting
                or e['direction'] != 'higher' or e['pdf_page'] != page):
            raise ValueError('Different experimental setting ' + eid)
        pending.remove((grid, ds, metric))
        full = expand(grid, cells, ranked[eid], raw[eid], models, reference)
        old = [r for r in full if r['retained']]
        scope = dict(source=e['source_id'], table=e['source_table'], setting=setting,
                     dataset=ds, metric=metric, subset='DEK' if grid=='H039a' else
                     'Avg' if grid.startswith('H032') else '')
        rows.extend(dict(**scope, **r) for r in full)
        pairs.extend(outcomes(full))
        score = lambda r: Decimal(r['printed'])
        before, after = max(map(score, old)), max(map(score, full))
        blocks.append(dict(**scope, experiment=eid, grid=grid,
                           before=[r['name'] for r in old if score(r) == before],
                           after=[r['name'] for r in full if score(r) == after],
                           bestBefore=str(before), bestAfter=str(after),
                           strictlyHigher=after > before))
    if pending:
        raise ValueError('Missing variant blocks')
    return rows, pairs, blocks


def summarize(rows, pairs, blocks):
    additions = [p for p in pairs if p['added']]
    restored = [r for r in rows if not r['retained']]
    counts = defaultdict(Counter)
    scores = {(r['experiment'], r['name']): Decimal(r['printed']) for r in rows}
    margins = {}
    for r in restored:
        eid, grid = r['experiment'], r['grid']
        x = Decimal(r['printed'])
        if grid.startswith('H014') and r['dataset'] in SHARED:
            base = SEMANTIC[r['label']]
            y = scores[eid, base]
            counts[r['setting']][('wins' if x > y else 'losses' if x < y else 'ties')] += 1
        if grid.startswith('H032') and r['label'] == 'Sym. ERA (Qwen3-8B)':
            margins[r['setting']] = str(x - scores[eid, 'Sym. ERA w/o adapt. (Qwen3-8B) [MAIR]'])
    return dict(blocks=len(blocks), sources=len({b['source'] for b in blocks}),
                tables=len({b['grid'] for b in blocks}), scores=len(rows),
                restored=len(restored), variants=len({r['model_id'] for r in restored}),
                observations=len(pairs), added=len(additions),
                distinctAddedPairs=len({(p['left'], p['right']) for p in additions}),
                higherBest=sum(b['strictlyHigher'] for b in blocks),
                affectedWorks=len({b['source'] for b in blocks if b['strictlyHigher']}),
                semanticVsIDShared=dict(counts), symmetricAdaptationDelta=margins, results=blocks)


def export(rows, path):
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--pairs', type=Path, help='Also export all within-block comparisons')
    args = parser.parse_args()
    cells, votes, details = study(args.data)
    report = summarize(cells, votes, details)
    export(cells, args.output/'variant-cells.csv')
    if args.pairs:
        export(votes, args.pairs)
    (args.output/'variants.json').write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n',
                                               encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k != 'results'}))
