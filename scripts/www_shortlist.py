"""Retrospective selection of one familiar baseline from a later table's rows."""
import argparse
from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache, partial
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

import numpy as np
from www_author_links import author_records
from www_matched import influence

from validate_rankings import ARXIV_MANIFEST, ROOT, Fit, block_pairs, cluster_ids, comparisons, specified
from www_panels import indexed_pairs, matching_panels

QUARTERS = tuple(date.fromisoformat(day) for day in (
    '2026-01-01', '2026-04-01', '2026-07-01', '2026-10-01', '2027-01-01'
))
METHODS = ('bt', 'frequency', 'direct')
# Extra controls apply to reranking an observed list only. The prospective
# experiment in www_prospective_pool uses the original three nominations.
RERANKERS = METHODS + ('rare', 'recent')
MIN_CANDIDATES = 3
SEED = 42
REPEATS = 5000
SCORE_TOLERANCE = 1e-8


def load_metadata(path):
    records = {}
    for row, authors in author_records(path):
        published = date.fromisoformat(row['published'][:10]) if row.get('published') else None
        updated = date.fromisoformat(row['updated'][:10]) if row.get('updated') else None
        if published and updated and published <= updated:
            records['arxiv:' + row['arxivId']] = (published, updated, authors)
    return records


def known_links(blocks):
    """Combine declared experiment origins and the WWW partial-panel overlap screen."""
    _, panels = matching_panels(blocks, indexed_pairs(blocks))
    overlaps = sorted({tuple(sorted(p['works'])) for p in panels})
    # Synthetic link records allow the same transitive clustering as declared origins.
    links = [{'work': work, 'experimentOrigins': [f'matched-panel:{i}']}
             for i, pair in enumerate(overlaps) for work in pair]
    return cluster_ids(blocks + links), overlaps


def context(block, dataset_specific):
    domain, task, dataset = (block[k] for k in ('domain', 'task', 'dataset'))
    if specified(domain) and specified(task):
        if not dataset_specific:
            return domain, task
        if specified(dataset):
            return domain, task, dataset
    return None


def first_edition(blocks, metadata):
    """Keep entire dated works with consistent v1 locators, on both sides of each split."""
    excluded = set()
    for block in blocks:
        work = block['work']
        published, updated, _ = metadata[work]
        prefix, _, identifier = work.partition(':')
        target = 'https://arxiv.org/pdf/' + identifier + 'v1'
        if (prefix!='arxiv' or not identifier or published!=updated or
                block.get('url','').partition('#')[0]!=target):
            excluded.add(work)
    return [b for b in blocks if b['work'] not in excluded]


def fit_history(by_work, excluded, *, metadata=None):
    """Build all selectors from identical retained work-pair evidence."""
    counts, first_seen = Counter(), {}
    edges = defaultdict(lambda: [0., 0.])
    for work, matches in by_work.items():
        if work in excluded:
            continue
        models = set()
        for _, left, right, outcome, weight in matches:
            models.update((left, right))
            edge = edges[left, right]
            edge[0] += weight * outcome
            edge[1] += weight
        counts.update(models)
        if metadata is not None:
            # Only the retained edition is known. Backdating a revised paper
            # to its initial posting would introduce unobserved evidence.
            updated = metadata[work][1].toordinal()
            for model in models:
                first_seen[model] = min(first_seen.get(model, updated), updated)

    if not edges:
        return {}, {}
    # Sum repeated pair observations, preserving the BT likelihood exactly.
    fit = Fit([(None, left, right, wins / weight, weight)
               for (left, right), (wins, weight) in edges.items()])
    theta, _ = fit.estimate(fit.weights)
    total = np.bincount(fit.i, fit.weights, fit.n) + np.bincount(fit.j, fit.weights, fit.n)
    wins = (np.bincount(fit.i, fit.weights * fit.y, fit.n)
            + np.bincount(fit.j, fit.weights * (1 - fit.y), fit.n))
    scores = {name: (theta[i], counts[name], wins[i] / total[i])
              for i, name in enumerate(fit.names)}
    if metadata is not None:
        scores = {name: values + (-counts[name], first_seen[name]) for name, values in scores.items()}
    return scores, dict(zip(fit.names, fit.components))


