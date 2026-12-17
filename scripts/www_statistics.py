"""Reproduce the WWW resource study from the default, non-Terra evidence export.

All groupings are within domain. A tie contributes half a point for the
fractional fit and zero net margin to the majority of a work's blocks.
"""
import argparse
from collections import Counter, defaultdict
from datetime import date
import json
from pathlib import Path

import numpy as np

from www_panels import indexed_pairs, matching_panels
from www_matched import matched
import www_shortlist
from www_prospective_pool import fixed_pool
from validate_rankings import (ARXIV_MANIFEST, Fit, bootstrap,
                               cluster_ids, comparisons, established, forward, specified)


MIN_WORKS = 5
# A pair must retain support from >=5 *different* works in each exact stratum.
STAGES = ('domain', 'task', 'metric', 'dataset', 'candidates', 'preprocessing', 'split', 'conditions')
GROUPS = (('domain',), ('task',), ('metric', 'direction'), ('dataset',), ('candidates',),
          ('preprocessing',), ('split',), ('language', 'backbone', 'trainingCondition'))
EXAMPLES = {
    'Recommendation': [('LightGCN', 'SASRec'), ('SASRec', 'BERT4Rec')],
    'Search': [('BM25', 'Contriever')],
}


def conflict_curve(blocks, pairs):
    """Count both protocol strata and unique pairs with any conflicting stratum."""
    fields = []
    result = []
    eligible = {p: obs for p, obs in pairs.items()
                if len({blocks[i]['work'] for i, _ in obs}) >= MIN_WORKS}
    for stage, extra in zip(STAGES, GROUPS):
        fields.extend(extra)
        # Language, backbone and training condition may be inapplicable. Require
        # exact recorded labels (including empty) for these three at the last step.
        keys = [tuple(b[k] for k in fields) if not (stage == 'conditions' and b.get('inferredFields')) and all(
            specified(b[k]) for k in fields if k not in GROUPS[-1]) else None for b in blocks]
        n = conflicts = covered = disputed = replicated = 0
        strict, singleton = [], set()
        works = set()
        for pair, observations in eligible.items():
            strata = defaultdict(Counter)
            for i, margin in observations:
                if keys[i] is not None:
                    strata[keys[i]][blocks[i]['work']] += margin
            supported = contrary = False
            for protocol, votes in strata.items():
                if len(votes) < MIN_WORKS:
                    continue
                supported = True
                n += 1
                works.update(votes)
                left = [w for w, v in votes.items() if v > 0]
                right = [w for w, v in votes.items() if v < 0]
                if stage == 'conditions':
                    strict.append(dict(pair=pair, protocol=dict(zip(fields, protocol)), margins=dict(votes)))
                if left and right:
                    conflicts += 1
                    contrary = True
                    if min(len(left), len(right)) >= 2:
                        replicated += 1
                    else:
                        for side in (left, right):
                            if len(side) == 1:
                                singleton.update(side)
            covered += supported
            disputed += contrary
        result.append(dict(stage=stage, fields=list(fields), works=len(works), pairs=covered,
                           conflictingPairs=disputed, strata=n, conflictingStrata=conflicts,
                           twoWorksPerSide=replicated, singletonWorks=len(singleton),
                           conflictRate=conflicts / n if n else None))
        if stage == 'conditions':
            result[-1]['groups'] = strict
    return result


def direct(blocks, observations):
    net = Counter()
    sizes = Counter()
    for i, margin in observations:
        work = blocks[i]['work']
        net[work] += margin
        sizes[work] += 1

    def tally(margins):
        tally = Counter((x > 0) - (x < 0) for x in margins)
        return dict(left=tally[1], right=tally[-1], tied=tally[0])

    return dict(blocks=len(observations), works=len(net),
                byBlock=tally(x for _, x in observations), byWork=tally(net.values()),
                fractionalLeft=sum((1 + v / sizes[w]) / 2 for w, v in net.items()) / len(net) if net else None)


def example_pairs(domain, blocks, pairs, omitted):
    examples = []
    for a, b in EXAMPLES[domain]:
        key = tuple(sorted([a, b]))
        observations = [(i, s if a < b else -s) for i, s in pairs.get(key, [])]
        retained = [(i, s) for i, s in observations if (i, *key) not in omitted]
        item = dict(left=a, right=b, **direct(blocks, observations),
                    withoutMatchingCells=direct(blocks, retained))
        if (a, b) == ('SASRec', 'BERT4Rec'):
            sampled = [(i, s) for i, s in observations if blocks[i]['task'] == 'Next-item recommendation'
                       and blocks[i]['metric'] == 'NDCG@10']
            item['nextItemNdcg10'] = {prefix: direct(blocks, [(i, s) for i, s in sampled
                                       if blocks[i]['candidates'].casefold().startswith(prefix.casefold())])
                                       for prefix in ('Full catalog', 'Sampled candidates')}
        examples.append(item)
    return examples


