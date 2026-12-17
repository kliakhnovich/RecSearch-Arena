"""Cumulative sensitivity of the published Recommendation NDCG 10/20 contrast."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

from validate_rankings import specified
from www_matched import matched, summarize
from www_method_names import classify, project


STEPS = ('all', 'specified', 'setting', 'edition', 'names', 'overlap', 'alerts', 'margin')


# Source follow-up selected after tracing the remaining cutoff switch.
# This is a table exclusion, not a judgment about the work's other tables.
CASE = dict(work='arxiv:2603.13253', table='Table 3', page=11,
            url='https://arxiv.org/pdf/2603.13253v1#page=11',
            pdfSha256='364461246e5077a04abd4dc3482991f1a27de5d3604d821eb9753d506f7d39b7',
            basis='Paragraph above Table 3. Candidate user counts match, user identities vary by algorithm.',
            selectedAfter='Tracing the remaining cutoff switch')


def flagged(b):
    return all(b[k] == CASE[k] for k in ('work', 'table', 'url'))


def corroborated(original, headers, conferences):
    """Require every original strict rectangle in the work to match a traced edition."""
    primary = headers['eligible']['workCounts']
    secondary = conferences['eligible']['workCounts']
    if primary.keys() & secondary.keys() or primary | secondary != original:
        raise ValueError('Source cohorts do not partition the original rectangles')
    complete = set()
    for cohort, report in [(primary, headers), (secondary, conferences['linked'])]:
        if any(cohort.get(w) != row for w, row in report['eligible'].get('workCounts', {}).items()):
            raise ValueError('Unexpected linked cohort')
        eligible = report['eligible'].get('workCounts', {})
        for key in ('tested', 'exact'):
            subset = report[key].get('workCounts', {})
            for w, row in subset.items():
                if w not in eligible or len(row) != 3 or any(
                        n < 0 or n > bound for n, bound in zip(row, eligible[w])) or (
                        row[0] == eligible[w][0] and row != eligible[w]):
                    raise ValueError('Inconsistent edition counts')
                if key == 'exact' and row == original[w]:
                    complete.add(w)
            eligible = subset
    return complete


def screen(blocks, editions, overlaps, alerts):
    """Visit only original strict rectangles. Never free a duplicate coordinate."""
    counts = {step: defaultdict(lambda: [0, 0, 0]) for step in STEPS}
    policies = defaultdict(set)
    sensitivity = {step: defaultdict(lambda: [0, 0, 0]) for step in ('all', 'margin')}
    cells = set()
    retained_cells = set()
    for block in blocks:
        block['matching'] = {name for name, label in block['labels'].items()
                             if classify(name, label) in ('literal', 'citation')}

    def inspect(corners, values, a, b, ds, cutoff):
        first = corners[0]
        work = first['work']

        exclude = any(map(flagged, corners))

        def add(step):
            targets = [counts[step]]
            if step in sensitivity and not exclude:
                targets.append(sensitivity[step])
            for target in targets:
                row = target[work]
                row[0] += 1
                row[1] += ds
                row[2] += cutoff

        add('all')
        if any(c.get('inferredFields') for c in corners) or not all(
                specified(first[k]) for k in ('task', 'candidates', 'split', 'preprocessing')):
            return
        add('specified')
        policies[work].add(first['candidates'])
        if not first['url'] or len({(c['url'], c['panelAxis'], c['panelValue']) for c in corners}) != 1:
            return
        add('setting')
        if work not in editions:
            return
        add('edition')
        if any(not {a, b} <= c['matching'] for c in corners):
            return
        add('names')
        if work in overlaps:
            return
        add('overlap')
        if work in alerts:
            return
        add('alerts')
        if any(abs(v[a]-v[b])/max(abs(v[a]), abs(v[b])) < .05 for v in values):
            return
        add('margin')
        used = {(c['experimentId'], m) for c in corners for m in (a, b)}
        cells.update(used)
        if not exclude:
            retained_cells.update(used)

    baseline = matched(blocks, inspect=inspect)
    for key in ('all', 'specified'):
        if baseline[key].get('workCounts', {}) != counts[key]:
            raise ValueError('Matched cohort drift')
    retained = counts['margin'].keys()
    original = counts['all']
    followup = dict(**CASE, experimentIds=sorted(b['experimentId'] for b in blocks if flagged(b)),
                    distinctCells=len(cells), retainedCells=len(retained_cells),
                    withoutTable={k: summarize(rows) for k, rows in sensitivity.items()})
    return dict(populationFollowup=followup, order=list(STEPS), stages={k: summarize(rows) for k, rows in counts.items()},
                candidateLabels={w: sorted(policies[w]) for w in sorted(policies)},
                retainedOriginal=summarize({w: original[w] for w in retained}),
                excludedOriginal=summarize({w: row for w, row in original.items() if w not in retained}))


def analyze(data, reports):
    def read(name):
        return json.loads((reports / (name + '.json')).read_bytes())

    original = read('statistics')['matched']['Recommendation']['10-20']['all']['workCounts']
    editions = corroborated(original, read('headercheck'), read('counterparts'))
    checks = read('metric_consistency')
    alerts = {r['work'] for r in checks['warnings'] + checks['prefix']['warnings']}
    alerts.update(checks['ndcgBands']['10-20']['incompatibleWorks'])
    blocks = project(data)
    with (data / 'experiments.jsonl').open('rb') as stream:
        for b, e in zip(blocks, map(json.loads, stream), strict=True):
            if b['url'] != e['source_url'] or bool(e['panel_axis']) != bool(e['panel_value']):
                raise ValueError('Inconsistent source or table setting')
            b.update(experimentId=e['experiment_id'], panelAxis=e['panel_axis'], panelValue=e['panel_value'])
    result = screen([b for b in blocks if b['domain'] == 'Recommendation'],
                    editions, set(checks['overlapWorks']), alerts)
    if result['stages']['all']['workCounts'] != original:
        raise ValueError('Main study and cumulative screen use different rectangles')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path)
    parser.add_argument('reports', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(analyze(args.data, args.reports), indent=2, allow_nan=False) + '\n')
