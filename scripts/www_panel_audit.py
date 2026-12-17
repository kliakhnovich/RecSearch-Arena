"""Find within-table protocol collisions and repeat the dataset/cutoff study."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import combinations
import json
import math
from pathlib import Path

import numpy as np

from validate_rankings import specified
from www_matched import matched

KEY = ('source_id', 'source_table', 'pdf_page', 'domain', 'task', 'dataset', 'metric',
       'direction', 'preprocessing', 'split', 'candidates', 'language', 'backbone',
       'training_condition')


def collisions(experiments, blocks, use_settings):
    """Count a repeated model pair once per condition group, regardless of multiplicity."""
    by_key = defaultdict(list)
    for pos, entry in enumerate(experiments):
        key = tuple(entry[field] for field in KEY)
        if use_settings:
            key += (entry['panel_axis'], entry['panel_value'])
        by_key[key].append(pos)
    details = []
    for key, positions in by_key.items():
        if len(positions) == 1:
            continue
        signs = defaultdict(list)
        for i in positions:
            for (x, a), (y, b) in combinations(sorted(blocks[i]['rows']), 2):
                signs[x, y].append((a > b) - (a < b))
        repeated = [v for v in signs.values() if len(v) > 1]
        if repeated:
            details.append(dict(source=key[0], work=experiments[positions[0]]['work_id'],
                                domain=key[3], positions=positions, pairs=len(repeated),
                                changed=sum(min(v) != max(v) for v in repeated),
                                reversed=sum(min(v) < 0 < max(v) for v in repeated)))
    return details


def across_tables(experiments, blocks, within):
    """Hold the original within-table disambiguation fixed.

    Count a pair once per original protocol, even with three or more tables.
    Only credit a separation when *every* opposing vote across table labels
    has a different explicit value of the same axis. Unknowns stay unresolved.
    """
    fields = [k for k in KEY if k not in ('source_table','pdf_page')]
    grouped = defaultdict(list)
    for i, e in enumerate(experiments):
        setting = e['panel_axis'], e['panel_value']
        key = tuple(e[k] for k in fields) + (setting if i in within else (None,None))
        grouped[key].append(i)
    works = defaultdict(Counter)
    examples = []
    for group in grouped.values():
        if len({experiments[i]['source_table'] for i in group}) < 2:
            continue
        votes = defaultdict(list)
        for i in group:
            e = experiments[i]
            direction = 1 if e['direction']=='higher' else -1
            for (a,x),(b,y) in combinations(sorted(blocks[i]['rows']), 2):
                sign = direction * ((x>y)-(x<y))
                votes[a,b].append((i,e['source_table'],sign,e['panel_axis'],e['panel_value']))
        for pair, obs in votes.items():
            if len({v[1] for v in obs}) < 2:
                continue
            e = experiments[obs[0][0]]
            item = works[e['domain'],e['work_id']]
            item['pairs'] += 1
            opposing = [(l,r) for l,r in combinations(obs,2) if l[1]!=r[1] and l[2]*r[2]<0]
            if not opposing:
                continue
            item['reversed'] += 1
            different = all(l[3] and l[3]==r[3] and l[4]!=r[4] for l,r in opposing)
            item['separated' if different else 'unresolved'] += 1
            if different and item['separated']==1:
                examples.append(dict(domain=e['domain'], work=e['work_id'], methods=list(pair),
                                     experiments=[experiments[v[0]]['experiment_id'] for v in opposing[0]]))

    def totals(domain=None):
        rows = [(w,v) for (d,w),v in works.items() if domain is None or domain==d]
        return dict(works=len({w for w,_ in rows}),
                    reversalWorks=len({w for w,v in rows if v['reversed']}),
                    **{k:sum(v[k] for _,v in rows) for k in ('pairs','reversed','separated','unresolved')})

    return dict(total=totals(),
                domains={d:totals(d)
                         for d in sorted({e['domain'] for e in experiments})},
                records=[dict(domain=d,work=w,**counts) for (d,w),counts in sorted(works.items())],
                examples=examples)


def summarize(groups):
    return dict(groups=len(groups), works=len({r['work'] for r in groups}),
                sources=len({r['source'] for r in groups}),
                blocks=sum(len(r['positions']) for r in groups),
                pairs=sum(r['pairs'] for r in groups), changed=sum(r['changed'] for r in groups),
                reversed=sum(r['reversed'] for r in groups),
                reversalWorks=len({r['work'] for r in groups if r['reversed']}))


AXES = ('dataset', 'metric', 'cutoff')


def axis_summary(counts):
    """The denominator is four edges per group on each axis, within a work."""
    result = dict(works=len(counts), groups=sum(v[0] for v in counts.values()))
    if not counts:
        return result
    ordered = {w:counts[w] for w in sorted(counts)}
    data = np.asarray(list(ordered.values()), dtype=float)
    rates = data[:,1:] / (4 * data[:, :1])
    diffs = {}
    if len(ordered) > 1:
        indices = np.random.default_rng(42).integers(len(ordered), size=(5000, len(ordered)))
    for i, j in combinations(range(3), 2):
        delta = rates[:,i] - rates[:,j]
        interval = None
        if len(ordered) > 1:
            interval = np.quantile(delta[indices].mean(axis=1), [.025, .975]).tolist()
        diffs[AXES[i] + '-' + AXES[j]] = dict(
            difference=float(delta.mean()), work95=interval,
            positive=int((delta > 0).sum()), negative=int((delta < 0).sum()),
            equal=int((delta == 0).sum()))
    result.update(rates=dict(zip(AXES, rates.mean(axis=0).tolist())), differences=diffs, workCounts=ordered)
    return result


def recall_bands(points, a, b):
    """Same strict groups as the three-axis analysis. Compare disjoint ranks.

    Recall@2k minus Recall@k is the contribution of the next k ranks only
    for nested lists with fixed relevance sets, query weights and denominators.
    Use stored decimals so equal increments cannot become floating-point wins.
    """
    return band_edges([points[i][0] for i in (2, 3, 6, 7)], a, b)


def band_edges(points, a, b):
    """Four prefix blocks in dataset-major order, then increasing cutoff."""
    cells = [tuple(Decimal(str(point[name])) for name in (a,b)) for point in points]
    values = [x for cell in cells for x in cell]
    if min(values) < 0 or max(values) > 100 or min(values) <= 1 < max(values):
        return 'scale', None
    pairs = (cells[:2], cells[2:])
    if any(t < e for early, total in pairs for t, e in zip(total, early)):
        return 'decreasing', None
    dataset_signs = []
    stable = True
    for early, total in pairs:
        first, prefix = early[0] - early[1], total[0] - total[1]
        late = prefix - first
        if not first or not prefix:
            return 'tiedPrefix', None
        if not late:
            return 'tiedIncrement', None
        # Treat the last retained decimal as the rounding unit. Losing
        # trailing zeros in serialization can only widen these intervals.
        r, s = (sum(Decimal(5).scaleb(x.as_tuple().exponent - 1) for x in cell)
                for cell in (early, total))
        stable &= abs(first) > r and abs(prefix) > s and abs(late) > r + s
        dataset_signs.append((first > 0, prefix > 0, late > 0))
    left, right = dataset_signs

    def changes(index):
        return (int(left[0] != right[0]) + int(left[index] != right[index]),
                int(left[0] != left[index]) + int(right[0] != right[index]))
    return 'stable' if stable else 'sensitive', (*changes(1), *changes(2))


# Gaps are measured per rectangle. The second axis compares the early list
# with the total (prefix) or with the increment (band), respectively.
TRANSITIONS = ((1,1), (1,0), (0,0), (0,-1), (-1,-1))


def tally_band(counts, work, edges):
    """Count all five possible transitions before averaging over rectangles."""
    a,b,c,d = edges
    if any(n not in (0,1,2) for n in edges) or b>d or (a-b)%2 or (c-d)%2:
        raise ValueError('Impossible switch counts for strict nested rankings')
    move = ((a-b)//2, (c-d)//2)
    if move not in TRANSITIONS:
        raise ValueError('Impossible change of gap under nesting')
    row = counts.setdefault(work, [0]*(5+len(TRANSITIONS)))
    for i, n in enumerate((1,*edges)):
        row[i] += n
    row[5+TRANSITIONS.index(move)] += 1


def transition_summary(counts):
    """Separate the two causes of a falling gap and assess work influence."""
    shifts = {}
    reversals = []
    gaps = {}
    for work,row in counts.items():
        n,a,b,c,d = row[:5]
        cells = row[5:]
        if (n<=0 or len(cells)!=len(TRANSITIONS) or min(cells)<0 or sum(cells)!=n or
                2*sum(x*k for (x,_),k in zip(TRANSITIONS,cells))!=a-b or
                2*sum(y*k for (_,y),k in zip(TRANSITIONS,cells))!=c-d):
            raise ValueError('Transition counts do not reproduce the two gaps')
        shifts[work] = cells
        if a>b and c<d:
            reversals.append(work)
        gaps[work] = (c-d)/(2*n)
    # A sensitivity check on the fixed cohort, with no new support threshold.
    without = {}
    if len(gaps)>1:
        for work in gaps:
            without[work] = math.fsum(g for w,g in gaps.items() if w!=work)/(len(gaps)-1)
    return dict(order=[list(move) for move in TRANSITIONS], byWork=shifts,
                totals=list(map(sum,zip(*shifts.values()))),
                workShares=[math.fsum(row[5+i]/row[0] for row in counts.values())/len(counts)
                            for i in range(len(TRANSITIONS))],
                positiveToNegative=reversals, bandGapWithout=without)


def band_summary(counts):
    """Each work has two opportunities per axis and group, in both designs."""
    result = dict(works=len(counts), groups=sum(v[0] for v in counts.values()))
    if not counts:
        return result
    rows = {w: counts[w] for w in sorted(counts)}
    result['transitions'] = transition_summary(rows)
    ordered = {w: row[:5] for w,row in rows.items()}
    data = np.asarray(list(ordered.values()), dtype=float)
    rates = data[:, 1:] / (2 * data[:, :1])
    cumulative = rates[:, 0] - rates[:, 1]
    disjoint = rates[:, 2] - rates[:, 3]
    change = np.column_stack((cumulative, disjoint, disjoint - cumulative, rates[:, 3] - rates[:, 1]))
    intervals = [None] * 4
    if len(ordered) > 1:
        indices = np.random.default_rng(42).integers(len(ordered), size=(5000, len(ordered)))
        intervals = np.quantile(change[indices].mean(axis=1), [.025, .975], axis=0).T.tolist()
    result['rates'] = dict(zip(('prefixDataset','prefixCutoff','bandDataset','bandRank'),
                               rates.mean(axis=0).tolist()))
    result['contrasts'] = {
        label: dict(mean=float(change[:, i].mean()), work95=intervals[i])
        for i, label in enumerate(('prefixGap','bandGap','gapChange','rankChange'))}
    result['workCounts'] = ordered
    return result


def compare_axes(blocks, cutoffs):
    """Keep the same methods and all eight observations for each contrast.

    Input blocks already include table settings in the training condition.
    Only exact Recall and NDCG labels qualify. Do not equate Hit Rate to Recall.
    """
    if len(cutoffs) != 2 or not 0 < cutoffs[0] < cutoffs[1]:
        raise ValueError('Two increasing positive cutoffs required')
    metrics = [f'{m}@{k}' for m in ('NDCG','Recall') for k in cutoffs]
    tables = defaultdict(dict)
    for block in blocks:
        if (block['domain'] != 'Recommendation' or block['metric'] not in metrics
                or not specified(block['dataset'])):
            continue
        key = tuple(block[k] for k in ('work','source','table','task','candidates',
                                        'split','preprocessing','language','backbone','trainingCondition'))
        slots = tables[key]
        point = block['dataset'], block['metric']
        if point in slots or block['direction'] != 'higher':
            slots[point] = None
            continue
        values = dict(block['rows'])
        if len(values) != len(block['rows']) or not all(math.isfinite(x) for x in values.values()):
            raise ValueError('Ambiguous method or invalid value')
        slots[point] = values, bool(block.get('inferredFields'))

    counts = {name:defaultdict(lambda: [0,0,0,0]) for name in ('strict','includingTies','specified')}
    bands = {name: {} for name in ('strict','stable','specified')}
    eligibility = Counter()
    decreasing = set()
    for key, slots in tables.items():
        work = key[0]
        ready = {d for d,_ in slots if all(slots.get((d,m)) for m in metrics)}
        for datasets in combinations(sorted(ready), 2):
            # In lexicographic order the three bits encode dataset, metric, cutoff.
            points = [slots[d,m] for d in datasets for m in metrics]
            fully_specified = all(specified(v) for v in key[3:7]) and not any(flag for _,flag in points)
            common = set.intersection(*(set(values) for values,_ in points))
            for a,b in combinations(sorted(common), 2):
                signs = [(v[a] > v[b]) - (v[a] < v[b]) for v,_ in points]
                changes = [sum(signs[i] != signs[i+bit] for i in range(8) if not i & bit)
                           for bit in (4,2,1)]
                if 0 not in signs and cutoffs[1] == 2 * cutoffs[0]:
                    status, edges = recall_bands(points, a, b)
                    eligibility[status] += 1
                    if status == 'decreasing':
                        decreasing.add(work)
                    if edges is not None:
                        for name, keep in [('strict', True), ('stable', status=='stable'),
                                           ('specified', fully_specified)]:
                            if keep:
                                tally_band(bands[name], work, edges)
                for name in counts:
                    if name != 'includingTies' and 0 in signs:
                        continue
                    if name == 'specified' and not fully_specified:
                        continue
                    row = counts[name][work]
                    row[0] += 1
                    for i, n in enumerate(changes, 1):
                        row[i] += n
    result = {k:axis_summary(v) for k,v in counts.items()}
    if cutoffs[1] == 2 * cutoffs[0]:
        bands['withoutDecreases'] = {w: v for w, v in bands['strict'].items() if w not in decreasing}
        result['recallBands'] = dict(eligibility=dict(sorted(eligibility.items())),
                                     decreasesIn=sorted(decreasing),
                                     **{k: band_summary(v) for k, v in bands.items()})
    return result


def compare(experiments, blocks):
    for e, b in zip(experiments, blocks, strict=True):
        if (e['source_id'], e['source_table'], e['dataset'], e['metric'], e['domain']) != (
                b['source'], b['table'], b['dataset'], b['metric'], b['domain']):
            raise ValueError('Mismatch in experiment order')
        if bool(e['panel_axis']) != bool(e['panel_value']):
            raise ValueError('Incomplete table setting')
    original = collisions(experiments, blocks, False)
    residual = collisions(experiments, blocks, True)
    referenced = {i for g in original for i in g['positions']}
    settings = Counter(e['panel_axis'] for e in experiments if e['panel_axis'])
    masked, annotated, baseline = [], [], []
    for i, (e, b) in enumerate(zip(experiments, blocks)):
        if e['domain'] != 'Recommendation':
            continue
        baseline.append(b)
        if i not in referenced:
            masked.append(b)
        if e['panel_axis']:
            # A separate sensitivity analysis. Extend equality within each work.
            # Do not change the stored training label or the original match rule.
            new_key = json.dumps([b['trainingCondition'], e['panel_axis'], e['panel_value']])
            b = dict(b, trainingCondition=new_key)
        annotated.append(b)
    result = {}
    for name, group in [('original', baseline), ('withSettings', annotated), ('omittingGroups', masked)]:
        summary = matched(group)['all']
        result[name] = {k: v for k, v in summary.items() if k != 'workCounts'}
    axes = {f'{a}-{b}':compare_axes(annotated, (a,b)) for a,b in ((10,20),(5,10))}
    return dict(original=summarize(original), withSettings=summarize(residual),
                acrossTables=across_tables(experiments, blocks, referenced), axes=axes,
                domains={d:summarize([r for r in original if r['domain'] == d])
                         for d in ('Recommendation', 'Search')},
                labeled=len([i for i in referenced if experiments[i]['panel_value']]),
                settings=dict(sorted(settings.items())), recommendation=result)


def checked_examples(experiments, blocks):
    """Post hoc source checks. Keep the two visible conditions and the printed scores."""
    readings = [
        ('FEASE', 'CEASE', 'DropoutNet',
         'https://arxiv.org/html/2504.02288v4',
         [('e_53283caec5322fc4e77c1571','All test users','0.4230','0.2915'),
          ('e_fc15f7e48325ed48b4567f3b','Cold users','0.0322','0.3625')]),
        ('QueryGym', 'CSQE', 'GenQR',
         'https://arxiv.org/html/2604.27421v1',
         [('e_4dbb8b61377d4c18674e9fd0','BM25','0.690','0.548'),
          ('e_5d87cba99a1cea98e7cb1751','SPLADE++','0.694','0.707')]),
        ('Deep research', 'ColBERTv2', 'SPLADE-v3',
         'https://eprints.gla.ac.uk/383313/2/383313.pdf#page=6',
         [('e_12c3fa67ab39d2391bd4bc41','gpt-oss-20b','0.552','0.545'),
          ('e_f7de31f4c7811fdaf66f47f2','GLM-4.7-Flash (30B)','0.571','0.578')]),
    ]
    lookup = {e['experiment_id']:(e,b) for e,b in zip(experiments,blocks,strict=True)}
    examples = []
    for label, left, right, url, cells in readings:
        settings = []
        protocols = set()
        for i,(eid,value,x,y) in enumerate(cells):
            e, b = lookup[eid]
            scores = dict(b['rows'])
            if (e['panel_value']!=value or e['direction']!='higher' or
                    (Decimal(x)>Decimal(y))!=(i==0) or Decimal(x)==Decimal(y) or
                    (Decimal(str(scores[left])),Decimal(str(scores[right])))!=(Decimal(x),Decimal(y))):
                raise ValueError('Recheck the printed setting and scores at '+eid)
            protocols.add(tuple(e[k] for k in KEY if k not in ('source_table','pdf_page')))
            settings.append(dict(experiment=eid, table=e['source_table'], axis=e['panel_axis'],
                                 value=value, scores=[x,y]))
        if (len(protocols)!=1 or settings[0]['table']==settings[1]['table'] or
                not settings[0]['axis'] or settings[0]['axis']!=settings[1]['axis']):
            raise ValueError('Different context for '+label)
        examples.append(dict(label=label, left=left, right=right, source=url, domain=e['domain'],
                             dataset=e['dataset'], metric=e['metric'], preprocessing=e['preprocessing'],
                             settings=settings))
    return examples


def report(data):
    experiments = list(map(json.loads, (data/'experiments.jsonl').read_bytes().splitlines()))
    blocks = json.loads((data/'blocks.json').read_bytes())
    result = compare(experiments, blocks)
    result['acrossTables']['sourceChecks'] = checked_examples(experiments, blocks)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(report(args.data), indent=2, allow_nan=False) + '\n')
