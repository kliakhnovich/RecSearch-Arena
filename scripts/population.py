"""Recompute work-level outcomes after omitting method-dependent populations."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

from arena_tables import encode, oriented_pairs

# These source readings are targeted. Unmarked blocks have no common-user guarantee.
READINGS = {
    'candidate_users': dict(source='arxiv:2603.13253', table='Table 3', page=11, blocks=18,
        basis='The paragraph above Table 3 states that different users can be selected at equal counts.',
        sha256='364461246e5077a04abd4dc3482991f1a27de5d3604d821eb9753d506f7d39b7'),
    'denoised_users': dict(source='arxiv:2601.18009', table='Table 3', page=10, blocks=27,
        basis='Section on p. 8 and the denoised share column on p. 10. Only users modified by each method enter.',
        sha256='9ccf91491d76515401f64f13e46dee9063385a4d78787616902f527d26a1aaf1'),
    'covered_queries': dict(source='arxiv:2601.09523', table='Table 4', page=6, blocks=1, metric='NDCG|FC@10',
        basis='Equation 5 on p. 15 conditions this score on the retriever covering every required time period.',
        sha256='9c29a4d99397e4b6301b9800aa47289bfb61e5d49c65cf61f52c4ad4fb9e5103'),
}


# Visual transcription, selected after observing a reversal. Within each PDF
# row read NDCG, HR, MRR at 10, 20, 100. DeepSeek and Mistral few-shot-2.
OBSERVATIONS = {
    ('Table 2', 'MovieLens 1M'): [
        [.2, 1.5, .7, .7, 2.6, .8, -.2, .4, .3],
        [2.3, 1.7, 1., 3.2, 1.9, .9, 1.7, 1.4, 1.2]],
    ('Table 2', 'Yelp'): [
        [1.8, 1.2, .8, 1.5, .7, .4, 2., 1.7, 1.5],
        [.9, .1, .5, 1.1, -.4, .4, .7, .5, .6]],
    ('Table 2', 'Amazon CDs & Vinyl'): [
        [3.7, 3.6, 2.3, 3., 3.1, 1.2, 4.5, 4.4, 4.],
        [2.4, 3.6, 1.7, 3., 4.9, 1.3, 1.9, 2.5, 2.]],
    ('Table 3', 'MovieLens 1M'): [
        [1.9, 3.2, 1.6, 2.7, 4.6, 1.5, 1.2, 1.8, 1.4],
        [5.2, 4.8, 2.8, 6.1, 5.2, 2.6, 4.3, 4.2, 3.4]],
    ('Table 3', 'Yelp'): [
        [3.1, 1.8, 1.5, 2.6, .8, .9, 3.5, 2.9, 2.6],
        [3.2, 1.1, 1.8, 3.1, -.6, 1.5, 3.3, 2.6, 2.6]],
    ('Table 3', 'Amazon CDs & Vinyl'): [
        [7.6, 6.3, 4., 6.2, 4.7, 1.8, 9.1, 8.4, 7.6],
        [6.2, 8., 3.8, 8.5, 11., 3., 4.4, 5.3, 4.2]],
}


def check_example(experiments, results, names):
    models = ['DeepSeek few-shot-2', 'Mistral few-shot-2']
    metrics = [f'{m}@{k} (relative change, %)' for m in ['NDCG','HR','MRR'] for k in (10,20,100)]
    expected = {(t,d,m,n):value for (t,d), scores in OBSERVATIONS.items()
                for n, row in zip(models, scores, strict=True)
                for m, value in zip(metrics, row, strict=True)}
    source = READINGS['denoised_users']['source']
    subset = {e['experiment_id']: e for e in experiments if e['source_id'] == source
              and e['source_table'] in ('Table 2', 'Table 3')}
    for r in results:
        e = subset.get(r['experiment_id'])
        if not e or names[r['model_id']] not in models:
            continue
        key = (e['source_table'], e['reported_dataset'], e['metric'], names[r['model_id']])
        if (e['direction'] != 'higher' or e['pdf_page'] != (9 if key[0]=='Table 2' else 10)
                or e['source_url'] != f"https://arxiv.org/pdf/2601.18009v1#page={e['pdf_page']}"
                or expected.pop(key, None) != r['value']):
            raise ValueError(f'Check the printed score at {key}, graph reads {r["value"]}')
    if expected:
        raise ValueError('Missing source-check scores')
    return len(OBSERVATIONS) * len(models) * len(metrics)


def pdf_name(note):
    return note['source'].split(':')[1] + 'v1'


def verify_sources(folder):
    for note in READINGS.values():
        path = folder / (pdf_name(note) + '.pdf')
        if hashlib.sha256(path.read_bytes()).hexdigest() != note['sha256']:
            raise ValueError(f'Unexpected edition of {path.name}')


def check_flags(experiments):
    found = {key: [] for key in READINGS}
    for e in experiments:
        flag = e['population_flag']
        expected = [key for key, r in READINGS.items()
                    if e['source_id'] == r['source'] and e['source_table'] == r['table']
                    and ('metric' not in r or e['metric'] == r['metric'])]
        if expected != ([flag] if flag is not None else []):
            raise ValueError('Population flag does not match the reviewed setting')
        if flag:
            note = READINGS[flag]
            url = f"https://arxiv.org/pdf/{pdf_name(note)}#page={note['page']}"
            if e['source_url'] != url or e['pdf_page'] != note['page']:
                raise ValueError('Recheck population after edition change')
            found[flag].append(e['experiment_id'])
    for key, ids in found.items():
        if len(set(ids)) != len(ids) or len(ids) != READINGS[key]['blocks']:
            raise ValueError('Recheck population scope for ' + key)
    return found


def index(records):
    return {(r['work_id'], r['domain'], r['left_id'], r['right_id']):r for r in records}


def direction(row):
    return (row['left_wins'] > row['right_wins']) - (row['left_wins'] < row['right_wins'])


def analyze(data, output=None):
    """Filter blocks before orienting pairs. Reallocate unit weight within each work and domain."""
    def rows(name):
        with (data / (name + '.jsonl')).open('rb') as stream:
            yield from map(json.loads, stream)

    experiments = list(rows('experiments'))
    flags = check_flags(experiments)
    names = {m['model_id']: m['name'] for m in rows('models')}
    verified = check_example(experiments, rows('results'), names)
    before = index(rows('comparisons'))
    blocks = json.loads((data / 'blocks.json').read_bytes())
    retained = []
    dropped = Counter()
    for b, e in zip(blocks, experiments, strict=True):
        if (b['source'], b['table'], b['url'], b['metric'], b['dataset'], b['domain']) != (
                e['source_id'], e['source_table'], e['source_url'], e['metric'], e['dataset'], e['domain']):
            raise ValueError('Misaligned comparison block')
        if e['population_flag']:
            n = len(b['rows'])
            dropped[e['population_flag']] += n * (n - 1) // 2
        else:
            retained.append((e['work_id'], b))
    after = index(oriented_pairs(retained))
    if after.keys() - before.keys():
        raise ValueError('Exclusion introduced a new work-pair')
    counts, flips = Counter(), []
    for key, old in before.items():
        new = after.get(key)
        if new and new['blocks'] == old['blocks']:
            continue
        counts['affected'] += 1
        counts['excludedComparisons'] += old['blocks'] - (new['blocks'] if new else 0)
        if not new:
            counts['lost'] += 1
        elif direction(new) == direction(old):
            counts['same'] += 1
        elif not direction(new) or not direction(old):
            counts['tieChanges'] += 1
        else:
            counts['reversed'] += 1
            def record(r):
                return [r[k] for k in ('left_wins','right_wins','ties')]
            work, domain, a, b = key
            flips.append(dict(work=work, domain=domain, left=names[a], right=names[b],
                              before=record(old), after=record(new)))
    if counts['excludedComparisons'] != sum(dropped.values()):
        raise ValueError('Lost block comparisons do not reconcile')
    if output:
        with output.open('x', encoding='utf-8') as stream:
            for row in after.values():
                stream.write(encode(row) + '\n')
    return dict(exampleCells=verified, blocks=len(blocks), flagged=len(blocks)-len(retained),
                originalPairs=len(before), remainingPairs=len(after),
                changes=dict(counts), reversals=flips,
                sources={key: dict(**reading, experimentIds=sorted(flags[key]),
                                   excludedComparisons=dropped[key])
                         for key, reading in READINGS.items()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf-dir', type=Path, help='Optional directory of the three versioned PDFs')
    parser.add_argument('--save', type=Path, help='New JSONL file for recomputed comparison weights')
    args = parser.parse_args()
    if args.pdf_dir:
        verify_sources(args.pdf_dir)
    print(json.dumps(analyze(Path('data'), args.save)['changes'], sort_keys=True))
