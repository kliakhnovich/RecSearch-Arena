"""Re-score the published choice sets from individual results, optionally checking MIRAGE."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import re
from statistics import mean
import subprocess

ROOT = Path(__file__).resolve().parents[1]
MIRAGE = 'arxiv:2607.23762'
DIGEST = 'f5f0d645f8c1d3cb7220bebcdcf9f0dc79f0337a398eb4b6b4c80b01b8368040'


def stream(root, name):
    with (root/'data'/(name+'.jsonl')).open(encoding='utf-8') as f:
        yield from map(json.loads, f)


def mirage(pdf, panel):
    if sha256(pdf.read_bytes()).hexdigest() != DIGEST:
        raise ValueError('Expected the checked edition 2607.23762v2')
    text = subprocess.check_output(['pdftotext', '-f', '7', '-l', '7', '-layout', pdf, '-'],
                                   encoding='utf-8')
    headings = ' '.join(text.split())
    if ('Beauty Sports Toys CDs' not in headings or ' '.join(['H@10 H@20 N@10 N@20']*4) not in headings
            or 'Table 2: Main results on four datasets (%' not in headings):
        raise ValueError('Verify the PDF table headings')
    expected = {}
    for model in {m for _, _, m in panel}:
        lines = [line for line in text.splitlines() if model in line.split()]
        if len(lines) != 1:
            raise ValueError('Ambiguous row for '+model)
        values = re.findall(r'(\d+\.\d+)\s*±\s*\d+\.\d+', lines[0])
        datasets = ('Beauty', 'Sports and Outdoors', 'Toys and Games', 'CDs and Vinyl')
        coords = [('Amazon 2014 '+d, metric, model) for d in datasets
                  for metric in ('HR@10', 'HR@20', 'NDCG@10', 'NDCG@20')]
        expected.update(zip(coords, map(float, values), strict=True))
    if not expected or panel != expected:
        raise ValueError('Released scores differ from MIRAGE Table 2')
    print(f'Checked {len(panel)} eligible means on PDF page 7.')


def credit(values, chosen, direction):
    if direction not in ('higher', 'lower') or not chosen or not set(chosen) <= values.keys():
        raise ValueError('Invalid choice or direction')
    return mean(.5 if values[a] == v else float((values[a] > v) == (direction == 'higher'))
                for a in chosen for b, v in values.items() if a != b)


def replay(root, pdf=None):
    report = json.loads((root/'reports/refit.json').read_bytes())['testChoices']
    experiments = {e['experiment_id']: e for e in stream(root, 'experiments')}
    models = {r['model_id']: r['name'] for r in stream(root, 'models')}
    rows = report['observations']
    selected = {row['experiment_id']: set(row['pool']) for row in rows}
    if not rows or len(selected) != len(rows):
        raise ValueError('Expected distinct held-out blocks')
    values = defaultdict(dict)
    for r in stream(root, 'results'):
        key, method = r['experiment_id'], models[r['model_id']]
        if key in selected and method in selected[key]:
            if method in values[key]:
                raise ValueError('Duplicate score')
            values[key][method] = r['value']
    panel, points = {}, defaultdict(list)
    for row in rows:
        key = row['experiment_id']
        exp = experiments[key]
        if (row['work'] != exp['source_id'] or selected[key] != values[key].keys()
                or any(row[k] != exp[k] for k in ('dataset', 'metric'))):
            raise ValueError('Experiment or pool mismatch')
        scores = {k: credit(values[key], v, exp['direction']) for k, v in row['picks'].items()}
        if not all(isclose(v, row['scores'][k], abs_tol=1e-12) for k, v in scores.items()):
            raise ValueError('Choice credit mismatch at '+key)
        points[row['work']].append(scores)
        if row['work'] == MIRAGE:
            if exp['source_table'] != 'Table 2' or exp['pdf_page'] != 7:
                raise ValueError('Unexpected MIRAGE table')
            panel.update({(exp['dataset'], exp['metric'], m): v for m, v in values[key].items()})
    print(f'{len(rows)} experiments in {len(points)} works')
    for method, result in report['btMinus'].items():
        same = sum(row['picks']['bt'] == row['picks'][method] for row in rows)
        delta = {w: mean(r['bt']-r[method] for r in group) for w, group in points.items()}
        omit = mean(v for w, v in delta.items() if w != MIRAGE)
        if (same != result['sameBlocks'] or not isclose(mean(delta.values()), result['mean'], abs_tol=1e-12)
                or not isclose(omit, result['omitTestWork'][MIRAGE], abs_tol=1e-12)):
            raise ValueError('Different selector summary')
        print(f'BT minus {method}: {same} identical pick sets. Gap {100*mean(delta.values()):.3f} points, '
              f'{100*omit:.3f} without MIRAGE. Group interval {result["clustered95"]} in fractions.')
    if pdf:
        mirage(pdf, panel)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--pdf', type=Path)
    replay(ROOT, cli.parse_args().pdf)
