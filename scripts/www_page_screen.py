"""Find scores needing a PDF check across entire tables in the frozen holdout.

This is a triage tool. An occurrence elsewhere on the page can hide an error,
and text extraction can lose digits. Never change scores or certify a winner here.
"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
from itertools import combinations
import json
from pathlib import Path
import re
import subprocess


TOKEN = re.compile(r'(?<![.0-9])[-−+]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?![.0-9])')


def positions(text):
    """One-based text line and character offsets, including repeated scores."""
    index = defaultdict(list)
    for i, line in enumerate(text.splitlines(), 1):
        for m in TOKEN.finditer(line):
            index[Decimal(m[0].replace('−', '-'))].append([i, m.start() + 1])
    return index


def extract(path, page):
    return subprocess.check_output(['pdftotext', '-layout', '-f', str(page), '-l', str(page),
                                    str(path.resolve()), '-']).decode('utf-8')


def read_page(path, observation, reader=extract):
    if hashlib.sha256(path.read_bytes()).hexdigest() != observation['sha256']:
        raise ValueError(f'PDF differs from the frozen source for {path.name}')
    page = observation.get('followupPage', observation['page'])
    return page, reader(path, page)


def classify(value, index):
    if value in index:
        return 'present', index[value]
    for alternative, status in ((value * 100, 'times100'), (value / 100, 'divided100')):
        if alternative in index:
            return status, index[alternative]
    return 'absent', []


def nearby_control(value, index):
    """Test whether a plausible, deliberately altered number also occurs."""
    if not Decimal(0) < value < Decimal(1):
        return None
    step = Decimal('0.001')
    return (value + step if value + step < 1 else value - step) in index


def method_lines(text):
    """Keep unique literal row prefixes with at least four decimal tokens."""
    rows = defaultdict(list)
    for i, line in enumerate(text.splitlines(), 1):
        hits = [m for m in TOKEN.finditer(line) if '.' in m[0]]
        if len(hits) < 4:
            continue
        prefix = ' '.join(line[:hits[0].start()].split())
        if prefix:
            rows[prefix].append((i, [Decimal(m[0].replace('−', '-')) for m in hits]))
    return {name: group[0] for name, group in rows.items() if len(group) == 1}


def order(v):
    return (v[0] > v[1]) - (v[0] < v[1])


def recover_pairs(scores, lines):
    """Require two other row addresses besides the two under test.

    All other matched rows of the same width must admit the chosen index.
    Rows with several possible positions cannot nominate a column.
    """
    panels = defaultdict(list)
    for s in scores:
        panels[s['experiment']].append(s)
    counts = Counter()
    details, traces = [], []
    for eid, block in panels.items():
        counts['possible'] += len(block) * (len(block) - 1) // 2
        groups = defaultdict(list)
        labels = [' '.join((s['label'] or '').split()) for s in block]
        multiplicity = Counter(labels)
        for s, label in zip(block, labels):
            if label in lines and multiplicity[label] == 1:
                number, values = lines[label]
                groups[len(values)].append((s, number, values))
        for group in groups.values():
            if len(group) < 4:
                continue
            for i, j in combinations(range(len(group)), 2):
                anchors = []
                candidates = []
                for k, (s, _, values) in enumerate(group):
                    if k == i or k == j:
                        continue
                    score = Decimal(str(s['value']))
                    options = [n for n, x in enumerate(values) if x == score]
                    candidates.append(options)
                    if len(options) == 1:
                        anchors.append(options[0])
                if len(anchors) < 2 or any(anchors[0] not in c for c in candidates):
                    continue
                col = anchors[0]
                pair = [group[i], group[j]]
                found = [values[col] for _, _, values in pair]
                expected = [Decimal(str(s['value'])) for s, _, _ in pair]
                is_probe = all(s['probe'] for s, _, _ in pair)
                counts['resolved'] += 1
                counts['originalProbe'] += is_probe
                counts['exact'] += found == expected
                counts['orderAgrees'] += order(found) == order(expected)
                counts['strict'] += order(found) != 0
                traces.append(dict(experiment=eid, methods=[s['model'] for s, _, _ in pair],
                                   lines=[line for _, line, _ in pair], decimal=col + 1,
                                   anchors=len(anchors), probe=is_probe))
                if found != expected:
                    details.append(dict(traces[-1], found=list(map(str, found)),
                                        expected=list(map(str, expected))))
    return dict(counts=counts, discrepancies=details, traces=traces)


def summarize(pages):
    summary = {}
    for cohort in sorted({p['cohort'] for p in pages}):
        subset = [p for p in pages if p['cohort'] == cohort]
        rows = [s for p in subset for s in p['scores']]
        controls = [r['nearby'] for r in rows if r['nearby'] is not None]
        pairs = Counter()
        for p in subset:
            pairs.update(p['pairs']['counts'])
        summary[cohort] = dict(pages=len(subset), experiments=len({s['experiment'] for s in rows}),
                               results=len(rows), statuses=Counter(s['status'] for s in rows),
                               probes=Counter(s['status'] for s in rows if s['probe']),
                               nearbyTrials=len(controls), nearbyPresent=sum(controls),
                               pairs=pairs, resolvedPages=sum(bool(p['pairs']['counts'].get('resolved'))
                                                              for p in subset),
                               repeated=sum(s['status'] == 'present' and len(s['occurrences']) > 1
                                            for s in rows),
                               flagged=[p['key'] for p in subset
                                        if any(s['status'] != 'present' for s in p['scores'])])
    return summary


def panel(e):
    return e['source_id'], e['source_table'], e['pdf_page']


def analyze(data, pdf_dir, reader=extract):
    def records(table):
        with (data / (table + '.jsonl')).open('rb') as lines:
            yield from map(json.loads, lines)
    sample = json.loads((data / 'holdout/sample.json').read_bytes())['sample']
    obs = json.loads((data / 'holdout/observations.json').read_bytes())
    experiments = {e['experiment_id']: e for e in records('experiments')}
    history = data / 'editions/metric-labels.json'
    if history.exists():
        from www_metric_labels import current_probes
        sample = current_probes(sample, json.loads(history.read_bytes()), experiments.values(), data)
    methods = {m['model_id']: m['name'] for m in records('models')}
    targets = {}
    for q in sample:
        # Keep the original table and page grouping when a linked preprint
        # places that same table on a different physical page.
        unit = panel(experiments[q['experiment']])
        if unit != (q['source'], q['table'], q['page']) or unit in targets:
            raise ValueError('Ambiguous or stale holdout target ' + q['key'])
        targets[unit] = q
    groups = defaultdict(list)
    for row in records('results'):
        unit = panel(experiments[row['experiment_id']])
        if unit in targets:
            groups[unit].append(row)

    pages = []
    for unit, q in targets.items():
        key = q['key']
        if not re.fullmatch(r'H[0-9]+', key):
            raise ValueError('Unexpected holdout identifier')
        page, text = read_page(pdf_dir / (key + '.pdf'), obs[key], reader)
        index = positions(text)
        scores = []
        for r in groups[unit]:
            eid = r['experiment_id']
            method = methods[r['model_id']]
            value = Decimal(str(r['value']))
            status, hits = classify(value, index)
            scores.append(dict(experiment=eid, model=method, label=r.get('label'), value=r['value'],
                               probe=eid == q['experiment'] and method in q['methods'],
                               status=status, occurrences=hits, nearby=nearby_control(value, index)))
        if sorted(s['model'] for s in scores if s['probe']) != sorted(q['methods']):
            raise ValueError('Missing or duplicated control pair ' + key)
        pages.append(dict(key=key, cohort=q['cohort'], source=q['pdf'], sha256=obs[key]['sha256'],
                          page=page, table=q['table'], scores=scores,
                          pairs=recover_pairs(scores, method_lines(text))))
    return dict(summary=summarize(pages), pages=pages)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path, help='data/ in the unzipped WWW release')
    parser.add_argument('pdf_dir', type=Path, help='local frozen PDFs named H001.pdf, H002.pdf, ...')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    report = analyze(args.data, args.pdf_dir)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + '\n',
                           encoding='utf-8')
    print(json.dumps(report['summary'], indent=2))
