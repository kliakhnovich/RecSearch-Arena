"""Follow up explicit Hit/HR columns on each PDF page in the external NDCG sample."""
import argparse
from decimal import Decimal
from hashlib import sha256
import json
from math import log2
from pathlib import Path
import re

from www_pdf_text import physical_page

# Basis, physical setup page, zero-based line and anchor, shift from each
# NDCG cell to the Hit cell in (line, ordinal decimal). The two entries
# correspond to cutoffs 10 and 20, repeated for each dataset.
PLAN = {
    '2508.05352v1': ('single',7,49,'last favor behavior',[(0,-1),(0,-1)]),
    '2408.12153v1': ('next item',8,20,'predict the next item',[(0,-2),(0,-2)]),
    '2501.15087v2': ('temporal split',5,56,'48:1:1',[(0,-1),(0,-1)]),
    '2510.04239v1': ('single',6,39,'leave-one-out',[(0,-3),(0,-3)]),
    '2509.02017v1': ('single',6,55,'treated as the target item',[(-4,0),(-4,0)]),
    '2411.01457v2': ('single',5,82,'final item serves as the test data',[(-4,0),(-4,0)]),
    '2412.18170v1': ('split',6,49,'ratio of 8:1:1',[(-3,0),(-2,0)]),
}
HIT = re.compile(r'\b(?:hr|hit|hits|h|hit[ _-]?rate)\s*@\s*(10|20)\b',re.I)


def hit_addresses(row):
    seen = {tuple(a) for method in row['addresses'] for a in method}
    shifts = PLAN[row['ref']][-1]
    result = []
    for method in row['addresses']:
        hits = []
        for (line,col),(dl,dc) in zip(method,shifts*2,strict=True):
            address = line+dl,col+dc
            if min(address)<0 or address in seen:
                raise ValueError('Reused or missing Hit coordinate')
            seen.add(address)
            hits.append(list(address))
        result.append(hits)
    return result


def read_pages(rows, folder):
    checked = {}
    for r in rows:
        ref = r['ref']
        pdf = folder/(ref+'.pdf')
        if sha256(pdf.read_bytes()).hexdigest()!=r['sha256']:
            raise ValueError('Different source edition '+ref)
        page = physical_page(pdf,str(r['page']))
        found = set(HIT.findall(page))=={'10','20'}
        if found!=(ref in PLAN):
            raise ValueError('Different explicit Hit header inventory '+ref)
        if not found:
            continue
        _,p,n,anchor,_ = PLAN[ref]
        setup = physical_page(pdf,str(p)).split('\n')
        if anchor not in ' '.join(setup[n].split()):
            raise ValueError('Unconfirmed setting '+ref)
        # Match the original source-first decimal ordinals, not Terra's tokens.
        grid = [re.findall(r'\d+\.\d+',line) for line in page.split('\n')]
        def values(addresses):
            return [[grid[line][col] for line,col in method] for method in addresses]
        if values(r['addresses'])!=r['values']:
            raise ValueError('Different NDCG reading '+ref)
        checked[ref] = values(hit_addresses(r))
    if checked.keys()!=PLAN.keys():
        raise ValueError('Missing Hit source')
    return checked


def flags(hit, ndcg):
    """Necessary restrictions for common ranks and one binary target per query."""
    def span(s):
        if not re.fullmatch(r'\d+\.\d+',s) or not 0<=Decimal(s)<=1:
            raise ValueError('Expected a printed fraction')
        x = Decimal(s)
        step = Decimal('0.5').scaleb(x.as_tuple().exponent)
        return max(0.,float(x-step)), min(1.,float(x+step))
    (h,H),(j,J) = map(span,hit)
    (d,D),(e,E) = map(span,ndcg)
    result = []
    eps = 1e-12
    if D+eps<h/log2(11) or E+eps<j/log2(21) or d>H+eps or e>J+eps:
        result.append('level')
    if J+eps<h or E+eps<d:
        result.append('decrease')
    if E-d+eps<max(0,j-H)/log2(21) or e-D>(J-h)/log2(12)+eps:
        result.append('gain')
    return result


