"""Paired diagnostics for the held-out baseline-selection experiment."""
from collections import Counter, defaultdict
from math import isclose
from statistics import mean

import numpy as np
from scipy.special import expit

from validate_rankings import block_pairs
from www_shortlist import METHODS, REPEATS, SCORE_TOLERANCE, SEED


def neutral_modes(history, sigma=1.5):
    """Fit one scalar per method against opponents fixed at the prior mean.

    The strictly decreasing derivative is wins - exposure * logistic(x) - x/sigma².
    Keep the weight on each historical work-pair exactly as in the joint fit.
    """
    wins, exposure = Counter(), Counter()
    for matches in history.values():
        for _, left, right, outcome, weight in matches:
            exposure[left] += weight
            exposure[right] += weight
            wins[left] += outcome * weight
            wins[right] += (1 - outcome) * weight
    names = sorted(exposure)
    mass = np.array([exposure[m] for m in names])
    hits = np.array([wins[m] for m in names])
    high = mass * sigma**2
    low = -high
    for _ in range(60):
        x = (low + high) / 2
        up = hits - mass * expit(x) > x / sigma**2
        low, high = np.where(up, x, low), np.where(up, high, x)
    return dict(zip(names, (low + high) / 2))


def observe(block, selection, neutral):
    pool, picks, scores = selection
    best = max(neutral[x] for x in pool)
    top = {x for x in pool if best - neutral[x] <= SCORE_TOLERANCE}
    picks = {**picks, 'neutral': top}
    # Reconstruct the outcome of every pick, including uniform selection
    # among tied maximizers. Check the original three before adding a fourth.
    rows = [(m, v) for m, v in block['rows'] if m in pool]
    if len(rows) != len(pool):
        raise ValueError('Non-unique test pool')
    points = Counter()
    for a, b, win in block_pairs(dict(rows=rows, direction=block['direction'], url=block.get('url'))):
        points[a] += win
        points[b] += 1 - win
    values = {k: mean(points[m] for m in sorted(names)) / (len(pool)-1) for k, names in picks.items()}
    if any(not isclose(scores[k], values[k], abs_tol=1e-12) for k in METHODS):
        raise ValueError('Changed held-out choice outcome')
    return dict(work=block['work'], experiment_id=block.get('experiment_id'),
                table=block.get('table'), dataset=block['dataset'],
                metric=block.get('metric'), url=block.get('url'), pool=sorted(pool),
                picks={k: sorted(names) for k, names in picks.items()}, scores=values)


def audit(observations, groups):
    """The unit of analysis is a work, including works with identical selections."""
    by_work = defaultdict(list)
    for row in observations:
        by_work[row['work']].append(row)
    if not by_work or sorted(w for g in groups for w in g) != sorted(by_work) or not all(groups):
        raise ValueError('Invalid held-out groups')
    means = {w: {k: mean(b['scores'][k] for b in rows) for k in (*METHODS, 'neutral')}
             for w, rows in sorted(by_work.items())}
    draws = np.random.default_rng(SEED).integers(len(groups), size=(REPEATS, len(groups)))
    counts = np.array(list(map(len, groups)))[draws].sum(axis=1)
    contrasts = {}
    for method in ('frequency', 'direct', 'neutral'):
        delta = {w: v['bt'] - v[method] for w, v in means.items()}
        same = [b['picks']['bt'] == b['picks'][method] for b in observations]
        touched = {b['work'] for b, equal in zip(observations, same) if not equal}
        sums = np.array([sum(delta[w] for w in group) for group in groups])
        ci = np.quantile(sums[draws].sum(axis=1) / counts, [.025, .975]).tolist()
        omit = {w: mean(d for key, d in delta.items() if key != w) for w in delta} if len(delta)>1 else {}
        contrasts[method] = dict(
            sameBlocks=sum(same), differentBlocks=len(same)-sum(same), differentWorks=len(touched),
            btAhead=sum(d > 1e-12 for d in delta.values()), otherAhead=sum(d < -1e-12 for d in delta.values()),
            tiedWorks=sum(abs(d) <= 1e-12 for d in delta.values()), mean=mean(delta.values()),
            clustered95=ci if len(groups)>1 else None, omitTestWork=omit)
    return dict(blocks=len(observations), works=len(means), components=len(groups),
                neutral=mean(v['neutral'] for v in means.values()),
                btMinus=contrasts, workScores=means, observations=observations)