def top(fit, matches, sigma):
    biggest = np.bincount(fit.components).argmax()
    main = fit.components == biggest
    theta, scores = fit.conservative(fit.weights, np.flatnonzero(main), sigma)
    cohort = np.flatnonzero(established(matches, fit) & main)
    order = sorted(cohort, key=lambda i: (-scores[i], -theta[i]))
    return [fit.names[i] for i in order[:10]], dict(zip(fit.names, theta))


def sensitivity(blocks, pairs, omitted, reports):
    matches = comparisons(blocks)
    fit = Fit(matches)
    reference, theta = top(fit, matches, 1.5)
    filtered = comparisons(blocks, omitted)
    strict, strict_theta = top(Fit(filtered), filtered, 1.5)

    def comparison(ranking):
        return dict(top10=ranking, overlap=len(set(reference) & set(ranking)))

    # Direction changes exclude ties under either method. Compare BT MAP
    # differences only when connected by a direct, retained comparison.
    supported = changes = majority_bt = majority_changes = map_changes = retained = 0
    for (a, b), obs in pairs.items():
        if len(obs) < MIN_WORKS:
            continue
        all_rows = direct(blocks, obs)
        if all_rows['works'] < MIN_WORKS:
            continue
        supported += 1
        block = all_rows['byBlock']['left'] - all_rows['byBlock']['right']
        vote = all_rows['byWork']['left'] - all_rows['byWork']['right']
        bt = round(float(theta[a] - theta[b]), 8)
        changes += block * vote < 0
        majority_bt += vote * bt < 0
        once = direct(blocks, [(i, s) for i, s in obs if (i, a, b) not in omitted])
        if once['works'] < MIN_WORKS:
            continue
        retained += 1
        majority_changes += vote * (once['byWork']['left'] - once['byWork']['right']) < 0
        map_changes += bt * round(float(strict_theta[a] - strict_theta[b]), 8) < 0
    return dict(supportedPairs=supported, blockVsWorkReversals=changes, workVsBtMapReversals=majority_bt,
                top10=reference, priorSigma={str(s): comparison(top(fit, matches, s)[0]) for s in (1., 2.)},
                withoutMatchingCells=dict(omittedBlockPairs=len(omitted), retainedPairs=retained,
                                          workReversals=majority_changes, btMapReversals=map_changes,
                                          **comparison(strict)), matchedPanels=reports)


def analyze(blocks, manifest, cutoff, repeats, seed=42):
    if repeats < 1:
        raise ValueError('Bootstrap repetitions must be positive')
    if any(b.get('terraDraft') for b in blocks):
        raise ValueError('Use the default evidence export for the WWW study')
    result = dict(seed=seed, minWorks=MIN_WORKS, works=len({b['work'] for b in blocks}),
                  blocks=len(blocks), values=sum(len(b['rows']) for b in blocks),
                  models=len({name for b in blocks for name, _ in b['rows']}),
                  datasets=len({b['dataset'] for b in blocks}), domains={}, rq1={}, rq2={},
                  bootstrap={}, examples={}, forward=forward(blocks, cutoff, manifest))
    metadata = www_shortlist.load_metadata(manifest)
    links = www_shortlist.known_links(blocks)
    result['shortlist'] = www_shortlist.analyze(blocks, metadata, links)
    result['historicalPool'] = fixed_pool(blocks, metadata, links[0])
    result['matched'] = {}
    rng = np.random.default_rng(seed)
    clusters = cluster_ids(blocks)
    for domain in EXAMPLES:
        group = [b for b in blocks if b['domain'] == domain]
        if not group:
            continue
        pairs = indexed_pairs(group)
        result['domains'][domain] = dict(works=len({b['work'] for b in group}), blocks=len(group),
                                         pairs=len(pairs), blockPairs=sum(map(len, pairs.values())),
                                         workPairs=len(comparisons(group)))
        result['rq1'][domain] = conflict_curve(group, pairs)
        omitted, reports = matching_panels(group, pairs)
        flagged = {w for report in reports for w in report['works']}
        result['matched'][domain] = {f'{a}-{b}':matched(group, (a,b), flagged,
                                     stress=domain == 'Recommendation' and (a,b) == (10,20))
                                     for a,b in [(10,20),(5,10)]}
        result['rq2'][domain] = sensitivity(group, pairs, omitted, reports)
        result['examples'][domain] = example_pairs(domain, group, pairs, omitted)
        result['bootstrap'][domain] = bootstrap(group, repeats, rng, clusters)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('blocks', type=Path, help='Default blocks from audit_evidence.js')
    parser.add_argument('--manifest', type=Path, default=ARXIV_MANIFEST)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--cutoff', type=date.fromisoformat, default=date(2026, 6, 30))
    parser.add_argument('--bootstrap', type=int, default=500)
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()
    report = analyze(json.loads(args.blocks.read_bytes()), args.manifest, args.cutoff.isoformat(),
                     args.bootstrap, args.seed)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + '\n')
