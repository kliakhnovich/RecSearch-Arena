"""Audit the graph boundary for independently screened arXiv controls."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import subprocess
from www_metric_labels import before_metric_labels

ROUT = 'arxiv:2601.10644'
TECH = 'arxiv:2602.05334'


def read(path):
    return json.loads(path.read_bytes())


def before_retrieval(raw, data):
    """Undo just the two added panels and NeuCLIRTech metadata, byte for byte."""
    raw = before_metric_labels(raw, data)
    path = data/'retrieval-audit/repair.json'
    if not path.is_file():
        return raw
    change = read(path)
    if sha256(raw).hexdigest() != change['blocksSha256']:
        return raw   # Already historical, checked by the next snapshot in the chain.
    seen = []
    def undo(m):
        b = json.loads(m[0][:-1])
        seen.append((b['source'], b['task'], b['language']))
        if b['source']==ROUT or (b['task']=='Ad-hoc retrieval' and b['language']=='English'):
            return b''
        b['language']=''
        for r in b['rows']:
            if r[0]=='BGE-M3 Sparse':
                r[0]='BGE-M3'
        return json.dumps(b,ensure_ascii=False,separators=(',',':')).encode()+b','
    sources = b'|'.join(re.escape(s.encode()) for s in (ROUT, TECH))
    pattern = rb'\{"work":"(?:'+sources+rb')","source":"(?:'+sources+rb')",.*?\]\]\},'
    # Add a trailing separator so that a last record can be removed as well.
    previous = re.sub(pattern,undo,raw[:-1]+b',')[:-1]+b']'
    if len(set(seen))!=5 or len(seen)!=5 or sha256(previous).hexdigest()!=change['priorBlocksSha256']:
        raise ValueError('Unrelated change in retrieval evidence')
    return previous


def before_domains(raw, data):
    if not (data/'retrieval-audit/repair.json').is_file():
        return raw
    rows = raw.splitlines(keepends=True)
    row, = (r for r in rows if r.startswith(b'{"work_id":"'+ROUT.encode()+b'"'))
    if row.count(b'"domains":["Search"]')!=1:
        raise ValueError('Unexpected RoutIR domain')
    return raw.replace(row,row.replace(b'"domains":["Search"]', b'"domains":[]'),1)


def controls(data):
    """Retain the two different study designs and the original extracted strata."""
    w=read(data/'next-audit/readings.json')
    for t in read(data/'next-audit/coordinator.json')['targets']:
        if t['stratum']=='arXiv 2026 extracted':
            yield t,bool(w[t['key']]['decision']['panels'])
    calls=read(data/'random-screen/resolutions.json')
    first=read(data/'random-screen/readings.json')['layout']['decisions']
    for t in read(data/'random-screen/plan.json')['targets']:
        if t['status']=='extracted':
            verdict=calls.get(t['key'],first[t['key']])['decision']
            if verdict not in ('eligible','excluded'):
                raise ValueError('Unresolved control')
            yield t,verdict=='eligible'


def coverage(data, blocks):
    ranked=Counter(b['source'] for b in blocks)
    return [dict(key=t['key'],source=t['work'],eligible=eligible,rankedBlocks=ranked[t['work']])
            for t,eligible in controls(data)]


def check_page(src, pdf):
    """Re-read addressed rows from the pinned PDFs. Lines are 1-based on each page."""
    if sha256(pdf.read_bytes()).hexdigest()!=src['pdfSha256']:
        raise ValueError('Different source PDF')
    pages=subprocess.check_output(['pdftotext','-layout',str(pdf),'-']).decode().split('\f')
    lines=pages[src['page']-1].splitlines()
    if src['source']==ROUT:
        if 'nDCG@20' not in lines[5] or 'Table 2.' not in lines[2]:
            raise ValueError('Unexpected RoutIR header')
        addresses=[(range(7,10),1)]
    else:
        if ('Table 1: Retrieval nDCG@20' not in lines[0]
            or not re.search(r'Monolingual\s+Cross-Lang\.',lines[4])
            or not re.search(r'nDCG\s+Jdg\s+nDCG\s+Jdg',lines[5])):
            raise ValueError('Unexpected NeuCLIRTech header')
        first=[7,8,*range(10,21)]
        rerank=[*range(23,30),*range(33,37)]
        addresses=[(first[1:],1),(first,3),(rerank,1),(rerank,3)]
    for (numbers,column),panel in zip(addresses,src['panels'],strict=True):
        for n,(label,value,_) in zip(numbers,panel['rows'],strict=True):
            line=lines[n-1]
            if src['source']==TECH:
                line=line[55:]  # Right half of two-column page.
            else:
                line=re.sub(r' \[\d+\]','',line)
            cells=re.split(r'\s{2,}',line.strip())
            if cells[0]!=label or float(cells[column])!=value:
                raise ValueError(f"Different source row at {src['version']} line {n}, column {column}")


def report(raw, data, pdf_dir=None):
    raw=before_metric_labels(raw,data)
    change=read(data/'retrieval-audit/repair.json')
    if sha256(raw).hexdigest()!=change['blocksSha256']:
        raise ValueError('Wrong retrieval snapshot')
    before=json.loads(before_retrieval(raw,data))
    after=json.loads(raw)
    checked=ranked=0
    for src in change['sources']:
        version=src['version']
        if (not re.fullmatch(r'\d{4}\.\d{5}v\d+',version)
            or src['source']!='arxiv:'+version.split('v')[0]
            or not re.fullmatch(r'[a-f0-9]{64}',src['pdfSha256'])):
            raise ValueError('Invalid source edition')
        if pdf_dir:
            check_page(src, pdf_dir/(version+'.pdf'))
        actual=[b for b in after if b['source']==src['source']]
        for panel,b in zip(src['panels'],actual,strict=True):
            task='Re-ranking / LTR' if panel['task']=='Re-ranking' else 'Ad-hoc retrieval'
            if (b['domain']!='Search' or b['task']!=task or b['language']!=panel['query']
                or b['url']!=f"https://arxiv.org/pdf/{version}#page={src['page']}"
                or b['table']!=src['table'] or b['direction']!='higher' or b['metric']!='NDCG@20'):
                raise ValueError('Wrong panel or column')
            rows=[[model,v] for label,v,model in panel['rows'] if model]
            if sorted(rows)!=sorted(b['rows']):
                raise ValueError('Different ranked methods or scores')
            checked+=len(panel['rows'])
            ranked+=len(rows)
    if [s['source'] for s in change['sources']]!=[ROUT,TECH] or (checked,ranked)!=(50,48):
        raise ValueError('Incomplete table check')
    return dict(before=coverage(data,before),after=coverage(data,after),
                checkedScores=checked,rankedScores=ranked,addedBlocks=len(after)-len(before),
                addedScores=sum(len(b['rows']) for b in after)-sum(len(b['rows']) for b in before))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('blocks',type=Path)
    p.add_argument('data',type=Path)
    p.add_argument('--pdf-dir',type=Path)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    args.output.write_text(json.dumps(report(args.blocks.read_bytes(),args.data,args.pdf_dir),indent=2)+'\n')
