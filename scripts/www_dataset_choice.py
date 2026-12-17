"""Sensitivity of the external NDCG contrast to dataset choice within the frozen tables."""
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from itertools import combinations
from fractions import Fraction
import re
from statistics import mean

# Extra datasets in the same source panels, with zero-based physical line
# and decimal ordinal. Each profile is Hit or Recall at 10 and 20, then
# NDCG at 10 and 20. The first two datasets use the archived coordinates.
def column_panel(lines, width=6):
    return [[[line,i] for line in lines] for i in range(width)]


def row_panel(lines):
    return [[[line,i] for i in (1,2,4,5)] for line in lines]


LAYOUT = {
    '2406.02048v3': {'Video':row_panel([28,30]),'Yelp':row_panel([33,35]),'ML-1M':row_panel([36,38])},
    '2411.01457v2': {'Toys':column_panel([21,22,25,26]),'ML-20m':column_panel([28,29,32,33])},
    '2504.04843v3': {},
    # Only SASRec Rec columns. The dash in Pure Atk at N@10 shifts decimal ordinals.
    '2504.06586v1': {'Toys':[[[26,i],[28,i],[27,i-1],[29,i]] for i in (2,4,6,8,10,12)]},
    '2505.13974v1': {'Sports':column_panel([19,20,22,23]),'Toys':column_panel([24,25,27,28])},
    '2508.05352v1': {},
    '2508.13670v1': {'Sports':column_panel([21,22,24,25]),'Yelp':column_panel([27,28,31,32]),
                     'ML-1M':column_panel([34,35,37,38])},
    '2509.02017v1': {'Sports & Outdoors':column_panel([22,23,26,27])},
    '2510.04239v1': {'Toys':row_panel([49,50,52,53])},
}


def extract(panel, folder):
    from www_pdf_text import physical_page
    data = {}
    for ref, extra in LAYOUT.items():
        row = panel[ref]
        pdf = folder/(ref+'.pdf')
        if sha256(pdf.read_bytes()).hexdigest()!=row['sha256']:
            raise ValueError('Different version for '+ref)
        text = physical_page(pdf,str(row['page']))
        grid = [re.findall(r'\d+\.\d+',line) for line in text.split('\n')]
        data[ref] = {dataset:[[grid[line][i] for line,i in profile] for profile in addresses]
                      for dataset,addresses in extra.items()}
    return data


def inputs(packet,analysis):
    frame = packet['pdf']
    panels = {row['ref']:row for row in frame['sample']+frame['remaining']
              if row.get('ref') in analysis['mapped'] and analysis['mapped'][row['ref']]['profiles']}
    if set(panels)!=set(LAYOUT):
        raise ValueError('Changed single-target panels')
    return panels,packet['hitFollowUp']|packet['extraRankReadings']


def compare(first,second,keep_stable):
    from www_panel_audit import band_edges
    common = [x+y for x,y in zip(first,second,strict=True)]
    flow = Counter()
    totals = [0]*5
    for i,j in combinations(range(len(common)),2):
        a,b = common[i],common[j]
        if any(Decimal(a[k])==Decimal(b[k]) for k in (2,3,7,8)):
            flow['tiedPrefix'] += 1
            continue
        if not (a[4] and b[4] and a[9] and b[9]):
            flow['incompatible'] += 1
            continue
        kind,edges = band_edges([(a[k],b[k]) for k in (2,3,7,8)],0,1)
        flow[kind] += 1
        if edges is None or (keep_stable and kind!='stable'):
            continue
        for k,value in enumerate((1,*edges)):
            totals[k] += value
    return dict(flow=dict(flow),counts=totals)


def fractions(row):
    n,a,b,c,d = row
    if n<=0:
        raise ValueError('No support')
    return ((a-b)/(2*n),(c-d)/(2*n))


def averaged(rows):
    return tuple(map(mean,zip(*rows,strict=True)))


def selections(work_rows):
    """Count all supported choices of one dataset pair per paper, including exact ties."""
    # The sign of a sum equals the sign of the equally weighted mean.
    frequencies = Counter({Fraction(0):1})
    for rows in work_rows:
        options = Counter(Fraction(c-d,2*n) for n,a,b,c,d in rows)
        combined = Counter()
        for value,count in frequencies.items():
            for delta,multiplicity in options.items():
                combined[value+delta] += count*multiplicity
        frequencies = combined
    return dict(total=sum(frequencies.values()), zero=frequencies[0],
                positive=sum(n for x,n in frequencies.items() if x>0),
                negative=sum(n for x,n in frequencies.items() if x<0))


def sensitivity(tables):
    # Optimize each endpoint separately on a fixed set of eligible studies.
    within, families = [], []
    for ref, choices in tables.items():
        data = [choice['counts'] for choice in choices if choice['counts'][0]]
        values = [fractions(row) for row in data]
        if values:
            families.append(data)
            within.append(dict(pooled=fractions(list(map(sum,zip(*data,strict=True)))),
                               equal=averaged(values), lower=tuple(map(min,zip(*values))),
                               upper=tuple(map(max,zip(*values))), ref=ref, pairs=len(data),
                               rectangles=sum(v[0] for v in data)))
    if not within:
        return None
    return dict(works=len(within),pairs=sum(w['pairs'] for w in within),
                rectangles=sum(w['rectangles'] for w in within), detail=within,
                disjointSelections=selections(families),
                **{k:averaged([w[k] for w in within]) for k in ('pooled','equal','lower','upper')})


def report(packet,analysis):
    from www_metric_consistency import feasible
    more = packet['extraDatasets']
    panel,hits = inputs(packet,analysis)
    if more.keys()!=LAYOUT.keys():
        raise ValueError('Missing panel')
    tables = {'matched':{},'stable':{}}
    checked = []
    for ref,row in panel.items():
        if more[ref].keys()!=LAYOUT[ref].keys():
            raise ValueError('Dataset mismatch')
        scores = {ds:[h[i:i+2]+n[i:i+2] for h,n in zip(hits[ref],row['values'],strict=True)]
                  for ds,i in zip(row['datasets'],(0,2),strict=True)}
        if set(scores)&set(more[ref]):
            raise ValueError('Duplicate dataset')
        scores.update({ds:[list(cells) for cells in more[ref][ds]] for ds in LAYOUT[ref]})
        for ds,values in scores.items():
            for method,profile in zip(row['methods'],values,strict=True):
                if len(profile)!=4 or not all(re.fullmatch(r'0\.\d+',v) and Decimal(v)>0 for v in profile):
                    raise ValueError('Invalid score')
                valid = feasible(profile,10,20)
                if valid is None:
                    raise ValueError('Missing feasibility check')
                checked.append(dict(ref=ref,method=method,dataset=ds,compatible=valid))
                profile.append(valid)
        for key in tables:
            tables[key][ref] = [dict(datasets=[x,y],**compare(scores[x],scores[y],key=='stable'))
                                for x,y in combinations(scores,2)]
            expected = analysis[key]['workCounts'].get(ref,[0]*5)
            if tables[key][ref][0]['counts']!=expected:
                raise ValueError('Different original result for '+ref)
    results = {}
    for key,by_work in tables.items():
        supported = {ref:rows for ref,rows in by_work.items() if rows[0]['counts'][0]}
        results[key] = dict(original=sensitivity({r:v[:1] for r,v in supported.items()}),
                            sameWorks=sensitivity(supported),allWorks=sensitivity(by_work))
    return dict(profiles=checked,results=results,choices=tables,
                extraCells=sum(len(v)*4 for row in more.values() for v in row.values()))