def audit(rows, hits, repeated, estimate):
    indexed = {r['ref']:r for r in rows}
    if set(hits)!=PLAN.keys() or not PLAN.keys()<=indexed.keys():
        raise ValueError('Different Hit check sample')
    checked, warnings = {},set()
    for ref,(basis,page,line,_,_) in PLAN.items():
        row = indexed[ref]
        scores = hits[ref]
        if len(scores)!=len(row['methods']) or any(len(m)!=4 for m in scores):
            raise ValueError('Incomplete Hit observations')
        if any(not re.fullmatch(r'\d+\.\d+',v) or not 0<=Decimal(v)<=(100 if ref=='2408.12153v1' else 1)
               for method in scores for v in method):
            raise ValueError('Unexpected Hit value')
        details = []
        if basis=='single':
            for method,x,y in zip(row['methods'],scores,row['values'],strict=True):
                for i,ds in enumerate(row['datasets']):
                    part = slice(2*i,2*i+2)
                    problems = flags(x[part],y[part])
                    details.append(dict(method=method,dataset=ds,flags=problems))
                    if problems:
                        warnings.add(ref)
        checked[ref] = dict(basis=basis,setupPage=page,setupLine=line,addresses=hit_addresses(row),
                            profiles=details,flagged=sum(bool(x['flags']) for x in details))
    def exclude(skip):
        return estimate([r for r in rows if r['ref'] not in skip])
    return dict(pages=len(rows),mapped=checked,worksTested=sum(bool(x['profiles']) for x in checked.values()),
                tested=sum(len(x['profiles']) for x in checked.values()),
                flagged=sum(x['flagged'] for x in checked.values()), warnings=sorted(warnings),
                withoutWarnings=exclude(warnings), withoutWarningsOrMatches=exclude(warnings|repeated),
                withoutHitPages=exclude(set(PLAN)))


# Additional target checks on the two PDF samples, in their original order.
# R denotes recall, which equals hit rate only with a single target.
EXTRA = {
    '2505.13974v1': ('Recall','single',6,32,'last item for testing'),
    '2508.13670v1': ('Recall','single',6,40,'last item is held out as the test instance'),
    '2508.19507v2': ('HR','unknown',7,15,'rank all candidate items'),
    '2504.04843v3': ('HR','single',6,24,'leave-one-out'),
    '2504.06586v1': ('HR','single',7,4,'last item in each sequence'),
    '2406.02048v3': ('Recall','single',2,51,'last item in the sequence as the test set'),
}


def extra_addresses(row):
    ref = row['ref']
    grid = []
    used = {tuple(p) for m in row['addresses'] for p in m}
    for i,coords in enumerate(row['addresses']):
        if ref=='2505.13974v1':
            aux = [(n,i) for n in (9,10,14,15)]
        elif ref=='2508.13670v1':
            aux = [(n,i) for n in (8,9,14,15)]
        elif ref=='2508.19507v2':
            aux = [(n,i) for n in (10,13,15,18)]
        elif ref=='2504.04843v3':
            aux = [(n,j-1) for n,j in coords]
        elif ref=='2504.06586v1':
            # Select the Rec column under each attack. A dash in Atk is not a decimal.
            aux = [(n,2*(i+1)) for n in (10,12,18,20)]
        elif ref=='2406.02048v3':
            aux = [(n,j-3) for n,j in coords]
        else:
            raise ValueError('Unknown auxiliary table')
        if len(set(aux))!=4 or any(p in used or min(p)<0 for p in aux):
            raise ValueError('Ambiguous auxiliary coordinate')
        used.update(aux)
        grid.append([list(p) for p in aux])
    return grid


HEADERS = {
    '2505.13974v1': [(9,'R@10'),(10,'R@20'),(14,'R@10'),(15,'R@20')],
    '2508.13670v1': [(8,'R@10'),(9,'R@20'),(14,'R@10'),(15,'R@20')],
    '2508.19507v2': [(10,'HR@10'),(13,'HR@20'),(15,'HR@10'),(18,'HR@20')],
    '2504.04843v3': [(4,'Beauty Sports'),(6,'H@10 N@10 H@20 N@20 H@10 N@10 H@20 N@20'),
                     (67,'Section 5.1')],
    '2504.06586v1': [(4,'Rec is recommendation performance'),(9,'Rec Atk '*7+'Rec Atk'),
                     (10,'H@10'),(12,'H@20'),(18,'H@10'),(20,'H@20')],
    '2406.02048v3': [(16,'R@5 R@10 R@20 N@5 N@10 N@20')],
}


def read_extra(rows, folder):
    """Check selected source pages including empty and ambiguous Hit header matches."""
    checked = {}
    for r in rows:
        ref = r['ref']
        pdf = folder/(ref+'.pdf')
        if sha256(pdf.read_bytes()).hexdigest()!=r['sha256']:
            raise ValueError('Different source edition '+ref)
        page = physical_page(pdf,str(r['page']))
        found = set(HIT.findall(page))=={'10','20'}
        is_hit = ref in PLAN or (ref in EXTRA and EXTRA[ref][0]=='HR')
        if found!=is_hit:
            raise ValueError('Changed Hit header inventory '+ref)
        if ref not in EXTRA:
            continue
        _,_,p,n,anchor = EXTRA[ref]
        setup = physical_page(pdf,str(p)).split('\n')
        table = page.split('\n')
        if (anchor not in ' '.join(setup[n].split()) or
                any(label not in ' '.join(table[i].split()) for i,label in HEADERS[ref])):
            raise ValueError('Changed heading or protocol '+ref)
        grid = [re.findall(r'\d+\.\d+',line) for line in table]
        def values(addresses):
            return [[grid[line][col] for line,col in method] for method in addresses]
        if values(r['addresses'])!=r['values']:
            raise ValueError('Different NDCG reading '+ref)
        checked[ref] = values(extra_addresses(r))
    if checked.keys()!=EXTRA.keys():
        raise ValueError('Missing follow-up source')
    return checked


