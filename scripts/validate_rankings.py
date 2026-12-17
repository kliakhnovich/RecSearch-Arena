"""Offline publication-cluster bootstrap and forward validation of Arena comparisons."""
import argparse
from collections import Counter, defaultdict
from datetime import date
from itertools import combinations
import json
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
ARXIV_MANIFEST = ROOT / 'data/dates.jsonl'
PROTOCOL = ('domain', 'task', 'metric', 'direction', 'dataset', 'candidates',
            'preprocessing', 'split', 'language', 'backbone', 'trainingCondition')


def specified(value):
    """Keep the original validation exclusion policy explicit in all analyses."""
    return bool(value and value.strip()) and not any(
        x in value.casefold() for x in ('unspecified', 'not reported', 'paper-defined'))


def block_pairs(block):
    if block['direction'] not in ('higher', 'lower'):
        raise ValueError(f"Unknown metric direction at {block['url']}")
    higher = block['direction'] == 'higher'
    for (a, x), (b, y) in combinations(sorted(block['rows']), 2):
        yield a, b, .5 if x == y else float((x > y) == higher)


def comparisons(blocks, omitted=None):
    """Collapse within work, then distribute a unit weight over its retained pairs."""
    pairs = defaultdict(lambda: [0., 0])
    for index, block in enumerate(blocks):
        for a, b, outcome in block_pairs(block):
            if omitted and (index, a, b) in omitted:
                continue
            row = pairs[block['work'], a, b]
            row[0] += outcome
            row[1] += 1
    counts = Counter(p for p, _, _ in pairs)
    return [(p, a, b, wins / n, 1 / counts[p]) for (p, a, b), (wins, n) in pairs.items()]


class Fit:
    def __init__(self, matches):
        self.names = sorted({n for m in matches for n in m[1:3]})
        self.index = {n: i for i, n in enumerate(self.names)}
        self.i = np.array([self.index[m[1]] for m in matches], dtype=int)
        self.j = np.array([self.index[m[2]] for m in matches], dtype=int)
        self.y = np.array([m[3] for m in matches])
        self.weights = np.array([m[4] for m in matches])
        self.n = len(self.names)
        self.components = self.components_for(self.weights)

    def components_for(self, weights):
        # Protocol and score audits import this module without fitting a model.
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components

        keep = weights > 0
        graph = coo_matrix((weights[keep], (self.i[keep], self.j[keep])), shape=(self.n, self.n))
        return connected_components(graph, directed=False)[1]

    def estimate(self, weights, sigma=1.5):
        from scipy.optimize import minimize
        from scipy.special import expit

        ridge = 1 / sigma**2
        def objective(theta):
            delta = theta[self.i] - theta[self.j]
            error = weights * (expit(delta) - self.y)
            loss = np.sum(weights * (np.logaddexp(0, delta) - self.y * delta)) + ridge * (theta @ theta) / 2
            gradient = ridge * theta + np.bincount(self.i, error, self.n) - np.bincount(self.j, error, self.n)
            return loss, gradient
        result = minimize(objective, np.zeros(self.n), jac=True, method='L-BFGS-B', options={'ftol': 1e-12})
        if not result.success:
            raise RuntimeError(result.message)
        theta = result.x
        prob = expit(theta[self.i] - theta[self.j])
        info = weights * prob * (1 - prob)
        diagonal = ridge + np.bincount(self.i, info, self.n) + np.bincount(self.j, info, self.n)
        return theta, theta - 1.64 / np.sqrt(diagonal)

    def conservative(self, weights, component, sigma=1.5):
        """As in the UI, use full information for connected groups of <=180."""
        theta, score = self.estimate(weights, sigma)
        if len(component) <= 180:
            from scipy.special import expit
            from scipy.sparse import coo_matrix, diags

            p = expit(theta[self.i] - theta[self.j])
            info = weights * p * (1 - p)
            diag = 1 / sigma**2 + np.bincount(self.i, info, self.n) + np.bincount(self.j, info, self.n)
            offdiag = coo_matrix((-info, (self.i, self.j)), shape=(self.n, self.n)).tocsr()
            hessian = diags(diag) + offdiag + offdiag.T
            covariance = np.linalg.inv(hessian[component][:, component].toarray())
            score[component] = theta[component] - 1.64 * np.sqrt(covariance.diagonal())
        return theta, score


def cluster_ids(blocks):
    parents = {b['work']: b['work'] for b in blocks}
    def root(x):
        while parents[x] != x:
            parents[x] = parents[parents[x]]
            x = parents[x]
        return x
    origins = {b['url']: b['work'] for b in blocks if b.get('url')}
    for b in blocks:
        for origin in b.get('experimentOrigins', ()):
            primary = origins.setdefault(origin, b['work'])
            parents[root(b['work'])] = root(primary)
    return {p: root(p) for p in parents}


