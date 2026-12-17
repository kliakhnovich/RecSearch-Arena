"""Use printed precision where the exact PDF, table, column and value are known."""
from collections import defaultdict
from decimal import Decimal
from itertools import product
import json
from www_pdf_text import DECIMAL


def anchored_cells(data):
    from www_headercheck import locations
    from www_metric_sources import positions
    for folder in ('headers','metric-sources','prefix-sources'):
        plan = json.loads((data/folder/'addresses.json').read_bytes())
        cells = json.loads((data/folder/'observations.json').read_bytes())
        if folder=='headers':
            for p,ds,model,metric,addr in locations(plan):
                selectors = {k:p[k] for k in ('split','backbone') if k in p}
                yield p,ds,model,metric,selectors,addr,cells[p['url']][addr]
        else:
            for (_,url,_,ds,axis,setting,model,metric),p,addr in positions(plan):
                if url==p['pdf']:
                    yield p,ds,model,metric,dict(panelAxis=axis,panelValue=setting),addr,cells[url][addr]


def restore(blocks, cells):
    """Match one exact cited edition. Keep the unmodified numbers for the original screens."""
    lookup = defaultdict(list)
    for i,b in enumerate(blocks):
        lookup[b['work'],b['url'],b['table'],b['reported'],b['metric']].append(i)
    anchors = {}
    seen = {}
    editions = {}
    for panel,dataset,model,metric,selectors,addr,token in cells:
        url = panel['url']
        edition = url.split('#')[0]
        if (not panel['work'].startswith('arxiv:') or
                edition.split('/')[-1].split('v')[0]!=panel['work'][6:] or
                editions.setdefault(edition,panel['sha256'])!=panel['sha256'] or
                not DECIMAL.fullmatch(token)):
            raise ValueError('Different source edition or malformed score')
        key = panel['work'],url,panel['table'],dataset,metric
        indices = [i for i in lookup[key] if all((blocks[i][k] or '')==(v or '') for k,v in selectors.items())]
        if len(indices)!=1:
            raise ValueError(f'Ambiguous source for {key} {selectors}')
        i = indices[0]
        printed = Decimal(token)
        stored = [Decimal(str(v)) for name,v in blocks[i]['rows'] if name==model]
        if stored!=[printed]:
            raise ValueError(f'Check original value for {key} {model}')
        if (anchors.setdefault((i,model),(addr,token))!=(addr,token)
                or seen.setdefault((url,addr),(i,model))!=(i,model)):
            raise ValueError('Conflicting printed addresses')
    changes = []
    output = []
    for i,b in enumerate(blocks):
        rows = []
        for model,v in b['rows']:
            if (i,model) in anchors:
                addr,token = anchors[i,model]
                if Decimal(token).as_tuple().exponent < Decimal(str(v)).as_tuple().exponent:
                    changes.append(dict(work=b['work'],url=b['url'],table=b['table'],dataset=b['reported'],
                                        method=model,metric=b['metric'],stored=str(v),printed=token,
                                        address=addr,experiment=b['id']))
                    v = Decimal(token)
            rows.append((model,v))
        output.append(dict(b,rows=rows))
    return output,dict(checked=len(anchors),pages=len({key[0] for key in seen}),
                       restored=len(changes),changes=changes)


def strict_signs(a,b):
    """All strict early, total and late winners under separate decimal rounding intervals."""
    intervals = []
    for x,y in zip(a,b,strict=True):
        x,y = Decimal(str(x)),Decimal(str(y))
        width = sum(Decimal(5).scaleb(z.as_tuple().exponent-1) for z in (x,y))
        intervals.append((x-y-width,x-y+width))
    for early,total in product((-1,1),repeat=2):
        (lo,hi),(start,end) = [(max(0,l),u) if sign>0 else (l,min(0,u))
                               for (l,u),sign in zip(intervals,(early,total),strict=True)]
        if lo>=hi or start>=end:
            continue
        if end>lo:
            yield early,total,1
        if start<hi:
            yield early,total,-1


def contribution_bounds(values,first,second):
    """Outer bounds only. Different rectangles can reuse the same score."""
    signs = [strict_signs([v[first] for v in group],[v[second] for v in group])
             for group in (values[:2],values[2:])]
    options = []
    for left,right in product(*signs):
        def gap(j):
            return ((left[0]!=right[0])+(left[j]!=right[j])-
                    (left[0]!=left[j])-(right[0]!=right[j]))//2
        a,b = gap(1),gap(2)
        options.append((a,b,b-a))
    return [v for field in zip(*options) for v in (min(field),max(field))]


def summarize(bounds, counts):
    """Average extrema using the same fixed papers, rectangles and weights."""
    works = sorted(counts)
    if not works:
        return {}
    if set(works)!=set(bounds):
        raise ValueError('Different rounding and study samples')
    from math import fsum
    names = ('nested','disjoint','change')
    values = {name:[fsum(bounds[w][i]/counts[w][0] for w in works)/len(works) for i in (2*j,2*j+1)]
              for j,name in enumerate(names)}
    for w in works:
        n,a,b,c,d = counts[w]
        if any(not (2*bounds[w][j]<=value<=2*bounds[w][j+1])
               for j,value in zip((0,2,4),(a-b,c-d,c-d-a+b))):
            raise ValueError('Observed value outside rounding bounds')
    return dict(bounds=values,totalsByWork={w:bounds[w] for w in works})