def evaluate_block(block, scores, components, *, methods=METHODS):
    rows = sorted((name, value) for name, value in block['rows'] if name in scores)
    if len(rows) < MIN_CANDIDATES:
        return None
    outcome = Counter()
    for left, right, win in block_pairs({**block, 'rows': rows}):
        outcome[left] += win
        outcome[right] += 1 - win

    selectors = []
    for i in range(len(methods)):
        highest = max(scores[name][i] for name, _ in rows)
        top = [name for name, _ in rows if highest - scores[name][i] <= SCORE_TOLERANCE]
        selectors.append(sum(outcome[name] for name in top) / (len(top) * (len(rows) - 1)))
    disconnected = len({components[name] for name, _ in rows}) > 1
    return tuple(selectors), len(rows), disconnected


def summarize(eligible, scored, *, include_work_support=False, methods=METHODS):
    by_work = defaultdict(list)
    for work, values, _, _ in scored:
        by_work[work].append(values)
    work_order = sorted(by_work)
    work_scores = np.array([np.mean(by_work[w], axis=0) for w in work_order])
    points = work_scores.mean(axis=0).tolist() if len(work_scores) else [None] * len(methods)
    rows = {'eligibleWorks': len({b['work'] for b in eligible}), 'eligibleBlocks': len(eligible),
            'scoredWorks': len(by_work), 'scoredBlocks': len(scored),
            'blocksWithDisconnectedCandidates': sum(disconnected for _, _, _, disconnected in scored),
            'candidateCountHistogram': dict(sorted(Counter(n for _, _, n, _ in scored).items())),
            'meanFractionalWinRate': dict(zip(methods, points)), 'pairedDifferences': {}}
    if include_work_support:
        eligible_counts = Counter(b['work'] for b in eligible)
        rows['workSupport'] = [
            {'work': work, 'eligibleBlocks': eligible_counts[work], 'scoredBlocks': len(by_work[work]),
             'meanFractionalWinRate': dict(zip(methods, scores.tolist()))}
            for work, scores in zip(work_order, work_scores)
        ]
        # Every unordered pair awards one point in total, including ties.
        # Uniform selection among the same n methods therefore scores exactly
        # n(n-1)/2 divided by n(n-1) in expectation, even as n varies.
        if len(work_scores):
            differences = work_scores - .5
            draws = np.random.default_rng(SEED).integers(len(work_scores),size=(REPEATS,len(work_scores)))
            interval = np.quantile(differences[draws].mean(axis=1), [.025, .975], axis=0)
            rows['versusUniform'] = {
                name: dict(mean=float(differences[:,i].mean()),
                           percentile95=interval[:,i].tolist() if len(work_scores)>1 else None)
                for i,name in enumerate(methods)
            }
    rng = np.random.default_rng(SEED)
    # Preserve the order of the original three work bootstrap draws.
    pairs = list(combinations(range(len(methods)), 2))
    for left, right in sorted(pairs, key=lambda pair: pair[1] >= len(METHODS)):
        delta = interval = None
        if len(work_scores):
            differences = work_scores[:, left] - work_scores[:, right]
            delta = float(differences.mean())
            if len(work_scores) > 1:
                drawn = rng.choice(differences, size=(REPEATS, len(differences))).mean(axis=1)
                interval = np.quantile(drawn, [.025, .975]).tolist()
        rows['pairedDifferences'][f'{methods[left]}Minus{methods[right].capitalize()}'] = {
            'mean': delta, 'percentile95': interval,
            'influence': influence(differences) if len(work_scores) else None}
    return rows