def established(matches, fit):
    support, opponents = defaultdict(set), defaultdict(set)
    for paper, a, b, _, _ in matches:
        support[a].add(paper)
        support[b].add(paper)
        opponents[a].add(b)
        opponents[b].add(a)
    return np.array([len(support[n]) >= 3 and len(opponents[n]) >= 3 for n in fit.names])


def bootstrap(blocks, repeats, rng, clusters=None):
    """Track established models inside a connected component on each resample."""
    from scipy.special import expit
    from scipy.sparse import coo_matrix, diags
    from scipy.sparse.linalg import spsolve

    matches = comparisons(blocks)
    if not matches:
        return {'clusters': 0, 'established': 0, 'repeats': repeats, 'top': []}
    fit = Fit(matches)
    biggest = np.bincount(fit.components).argmax()
    component = np.flatnonzero(fit.components == biggest)
    clusters = cluster_ids(blocks) if clusters is None else clusters
    units = sorted({clusters[m[0]] for m in matches})
    unit_index = {p: i for i, p in enumerate(units)}
    source = np.array([unit_index[clusters[m[0]]] for m in matches])
    cohort = np.flatnonzero(established(matches, fit) & (fit.components == biggest))
    if not len(cohort):
        return {'clusters': len(units), 'established': 0, 'repeats': repeats, 'top': []}
    theta, point = fit.conservative(fit.weights, component)
    probability = expit(theta[fit.i] - theta[fit.j])
    information = fit.weights * probability * (1 - probability)
    diagonal = 1 / 1.5**2 + np.bincount(fit.i, information, fit.n) + np.bincount(fit.j, information, fit.n)
    offdiag = coo_matrix((-information, (fit.i, fit.j)), shape=(fit.n, fit.n)).tocsr()
    hessian = (diags(diagonal) + offdiag + offdiag.T).tocsc()
    uncertainty = {}
    for model in ('SASRec', 'BM25'):
        if model in fit.index and fit.components[fit.index[model]] == biggest:
            i = fit.index[model]
            unit = np.zeros(fit.n)
            unit[i] = 1
            uncertainty[model] = dict(diagonalSE=float(1 / np.sqrt(diagonal[i])),
                                      fullLaplaceSE=float(np.sqrt(spsolve(hessian, unit)[i])))

    chosen = sorted(cohort, key=lambda i: (-point[i], -theta[i]))[:10]
    samples = defaultdict(list)
    overlaps = []
    for _ in range(repeats):
        multiplicity = rng.multinomial(len(units), np.full(len(units), 1 / len(units)))[source]
        weights = fit.weights * multiplicity
        # Removing works can disconnect the original main component. Rank only
        # its largest surviving fragment and record absences from that fragment.
        labels = fit.components_for(weights)
        main = np.bincount(labels[component]).argmax()
        fragment = np.flatnonzero(labels == main)
        if len(fragment) < 2:
            overlaps.append(0)
            continue
        draw_theta, scores = fit.conservative(weights, fragment)
        eligible = cohort[labels[cohort] == main]
        order = sorted(eligible, key=lambda i: (-scores[i], -draw_theta[i]))
        ranks = {i: r for r, i in enumerate(order, 1)}
        overlaps.append(len(set(order[:10]).intersection(chosen)))
        for i in chosen:
            if i in ranks:
                samples[i].append(ranks[i])
    return {'clusters': len(units), 'established': len(cohort), 'repeats': repeats,
            'meanTop10Overlap': float(np.mean(overlaps)) if overlaps else None,
            'uncertainty': uncertainty, 'top': [
        {'model': fit.names[i], 'rank': rank, 'present': len(samples[i]),
         'top10Draws': sum(r <= 10 for r in samples[i]),
         'rankInterval': np.quantile(samples[i], [.025, .975], method='nearest').astype(int).tolist() if samples[i] else None}
        for rank, i in enumerate(chosen, 1)]}


