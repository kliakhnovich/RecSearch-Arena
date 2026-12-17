"""Stress the matched switch analysis under a conditional rank consistency screen."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
from itertools import combinations
import json
from math import log2
from pathlib import Path
import re

from www_matched import matched, summarize

FIELDS = ('work', 'source', 'url', 'table', 'task', 'dataset', 'reported', 'split',
          'candidates', 'preprocessing', 'backbone', 'language', 'trainingCondition')
ONE = re.compile(r'\b(?:1|one|single) positive\b', re.I)


def bounds(scores, k, l):
    """Necessary conditions for two prefix cutoffs with one relevant item.

    Use a common scale. Never infer percentages from a single large score.
    Decimal places lost in JSON make these rounding bounds more permissive.
    """
    if not 0 < k < l or len(scores)!=4:
        raise ValueError('Need four scores and increasing positive cutoffs')
    vals = [Decimal(s) for s in scores]
    if min(vals) <= 0 or max(vals) > 100 or min(vals) <= 1 < max(vals):
        return None
    scale = 100 if max(vals)>1 else 1
    a,b,c,d = [float(v) / scale for v in vals]
    ra,rb,rc,rd = [0.5*10**v.as_tuple().exponent/scale for v in vals]
    # New hits lie at ranks k+1 through l. A gain in discounted utility
    # cannot come from ranks already counted in the shorter list.
    floor = max(0,b-a-rb-ra)/log2(l+1)
    ceiling = (b-a+rb+ra)/log2(k+2)
    tol = 1e-12
    reasons = []
    if b+rb < a-ra-tol:
        reasons.append('hit_decreases')
    if d+rd < c-rc-tol:
        reasons.append('ndcg_decreases')
    if c-rc > a+ra+tol or d-rd > b+rb+tol:
        reasons.append('ndcg_above_hit')
    if d-c+rc+rd < floor-tol or d-c-rc-rd > ceiling+tol:
        reasons.append('incompatible_increment')
    return reasons


def feasible(scores, k, l):
    """Can one distribution of a single target rank explain four rounded means?

    Inputs are H@k, H@l, D@k, D@l on one scale. Let x=H@k and y=H@l.
    Early hits have average discount in [a,1], later hits in [c,b].
    At fixed x the possible D@l values fill an interval. Intersecting that
    interval with the reported D@l range gives linear constraints on x.
    """
    if len(scores) != 4 or not 0 < k < l:
        raise ValueError('Need two increasing cutoffs and four scores')
    vals = [Decimal(str(x)) for x in scores]
    if min(vals) <= 0 or max(vals) > 100 or min(vals) <= 1 < max(vals):
        return None
    scale = 100 if max(vals)>1 else 1

    def interval(v):
        r = Decimal(5).scaleb(v.as_tuple().exponent-1)
        return max(0., float((v-r)/scale)), min(1., float((v+r)/scale))

    (h,H), (j,J), (d,D), (e,E) = map(interval, vals)
    a, b, c = 1/log2(k+1), 1/log2(k+2), 1/log2(l+1)
    # max(d, ax) <= D@k <= min(D,x) and max(j,x) <= y <= J.
    lo, hi = max(h,d), min(H,J,D/a)
    # max(d, ax) + c max(0,j-x) <= E
    if d > E + 1e-12:
        return False
    lo = max(lo, j-(E-d)/c)
    hi = min(hi, E/a, (E-c*j)/(a-c))
    # min(D,x) + b (J-x) >= e
    lo = max(lo, (e-b*J)/(1-b))
    hi = min(hi, (D+b*J-e)/b)
    return lo <= hi + 1e-12


def check_profiles(profiles):
    """Independently verify joint feasibility by fitting one mass per rank plus a miss."""
    import numpy as np
    from scipy.optimize import linprog

    counts = Counter()
    for (scores,k,l), expected in profiles.items():
        # This direct linear program does not use any of the eliminated bounds.
        design = np.array([[float(r<=q)/(log2(r+1) if discount else 1)
                            for r in range(1,l+2)] for discount in (False,True) for q in (k,l)])
        scale = 100 if max(map(float,scores)) > 1 else 1
        values = np.array(list(map(float,scores)))/scale
        radius = np.array([0.5*10**Decimal(s).as_tuple().exponent for s in scores])/scale
        fit = linprog(np.zeros(l+1),np.vstack([design,-design]),np.r_[values+radius,-values+radius],
                      [np.ones(l+1)],[1],options={'primal_feasibility_tolerance':1e-9})
        if fit.status not in (0,2) or (fit.status==0) != expected:
            raise ValueError(f'Rank feasibility cross-check failed for {scores} at {k}, {l}')
        counts[f'{k}-{l}'] += 1
    return dict(counts)


def discounted_bands(blocks, cutoffs=(10,20), overlaps=(), *, profiles=None):
    """Repeat the prefix vs disjoint contrast with discounted single-target gains."""
    from validate_rankings import specified
    from www_panel_audit import band_edges, band_summary, tally_band
    from www_precision import contribution_bounds, summarize as summarize_precision
    ranges = defaultdict(lambda:[0]*6)

    k,l = cutoffs
    if k <= 0 or l != 2*k:
        raise ValueError('Compare the first k ranks with the next k ranks')
    def profile(cells, model):
        scores = tuple(str(p[0][model]) for p in cells)
        test = feasible(scores,k,l)
        if profiles is not None and test is not None:
            profiles[scores,k,l] = test
        return test

    # Hold the table locator, setting and explicit protocol fixed. Require the
    # same auxiliary metric on all four corners. HR takes precedence if both
    # are complete. Do not retry a failed HR check using Recall.
    fields = tuple(f for f in FIELDS if f not in ('reported','dataset'))
    tables = defaultdict(dict)
    for r in blocks:
        metric = re.fullmatch(r'(NDCG|HR|Recall)@([1-9]\d*)', r['metric'])
        if (r['domain']!='Recommendation' or not metric or int(metric[2]) not in cutoffs
                or not specified(r['dataset'])
                or not ('leave-one-out' in r['split'].lower() or ONE.search(r['candidates']))):
            continue
        key = tuple(r[f] for f in fields)+(r.get('panelAxis') or '',r.get('panelValue') or '')
        slots = tables[key]
        pos = r['dataset'],metric[1],int(metric[2])
        rows = dict(r['rows'])
        if len(rows) != len(r['rows']):
            raise ValueError('Ambiguous model within a block')
        valid = pos not in slots and r['direction']=='higher' and not r['inferredFields']
        slots[pos] = (rows, r['reported']) if valid else None

    flow, used = Counter(), Counter()
    flagged, cohort = set(), set()
    counts = {s:{} for s in ('matched','stable')}
    for key,slots in sorted(tables.items()):
        work = key[0]
        ready = {d for d,_,_ in slots if all(slots.get((d,'NDCG',i)) for i in cutoffs)}
        for datasets in combinations(sorted(ready),2):
            def coordinates(name):
                return [slots.get((d,name,i)) for d in datasets for i in cutoffs]

            ndcg = coordinates('NDCG')
            values = [point[0] for point in ndcg]
            common = set.intersection(*(set(v) for v in values))
            # Cache feasibility by method, dataset and auxiliary metric.
            compatible = {}
            for name in ('HR','Recall'):
                aux = coordinates(name)
                if not all(aux) or any(len({s[1] for s in ndcg[i:i+2]+aux[i:i+2]})>1 for i in (0,2)):
                    continue
                methods = common.intersection(*(set(v) for v,_ in aux))
                compatible[name] = {m:[profile(aux[i:i+2]+ndcg[i:i+2],m)
                                        for i in (0,2)] for m in methods}
            for first,second in combinations(sorted(common),2):
                if any(v[first]==v[second] for v in values):
                    flow['tiedPrefix'] += 1
                    continue
                cohort.add(work)
                aux = next((name for name,t in compatible.items() if first in t and second in t),None)
                if not aux:
                    flow['noCommonHitMetric'] += 1
                    continue
                checks = compatible[aux][first]+compatible[aux][second]
                if None in checks:
                    flow['scaleOrZero'] += 1
                    continue
                if not all(checks):
                    flagged.add(work)
                    flow['incompatible'] += 1
                    continue
                status, edges = band_edges(values, first, second)
                flow[status] += 1
                if edges is None:
                    continue
                used[aux] += 1
                for pos,value in enumerate(contribution_bounds(values,first,second)):
                    ranges[work][pos] += value
                for view in ('matched','stable') if status=='stable' else ('matched',):
                    tally_band(counts[view], work, edges)
    counts['withoutIncompatibleWorks'] = {w:v for w,v in counts['matched'].items() if w not in flagged}
    counts['withoutOverlaps'] = {w:v for w,v in counts['matched'].items() if w not in overlaps}
    counts['withoutEither'] = {w:v for w,v in counts['withoutOverlaps'].items() if w not in flagged}
    return dict(cutoffs=list(cutoffs), prefixWorks=len(cohort), eligibility=dict(flow),
                auxiliary=dict(used), incompatibleWorks=sorted(flagged),
                rounding=summarize_precision(ranges,{w:r[:5] for w,r in counts['matched'].items()}),
                **{name:band_summary(records) for name,records in counts.items()})


def screen(blocks):
    groups = defaultdict(dict)
    for r in blocks:
        name = re.fullmatch(r'(NDCG|HR|Recall)@([1-9]\d*)', r['metric'])
        if (r['domain']!='Recommendation' or not name or r['direction']!='higher'
                or r['inferredFields'] or not ('leave-one-out' in r['split'].lower()
                                                or ONE.search(r['candidates']))):
            continue
        slots = groups[tuple(r[k] for k in FIELDS) + (r.get('panelAxis') or '', r.get('panelValue') or '')]
        pos = name[1], int(name[2])
        if len(dict(r['rows'])) != len(r['rows']):
            raise ValueError('Ambiguous model within a block')
        slots[pos] = dict(r['rows']) if pos not in slots else None
    counts, works, warnings = Counter(), set(), []
    for key, slots in sorted(groups.items()):
        panel = dict(zip((*FIELDS,'panelAxis','panelValue'),key,strict=True))
        for h in ('HR','Recall'):
            cuts = [k for m,k in slots if m==h and slots[h,k] and slots.get(('NDCG',k))]
            for k,l in combinations(sorted(cuts),2):
                results = [slots[m,i] for m in (h,'NDCG') for i in (k,l)]
                for model in sorted(set.intersection(*(set(g) for g in results))):
                    values = [str(g[model]) for g in results]
                    reasons = bounds(values,k,l)
                    if reasons is None:
                        counts['skippedScaleOrZero'] += 1
                        continue
                    works.add(panel['work'])
                    counts[h] += 1
                    if reasons:
                        warnings.append(dict(**panel, model=model, metric=h, cutoffs=[k,l],
                                             scores=values, reasons=reasons))
    return counts, works, warnings


def contrast(counts, omit):
    result = summarize({k:v for k,v in counts.items() if k not in omit})
    return {k:result[k] for k in ('works','panels','datasetSwitch','cutoffSwitch','difference','work95')
            if k in result}


def report(blocks):
    data = [b for b in blocks if b['domain']=='Recommendation']
    counts, works, warnings = screen(data)
    warn = {r['work'] for r in warnings}
    hr = {r['work'] for r in warnings if r['metric']=='HR'}
    cases = matched(data)['all'].get('workCounts', {})
    # Keep the original rectangle selection. Whole-work exclusions are deliberately severe.
    return dict(checked=dict(counts), works=len(works), flagged=len(warnings), flaggedWorks=len(warn),
                byMetric=dict(Counter(r['metric'] for r in warnings)),
                byReason=dict(Counter(reason for r in warnings for reason in r['reasons'])),
                overlap=len(works & cases.keys()), original=contrast(cases,set()),
                withoutHRWarnings=contrast(cases,hr), withoutAnyWarnings=contrast(cases,warn),
                screenedWithoutWarning=contrast(cases,(cases.keys()-works)|warn), warnings=warnings)


def attach_labels(data, blocks, warnings):
    """Retain the reported method alongside the graph name for every marked cell."""
    def panel(r):
        return tuple(r[k] for k in FIELDS) + (r['panelAxis'] or '', r['panelValue'] or '')
    wanted = {panel(r) for r in warnings}
    lookup = {(panel(b),b['metric']): b['id'] for b in blocks if panel(b) in wanted}
    with (data/'models.jsonl').open('rb') as stream:
        models = {r['name']:r['model_id'] for r in map(json.loads,stream)}
    ids = set(lookup.values())
    with (data/'results.jsonl').open('rb') as stream:
        results = {(r['experiment_id'], r['model_id']):r for r in map(json.loads,stream)
                   if r['experiment_id'] in ids}
    for r in warnings:
        pid = panel(r)
        keys = [lookup[pid, f'{name}@{k}'] for name in (r['metric'], 'NDCG') for k in r['cutoffs']]
        cells = [results[eid, models[r['model']]] for eid in keys]
        if any(Decimal(str(cell['value'])) != Decimal(value)
               for cell,value in zip(cells,r['scores'],strict=True)):
            raise ValueError('Different graph scores')
        r.update(experimentIds=keys,labels=[cell['label'] for cell in cells])


def prefix_screen(blocks):
    """Check two necessary inequalities conditional on common definitions.

    For nested rankings with fixed denominators, Recall and HR cannot decrease.
    With the same queries and weights, per-query recall is bounded by an
    any-hit indicator. Neither assumption is established by matching labels.
    """
    fields = (*FIELDS, 'domain', 'panelAxis', 'panelValue')
    groups = defaultdict(dict)
    for row in blocks:
        match = re.fullmatch(r'(Recall|HR)@([1-9]\d*)', row['metric'])
        if not match:
            continue
        slots = groups[tuple(row.get(f) for f in fields)]
        key = int(match[2]), match[1]
        if len(dict(row['rows'])) != len(row['rows']):
            raise ValueError('Ambiguous model within a block')
        slots[key] = None if key in slots or row['direction'] != 'higher' else row

    checked, skipped, works, warnings = Counter(), 0, set(), []
    for key, slots in groups.items():
        # Recall must come before HR at the same cutoff.
        ordered = sorted((k for k in slots if slots[k]), key=lambda k: (k[0], k[1] == 'HR'))
        for i,j in combinations(ordered, 2):
            if i[0] != j[0] and i[1] != j[1]:
                continue
            pair = slots[i], slots[j]
            left, right = (dict(row['rows']) for row in pair)
            for name in sorted(left.keys() & right.keys()):
                a, b = (Decimal(str(x)) for x in (left[name], right[name]))
                if min(a,b) < 0 or max(a,b) > 100 or min(a,b) <= 1 < max(a,b):
                    skipped += 1
                    continue
                reason = 'recall_above_hr' if i[0] == j[0] else i[1].lower() + '_decreases'
                checked[reason] += 1
                works.add(pair[0]['work'])
                if a - b <= sum(Decimal('0.5').scaleb(x.as_tuple().exponent) for x in (a,b)):
                    continue
                warnings.append(dict(zip(fields,key,strict=True), model=name, reason=reason,
                    metrics=[r['metric'] for r in pair], experimentIds=[r['id'] for r in pair],
                    scores=[str(a),str(b)]))

    counts = matched([b for b in blocks if b['domain'] == 'Recommendation'])['all'].get('workCounts', {})
    flagged = {r['work'] for r in warnings}
    affected = {(eid,r['model']) for r in warnings for eid in r['experimentIds']}
    return dict(checked=dict(checked), skippedScale=skipped, works=len(works),
                flaggedWorks=len(flagged), flaggedCells=len(affected),
                byReason=dict(Counter(r['reason'] for r in warnings)),
                original=contrast(counts,set()), withoutFlaggedWorks=contrast(counts,flagged),
                warnings=warnings)


def analyze(data, *, verify_ranks=False):
    # Include the additional settings in the experimental download for the
    # diagnostic only. The original NDCG contrast keeps its published strata.
    blocks = json.loads((data/'blocks.json').read_bytes(), parse_float=Decimal)
    with (data/'experiments.jsonl').open('rb') as stream:
        for b,e in zip(blocks,map(json.loads,stream),strict=True):
            if (e['publication_id'],e['source_id'],e['source_table'],e['metric'],e['dataset']) != (
                    b['work'], b['source'], b['table'], b['metric'], b['dataset']):
                raise ValueError('Different experimental series')
            if bool(e['panel_axis']) != bool(e['panel_value']):
                raise ValueError('Incomplete table setting')
            b.update(id=e['experiment_id'],panelAxis=e['panel_axis'],panelValue=e['panel_value'])
    from www_metric_sources import compare
    result = report(blocks)
    attach_labels(data, blocks, result['warnings'])
    folder = data/'metric-sources'
    result['sources'] = compare(result['warnings'], json.loads((folder/'addresses.json').read_bytes()),
                                json.loads((folder/'observations.json').read_bytes()))
    prefix = prefix_screen(blocks)
    folder = data / 'prefix-sources'
    prefix['sources'] = compare(prefix['warnings'], json.loads((folder/'addresses.json').read_bytes()),
                                json.loads((folder/'observations.json').read_bytes()), prefix_only=True)
    result['prefix'] = prefix
    # Match the union used by the expanded overlap sensitivity in RQ2.
    from www_cross_protocol import scan
    rec = [b for b in blocks if b['domain']=='Recommendation']
    overlaps = {p['work'] for mode in (False,True) for pair in scan(rec,mode) for p in pair['panels']}
    result['overlapWorks'] = sorted(overlaps)
    profiles = {} if verify_ranks else None
    from www_precision import anchored_cells, restore
    restored, precision = restore(blocks,anchored_cells(data))
    result['ndcgBands'] = {}
    precision['storedOnly'] = {}
    for k in (10,5):
        original = discounted_bands(rec,(k,k*2),overlaps)
        corrected = discounted_bands(restored,(k,k*2),overlaps,profiles=profiles)
        if original['prefixWorks']!=corrected['prefixWorks']:
            raise ValueError('Restoring precision changed the underlying scores')
        key = f'{k}-{k*2}'
        precision['storedOnly'][key] = {
            'matched':original['matched'], 'stable':original['stable'],
            'rounding':original['rounding'], 'eligibility':original['eligibility']}
        result['ndcgBands'][key] = corrected
    result['scorePrecision'] = precision
    from www_repeats import study
    result['withinWork'] = study(blocks, data, result['ndcgBands']['10-20']['matched']['workCounts'])
    if verify_ranks:
        print(json.dumps({'rankProfilesChecked':check_profiles(profiles)}))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--verify-ranks', action='store_true',
                        help='Cross-check the closed-form test by linear programming')
    args = parser.parse_args()
    # Read reported decimal places before converting to floating point.
    result = analyze(args.data,verify_ranks=args.verify_ranks)
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False, ensure_ascii=False)+'\n',
                           encoding='utf-8')
