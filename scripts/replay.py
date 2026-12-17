"""Verify the download and replay the analyses without network access or an LLM."""
import argparse
import hashlib
from itertools import zip_longest
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile
from www_metric_labels import current_probes

from arena_tables import oriented_pairs, header_coordinates
from population import analyze as populations
from graph_check import check_graph, check_claims, check_publications
from www_selection import report as selection_report
from www_access import analyze as source_access
from www_next_audit import verify_draw
from www_screen import verify_targets, analyze as screen_report
from www_random_screen import analyze as random_screen
from source_notes import verify as verify_source_notes
from www_transfer import report as transfer_report
from study import update as update_study


TABLES = ('works', 'models', 'experiments', 'results', 'comparisons')


def read(path):
    return json.loads(Path(path).read_bytes())


def check_files():
    required = {'data/variant-sources.csv', 'reports/variant-cells.csv',
                'scripts/www_variants.py', 'reports/variants.json',
                'data/counterparts/edition-history.json','scripts/www_edition_history.py','scripts/www_pdf_text.py',
                'data/prefix-sources/addresses.json', 'data/prefix-sources/observations.json',
                'scripts/www_method_names.py', 'reports/method-names.json',
                'scripts/www_joint.py', 'reports/joint.json',
                'scripts/population.py', 'reports/population.json',
                'scripts/www_metric_sources.py', 'data/metric-sources/addresses.json',
                'data/metric-sources/observations.json', 'scripts/www_metric_consistency.py', 'scripts/www_repeats.py',
                'reports/metric_consistency.json',
                'examples/protocol_overlap.py', 'scripts/www_cross_protocol.py', 'reports/cross_protocol.json',
                'data/transfer.json', 'reports/transfer.json', 'scripts/www_transfer.py','scripts/www_transfer_hits.py',
                'scripts/www_dataset_choice.py',
                'reports/panel-audit.json', 'release.json', 'STUDY.md', 'scripts/study.py', 'reports/statistics.json',
                'data/blocks.json', 'prototype/dist/paper-index.js',
                'prototype/dist/data.js', 'scripts/demo_evidence.js', 'scripts/graph_check.py'}
    required.update({'scripts/www_intact.py', 'scripts/www_intact_reference.py',
                     'scripts/www_intact_score.py', 'reports/intact.json',
                     'scripts/www_audit_limits.py', 'reports/audit-limits.json',
                     'scripts/domain_support.py', 'reports/domain-support.json',
                     'reports/source-first-pairs.jsonl',
                     'scripts/www_author_links.py', 'scripts/check_www_shortlist.py', 'data/dates.jsonl',
                     'scripts/www_pick_labels.py', 'reports/choice-labels.json',
                     'scripts/www_pick_controls.py', 'reports/pick-controls.json',
                     'scripts/www_refit.py', 'scripts/www_choice_audit.py', 'examples/picks.py', 'reports/refit.json'})
    required.update('artifacts/www2027/intact/' + name for name in
                    ('plan.json', 'reference.json', 'alignment.json', 'scores.json',
                     'README.md', 'design.md', 'matching.md'))
    required.update(f'data/{name}.{ext}' for name in TABLES for ext in ('jsonl', 'parquet'))
    checked = set()
    for line in Path('SHA256SUMS').read_text(encoding='utf-8').splitlines():
        digest, name = line.split('  ', 1)
        if name in checked or Path(name).is_absolute() or '..' in Path(name).parts:
            raise ValueError(f'Invalid checksum entry for {name}')
        if hashlib.sha256(Path(name).read_bytes()).hexdigest() != digest:
            raise ValueError(f'Checksum failed for {name}')
        checked.add(name)
    if required - checked:
        raise ValueError('Missing checksums for ' + ', '.join(sorted(required - checked)))


def check_manifest(metadata, payload):
    if metadata['missingInputs']:
        raise ValueError('Incomplete development candidate. Missing ' + ', '.join(metadata['missingInputs']))
    counts = metadata['counts']
    if (set(counts) != set(TABLES) or any(type(n) is not int or n <= 0 for n in counts.values())
            or type(metadata['rankedWorks']) is not int):
        raise ValueError('Invalid release table counts')
    if hashlib.sha256(payload).hexdigest() != metadata['blocksSha256']:
        raise ValueError('Block snapshot differs from release metadata')


def stream(name):
    with Path(f'data/{name}.jsonl').open('rb') as lines:
        yield from map(json.loads, lines)


