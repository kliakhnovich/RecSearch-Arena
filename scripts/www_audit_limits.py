"""What can two balanced, small work samples say about all-pairs recovery?"""
from itertools import product
import json
from math import comb, prod
from pathlib import Path


def tail(sizes, draws, successes, observed):
    """Number of stratified samples with at least 'observed' complete works."""
    ways = []
    for n, k, m in zip(sizes, draws, successes, strict=True):
        ways.append([comb(m, i) * comb(n - m, k - i) for i in range(k + 1)])
    return sum(prod(ways[j][x] for j, x in enumerate(xs))
               for xs in product(*(range(k + 1) for k in draws)) if sum(xs) >= observed)


def lower(sizes, draws, observed):
    """Invert the upper-tail test at 5%, worst allocation for a given total."""
    if (len(sizes) not in (1, 2) or len(sizes) != len(draws) or not 0 <= observed <= sum(draws)
            or any(not 0 < k <= n for n, k in zip(sizes, draws))):
        raise ValueError('Invalid work sample')
    denominator = prod(comb(n, k) for n, k in zip(sizes, draws))

    def worst(total):
        splits = [(total,)] if len(sizes) == 1 else (
            (m, total - m) for m in range(max(0, total - sizes[1]), min(total, sizes[0]) + 1))
        return max((tail(sizes, draws, split, observed), split) for split in splits)

    # Adding a success in either stratum cannot decrease the tail.
    lo, hi = 0, sum(sizes)
    while lo < hi:
        mid = (lo + hi) // 2
        if worst(mid)[0] * 20 <= denominator:
            lo = mid + 1
        else:
            hi = mid
    ways, split = worst(lo)
    return dict(frame=sum(sizes), sampled=sum(draws), complete=observed, lower95=lo,
                allocation=list(split), atBound=ways / denominator,
                belowBound=worst(lo - 1)[0] / denominator if lo else None)


DOMAINS = ('Search', 'Recommendation')


def audit(plan, results, field):
    targets = {x['key']: x for x in plan['targets'] if x[field] != 'negative'}
    if (targets.keys() != results.keys() or len({t['work'] for t in targets.values()}) != len(targets)
            or len(targets) != sum(x[field] != 'negative' for x in plan['targets'])):
        raise ValueError('Every sampled positive work must be represented once')
    sizes, draws, counts = [], [], []
    complete = []
    for key, target in targets.items():
        row = results[key]
        metrics = row['counts']
        if (row.get('group', target[field]) != target[field] or target[field] not in DOMAINS
                or not 0 <= metrics['correct'] <= metrics['pairs'] or not metrics['pairs']):
            raise ValueError('Invalid outcome counts or stratum')
        if metrics['correct'] == metrics['pairs']:
            complete.append(key)
    table = {}
    for domain in DOMAINS:
        n = plan['frame'][domain]['count']
        ids = {k for k, t in targets.items() if t[field] == domain}
        count = len(ids.intersection(complete))
        sizes.append(n)
        draws.append(len(ids))
        counts.append(count)
        table[domain] = lower([n], [len(ids)], count)
    table['Both'] = lower(sizes, draws, sum(counts))
    return dict(completeWorks=sorted(complete), strata=list(DOMAINS), results=table)


def evaluate(root, first, intact):
    one = json.loads((root / 'data/source-first/plan.json').read_bytes())
    many = json.loads((root / 'artifacts/www2027/intact/plan.json').read_bytes())
    if {t['work'] for t in one['targets']} & {t['work'] for t in many['targets']}:
        raise ValueError('Repeated work across source audits')
    columns = {k: v for k, v in first['works'].items() if v['group'] != 'negative'}
    return dict(column=audit(one, columns, 'group'), panel=audit(many, intact['papers'], 'domain'))


def guide_rows(report):
    for name, result in report.items():
        for domain, x in result['results'].items():
            rate = 100 * x['lower95'] / x['frame']
            yield (f"| {name.capitalize()} | {domain} | {x['complete']}/{x['sampled']} | "
                   f"{x['lower95']}/{x['frame']} | {rate:.1f}% |")


def check_guide(root, report):
    lines = (root / 'QUALITY.md').read_text(encoding='utf-8').splitlines()
    if any(lines.count(row) != 1 for row in guide_rows(report)):
        raise ValueError('Work-level recovery bounds changed in QUALITY.md')


if __name__ == '__main__':
    root = Path.cwd()
    first, intact = (json.loads((root / f'reports/{name}.json').read_bytes())
                     for name in ('source-first', 'intact'))
    print(json.dumps(evaluate(root, first, intact), indent=2))
