"""Decompose direct reversals and delete each contributing work once."""
import argparse
from collections import defaultdict
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import subprocess

EXAMPLE = ('Recommendation','LightGCN','SASRec')
MEMREC = 'arxiv:2601.08816'
THRESHOLD = 5


def sign(x):
    return int(x>0)-int(x<0)


def pairs_from_blocks(blocks):
    pairs = defaultdict(dict)
    for b in blocks:
        if b['direction'] not in ('higher','lower') or len(dict(b['rows']))!=len(b['rows']):
            raise ValueError('Unresolved direction or model collision')
        for (a,x),(c,y) in combinations(sorted(b['rows']),2):
            vote = sign(x-y) if b['direction']=='higher' else sign(y-x)
            row = pairs[b['domain'],a,c].setdefault(b['work'],[0,0,0])
            row[0 if vote>0 else 1 if vote<0 else 2]+=1
    return pairs


def check_export(pairs, data):
    """Independently join the public work and model IDs to the direct tallies."""
    def rows(name):
        with (data/(name+'.jsonl')).open('rb') as stream:
            yield from map(json.loads,stream)
    names = {m['model_id']:m['name'] for m in rows('models')}
    pub = {}
    for e in rows('experiments'):
        if pub.setdefault(e['work_id'],e['publication_id'])!=e['publication_id']:
            raise ValueError('Several publications per work. Revisit the unit of analysis.')
    seen=set()
    for r in rows('comparisons'):
        a,b = names[r['left_id']],names[r['right_id']]
        x,y = r['left_wins'],r['right_wins']
        if a>b:
            a,b,x,y=b,a,y,x
        key = (r['domain'],a,b)
        w = pub[r['work_id']]
        if ((key,w) in seen or pairs.get(key,{}).get(w)!=[x,y,r['ties']]
                or x+y+r['ties']!=r['blocks']):
            raise ValueError('Inconsistent comparison '+str((key,w)))
        seen.add((key,w))
    if len(seen)!=sum(map(len,pairs.values())):
        raise ValueError('Missing comparison')


def analyze_pair(rows):
    """A signed margin of zero is neutral. Avoid floating-point tiebreaks."""
    votes={}
    for work,(x,y,t) in sorted(rows.items()):
        n=x+y+t
        if n<=0 or min(x,y,t)<0:
            raise ValueError('Invalid work counts')
        votes[work]=(x-y,Fraction(x-y,n),sign(x-y))
    blocks,share,majority=map(sum,zip(*votes.values()))
    remove = {}
    for w,(d,f,s) in votes.items():
        remove[w]=dict(blockMargin=blocks-d,majorityMargin=majority-s,
                       fractionalDirection=sign(share-f))
    return dict(works=len(votes),blockMargin=blocks,majorityMargin=majority,
                leftShare=float((1+share/len(votes))/2), fractionalDirection=sign(share),
                without=remove)


def summarize(pairs):
    result={}
    for (domain,a,b),rows in sorted(pairs.items()):
        if len(rows)<THRESHOLD:
            continue
        r=result.setdefault(domain,dict(supported=0,blocksVsShare=0,shareVsMajority=0,
                                        reversals=[],sameAfterEveryDeletion=0))
        v=analyze_pair(rows)
        x,y,z=v['blockMargin'],v['fractionalDirection'],v['majorityMargin']
        r['supported']+=1
        r['blocksVsShare']+=int(x*y<0)
        r['shareVsMajority']+=int(y*z<0)
        if x*z>=0:
            continue
        # The cohort stays fixed. Even a five-work pair has four-work deletions.
        lost=[w for w,s in v['without'].items()
              if s['blockMargin']*x<=0 or s['majorityMargin']*z<=0]
        r['sameAfterEveryDeletion']+=int(not lost)
        r['reversals'].append(dict(left=a,right=b,works=len(rows),blockMargin=x,
            majorityMargin=z,leftShare=v['leftShare'],fractionalDirection=y,
            lostAfterDeleting=lost))
    return result


