"""Reproduce the dataset row of the coverage table and its size sensitivity."""
from collections import Counter, defaultdict
from itertools import combinations
import json
from pathlib import Path
from random import Random

FIELDS = ('task', 'metric', 'direction', 'dataset')
MINIMUM = 5
DRAWS = 5000
SEED = 2027

# Deliberately over-pool single-year labels as a sensitivity check only. In
# particular, passage and document retrieval need not use the same test set.
DL_LABELS = {
    label: f'TREC DL {year}'
    for year in (2019, 2020)
    for label in (f'DL{year%100}', f'MS MARCO DL-{year%100}', f'MS MARCO v1 DL{year%100}',
                  f'TREC Deep Learning {year}', f'TREC DL {year} (in-domain)',
                  f'TREC DL {year} (passage)', f'TREC DL {year} (Documents)',
                  f'DL {year} (lsr_benchmark subsample)', f'MS MARCO Passage (TREC DL{year%100})')
}


def known(value):
    return value and value.strip() and not any(
        x in value.casefold() for x in ('unspecified', 'not reported', 'paper-defined'))


def index(blocks, aliases=None):
    """One bit per work. Only methods from the very same block form an edge."""
    ids = {w: 1 << i for i, w in enumerate(sorted({b['work'] for b in blocks}))}
    groups = defaultdict(list)
    for b in blocks:
        if b.get('terraDraft'):
            raise ValueError('Unreviewed Terra rows are outside the coverage analysis')
        key = tuple(b[k] for k in FIELDS)
        if not all(map(known, key)):
            continue
        if aliases:
            key = (*key[:-1], aliases.get(key[-1], key[-1]))
        groups[key].append(b)
    settings, by_pair = [], defaultdict(list)
    for key in sorted(groups):
        works, models, pairs = 0, defaultdict(int), defaultdict(int)
        for block in groups[key]:
            work = ids[block['work']]
            names = sorted(m for m, _ in block['rows'])
            if len(names) < 2 or len(set(names)) != len(names):
                raise ValueError('Expected distinct models from a ranked block')
            works |= work
            for name in names:
                models[name] |= work
            for pair in combinations(names, 2):
                pairs[pair] |= work
        for pair, mask in pairs.items():
            if mask.bit_count() >= 2:
                by_pair[pair].append(mask)
        if works.bit_count() < MINIMUM:
            continue
        common = {m: mask.bit_count() for m, mask in models.items() if mask.bit_count() >= MINIMUM}
        overlaps = [dict(pair=[a,b], sameWork=(models[a] & models[b]).bit_count(),
                         sameBlock=pairs.get((a,b), 0).bit_count())
                    for a,b in combinations(sorted(common), 2)]
        settings.append(dict(zip(FIELDS, key), works=works.bit_count(), frequentMethods=common,
                             frequentOverlaps=overlaps,
                             largestPair=max(mask.bit_count() for mask in pairs.values()),
                             eligiblePairs=sum(m.bit_count() >= MINIMUM for m in pairs.values())))
    return len(ids), settings, by_pair


def summarize(indexed):
    n, settings, pairs = indexed
    levels = {}
    for threshold in range(2, MINIMUM + 1):
        kept = [[m for m in masks if m.bit_count() >= threshold] for masks in pairs.values()]
        levels[str(threshold)] = dict(pairs=sum(bool(ms) for ms in kept), strata=sum(map(len, kept)))
    return dict(works=n, settings=len(settings),
                withTwoFrequentMethods=sum(len(s['frequentMethods']) >= 2 for s in settings),
                withPair=sum(bool(s['eligiblePairs']) for s in settings),
                thresholds=levels, details=settings)


def subsample(indexed, count, draws, seed):
    """Draw whole works without replacement. Reapply the threshold after each draw."""
    n, _, pairs = indexed
    if not MINIMUM <= count <= n or draws < 1:
        raise ValueError('Invalid sample size or number of draws')
    pools = [[m for m in masks if m.bit_count() >= MINIMUM] for masks in pairs.values()]
    pools = [masks for masks in pools if masks]
    rng = Random(seed)
    bits = [1 << i for i in range(n)]
    hist = Counter()
    for _ in range(draws):
        # Sorting iid random keys keeps the seeded sample independent of
        # random.sample implementation changes. Distinct bits sum to a mask.
        selected = sum(sorted(bits, key=lambda _: rng.random())[:count])
        retained = sum(any((mask & selected).bit_count() >= MINIMUM for mask in masks)
                       for masks in pools)
        hist[retained] += 1

    def percentile(p):
        seen = 0
        for k, frequency in sorted(hist.items()):
            seen += frequency
            if 1000 * seen >= p * draws:
                return k

    return dict(works=count, draws=draws, seed=seed, median=percentile(500),
                central95=[percentile(25), percentile(975)], zero=hist[0],
                histogram={str(k): v for k, v in sorted(hist.items())})


def analyze(blocks, draws=DRAWS, seed=SEED):
    if any(b['domain'] not in ('Recommendation','Search') for b in blocks):
        raise ValueError('Unknown domain in coverage analysis')
    rec = index([b for b in blocks if b['domain'] == 'Recommendation'])
    retrieval = [b for b in blocks if b['domain'] == 'Search']
    search = index(retrieval)
    pooled = summarize(index(retrieval, DL_LABELS))
    return dict(minWorks=MINIMUM, fields=list(FIELDS),
                domains={'Recommendation': summarize(rec), 'Search': summarize(search)},
                matchedSizeRecommendation=subsample(rec, search[0], draws, seed),
                searchDLStress=dict(pooled, aliases={x: DL_LABELS[x] for x in sorted(
                    {b['dataset'] for b in retrieval} & DL_LABELS.keys())}))


if __name__ == '__main__':
    result = analyze(json.loads(Path('data/blocks.json').read_bytes()))
    for name, row in [*result['domains'].items(), ('Search · pooled DL labels', result['searchDLStress'])]:
        print(name, row['settings'], 'settings,', row['withPair'], 'with repeated pairs')
        print('Distinct pairs by minimum studies', {n: v['pairs'] for n,v in row['thresholds'].items()})
    trial = result['matchedSizeRecommendation']
    print('Recommendation subsets', trial['works'], 'works, median', trial['median'],
          'central 95%', trial['central95'], 'zero', trial['zero'], 'of', trial['draws'])