def heldout_dependence(evaluations, metadata, clusters, *, methods=METHODS):
    """Conditional sensitivity of the held-out evidence, keeping historical fits fixed."""
    # Author links are restricted to scored test works. A shared panel can
    # connect two of these works via the existing graph-wide cluster ID.
    contrasts = [('bt', 'frequency'), ('bt', 'direct'), ('direct', 'frequency')]
    contrasts.extend((model, control) for model in ('bt', 'direct')
                     for control in ('rare', 'recent') if control in methods)
    by_work = defaultdict(list)
    for work, dataset, results in evaluations:
        scores = dict(zip(methods, results, strict=True))
        by_work[work].append((dataset, tuple(scores[lhs] - scores[rhs] for lhs, rhs in contrasts)))
    if not by_work:
        return None
    links = []
    for work in sorted(by_work):
        labels = [('panel', clusters[work])]
        labels.extend(('author', name) for name in sorted(metadata[work][2]))
        links.append(dict(work=work, experimentOrigins=labels))
    components = defaultdict(list)
    for work, root in cluster_ids(links).items():
        components[root].append(work)
    groups = sorted(sorted(group) for group in components.values())
    names = [lhs + 'Minus' + rhs.capitalize() for lhs, rhs in contrasts]

    def named(values):
        return dict(zip(names, values.tolist(), strict=True))

    def support(scores):
        return dict(works=len(scores), differences=named(np.mean(scores, axis=0)) if scores else None)

    def work_means(omit=None):
        result = {}
        for w, pairs in by_work.items():
            values = [v for dataset, v in pairs if omit is None or dataset != omit]
            if values:
                result[w] = np.mean(values, axis=0)
        return result

    scores = work_means()
    sums = np.array([np.sum([scores[w] for w in group], axis=0) for group in groups])
    sizes = np.array(list(map(len, groups)))
    intervals = None
    if len(groups) > 1:
        # Sample components jointly for all contrasts and divide by the
        # number of drawn works. Large components retain their full weight.
        ids = np.random.default_rng(SEED).integers(len(groups), size=(REPEATS, len(groups)))
        draws = sums[ids].sum(axis=1) / sizes[ids].sum(axis=1)[:, None]
        intervals = named(np.quantile(draws, [.025, .975], axis=0).T)
    removed = []
    for group in groups:
        kept = [v for w, v in scores.items() if w not in group]
        removed.append(dict(omitted=group, **support(kept)))
    datasets = sorted({d for _, d, _ in evaluations})
    return dict(
        observed=support(list(scores.values())), components=len(groups),
        largestComponent=int(sizes.max()), clusteredPercentile95=intervals,
        equalComponentMean=named(np.mean(sums / sizes[:, None], axis=0)),
        omitComponent=removed,
        omitDataset=[dict(omitted=d, **support(list(work_means(d).values()))) for d in datasets])


def replay(blocks, metadata, clusters, dataset_specific=False, *, sensitivity=False):
    overall_test, overall_scored, quarters = [], [], []
    report = partial(summarize, methods=RERANKERS)
    evaluations = []
    test_by_domain, scored_by_domain = defaultdict(list), defaultdict(list)
    for start, end in zip(QUARTERS, QUARTERS[1:]):
        training, test = defaultdict(list), []
        training_authors, training_clusters = defaultdict(set), defaultdict(set)
        for block in blocks:
            work = block['work']
            published, updated, authors = metadata[work]
            key = context(block, dataset_specific)
            if updated < start and authors and key:
                training[key].append(block)
                training_clusters[clusters[work]].add(work)
                for author in authors:
                    training_authors[author].add(work)
            elif start <= published < end:
                test.append(block)
        quarter_training_works = {b['work'] for group in training.values() for b in group}

        @lru_cache(maxsize=None)
        def history(key):
            groups = defaultdict(list)
            for match in comparisons(training.get(key, ())):
                groups[match[0]].append(match)
            return groups

        @lru_cache(maxsize=None)
        def fitted(key, excluded):
            return fit_history(history(key), excluded, metadata=metadata)

        scored = []
        removed_training_works = {}
        for block in test:
            work = block['work']
            test_by_domain[block['domain']].append(block)
            key = context(block, dataset_specific)
            authors = metadata[work][2]
            if not key or not authors or len(block['rows']) < MIN_CANDIDATES:
                continue
            if work not in removed_training_works:
                removed_training_works[work] = (set.union({work}, *(training_authors[a] for a in authors))
                                                | training_clusters[clusters[work]])
            excluded = frozenset(removed_training_works[work].intersection(history(key)))
            result = evaluate_block(block, *fitted(key, excluded), methods=RERANKERS)
            if result is not None:
                scored.append((work, *result))
                scored_by_domain[block['domain']].append((work, *result))
                if sensitivity:
                    evaluations.append((work, block['dataset'], result[0]))
        quarters.append({'startInclusive': str(start), 'endExclusive': str(end),
                         'potentialTrainingWorks': len(quarter_training_works),
                         **report(test, scored)})
        overall_test.extend(test)
        overall_scored.extend(scored)
    connected = [row for row in overall_scored if not row[-1]]
    return {**report(overall_test, overall_scored, include_work_support=True), 'quarters': quarters,
            **({'testDependence': heldout_dependence(evaluations, metadata, clusters, methods=RERANKERS)} if sensitivity else {}),
            'byDomain': {domain: report(group, scored_by_domain[domain], include_work_support=True)
                         for domain, group in sorted(test_by_domain.items())},
            'connectedCandidates': report(overall_test, connected)}


