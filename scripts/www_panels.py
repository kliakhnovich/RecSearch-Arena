"""Common panel identity and overlap screen for the corpus and forward tests."""
from collections import defaultdict
from decimal import Decimal
from itertools import combinations

from validate_rankings import PROTOCOL, block_pairs


def indexed_pairs(blocks):
    """Project each scored comparison to its block index and signed margin."""
    pairs = defaultdict(list)
    for i, block in enumerate(blocks):
        for a, b, point in block_pairs(block):
            pairs[a, b].append((i, int(2 * point - 1)))
    return pairs


def normalized_values(block):
    """Use only declared scales, preserve the original numeric data in blocks.

    Table 2 in MIRAGE reports percentages (https://arxiv.org/html/2607.23762v2).
    PRISM has the same NDCG cutoffs in fractional units (https://arxiv.org/html/2601.16556v1).
    Recall and hit rate remain distinct even if the printed numbers coincide.
    """
    scale = block.get('valueScale')
    if scale is None:
        scaled = (block['source'] == 'arxiv:2607.23762' and block['table'] == 'Table 2'
                  and block['metric'] in ('NDCG@10', 'NDCG@20'))
        scale = .01 if scaled else 1
    if scale <= 0:
        raise ValueError(f"Non-positive scale at {block['url']}")
    return {name: Decimal(str(value)) * Decimal(str(scale)) for name, value in block['rows']}


def matching_panels(blocks, pairs, *, min_shared=6):
    """Flag partial overlaps without equating a numerical match with shared runs.

    A cell here contains both models' scores for one full condition. Drop only
    the matched cells of the later panel, and only in the sensitivity analysis.
    """
    if type(min_shared) is not int or min_shared < 2:
        raise ValueError('Require at least two shared coordinates')
    values = [normalized_values(b) for b in blocks]
    conditions = [tuple(b[k] for k in PROTOCOL) for b in blocks]
    tables = [(b.get('year') or 0, b['source'], b['table'], b['url'], b['work']) for b in blocks]
    omitted = set()
    reports = []
    for (a, b), obs in sorted(pairs.items()):
        if len(obs) < 2 * min_shared:
            continue
        grouped = defaultdict(dict)
        ambiguous = set()
        for i, _ in obs:
            t, k = tables[i], conditions[i]
            if k in grouped[t]:
                ambiguous.add(t)
            grouped[t][k] = i
        valid = sorted(t for t, cells in grouped.items() if t not in ambiguous and len(cells) >= min_shared)
        for before, after in combinations(valid, 2):
            if before[-1] == after[-1]:
                continue
            x, y = grouped[before], grouped[after]
            common = x.keys() & y.keys()
            if len(common) < min_shared:
                continue
            matched = [y[k] for k in common if all(values[x[k]][m] == values[y[k]][m] for m in (a, b))]
            datasets = {blocks[i]['dataset'] for i in matched}
            metrics = {blocks[i]['metric'] for i in matched}
            if len(matched) < min_shared or min(len(datasets), len(metrics)) < 2:
                continue
            omitted.update((i, a, b) for i in matched)
            reports.append(dict(models=[a, b], works=[before[-1], after[-1]],
                                urls=[before[3], after[3]], tables=[before[2], after[2]],
                                matchedCells=len(matched), sharedCells=len(common),
                                datasets=sorted(datasets), metrics=sorted(metrics)))
    return omitted, reports
