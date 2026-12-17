"""Find baselines and their direct win rates within a chosen evaluation setting."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from arena_tables import oriented_pairs
from source_notes import rows, source_notes

CONDITION = ('Recommendation', 'Next-item recommendation', 'NDCG@10', 'Full catalog')


def shortlist(blocks, names):
    # Rebuild work-pair weights after filtering. The unfiltered comparisons
    # table combines tasks and datasets and cannot answer this question.
    works, opponents = defaultdict(set), defaultdict(set)
    wins, weight = Counter(), Counter()
    for pair in oriented_pairs((b['work'], b) for b in blocks):
        left, right, score = pair['left_id'], pair['right_id'], pair['left_point']
        for model, other, point in [(left, right, score), (right, left, 1-score)]:
            works[model].add(pair['work_id'])
            opponents[model].add(other)
            wins[model] += pair['weight'] * point
            weight[model] += pair['weight']
    return [(names[m], len(works[m]), len(opponents[m]), wins[m]/weight[m])
            for m in sorted(works, key=lambda x: (-len(works[x]), names[x]))]


def protocol(e):
    # The split label also identifies reported population subsets, e.g. active users.
    return tuple(e[k] or "" for k in ("dataset", "split", "preprocessing", "language",
                                       "backbone", "training_condition")) + tuple(e.get(k) or "" for k in ("panel_axis","panel_value"))


def breakdown(blocks, names, model):
    """Refit the weights on all blocks of each stratum before selecting the model."""
    groups = defaultdict(list)
    for block in blocks:
        groups[protocol(block)].append(block)
    for key, group in sorted(groups.items()):
        for name, works, opponents, rate in shortlist(group, names):
            if name == model:
                yield key, works, opponents, rate


def sample(root, dataset=None, exclude_inferred=False, split=None, preprocessing=None):
    """Keep the experiment IDs when reconstructing the score rows for the query."""
    data = root/'data'
    names = {r['model_id']:r['name'] for r in rows(data/'models.jsonl')}
    blocks = {}
    for e in rows(data/'experiments.jsonl'):
        if (e['domain'],e['task'],e['metric'],e['candidates']) != CONDITION:
            continue
        if (dataset is not None and e['dataset'] != dataset) or (exclude_inferred and e['inferred_fields']):
            continue
        if split is not None and e['split'] != split:
            continue
        if preprocessing is not None and e['preprocessing'] != preprocessing:
            continue
        blocks[e['experiment_id']] = dict(e, work=e['publication_id'], url=e['source_url'], rows=[])
    evidence = defaultdict(list)
    for r in rows(data/'results.jsonl'):
        e = blocks.get(r['experiment_id'])
        if e is not None:
            name = names[r['model_id']]
            e['rows'].append((name,r['value']))
            evidence[name].append((e,r))
    return names, list(blocks.values()), evidence


def targeted_checks(evidence):
    """Keep the score-visible follow-up separate from the sampled audit."""
    records = json.loads(Path(__file__).with_name('movielens.json').read_bytes())
    by_id = {r['experiment']: r for r in records}
    if len(by_id) != len(records) or not records:
        raise ValueError('Missing or duplicated control records')
    matches = {}
    for e, result in evidence.get('SASRec', []):
        row = by_id.get(e['experiment_id'])
        if not row:
            continue
        url = f"https://arxiv.org/pdf/{row['ref']}#page={row['page']}"
        if (e['source_url'] != url or e['source_table'] != f"Table {row['table']}"
                or row['label'] != result['label'] or float(row['printed']) != result['value']
                or ('protocol' in e['inferred_fields']) != (row['poolEvidence'] is None)):
            raise ValueError('Recheck the score, source and protocol for ' + url)
        matches[e['experiment_id']] = row
    return matches


def source_check(name, experiment, notes):
    """The demo's cell follow-up is method-specific. A table audit alone is insufficient."""
    entry = notes['cells'].get(experiment['experiment_id'])
    if not entry or name not in entry['methods']:
        followup = notes.get('targeted', {}).get(experiment['experiment_id'])
        if followup and name == 'SASRec':
            return True, (f"targeted match, PDF line {followup['line']}, "
                          f"decimal {followup['decimal']}")
        return None, 'no source cell check'
    line, token, agrees = entry['methods'][name]
    status = 'match' if agrees else 'mismatch'
    if 'key' in entry:
        doc = notes['supplements'][entry['key']]
        return agrees, f"{status}, {doc['mode']} follow-up {entry['key']} {doc['url']}"
    return agrees, f"{status}, PDF line {line}, decimal {token}"


