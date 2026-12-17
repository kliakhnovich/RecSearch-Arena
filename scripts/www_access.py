"""Measure access in the stratified whole-work audit without altering the first readings."""
import argparse
from collections import Counter
import hashlib
from itertools import combinations
from math import comb
import json
from pathlib import Path
import re
import subprocess


PRIMARY = {'arxiv', 'repository-copy'}


def read(path):
    return json.loads(path.read_bytes())


def access(plan, sources):
    """Report observed access by stratum. Never interpret absence as a negative result."""
    keys = [t['key'] for t in plan['targets']]
    if len(set(keys)) != len(keys) or not set(sources) <= set(keys):
        raise ValueError('Unknown or repeated source')
    strata = {name:Counter() for name in plan['population']}
    for row in plan['targets']:
        group = strata[row['stratum']]
        src = sources.get(row['key'])
        kind = src['edition'] if src else 'unavailable'
        if kind not in PRIMARY | {'web-text','linked-preprint','unavailable'}:
            raise ValueError('Unknown edition')
        if kind in PRIMARY and not re.fullmatch('[a-f0-9]{64}',src.get('sha256') or ''):
            raise ValueError('Missing source digest')
        if kind == 'arxiv' and src['url'] != row['url']:
            raise ValueError('Different version')
        if kind == 'repository-copy' and (not src.get('doiPrinted') or not row['work'].startswith('doi:')):
            raise ValueError('Unconfirmed DOI copy')
        group[kind] += 1
    table = {}
    for name, group in sorted(strata.items()):
        n = sum(group.values())
        size = plan['population'][name]
        if not 0 < n <= size:
            raise ValueError('Invalid stratum size')
        table[name] = dict(population=size, sampled=n, primary=sum(group[k] for k in PRIMARY),
                           editions=dict(group), weight=size/n)
    def summary(rows):
        total = sum(v['population'] for v in rows)
        return dict(population=total, sampled=sum(v['sampled'] for v in rows),
                    primary=sum(v['primary'] for v in rows),
                    weightedAccess=sum(v['primary']*v['weight'] for v in rows)/total)
    return dict(strata=table, all=summary(list(table.values())),
                negative=summary([v for k,v in table.items() if k.endswith(' no_eligible_results')]))


def detection_design(sizes, draws, misses):
    """Worst detection probability over placements of a fixed number of missed works.

    Assumes independent uniform draws without replacement in each stratum,
    complete source access and error-free evaluation. No reader labels are used.
    """
    if (not sizes or sizes.keys()!=draws.keys() or
            any(not 0 <= draws[k] <= n or n < 1 for k,n in sizes.items()) or
            not 0 <= misses <= sum(sizes.values())):
        raise ValueError('Invalid stratum design')
    # Each new miss multiplies the no-hit probability by (N-d-n)/(N-d).
    # Ratios decrease within a stratum, so the largest remaining ratio is optimal.
    placed = dict.fromkeys(sizes, 0)
    for _ in range(misses):
        k = min((k for k in sizes if placed[k] < sizes[k]),
                key=lambda k: (draws[k]/(sizes[k]-placed[k]), k))
        placed[k] += 1
    no_hit = 1.0
    for k,n in sizes.items():
        no_hit *= comb(n-placed[k],draws[k])/comb(n,draws[k])
    return dict(minDetection=1-no_hit, worstPlacement=placed)


def negative_screen(plan, readings, inventory, original):
    """Sensitivity to missing editions in the initial blinded inventory only."""
    groups = {k:v for k,v in original['strata'].items() if k.endswith(' no_eligible_results')}
    by_group = {k:dict(sampled=v['sampled'], population=v['population'],
                       missed=[], clear=[], unknown=[]) for k,v in groups.items()}
    for target in plan['targets']:
        label = target['stratum']
        if label not in groups:
            continue
        key = target['key']
        state = 'unknown'
        if key in readings:
            item = inventory[key]
            if item['work'] != target['work'] or item['status'] != 'no_eligible_results':
                raise ValueError('Negative status or work mismatch '+key)
            if readings[key]['source']['edition'] in PRIMARY:
                state = 'missed' if readings[key]['decision']['panels'] else 'clear'
        by_group[label][state].append(key)
    sizes = {k:r['population'] for k,r in by_group.items()}
    draws = {k:r['sampled'] for k,r in by_group.items()}
    total = sum(sizes.values())
    def weighted(state):
        return sum(len(r[state])*r['population']/r['sampled'] for r in by_group.values())/total
    missed = sum(len(r['missed']) for r in by_group.values())
    unknown = sum(len(r['unknown']) for r in by_group.values())
    # 5% is a hypothetical work-level omission rate, unrelated to pair recall.
    count = (total+19)//20
    def simple_detection(n):
        return 1-comb(total-count,n)/comb(total,n)
    return dict(strata=by_group, missed=missed, unassessed=unknown,
                weightedLower=weighted('missed'), weightedUpper=1-weighted('clear'),
                hypothetical=dict(misses=count, **detection_design(sizes,draws,count),
                                  simpleDetection=simple_detection(sum(draws.values())),
                                  simpleN95=next(n for n in range(total+1) if simple_detection(n)>=.95)))