def check_tables(metadata, blocks, demo):
    import pyarrow.parquet as pq
    for name, count in metadata['counts'].items():
        path = Path('data') / name
        parquet = pq.ParquetFile(path.with_suffix('.parquet'))
        if count != parquet.metadata.num_rows:
            raise ValueError('Unexpected row count for ' + name)
        rows = (r for batch in parquet.iter_batches() for r in batch.to_pylist())
        for i, (left, right) in enumerate(zip_longest(stream(name), rows), 1):
            if (not isinstance(left, dict) or left != right
                    or any(type(v) is not type(right[k]) for k, v in left.items())):
                raise ValueError(f'{name} JSONL / Parquet mismatch at record {i}')
    aliases, versions = check_graph(blocks, demo, stream('works'), stream('models'),
                                    stream('experiments'), stream('results'), metadata['rankedWorks'])
    probes = current_probes(read('data/holdout/sample.json')['sample'],
                            read('data/editions/metric-labels.json'), stream('experiments'), Path('data'))
    check_claims(stream('experiments'), read('data/quality/sample.json')['sample'],
                 read('data/quality/reads.json'), read('reports/quality.json')['details'],
                 probes, read('data/holdout/observations.json'),
                 read('data/holdout/locators.json'), demo['probes'])
    with Path('data/experiments.jsonl').open('rb') as exps, Path('data/results.jsonl').open('rb') as results:
        header_coordinates(map(json.loads,exps),map(json.loads,results),Path('data/headers'),verify=True)
        exps.seek(0)
        results.seek(0)
        preview = header_coordinates(map(json.loads,exps),map(json.loads,results),
                                     Path('data/counterparts'),verify=True,linked=True)
    prefix = 'window.arenaPreprintCells='
    with Path('prototype/dist/paper-index.js').open(encoding='utf-8') as index:
        supplied = [json.loads(line[len(prefix):].rstrip(';\n')) for line in index if line.startswith(prefix)]
    if supplied != [preview]:
        raise ValueError('Demo preprint values differ from the source audit')
    for panel in read('data/counterparts/addresses.json'):
        preprint = 'arxiv:' + panel['url'].rsplit('/',1)[1].split('v')[0]
        if preprint not in versions[panel['work']]:
            raise ValueError('Preprint not linked in this release: '+preprint)
    outcomes = oriented_pairs((aliases[b['work']], b) for b in blocks)
    with Path('data/comparisons.jsonl').open('rb') as lines:
        for i, (a, b) in enumerate(zip_longest(outcomes, map(json.loads, lines)), 1):
            if a != b:
                raise ValueError(f'Outcome mismatch at comparison {i}')


def compare(expected, actual, label):
    if isinstance(expected, float) and math.isclose(expected, actual, rel_tol=1e-6, abs_tol=1e-8):
        return
    if isinstance(expected, dict) and expected.keys() == actual.keys():
        for key in expected:
            compare(expected[key], actual[key], f'{label}.{key}')
    elif isinstance(expected, list) and len(expected) == len(actual):
        for i, (x, y) in enumerate(zip(expected, actual)):
            compare(x, y, f'{label}[{i}]')
    elif expected != actual:
        raise ValueError(f'Analysis mismatch at {label}')


