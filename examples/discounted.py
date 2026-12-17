"""Reproduce the two MovieLens comparisons from the original TD3 columns."""
from decimal import Decimal
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from www_metric_consistency import feasible

URL = 'https://arxiv.org/pdf/2502.02854v2#page=6'
PDF = '44c6b029e61ee48ffdf720932de7eebd3fa66a7ecbe95bb32be21e7c7adc2238'
DATASETS = ('ML-100k', 'ML-1M')
COLUMNS = ('Full-Data', 'TD3')
METRICS = ('HR@10','HR@20','NDCG@10','NDCG@20')


def rows(table):
    with (ROOT/'data'/(table+'.jsonl')).open('rb') as f:
        for line in f:
            yield json.loads(line, parse_float=Decimal)


def main():
    experiments = {}
    conditions = set()
    for e in rows('experiments'):
        if (e['source_url']!=URL or e['source_table']!='Table 2'
                or e['reported_dataset'] not in DATASETS or e['metric'] not in METRICS):
            continue
        if e['pdf_sha256'] != PDF or e['direction']!='higher' or e['inferred_fields']:
            raise ValueError('Check the edition and protocol before comparing scores')
        conditions.add(tuple(e[k] for k in ('task','split','preprocessing','candidates','language',
                                            'training_condition','panel_axis','panel_value','backbone')))
        experiments[e['experiment_id']] = e['reported_dataset'],e['metric']
    if (len(conditions)!=1 or len(experiments)!=8 or len(set(experiments.values()))!=8
            or next(iter(conditions))[1]!='Per-user leave-one-out'):
        raise ValueError('Expected eight unambiguous single-target blocks')
    scores = {}
    for r in rows('results'):
        if r['experiment_id'] in experiments and r['label'] in COLUMNS:
            key = (*experiments[r['experiment_id']], r['label'])
            if key in scores:
                raise ValueError(f'Duplicate cell {key}')
            scores[key] = r['value']
    print('Table 2 on the printed percentage scale',URL)
    for dataset in DATASETS:
        for column in COLUMNS:
            values = [scores[dataset,m,column] for m in METRICS]
            if not feasible(values,10,20):
                raise ValueError('Incompatible single-target scores')
            a,b = values[2:]
            print(dataset,column,f'NDCG@10 {a:.2f}, NDCG@20 {b:.2f}, ranks 11-20 {b-a:.2f}')


if __name__ == '__main__':
    main()
