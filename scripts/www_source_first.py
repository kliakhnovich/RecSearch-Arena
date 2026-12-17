"""Reproduce the source-first blind draw from the archive and previous audit lists."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import combinations
from math import comb
from random import Random
import subprocess
from hashlib import sha256
from www_configurations import before_location_correction, before_sample_exclusion
import json
from pathlib import Path
import re

SEED = 'www-source-first-20261216-a'
N = {'Recommendation': 8, 'Search': 8, 'negative': 4}
PRIOR = (
    'quality/sample.json', 'holdout/sample.json', 'headers/addresses.json',
    'counterparts/addresses.json', 'next-audit/coordinator.json', 'row-pages.json',
    'random-screen/plan.json', 'targeted-audit/plan.json', 'bright.json', 'memrec.json',
    'editions/amazon.json', 'editions/metric-labels.json', 'retrieval-audit/repair.json',
    'pilot-inventory/plan.json', 'row-retention/configurations.json',
)


def read(path):
    return json.loads(path.read_bytes())


def key(stage, work):
    return sha256(f'{SEED}|{stage}|{work}'.encode()).hexdigest()


def draw(data):
    from www_next_audit import DIRECTED
    excluded = set(DIRECTED)
    for name in PRIOR:
        text = (data / name).read_text(encoding='utf-8')
        excluded.update('arxiv:' + x for x in re.findall(r'(?:arxiv:|arxiv.org/(?:abs|pdf|html)/)(\d{4}\.\d{4,5})', text))
        excluded.update(re.findall(r'doi:10\.\d+/[.\d]+', text))
    pins = read(data / 'next-audit/pins.json')
    groups = defaultdict(list)
    for w in map(json.loads, (data / 'works.jsonl').read_bytes().splitlines()):
        work = w['work_id']
        versions = w['versions']
        if (work not in pins or work in excluded or len(w['domains']) > 1
                or any(v['id'] in excluded or v['pending'] or v['partial'] for v in versions)):
            continue
        p, = [v for v in versions if v['id'] == work]
        if p['status'] == 'no_eligible_results' and not w['domains']:
            group = 'negative'
        elif p['status'] == 'extracted' and w['domains']:
            group = w['domains'][0]
        else:
            continue
        if not re.fullmatch(r'arxiv:26\d{2}\.\d{5}v[1-9]\d*', work + pins[work]):
            raise ValueError(f'Unexpected edition {work}')
        groups[group].append(work)
    selected, frame = [], {}
    for group, n in N.items():
        ids = sorted(groups[group], key=lambda x: key('draw', x))
        if len(set(ids)) != len(ids) or len(ids) < n:
            raise ValueError('Insufficient unique works in ' + group)
        frame[group] = dict(count=len(ids), sha256=sha256('\n'.join(ids).encode()).hexdigest())
        selected.extend(dict(work=work, group=group, url='https://arxiv.org/pdf/' + work[6:] + pins[work])
                        for work in ids[:n])
    selected.sort(key=lambda t: key('mask', t['work']))
    return dict(seed=SEED, blocksSha256=sha256(before_sample_exclusion((data/'blocks.json').read_bytes(), data)).hexdigest(),
                frame=frame, targets=[dict(key=f'S{i:02}', **row) for i, row in enumerate(selected, 1)])


DRAWS = 2000
BOOT_SEED = 20261216
MEASURES = {
    'methodCoverage': ('matched', 'methods'),
    'conditionalNumericAgreement': ('exact', 'matched'),
    'exactCellRecall': ('exact', 'methods'),
    'comparisonCoverage': ('covered', 'pairs'),
    'outcomeRecall': ('correct', 'pairs'),
    'outcomePrecision': ('correct', 'emitted'),
}


def verify_inputs(folder):
    expected = {'reference': {'plan.json', 'design.md', 'sources.json', 'reference.json',
                              'layout.jsonl', 'pixels.jsonl'},
                'alignment': {'alignment.json', 'reference.sha256'}}
    for stage, names in expected.items():
        lines = (folder / (stage + '.sha256')).read_text().splitlines()
        for line in lines:
            digest, name = line.split('  ')
            if name not in names or sha256((folder / name).read_bytes()).hexdigest() != digest:
                raise ValueError('Frozen input differs: ' + name)
            names.remove(name)
        if names:
            raise ValueError('Uncommitted inputs: ' + repr(names))


def check_pdf(path, ref, source, physical_pages):
    """Check the selected physical page independently of the frozen text fragments."""
    if sha256(path.read_bytes()).hexdigest() != source['sha256']:
        raise ValueError('PDF version differs for ' + path.name)
    info = subprocess.check_output(['pdfinfo', str(path)])
    match = re.search(rb'^Pages:\s*([1-9]\d*)\s*$', info, re.M)
    if not match or int(match[1]) != physical_pages:
        raise ValueError('Unexpected physical page count for ' + path.name)
    if ref['rows']:
        page = ref['page']
        if type(page) is not int or not 1 <= page <= physical_pages:
            raise ValueError('Invalid physical page for ' + path.name)
        text = subprocess.check_output(['pdftotext', '-layout', '-f', str(page),
                                        '-l', str(page), str(path), '-']).decode()
        lines = text.removesuffix('\f').splitlines()
        for cell in ref['rows']:
            tail = lines[cell['line']-1][cell['char']-1:]
            if not re.match(re.escape(cell['printed']) + r'(?![.\d])', tail):
                raise ValueError(f"{path.name} line {cell['line']} does not contain {cell['printed']}")


def outcome(x, y, direction):
    if direction not in ('higher', 'lower'):
        raise ValueError('Unknown metric direction')
    return ((x > y) - (x < y)) * (1 if direction == 'higher' else -1)


WINNER = {-1: 'right', 0: 'tie', 1: 'left', None: 'missing'}
EXCLUSIONS = {'S11': {'TPSC': 'module', 'FO': 'module'},
              'S17': {'AgentRec (KaLM-v2.5*)': 'test_sample'}}


def matched_outcome(x, y, panel, direction):
    if x is None or y is None:
        return None
    return outcome(Decimal(str(panel[x])), Decimal(str(panel[y])), direction)


def score(ref, ids, panel, direction):
    """Compare every within-panel pair, retaining ties and absent rows."""
    source = [Decimal(r['printed']) for r in ref['rows']]
    observed = [k for k in ids if k is not None]
    if (len(source) < 2 or len(ids) != len(source) or len(set(observed)) != len(observed)
            or not set(observed) <= panel.keys() or None in panel):
        raise ValueError('Invalid one-to-one label alignment')
    values = {k: Decimal(str(v)) for k, v in panel.items()}
    if not all(x.is_finite() for x in [*source, *values.values()]):
        raise ValueError('Non-finite measurement')
    exact = sum(x == values.get(k) for x, k in zip(source, ids))
    correct = ties = 0
    for i, j in combinations(range(len(source)), 2):
        truth = outcome(source[i], source[j], ref['direction'])
        ties += truth == 0
        correct += truth == matched_outcome(ids[i], ids[j], values, direction)
    return dict(methods=len(source), matched=len(observed), exact=exact,
                pairs=comb(len(source), 2), covered=comb(len(observed), 2),
                emitted=comb(len(panel), 2), correct=correct, ties=ties)


def estimates(rows, a, b):
    valid = [r for r in rows if r[b]]
    if not valid:
        return None, None
    return (sum(r[a] for r in valid) / sum(r[b] for r in valid),
            sum(r[a] / r[b] for r in valid) / len(valid))


def interval(values):
    samples = sorted(x for x in values if x is not None)
    if not samples:
        return None
    return [round(samples[int((len(samples)-1) * p)], 6) for p in (0.025, 0.975)]


def summarize(rows, draws=DRAWS):
    counts = sum((Counter(r['counts']) for r in rows), Counter())
    groups = defaultdict(list)
    for row in rows:
        groups[row['group']].append(row['counts'])
    all_rows = [r['counts'] for r in rows]
    rng = Random(BOOT_SEED)
    samples = [[rng.choice(g) for g in groups.values() for _ in g] for _ in range(draws)]
    stats = {}
    for name, (a, b) in MEASURES.items():
        micro, macro = estimates(all_rows, a, b)
        ratios = [estimates(s, a, b) for s in samples]
        stats[name] = dict(n=counts[a], d=counts[b], micro=micro, macro=macro,
                           contributingWorks=sum(r[b] > 0 for r in all_rows),
                           micro95=interval(m for m, _ in ratios),
                           macro95=interval(m for _, m in ratios))
    return dict(works=len(rows), matchedPanels=sum(r['matched'] > 0 for r in all_rows),
                fullPanels=sum(r['matched'] == r['methods'] for r in all_rows),
                counts={k: counts[k] for k in all_rows[0]}, metrics=stats)


def records(path):
    with path.open('rb') as stream:
        for line in stream:
            yield json.loads(line)


def scope_check(k, ref, ids, panel, direction):
    """Post hoc policy sensitivity. Never alter the original reader denominator."""
    omit = set(EXCLUSIONS.get(k, {}))
    if not omit <= {r['label'] for r in ref['rows']}:
        raise ValueError('Missing scope exception')
    rows, retained = [], []
    panel = panel.copy()
    for r, mid in zip(ref['rows'], ids, strict=True):
        if r['label'] in omit:
            panel.pop(mid, None)
        else:
            rows.append(r)
            retained.append(mid)
    return score(dict(ref, rows=rows), retained, panel, direction)


def check_conditions(data, conditions, targets, experiments):
    from www_row_retention import literal
    ids = literal(data.parent/'prototype/dist/paper-index.js', 'window.arenaExperimentKeys=')
    if Counter(r['key'] for r in conditions.values()) != {'S03': 36, 'S08': 27, 'S17': 15}:
        raise ValueError('Condition coverage changed')
    for eid, note in conditions.items():
        exp = experiments[eid]
        if (note['source'] != targets[note['key']]['work']
                or ids[note['source']][str(note['sourceIndex'])] != eid
                or any(note[src] != exp[dst] for src, dst in [
                    ('source', 'source_id'), ('dataset', 'reported_dataset'),
                    ('table', 'source_table'), ('page', 'pdf_page'), ('metric', 'reported_metric')])):
            raise ValueError('Condition row drift: ' + eid)


def pair_log(key, target, ref, report, original, resolved):
    """Trace the same printed pair through all three denominators, in source order."""
    rows = ref['rows']
    omit = EXCLUSIONS.get(key, {})
    records = []
    for i, j in combinations(range(len(rows)), 2):
        a, b = rows[i], rows[j]
        truth = outcome(Decimal(a['printed']), Decimal(b['printed']), ref['direction'])
        reasons = {omit[r['label']] for r in (a, b) if r['label'] in omit}
        entry = dict(key=key, domain=target['group'], source=target['url'] + '#page=' + str(ref['page']),
                     table=ref['table'], dataset=ref['dataset'], metric=ref['metric'], direction=ref['direction'],
                     setting=ref.get('setting', ''), left=a, right=b, expected=WINNER[truth],
                     exclusion=','.join(sorted(reasons)))
        for stage, (eid, ids, panel, direction) in [('original', original), ('annotated', resolved)]:
            if stage == 'annotated' and reasons:
                entry[stage] = dict(winner='excluded')
                continue
            x, y = ids[i], ids[j]
            result = matched_outcome(x, y, panel, direction)
            entry[stage] = dict(experiment=eid, left=x, right=y, winner=WINNER[result],
                                leftScore=panel.get(x), rightScore=panel.get(y), direction=direction)
        records.append(entry)
    # Scope applies the exclusions alone, before using any extra metadata.
    for stage, field in [('original', 'counts'), ('original', 'scopeCheck'), ('annotated', 'withNotes')]:
        kept = [p for p in records if field == 'counts' or not p['exclusion']]
        counts = report[field]
        if (len(kept) != counts['pairs']
                or sum(p[stage]['winner'] in ('left','right','tie') for p in kept) != counts['covered']
                or sum(p[stage]['winner'] == p['expected'] for p in kept) != counts['correct']):
            raise ValueError(f'Pair log disagrees with {key} {field}')
    return records


def coverage_table(log):
    """Make the two denominators and the effect of added settings visible by domain."""
    lines = ['| Domain | Original | Comparable only | With settings | Still missed |',
             '|---|---:|---:|---:|---:|']
    for group in ('Search', 'Recommendation', 'Both'):
        selected = [p for p in log if group == 'Both' or p['domain'] == group]
        kept = [p for p in selected if not p['exclusion']]
        original = sum(p['original']['winner'] == p['expected'] for p in selected)
        scoped = sum(p['original']['winner'] == p['expected'] for p in kept)
        final = sum(p['annotated']['winner'] == p['expected'] for p in kept)
        lines.append(f'| {group} | {original}/{len(selected)} | {scoped}/{len(kept)} | '
                     f'{final}/{len(kept)} | {len(kept)-final} |')
    return '\n'.join(lines)


def evaluate(data, pdf_dir=None, *, pairs=None):
    folder = data / 'source-first'
    verify_inputs(folder)
    plan = read(folder / 'plan.json')
    if draw(data) != plan:
        raise ValueError('Source-first draw or graph changed')
    refs, sources, matches = [read(folder / (k + '.json')) for k in ('reference', 'sources', 'alignment')]
    targets = {t['key']: t for t in plan['targets']}
    physical = read(folder / 'physical-pages.json')
    if physical.keys() != targets.keys() or any(type(n) is not int or n < 1 for n in physical.values()):
        raise ValueError('Incomplete physical page inventory')
    if targets.keys() != refs.keys() or refs.keys() != sources.keys():
        raise ValueError('Incomplete adjudication')
    if matches.keys() != {k for k, r in refs.items() if r['status'] == 'eligible'}:
        raise ValueError('Missing alignment')
    readers = []
    for mode in ('layout', 'pixels'):
        answers = list(records(folder / (mode + '.jsonl')))
        if sorted(r['key'] for r in answers) != sorted(targets):
            raise ValueError('Reader keys differ')
        readers.append({r['key']: r for r in answers})
    conditions = read(folder / 'conditions.json')
    ids = conditions.keys() | {x for m in matches.values() for x in m['candidates']}
    experiments = {e['experiment_id']: e for e in records(data / 'experiments.jsonl')
                   if e['experiment_id'] in ids}
    check_conditions(data, conditions, targets, experiments)
    labels = defaultdict(dict)
    values = defaultdict(dict)
    for row in records(data / 'results.jsonl'):
        eid, model = row['experiment_id'], row['model_id']
        if eid in ids:
            if model in values[eid]:
                raise ValueError('Repeated row in ' + eid)
            values[eid][model] = row['value']
            labels[eid][model] = row['label']
    # Score the original locked alignment on the exact pre-correction rows.
    # This reconstruction is local to the audit and never changes the graph.
    patch = folder / 'sample-correction.json'
    if patch.is_file():
        change = read(patch)
        if (sha256(before_location_correction((data / 'blocks.json').read_bytes(), data)).hexdigest() != change['afterSha256']
                or change['beforeSha256'] != plan['blocksSha256']
                or change['pdfSha256'] != sources['S17']['sha256']
                or {r['experiment'] for r in change['excluded']} !=
                {eid for eid, note in conditions.items() if note['key']=='S17'}):
            raise ValueError('Wrong sample correction')
        for entry in change['excluded']:
            ident = entry['experiment']
            note = conditions[ident]
            if (change['modelId'] in values[ident] or change['model'] != note['cautionModel']
                    or entry['metric'] != note['metric'] or entry['dataset'] != note['dataset']):
                raise ValueError('Inconsistent excluded method or setting')
            values[ident][change['modelId']] = entry['score']
    details, included = {}, []
    for k, target in targets.items():
        ref = refs[k]
        if pdf_dir:
            check_pdf(pdf_dir / (k + '.pdf'), ref, sources[k], physical[k])
        a, b = [reader[k] for reader in readers]
        row = dict(status=ref['status'], group=target['group'],
                   readerDecisions=[a['decision'], b['decision']])
        details[k] = row
        if k not in matches:
            continue
        row['samePageTableNumbers'] = (a['decision'] == b['decision'] == 'yes'
            and (a['page'], a['table']) == (b['page'], b['table'])
            and [r[1] for r in a['rows']] == [r[1] for r in b['rows']])
        m = matches[k]
        eid = m['experiment']
        if not m['candidates'] or (eid and m['candidates'] != [eid]):
            raise ValueError('Ambiguous alignment ' + k)
        for candidate in m['candidates']:
            e = experiments[candidate]
            if (e['source_id'] != target['work'] or e['domain'] != target['group']
                    or e['pdf_page'] != ref['page'] or ref['table'] not in e['source_table'].split(' + ')
                    or not target['url'].endswith(target['work'][6:] + e['source_version'])):
                raise ValueError('Source identity drift for ' + k)
        if not set(m['excluded']) <= values[eid].keys():
            raise ValueError('Unknown excluded row')
        panel = {model: value for model, value in values[eid].items() if model not in m['excluded']}
        row['counts'] = score(ref, m['model_ids'], panel, experiments[eid]['direction'] if eid else None)
        row['scopeCheck'] = scope_check(ref=ref, k=k, ids=m['model_ids'], panel=panel,
                                        direction=experiments[eid]['direction'] if eid else None)
        row['withNotes'] = row['scopeCheck']
        original = (eid, m['model_ids'], panel, experiments[eid]['direction'] if eid else None)
        annotated = original
        if k in ('S03', 'S08'):
            field, wanted = ('indexer', 'RK-Means') if k == 'S03' else ('backbone', 'Llama-3.1-8B-Instruct')
            chosen, = [c for c in m['candidates'] if conditions[c][field] == wanted]
            # Restore the first configuration by text only. Other backbones,
            # and the appendix baselines from Table 7, are outside this slice.
            excluded = {'HSTU'} if k == 'S03' else {'pairwise', 'listwise', 'setwise'}
            by_name = {v: mid for mid, v in labels[chosen].items() if v not in excluded}
            if len(by_name) + len(excluded) != len(labels[chosen]):
                raise ValueError('Unexpected configuration labels')
            resolved = [by_name.get(r['label']) for r in ref['rows']]
            row['conditionExperiment'] = chosen
            annotated = (chosen, resolved, {mid: values[chosen][mid] for mid in by_name.values()},
                         experiments[chosen]['direction'])
            row['withNotes'] = score(ref, *annotated[1:])
        if pairs is not None and target['group'] != 'negative':
            pairs.extend(pair_log(k, target, ref, row, original, annotated))
        included.append(row)
    positive = [r for r in included if r['group'] != 'negative']
    matched = [r for r in positive if r['counts']['matched']]
    return dict(draws=DRAWS, seed=BOOT_SEED, works=details,
                agreement=sum(r['readerDecisions'][0] == r['readerDecisions'][1] for r in details.values()),
                agreedSequences=sum(r['samePageTableNumbers'] for r in included),
                controlsEligible=sum(r['group'] == 'negative' for r in included),
                scopeCheck=summarize([dict(r, counts=r['scopeCheck']) for r in positive]),
                withNotes=summarize([dict(r, counts=r['withNotes']) for r in positive]),
                all=summarize(positive), matchedOnly=summarize(matched),
                byDomain={dom: summarize([r for r in positive if r['group'] == dom])
                          for dom in ('Recommendation', 'Search')})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path)
    parser.add_argument('--pdf-dir', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--pairs', type=Path, help='Write a JSONL record per original reference pair')
    parser.add_argument('--check-guide', type=Path, help='Check the domain table in QUALITY.md')
    args = parser.parse_args()
    if (args.pairs or args.check_guide) and not args.output:
        parser.error('Pair diagnostics require --output')
    pairs = []
    obj = evaluate(args.data, args.pdf_dir, pairs=pairs) if args.output else draw(args.data)
    if args.check_guide and args.check_guide.read_text(encoding='utf-8').count(coverage_table(pairs)) != 1:
        raise ValueError('Update source audit coverage in QUALITY.md\n' + coverage_table(pairs))
    if args.pairs:
        with args.pairs.open('w', encoding='utf-8', newline='\n') as stream:
            for pair in pairs:
                stream.write(json.dumps(pair, ensure_ascii=False, allow_nan=False) + '\n')
    content = json.dumps(obj, indent=2, allow_nan=False) + '\n'
    if args.output:
        args.output.write_text(content)
    else:
        print(content, end='')