def verify_table(record, blocks):
    subset = [b for b in blocks if b['source']==record['work'] and b['table']==record['table']]
    if len(subset)!=len(record['metrics']):
        raise ValueError('Unexpected block count')
    cells = pairs = 0
    for j,(metric,direction) in enumerate(record['metrics'],1):
        block, = [b for b in subset if b['metric']==metric]
        expected = {r[0]:r[j] for r in record['rows']}
        if (len(expected)!=len(record['rows']) or len(expected)!=len(block['rows'])
                or dict(block['rows'])!=expected or block['direction']!=direction
                or block['dataset']!=record['dataset']):
            raise ValueError('Mismatch in '+metric)
        cells += len(expected)
        pairs += sum(1 for _ in combinations(expected,2))
    return dict(matchedCells=cells, impliedPairOutcomes=pairs)


def verify_reading(record, reading, blocks):
    """Join on labels only. Strip reference and venue suffixes in the text reading."""
    panels = [p for p in reading['panels'] if p['label']==record['table']]
    if len(panels)!=1 or not panels[0]['eligible'] or panels[0]['page']!=record['pdfPage']:
        raise ValueError('Missing source panel')
    expected = {}
    for b in reading['blocks']:
        key = (b['dataset'],b['metric'])
        if (key in expected or b['page']!=record['pdfPage'] or b['table']!=record['table']
                or b['direction']!='higher'):
            raise ValueError('Unexpected reader coordinate')
        scores = {}
        for raw, value in b['rows'].items():
            name = re.split(r' \[\d+\]',raw,maxsplit=1)[0]
            method = record['methodMap'].get(name,name)
            if method in scores:
                raise ValueError('Conflicting method identities')
            scores[method] = value
        expected[key] = scores
    actual = [b for b in blocks if b['source']==record['work'] and b['table']==record['table']]
    if not expected or len(actual)!=len(expected):
        raise ValueError('Missing block')
    cells = pairs = 0
    for b in actual:
        rows = expected.pop((b['reported'],b['metric']),None)
        if (not rows or len(rows)!=len(b['rows']) or dict(b['rows'])!=rows or
                b['direction']!='higher' or not b['url'].endswith('#page='+str(record['pdfPage']))):
            raise ValueError('Source scores, page, method names or direction changed')
        cells += len(rows)
        pairs += len(rows)*(len(rows)-1)//2
    return dict(blocks=len(actual),matchedCells=cells,impliedPairOutcomes=pairs)


def analyze(data, blocks, pdf_dirs=None):
    folder = data/'next-audit'
    supplement = data/'source-followup'
    plan = read(folder/'coordinator.json')
    readings = read(folder/'readings.json')
    sources = {k:r['source'] for k,r in readings.items()}
    note = read(supplement/'W050.json')
    target, = [t for t in plan['targets'] if t['key']=='W050']
    if (target['work']!=note['work'] or sources['W050']['url']!=note['url']
            or sources['W050']['edition']!='web-text'):
        raise ValueError('The source check requires the frozen text-only target')
    recovered = dict(sources)
    recovered['W050'] = dict(note,doiPrinted=True)
    arrow = read(supplement/'W017.json')
    target, = [t for t in plan['targets'] if t['key']=='W017']
    if 'W017' in sources or target['work']!=arrow['work'] or set(arrow['readings'])!={'text','visual'}:
        raise ValueError('Unlinked follow-up or absent reader')
    recovered['W017'] = dict(arrow,doiPrinted=True)
    results = {}
    for name,digest in arrow['readings'].items():
        path = supplement/f'W017-{name}.json'
        if hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError('Changed reader submission')
        results[name] = verify_reading(arrow,read(path),blocks)
    if pdf_dirs:
        for key, src in recovered.items():
            files = [d/(key+'.pdf') for d in pdf_dirs]
            pdf = next((p for p in files if p.is_file() and
                        hashlib.sha256(p.read_bytes()).hexdigest()==src['sha256']), None)
            if pdf is None:
                raise ValueError('Missing or changed PDF '+key)
            if key=='W017':
                text = subprocess.check_output(['pdftotext','-layout',str(pdf),'-']).decode()
                pages = text.rstrip().split('\f')
                if (len(pages)!=arrow['pages'] or arrow['work'][4:] not in pages[0] or
                        arrow['table']+':' not in pages[arrow['pdfPage']-1]):
                    raise ValueError('ARROW edition mismatch')
            if key=='W050':
                text = subprocess.check_output(['pdftotext','-layout',str(pdf),'-']).decode()
                page = text.split('\f')[note['pdfPage']-1]
                if note['work'][4:] not in text or str(note['printedPage']) not in page:
                    raise ValueError('DOI or page mismatch')
                for name,a,b in note['rows']:
                    pattern = re.escape(name)+r'(?: \(ours\))?\s+'+re.escape(f'{a:.3f}')+r'\s+'+re.escape(f'{b:.3f}')+r'\s'
                    if len(re.findall(pattern,page))!=1:
                        raise ValueError('Missing or repeated PDF row '+name)
    original = access(plan,sources)
    return dict(original=original, followup=access(plan,recovered),
                negativeScreen=negative_screen(plan,readings,read(folder/'inventory.json'),original),
                pdfsRehashed=len(recovered) if pdf_dirs else 0,
                W017=results, W050=verify_table(note,blocks))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('release',type=Path, help='Release root or a folder of study inputs with --blocks')
    parser.add_argument('--blocks',type=Path)
    parser.add_argument('--pdf-dir',type=Path,action='append')
    options=parser.parse_args()
    data = options.release if options.blocks else options.release/'data'
    print(json.dumps(analyze(data, read(options.blocks or data/'blocks.json'), options.pdf_dir),indent=2))