# MemRec v3. Poppler -layout page and one-based dataset-header line.
ADDRESSES = [(2,7,4,10),(3,7,19,10),(6,17,24,20),(7,18,4,20)]
DATASETS = dict(Books='Amazon Books',Goodreads='Amazon Goodreads',
                MovieTV='Amazon MovieTV',Yelp='Yelp')


def extract(pdf):
    pages=subprocess.check_output(['pdftotext','-layout',str(pdf),'-']).decode().split('\f')
    tables=[]
    for number,page,line,n in ADDRESSES:
        lines=pages[page-1].splitlines()
        title='Table '+str(number)
        if not any(s.strip().startswith(title+':') for s in lines[line-5 if line>5 else 0:line-1]):
            raise ValueError('Table address drift')
        datasets=lines[line-1].split()
        head,*metrics=lines[line].split()
        if head!='Model' or len(datasets)!=2 or len(metrics)!=10 or metrics[:5]!=metrics[5:]:
            raise ValueError('Different header layout')
        values={}
        for i,model in enumerate(EXAMPLE[1:],1):
            label,*scores=lines[line+i].split()
            if label!=model or len(scores)!=10:
                raise ValueError('Different method row')
            values[label]=list(map(float,scores))
        tables.append(dict(table=title,page=page,line=line,candidates=n,datasets=datasets,
                           metrics=metrics[:5],values=values))
    return dict(version='2601.08816v3',sha256=sha256(pdf.read_bytes()).hexdigest(),tables=tables)


def verify_example(blocks, record):
    if record['version']!='2601.08816v3':
        raise ValueError('Wrong case study edition')
    lookup={}
    for b in blocks:
        if b['source']!=MEMREC or not set(EXAMPLE[1:]).issubset(dict(b['rows'])):
            continue
        key=b['table'],b['reported'],b['metric']
        if key in lookup:
            raise ValueError('Ambiguous case study coordinate')
        lookup[key]=b
    for table,(number,page,line,n) in zip(record['tables'],ADDRESSES,strict=True):
        if ((table['table'],table['page'],table['line'],table['candidates'])!=('Table '+str(number),page,line,n)
            or len(table['metrics'])!=5 or len(table['datasets'])!=2
            or any(len(table['values'][k])!=10 for k in EXAMPLE[1:])):
            raise ValueError('Unexpected source location')
        for i,dataset in enumerate(table['datasets']):
            for j,label in enumerate(table['metrics']):
                prefix,cutoff=label.split('@')
                metric={'H':'HR','N':'NDCG'}[prefix]+'@'+cutoff
                b=lookup.pop((table['table'],DATASETS[dataset],metric))
                if (b['work']!=MEMREC or b['url']!=f"https://arxiv.org/pdf/{record['version']}#page={page}"
                    or b['domain']!=EXAMPLE[0] or b['direction']!='higher'
                    or b['candidates']!=f'Sampled candidates: {n} per user (candidate list N={n})'):
                    raise ValueError('Different protocol or page')
                for m in EXAMPLE[1:]:
                    if dict(b['rows'])[m]!=table['values'][m][5*i+j]:
                        raise ValueError(f"Different {m} score in {table['table']} {dataset} {metric}")
    if lookup:
        raise ValueError('Missing case study column')


def report(blocks,record):
    verify_example(blocks,record)
    pairs=pairs_from_blocks(blocks)
    results=summarize(pairs)
    rows=pairs[EXAMPLE]
    remaining=[row for work,row in rows.items() if work!=MEMREC]
    results['example']=dict(work=MEMREC,counts=rows[MEMREC],withoutCounts=list(map(sum,zip(*remaining))),
                            **analyze_pair(rows))
    return results,pairs


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('blocks',type=Path)
    p.add_argument('record',type=Path)
    p.add_argument('--pdf',type=Path)
    p.add_argument('--export',type=Path)
    p.add_argument('--output',type=Path,required=True)
    opt=p.parse_args()
    record=json.loads(opt.record.read_bytes())
    if opt.pdf and extract(opt.pdf)!=record:
        raise ValueError('Source file or transcription differs')
    result,pairs=report(json.loads(opt.blocks.read_bytes()),record)
    if opt.export:
        check_export(pairs,opt.export)
    opt.output.write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