def forward(blocks, cutoff, manifest=ARXIV_MANIFEST):
    """Compare fitted strengths, direct majority and prior work frequency.

    The auxiliary author-disjoint stratum requires observed author lists. All
    methods train in the same recorded protocol. Frequency, unlike BT, can
    compare known opponents from disconnected components.
    """
    from www_author_links import author_records
    metadata = {'arxiv:' + r['arxivId']: dict(r, author_keys=keys)
                for r, keys in author_records(manifest)}
    train, test = defaultdict(list), defaultdict(list)
    for b in blocks:
        m = metadata.get(b['source'])
        if not m or b['work'] != b['source'] or len(b['rows']) < 2:
            continue
        if b.get('inferredFields') or not all(specified(b[k]) for k in
                                              ('dataset', 'split', 'candidates', 'preprocessing')):
            continue
        key = tuple(b[k] for k in PROTOCOL)
        if not m.get('published') or not m.get('updated'):
            continue
        if m['published'][:10] <= m['updated'][:10] <= cutoff:
            train[key].append(b)
        elif m['published'][:10] > cutoff:
            test[key].append(b)
    def authors(work):
        return metadata[work]['author_keys']
    training_work = {b['work'] for group in train.values() for b in group}
    training_authors = set().union(*(authors(w) for w in training_work))
    origins = cluster_ids(blocks)
    train_clusters = {origins[w] for w in training_work}
    scores = defaultdict(Counter)
    tested = defaultdict(set)
    per_work = defaultdict(lambda: defaultdict(Counter))
    for key, group in test.items():
        past = comparisons(train[key])
        fit = Fit(past) if past else None
        theta = fit.estimate(fit.weights)[0] if fit else None
        direct = Counter()
        appearances = defaultdict(set)
        for paper, a, b, y, _ in past:
            direct[a, b] += np.sign(y - .5)
            appearances[a].add(paper)
            appearances[b].add(paper)
        for work, a, b, y, _ in comparisons(group):
            strata = ['all']
            if authors(work) and authors(work).isdisjoint(training_authors) and origins[work] not in train_clusters:
                strata.append('noKnownAuthorOrOriginOverlap')
            for stratum in strata:
                row = scores[stratum]
                tested[stratum].add(work)
                row['total'] += 1
                if not fit or a not in fit.index or b not in fit.index:
                    continue
                winner = int(np.sign(y - .5))
                frequent = int(np.sign(len(appearances[a]) - len(appearances[b])) == winner)
                item = per_work[stratum][work]
                item['frequency'] += 1
                item['frequencyCorrect'] += frequent
                row['frequencyCovered'] += 1
                row['frequencyCorrect'] += frequent
                i, j = fit.index[a], fit.index[b]
                if fit.components[i] != fit.components[j]:
                    continue
                bt = int(np.sign(np.round(theta[i] - theta[j], 8))) == winner
                item['covered'] += 1
                item['correct'] += int(bt)
                row['btCovered'] += 1
                row['btCorrect'] += int(bt)
                if (a, b) in direct:
                    majority = int(np.sign(direct[a, b]) == winner)
                    item['shared'] += 1
                    item['btSharedCorrect'] += int(bt)
                    item['frequencySharedCorrect'] += frequent
                    item['directCorrect'] += majority
                    row['sharedCovered'] += 1
                    row['btSharedCorrect'] += int(bt)
                    row['frequencySharedCorrect'] += frequent
                    row['directCorrect'] += majority
    report = {}
    for stratum in ('all', 'noKnownAuthorOrOriginOverlap'):
        row = scores[stratum]
        works = per_work[stratum].values()
        counts = {key: row[key] for key in ('total', 'btCovered', 'btCorrect', 'frequencyCovered',
                  'frequencyCorrect', 'sharedCovered', 'btSharedCorrect', 'frequencySharedCorrect', 'directCorrect')}

        def macro(hit, eligible):
            rates = [w[hit] / w[eligible] for w in works if w[eligible]]
            return float(np.mean(rates)) if rates else None

        report[stratum] = {
            **counts, 'works': len(tested[stratum]), 'coveredWorks': sum(bool(w['covered']) for w in works),
            'frequencyWorks': len(works), 'sharedWorks': sum(bool(w['shared']) for w in works),
            'btWorkMacroAccuracy': macro('correct', 'covered'),
            'frequencyWorkMacroAccuracy': macro('frequencyCorrect', 'frequency'),
            'sharedWorkMacroAccuracy': {m: macro(field, 'shared') for m, field in (
                ('bt', 'btSharedCorrect'), ('frequency', 'frequencySharedCorrect'), ('direct', 'directCorrect'))},
        }
    return {'cutoff': cutoff, 'trainingWorks': len(training_work),
            'trainingWorksMissingAuthors': sum(not authors(w) for w in training_work), 'test': report}



if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('blocks', type=Path)
    parser.add_argument('--cutoff', type=date.fromisoformat, default=date(2026, 6, 30))
    parser.add_argument('--bootstrap', type=int, default=100)
    args = parser.parse_args()
    blocks = json.loads(args.blocks.read_bytes())
    rng = np.random.default_rng(42)
    print(json.dumps({'bootstrap': {domain: bootstrap([b for b in blocks if b['domain'] == domain], args.bootstrap, rng)
                                    for domain in ['Recommendation', 'Search']}, 'forward': forward(blocks, args.cutoff.isoformat())}, indent=2))
