"""Recompute the baseline experiment with a stricter label rule.

Run inside the unpacked research release with its Python dependencies.
It reads the original method label recorded before graph normalization, which
may already differ from the printed PDF label. This is a sensitivity analysis,
not a checkpoint identification test. Retain the original dates, author and
panel exclusions, quarterly splits and within-work weighting procedure.
"""
import argparse
from collections import defaultdict
import json
from math import isclose
from pathlib import Path
from statistics import mean


def load(root):
    from validate_rankings import cluster_ids
    from www_shortlist import load_metadata
    from www_method_names import project

    trial = json.loads((root/'reports/statistics.json').read_bytes())['shortlist']
    reference = json.loads((root/'reports/refit.json').read_bytes())['testChoices']
    groups = [row['omitted'] for row in trial['domainTask']['testDependence']['omitComponent']]
    data = root/'data'
    meta = load_metadata(data/'dates.jsonl')
    blocks = project(data)
    links = [dict(work=w, experimentOrigins=[f'matched-panel:{i}'])
             for i, pair in enumerate(trial['exactPanelOverlapWorkPairs']) for w in pair]
    clusters = cluster_ids(blocks + links)
    valid = []
    with (data/'experiments.jsonl').open(encoding='utf-8') as stream:
        for b,e in zip(blocks,map(json.loads,stream),strict=True):
            if any(e[k] != b[k] for k in ('direction','task')) or e['source_url'] != b['url']:
                raise ValueError('Experiment order changed')
            if b['work'] == b['source'] and b['work'] in meta:
                valid.append(dict(b, experiment_id=e['experiment_id']))
    return valid, meta, clusters, reference, groups


def fit(blocks, meta, clusters):
    from www_refit import histories, score
    from www_shortlist import fit_history

    outcomes, fits = {}, {}
    for history, indices in histories(blocks,meta,clusters):
        model = fit_history(history,set())
        for i in indices:
            outcome = score(blocks[i], model)
            if outcome:
                if i in outcomes:
                    raise ValueError('Repeated eligible test block')
                outcomes[i] = outcome
                fits[i] = model
    return outcomes, fits


def verify(blocks, original, reference):
    from www_shortlist import METHODS

    expected = {b['experiment_id']: b for b in reference['observations']}
    if len(original) != len(expected) or len(expected) != len(reference['observations']):
        raise ValueError('Different eligible block count')
    for i, (pool,picks,scores) in original.items():
        ref = expected.pop(blocks[i]['experiment_id'])
        if (ref['work'] != blocks[i]['work'] or set(ref['pool']) != pool
                or any(set(ref['picks'][m]) != picks[m] or not isclose(
                    scores[m], ref['scores'][m], abs_tol=1e-10, rel_tol=0) for m in METHODS)):
            raise ValueError(f'Cannot replay original decision for {ref["experiment_id"]}')


def compare(blocks, original, strict, fits):
    """Use exactly the same eligible rivals for both histories."""
    from www_refit import score

    common = {}
    for i,(pool,_,_) in strict.items():
        if i not in original or not pool <= original[i][0]:
            raise ValueError('Label restriction added eligible models')
        restricted = dict(blocks[i], rows=[row for row in blocks[i]['rows'] if row[0] in pool])
        result = score(restricted,fits[i])
        if not result or result[0] != pool:
            raise ValueError('Different common pool')
        common[i] = result
    return common


def summarize(blocks, outcomes, groups):
    from www_shortlist import METHODS
    from www_refit import average

    report = average(blocks, outcomes)
    by_work = defaultdict(list)
    for i, (_,_,scores) in outcomes.items():
        by_work[blocks[i]['work']].append(scores)
    differences = {w: {m: mean(x['bt']-x[m] for x in group) for m in METHODS[1:]}
                   for w,group in by_work.items()}
    report.update(intervals(differences,groups))
    return report, differences


def intervals(differences, groups):
    import numpy as np
    from www_shortlist import METHODS, REPEATS, SEED

    parts = [[w for w in g if w in differences] for g in groups]
    parts = [g for g in parts if g]
    if not differences or sorted(w for g in parts for w in g) != sorted(differences):
        raise ValueError('Invalid test panel groups')
    draws = np.random.default_rng(SEED).integers(len(parts),size=(REPEATS,len(parts)))
    counts = np.array(list(map(len,parts)))[draws].sum(axis=1)
    ci = {}
    for m in METHODS[1:]:
        mass = np.array([sum(differences[w][m] for w in g) for g in parts])
        ci[m] = np.quantile(mass[draws].sum(axis=1)/counts,[.025,.975]).tolist() if len(parts)>1 else None
    return dict(groups=len(parts), clustered95=ci)


def analyze(root):
    from www_method_names import restrict
    from www_shortlist import METHODS, REPEATS, SEED

    blocks, meta, clusters, reference, groups = load(root)
    original, fits = fit(blocks, meta, clusters)
    verify(blocks, original, reference)
    baseline, _ = summarize(blocks, original, groups)
    strict, _ = fit(list(restrict(blocks,'literal')), meta, clusters)
    common = compare(blocks, original, strict, fits)
    loose_summary, loose = summarize(blocks, common, groups)
    strict_summary, filtered = summarize(blocks, strict, groups)
    change = {w:{m: row[m]-loose[w][m] for m in METHODS[1:]} for w,row in filtered.items()}
    return dict(
        original=baseline, originalFitOnStrictPools=loose_summary, strictFitOnStrictPools=strict_summary,
        blocksWithSmallerPool=sum(v[0]!=original[i][0] for i,v in strict.items()),
        changedPicksOnSamePools={m:sum(v[1][m]!=common[i][1][m] for i,v in strict.items()) for m in METHODS},
        pairedChange=dict(mean={m:mean(row[m] for row in change.values()) for m in METHODS[1:]},
                          **intervals(change, groups)), draws=REPEATS, seed=SEED)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('release', type=Path)
    args = cli.parse_args()
    print(json.dumps(analyze(args.release), indent=2, allow_nan=False))