def trace(name, evidence, notes):
    for e,r in evidence:
        _,check = source_check(name,e,notes)
        basis = e['version_basis'] or 'version basis unknown'
        edition = ' '.join(filter(None,[e['source_version'],basis]))
        print(f"\n{e['experiment_id']}  {e['source_id']}  {e['source_table']}  {e['dataset']}")
        print(f"  {r['label'] or name} = {r['value']}  {e['metric']}  {e['source_url']}")
        print(f"  Edition {edition}  |  Table audit {e['audit_state']}  |  Cell {check}")
        print(f"  {e['preprocessing']}  |  {e['split']}  |  Inferred fields {e['inferred_fields']}")
        if name == 'SASRec' and e['experiment_id'] in notes['targeted']:
            print('  Candidate pool follow-up:', notes['targeted'][e['experiment_id']]['note'])
        if r['preprint_agrees'] is not None:
            status = 'match' if r['preprint_agrees'] else 'mismatch'
            print(f"  Separate preprint {status}, {r['preprint_value']}  {r['preprint_url']}"
                  f"  {r['preprint_table']} line {r['preprint_line']}, decimal {r['preprint_token']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', help='Exact normalized dataset label, e.g. MovieLens-1M')
    parser.add_argument('--exclude-inferred', action='store_true', help='Skip blocks with flagged inferences')
    parser.add_argument('--split', help='Exact split label, including any population qualifier')
    parser.add_argument('--preprocessing', help='Exact preprocessing label, e.g. 5-core filtering')
    parser.add_argument('--trace', metavar='MODEL', help='Show supporting score rows for one exact model name')
    parser.add_argument('--pool', action='store_true', help='Also show a weighted rate across different settings')
    args = parser.parse_args()
    names, blocks, evidence = sample(ROOT, args.dataset, args.exclude_inferred, args.split, args.preprocessing)
    if args.trace and args.trace not in evidence:
        parser.error('No rows for that model under the selected filters')
    notes = source_notes(ROOT)
    notes['targeted'] = targeted_checks(evidence)
    print(CONDITION, args.dataset or 'All datasets', len(blocks), 'blocks')
    selected = [e for e, _ in evidence[args.trace]] if args.trace else blocks
    settings = {protocol(b) for b in selected}
    mixed = len(settings) > 1
    if mixed:
        print(f'{len(settings)} settings differ. Opponents and work weights can also change.')
    if any(key[1] == 'Not reported' for key in settings):
        print('The split is unknown for some scores, even when no inference flag is set.')
    if args.trace and mixed:
        print(f'\n{args.trace} by setting. A work can occur in more than one group.')
        print('Works  Opponents  Weighted wins  Dataset | Split and population | Preprocessing | Other conditions')
        for key, works, opponents, rate in breakdown(blocks, names, args.trace):
            condition = ' | '.join(k for k in key if k)
            print(f'{works:5d}  {opponents:9d}  {rate:12.1%}  {condition}')
    if mixed:
        if args.pool:
            print('\nPooled across settings at your request. This rate mixes evaluation protocols.')
        else:
            print('\nSupport across settings. Use --trace MODEL for separate rates or --pool to combine.')
    show_rate = not mixed or args.pool
    heading = 'Weighted wins' if show_rate else 'Settings'
    print(f'Works  Opponents  {heading:>13}  Matched/checked/total cells  Model')
    ranked = shortlist(blocks,names)
    shown = [r for r in ranked if r[0] == args.trace] if args.trace else ranked[:10]
    for name, works, opponents, rate in shown:
        checks = [source_check(name,e,notes)[0] for e,_ in evidence[name]]
        counts = f'{checks.count(True)}/{len(checks)-checks.count(None)}/{len(checks)}'
        stat = f'{rate:.1%}' if show_rate else str(len({protocol(e) for e,_ in evidence[name]}))
        print(f'{works:5d}  {opponents:9d}  {stat:>13}  {counts:>27}  {name}')
    print('Cell counts cover source PDF follow-ups only. Linked preprints are shown separately in --trace.')
    if args.trace:
        trace(args.trace,evidence[args.trace],notes)


if __name__ == '__main__':
    main()