def rank_follow_up(rows, hits, extra, repeated, estimate):
    """Use the graph study's rank-feasibility and paired contrast on outside papers."""
    from collections import Counter
    from itertools import combinations
    from www_metric_consistency import feasible
    from www_panel_audit import band_edges, band_summary, tally_band

    if hits.keys()!=PLAN.keys() or extra.keys()!=EXTRA.keys() or hits.keys() & extra.keys():
        raise ValueError('Changed auxiliary observations')
    readings = {**hits, **extra}
    mapped, counts, stable, warnings = {}, {}, {}, set()
    flow = Counter()
    for r in rows:
        ref = r['ref']
        if ref not in readings:
            continue
        if ref in PLAN:
            basis,p,n,_,_ = PLAN[ref]
            metric,coords = 'HR',hit_addresses(r)
        else:
            metric,basis,p,n,_ = EXTRA[ref]
            coords = extra_addresses(r)
        scores = readings[ref]
        if (len(scores)!=len(r['methods']) or any(len(m)!=4 for m in scores)
                or any(not re.fullmatch(r'\d+\.\d+',v) or not 0<=Decimal(v)<=(100 if ref=='2408.12153v1' else 1)
                       for m in scores for v in m)):
            raise ValueError('Invalid auxiliary scores in '+ref)
        details = []
        mapped[ref] = dict(metric=metric,basis=basis,setupPage=p,setupLine=n,
                           addresses=coords,profiles=details)
        if basis!='single':
            continue
        good = set()
        for i,(method,x,y) in enumerate(zip(r['methods'],scores,r['values'],strict=True)):
            valid = []
            for j,ds in enumerate(r['datasets']):
                part = slice(2*j,2*j+2)
                if any(not 0<Decimal(v)<=1 for v in x[part]+y[part]):
                    raise ValueError('Need positive fractions for '+ref)
                ok = feasible(x[part]+y[part],10,20)
                if ok is None:
                    raise ValueError('No rank check available')
                details.append(dict(method=method,dataset=ds,compatible=ok))
                valid.append(ok)
                if not ok:
                    warnings.add(ref)
            if all(valid):
                good.add(i)
        points = list(zip(*r['values'],strict=True))
        for i,j in combinations(range(len(scores)),2):
            if any(Decimal(point[i])==Decimal(point[j]) for point in points):
                flow['tiedPrefix'] += 1
                continue
            if i not in good or j not in good:
                flow['incompatible'] += 1
                continue
            kind,edges = band_edges(points,i,j)
            flow[kind] += 1
            if edges is None:
                continue
            for view in (counts,stable) if kind=='stable' else (counts,):
                tally_band(view, ref, edges)
    if mapped.keys()!=readings.keys():
        raise ValueError('Incomplete rank check')
    profiles = [m for r in mapped.values() for m in r['profiles']]
    clean = {k:v for k,v in counts.items() if k not in warnings|repeated}
    return dict(pages=len(rows),mapped=mapped,worksTested=sum(bool(m['profiles']) for m in mapped.values()),
                tested=len(profiles), flagged=sum(not m['compatible'] for m in profiles),
                warnings=sorted(warnings), eligibility=dict(flow),
                withoutWarnings=estimate([r for r in rows if r['ref'] not in warnings]),
                matched=band_summary(counts), stable=band_summary(stable),
                withoutWarningsOrMatches=band_summary(clean),
                multipleRectangles=band_summary({k:v for k,v in counts.items() if v[0]>1}))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('packet',type=Path)
    parser.add_argument('folder',type=Path,help='Versioned PDFs named <arXiv ID>v<version>.pdf')
    args = parser.parse_args()
    packet = json.loads(args.packet.read_bytes())
    rows = [r for r in packet['pdf']['sample'] if 'values' in r]
    if read_pages(rows,args.folder)!=packet['hitFollowUp']:
        raise ValueError('Physical PDF readings differ')
    all_rows = rows+[r for r in packet['pdf']['remaining'] if 'values' in r]
    if read_extra(all_rows,args.folder)!=packet['extraRankReadings']:
        raise ValueError('Physical PDF follow-up differs')
    print(f'Checked {len(all_rows)} PDFs and {len(PLAN)+len(EXTRA)} mapped auxiliary tables.')