def analyze(blocks, metadata, links=None):
    valid = [b for b in blocks if b['work'] == b['source'] and b['work'] in metadata]
    original = first_edition(valid, metadata)
    clusters, overlaps = links if links is not None else known_links(blocks)
    return {
        'protocol': {
            'cutoffs': [str(d) for d in QUARTERS],
            'metadata': 'Dated arXiv blocks from the canonical arXiv source, with known author lists required on both sides.',
            'training': 'Last update strictly before the quarter start. Hold out the target work, preprints sharing any normalized author, and its experiment-link cluster before fitting.',
            'testing': 'First posting in the quarter. Outcomes come from the extracted version, which may have been updated later.',
            'firstEdition': 'Sensitivity only. Refit and score on works with all canonical PDF links at v1 and equal posting and update dates. Retain the original exclusion clusters. The restriction uses retrospective revision metadata.',
            'uniform': 'Uniform choice from the same surviving methods has expected fractional win rate 0.5 in every scored block. Intervals resample works, without Monte Carlo selection noise.',
            'links': 'Declared experiment origins and exact multi-dataset multi-metric panels flagged by the WWW overlap screen.',
            'pool': 'At least three methods from the held-out block with retained prior comparison evidence in the same context.',
            'selection': {
                'bt': 'Bradley–Terry MAP with independent Gaussian priors (sigma=1.5). Priors anchor scores across disconnected components.',
                'frequency': 'Number of distinct retained prior works containing the model in a comparison.',
                'direct': 'Historical fractional wins divided by historical comparison weight, with half credit for ties.',
                'rare': 'Fewest distinct retained comparison works in context. Post hoc control.',
                'recent': 'Latest first observed update date across retained comparison works in context. Post hoc control, not a model release date.',
                'comparisonWeight': 'Average each pair within a work, then give each work a total weight of one in its context.',
                'selectionTieTolerance': SCORE_TOLERANCE,
                'selectionTies': 'Expected score of choosing uniformly among the tied top methods.',
            },
            'scoring': 'Fraction of other candidates beaten within a block, with half credit for ties. Average blocks within work, then weight works equally.',
            'connectedCandidates': 'Keep blocks whose entire common candidate pool lies in one training comparison component.',
            'coverage': 'Denominator is all blocks from dated test works, including blocks with too few candidates or insufficient metadata to score.',
            'bootstrap': {'unit': 'held-out work', 'paired': True, 'repeats': REPEATS, 'seed': SEED,
                          'interval': '95% percentile interval conditional on observed historical fits'},
            'scope': 'Retrospective choice among methods the authors evaluated. Assesses neither unseen methods nor performance under a prospective common protocol.',
        },
        'coverage': {'inputWorks': len({b['work'] for b in blocks}), 'inputBlocks': len(blocks),
                     'datedArxivWorks': len({b['work'] for b in valid}), 'datedArxivBlocks': len(valid),
                     'datedArxivWorksWithAuthors': len({b['work'] for b in valid if metadata[b['work']][2]})},
        'exactPanelOverlapWorkPairs': overlaps,
        'domainTask': replay(valid, metadata, clusters, sensitivity=True),
        'firstEdition': replay(original, metadata, clusters),
        'domainTaskDataset': replay(valid, metadata, clusters, dataset_specific=True),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blocks', type=Path, default=ROOT / 'data/blocks.json')
    parser.add_argument('--manifest', type=Path, default=ARXIV_MANIFEST)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    blocks = args.blocks.read_bytes()
    report = analyze(json.loads(blocks), load_metadata(args.manifest))
    report['inputSha256'] = {'blocks': sha256(blocks).hexdigest(),
                             'manifest': sha256(args.manifest.read_bytes()).hexdigest()}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False, sort_keys=True) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