def replay(verify_only):
    check_files()
    from www_author_links import author_records
    list(author_records(Path('data/dates.jsonl'), public_only=True))
    from www_intact_score import replay as replay_intact
    intact = replay_intact(Path('.'))
    compare(read('reports/intact.json'), intact, 'intact panels')
    population = populations(Path('data'))
    compare(read('reports/population.json'), population, 'evaluation population')
    metadata = read('release.json')
    blocks = Path('data/blocks.json')
    check_manifest(metadata, blocks.read_bytes())
    transfer = transfer_report(read('data/transfer.json'), Path('data/works.jsonl'))
    compare(read('reports/transfer.json'), transfer, 'external switch analysis')
    update_study(Path('STUDY.md'), read('reports/statistics.json'),
                 coverage=read('reports/domain-support.json'), controls=read('reports/pick-controls.json'),
                 panels=read('reports/panel-audit.json'), transfer=transfer,
                 cross=read('reports/cross_protocol.json'),
                 choice_labels=read('reports/choice-labels.json'),
                 names=read('reports/method-names.json'),
                 joint=read('reports/joint.json'),
                 consistency=read('reports/metric_consistency.json'), check=True)
    with tempfile.TemporaryDirectory() as temp:
        tmp = Path(temp)
        projection = tmp / 'demo.json'
        subprocess.run(['node', 'scripts/demo_evidence.js', projection], check=True)
        check_tables(metadata, read(blocks), read(projection))
        for tag, args in [('', []), ('terra-', ['--terra'])]:
            audit = tmp / (tag + 'audit.json')
            result = tmp / (tag + 'blocks.json')
            subprocess.run(['node', 'scripts/audit_evidence.js', *args, audit, result], check=True)
            compare(read(Path('reports') / audit.name), read(audit)['domains'], audit.name)
            if not tag:
                if read(result) != read(blocks):
                    raise ValueError('Demo and analytical blocks differ')
                screen = read(audit)['selection']
    print('Checksums, data formats, graph joins, within-work outcomes and both demo audits passed.', flush=True)
    subprocess.run([sys.executable, '-B', 'examples/protocol_overlap.py'], check=True)
    if verify_only:
        return
    verify_source_notes(Path('.'))
    verify_draw(Path('data'))
    verify_targets(Path('data'))
    out = Path('rerun')
    out.mkdir(exist_ok=True)
    from domain_support import analyze as domain_support
    support = domain_support(read(blocks))
    compare(read('reports/domain-support.json'), support, 'common datasets and direct comparison support')
    (out/'domain-support.json').write_text(json.dumps(support, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    with (out / 'shortlist-check.json').open('w', encoding='utf-8') as output:
        subprocess.run([sys.executable, '-B', '-S', 'scripts/check_www_shortlist.py', '.'],
                       stdout=output, check=True)
    (out/'transfer.json').write_text(json.dumps(transfer, indent=2)+'\n', encoding='utf-8')
    subprocess.run([sys.executable, '-B', 'scripts/www_source_first.py', 'data',
                    '--output', out/'source-first.json', '--pairs', out/'source-first-pairs.jsonl',
                    '--check-guide', 'QUALITY.md'], check=True)
    if (out/'source-first-pairs.jsonl').read_bytes() != Path('reports/source-first-pairs.jsonl').read_bytes():
        raise ValueError('Source-first pair decisions changed')
    compare(read('reports/source-first.json'), read(out/'source-first.json'), 'source-first coverage')
    from www_audit_limits import evaluate, check_guide
    limits = evaluate(Path('.'), read(out/'source-first.json'), intact)
    check_guide(Path('.'), limits)
    compare(read('reports/audit-limits.json'), limits, 'work-level recovery limits')
    (out/'audit-limits.json').write_text(json.dumps(limits, indent=2)+'\n', encoding='utf-8')
    subprocess.run([sys.executable, '-B', 'scripts/www_panel_audit.py', 'data',
                    out/'panel-audit.json'], check=True)
    compare(read('reports/panel-audit.json'), read(out/'panel-audit.json'), 'table settings')
    # Independent of the browser's rowRetention function. Reconnect each
    # original library block to the rows a downloader sees in the graph.
    subprocess.run([sys.executable, '-B', 'scripts/www_row_retention.py', '.', out], check=True)
    compare(read('reports/retention.json'), read(out/'retention.json'), 'row retention')
    subprocess.run([sys.executable, '-B', 'scripts/www_review_signals.py', '.', out/'inspection.csv'],
                   check=True)
    if (out/'inspection.csv').read_bytes() != Path('reports/inspection.csv').read_bytes():
        raise ValueError('Different source review queue')
    subprocess.run([sys.executable, '-B', 'scripts/www_configurations.py', '.',
                    out/'configuration-cells.csv'], check=True)
    if (out/'configuration-cells.csv').read_bytes() != Path('reports/configuration-cells.csv').read_bytes():
        raise ValueError('Different configuration addresses')
    subprocess.run([sys.executable, '-B', 'scripts/www_variants.py', 'data', out], check=True)
    compare(read('reports/variants.json'), read(out/'variants.json'), 'variant study')
    if (out/'variant-cells.csv').read_bytes() != Path('reports/variant-cells.csv').read_bytes():
        raise ValueError('Different source-specific identities')
    for name, args in [
        ('statistics', ['--manifest', 'data/dates.jsonl', '--bootstrap', '500']),
        ('cross_protocol', []),
        ('quality', ['data/quality']),
        ('checks', ['data/holdout']),
        ('inventory', ['data/next-audit']),
        ('pilot-inventory', ['data/pilot-inventory']),
        ('editions', ['data/editions/amazon.json']),
        ('retrieval', ['data']),
        ('influence', ['data/memrec.json','--export','data']),
        ('bright', ['data/bright.json']),
        ('rowcheck', ['data/row-pages.json']),
        ('headercheck', ['data/headers','--manifest','data/dates.jsonl']),
        ('counterparts', ['data/counterparts','--conference']),
    ]:
        dest = out / (name + '.json')
        script = {'counterparts':'headercheck','pilot-inventory':'whole_score'}.get(name,name)
        subprocess.run([sys.executable, '-B', f'scripts/www_{script}.py', blocks, *args,
                        '--output', dest], check=True)
        compare(read(Path('reports') / dest.name), read(dest), name)
    subprocess.run([sys.executable, '-B', 'scripts/www_metric_consistency.py', 'data',
                    '--output', out/'metric_consistency.json'], check=True)
    compare(read('reports/metric_consistency.json'), read(out/'metric_consistency.json'), 'rank consistency')
    subprocess.run([sys.executable, '-B', 'scripts/www_method_names.py', 'data',
                    '--output', out/'method-names.json'], check=True)
    compare(read('reports/method-names.json'), read(out/'method-names.json'), 'reported method names')
    subprocess.run([sys.executable, '-B', 'scripts/www_joint.py', 'data', out,
                    '--output', out/'joint.json'], check=True)
    compare(read('reports/joint.json'), read(out/'joint.json'), 'cumulative sensitivity')
    (out/'population.json').write_text(json.dumps(population, ensure_ascii=False, indent=2, allow_nan=False)+'\n')
    update_study(Path('STUDY.md'), read(out / 'statistics.json'),
                 joint=read(out/'joint.json'),
                 names=read(out/'method-names.json'),
                 panels=read(out / 'panel-audit.json'), transfer=transfer,
                 consistency=read(out / 'metric_consistency.json'),
                 cross=read(out / 'cross_protocol.json'), check=True)
    directed = screen_report(Path('data'),read(out/'checks.json'))
    compare(read(Path('reports/screen.json')),directed,'screen')
    (out/'screen.json').write_text(json.dumps(directed,indent=2,allow_nan=False)+'\n')
    extension = random_screen(Path('data'))
    compare(read(Path('reports/random-screen.json')),extension,'random-screen')
    (out/'random-screen.json').write_text(json.dumps(extension,indent=2,allow_nan=False)+'\n')
    access = source_access(Path('data'),read(blocks))
    compare(read(Path('reports/access.json')),access,'access')
    (out/'access.json').write_text(json.dumps(access,indent=2,allow_nan=False)+'\n')
    selection = selection_report(screen,read(out/'statistics.json'),read(blocks))
    compare(read(Path('reports/selection.json')),selection,'selection')
    (out/'selection.json').write_text(json.dumps(selection,indent=2,allow_nan=False)+'\n')
    audit = out / 'source-audit.json'
    subprocess.run([sys.executable, '-B', 'scripts/www_audit.py', blocks, '--ranked-only',
                    '--output', audit], check=True)
    reference = read('reports/source-audit.json')
    compare(reference['ranking'], read(audit)['ranking'], 'source-audit.ranking')
    audit.write_text(json.dumps({**reference, **read(audit)}), encoding='utf-8')
    from www_refit import replay as replay_history
    refit = replay_history(Path('.'))
    compare(read('reports/refit.json'), refit, 'training paper deletions')
    (out / 'refit.json').write_text(json.dumps(refit, indent=2) + '\n', encoding='utf-8')
    from www_pick_controls import analyze as matched_choices
    controls = matched_choices(Path('.'))
    compare(read('reports/pick-controls.json'), controls, 'choices matched by prior works')
    (out/'pick-controls.json').write_text(json.dumps(controls, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    from www_pick_labels import analyze as label_sensitivity
    labels = label_sensitivity(Path('.'))
    compare(read('reports/choice-labels.json'), labels, 'baseline choices under literal labels')
    (out/'choice-labels.json').write_text(json.dumps(labels, indent=2) + '\n', encoding='utf-8')
    update_study(Path('STUDY.md'), read(out/'statistics.json'), choice_labels=labels, coverage=support, controls=controls, check=True)
    (out / 'intact.json').write_text(json.dumps(intact, indent=2) + '\n', encoding='utf-8')
    subprocess.run([sys.executable, '-B', 'scripts/www_numbers.py', out, '--output',
                    out / 'numbers.tex', '--blocks', blocks], check=True)
    if (out / 'numbers.tex').read_bytes() != Path('reports/numbers.tex').read_bytes():
        raise ValueError('Manuscript numbers changed')
    print('Statistics, quality report and manuscript values reproduced in rerun/.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-only', action='store_true')
    replay(parser.parse_args().verify_only)
