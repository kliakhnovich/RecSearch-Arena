"""Reconcile the discordant conference record with two pinned MLLMRec preprints.

Targeted follow-up after seeing the discrepancy. No edition supplies an extra vote.
"""
import argparse
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
from unicodedata import normalize

from www_pdf_text import physical_page

WORK = 'doi:10.1145/3805712.3809749'
ROOT = 'https://arxiv.org/pdf/2508.15304'
METHOD = 'MLLMRec'
DATA = ('Amazon Baby','Amazon Sports and Outdoors','Amazon Clothing, Shoes and Jewelry')
METRICS = ('Recall@10','Recall@20','NDCG@10','NDCG@20')
COLS = [(d,m) for d in DATA for m in METRICS]
OLD = ('BPR','LightGCN','VBPR','LATTICE','SLMRec','FREEDOM','LGMRec','GUME','ModalSync',
       'COHESION','LLM-CF','LLMRec','DOGE','NEGGEN','LIP','MLLMRec w/ GCNUI',METHOD)
NEW = tuple(m for m in OLD if m not in ('LLMRec','LIP','MLLMRec w/ GCNUI'))
# Physical PDF pages. Line numbers count blank lines in pdftotext -layout.
SOURCES = {
    'v2': ('636ca25c34ff522cfc4ff97c3f4a6f337e4b5ad85cda33fd2dca8d09b425de9e',
           'Table 2',10,OLD,'Gemma3-27b',55),
    'v3': ('88859aac93960ea571e483ceccabd2685d28e78d452f31c1b6f5fd0be621703f',
           'Table 3',9,NEW,'Qwen2.5vl-7b',39),
}


def page(path, number):
    n = str(number)
    text = physical_page(path.resolve(), n)
    return [' '.join(normalize('NFKC',line).split()) for line in text.split('\n')]


def read_table(lines, table, first, labels):
    if (not lines[3].startswith(table+':') or lines[first-4]!='Baby Sports Clothing'
            or lines[first-2].split() != ['R@10','R@20','N@10','N@20']*3):
        raise ValueError(f'Check the column order in {table}')
    rows = {}
    for offset, label in enumerate(labels):
        text = lines[first-1+offset]
        name = text.split(' 0.',1)[0].split(' (')[0]
        if name != label:
            raise ValueError(f'Check row {first+offset} for {label}')
        tokens = re.findall(r'(?<![\d.])0\.\d{4}(?!\d)',text)
        if len(tokens)!=len(COLS):
            raise ValueError(f'Expected twelve scores for {label}')
        rows[label] = tokens
    return rows


def extract(folder):
    result = {}
    for version,(digest,table,start,methods,model,line) in SOURCES.items():
        pdf = folder/f'2508.15304{version}.pdf'
        if sha256(pdf.read_bytes()).hexdigest()!=digest:
            raise ValueError('Different PDF bytes for '+version)
        if model not in page(pdf,7)[line-1]:
            raise ValueError('Different implementation label for '+version)
        rows = read_table(page(pdf,8),table,start,methods)
        result[version] = dict(url=ROOT+version+'#page=8',sha256=digest,table=table,firstLine=start,
                               setupPage=7,setupLine=line,model=model,rows=rows)
    # The earlier ablation provides a same-label check across revisions.
    outputs = read_table(page(folder/'2508.15304v2.pdf',9),'Table 4',9,
                         ['Gemma3-4b','Gemma3-12b','Gemma3-27b','Llava-7b','Ministral3-8b','Qwen2.5vl-7b'])
    result['v2']['ablation'] = {spec[4]:outputs[spec[4]] for spec in SOURCES.values()}
    return result


def compare(history, blocks, plan, observations):
    for version,(digest,table,start,methods,model,line) in SOURCES.items():
        doc = history[version]
        if (doc['url'],doc['sha256'],doc['table'],doc['firstLine'],doc['setupPage'],
                doc['setupLine'],doc['model']) != (ROOT+version+'#page=8',digest,table,start,7,line,model):
            raise ValueError('Unexpected edition or setup')
        if set(doc['rows'])!=set(methods):
            raise ValueError('Method inventory differs')
        for row in list(doc['rows'].values())+list(doc.get('ablation',{}).values()):
            if len(row)!=len(COLS) or not all(re.fullmatch(r'0\.\d{4}',v) for v in row):
                raise ValueError('Invalid score vector')
    old, new = history['v2'],history['v3']
    if set(old['ablation'])!={old['model'],new['model']}:
        raise ValueError('Missing ablation control')
    if old['ablation'][old['model']] != old['rows'][METHOD]:
        raise ValueError('Earlier model setting does not reproduce the main row')
    source = [b for b in blocks if b['source']==WORK and b['table']=='Table 2']
    if len(source)!=len(COLS) or {(b['dataset'],b['metric']) for b in source} != set(COLS):
        raise ValueError('Incomplete conference record')
    for b in source:
        pos = COLS.index((b['dataset'],b['metric']))
        if (b['direction']!='higher' or len(b['rows'])!=len(OLD)
                or dict(b['rows'])!={m:float(old['rows'][m][pos]) for m in OLD}):
            raise ValueError('Conference extraction differs from the earlier table')
    # Link the targeted follow-up to the frozen 26-work comparison, including the
    # table and the original physical addresses. Do not select an edition by score.
    panels = [p for p in plan if p['work']==WORK]
    if (len(panels)!=1 or any(panels[0][key]!=new[key] for key in ('sha256','url'))
            or panels[0]['sourceTable']!=new['table'] or panels[0]['table']!=old['table']):
        raise ValueError('Unexpected linked preprint')
    checked = set()
    reported = {b['dataset']:b['reported'] for b in source}
    if set(panels[0]['rows'])!=set(reported.values()):
        raise ValueError('Unexpected linked datasets')
    for dataset,methods in panels[0]['rows'].items():
        if set(methods)!=set(NEW) or any(len(cells)!=2 for cells in methods.values()):
            raise ValueError('Unexpected linked method or cutoff inventory')
        for m,cells in methods.items():
            for j,(line,token) in enumerate(cells,2):
                i = token-1
                if (not 0<=i<len(COLS) or i%4!=j or reported[COLS[i][0]]!=dataset
                        or line!=new['firstLine']+NEW.index(m)
                        or new['rows'][m][i]!=observations[new['url']][f'{line}:{token}']):
                    raise ValueError('Different original NDCG reading')
                checked.add((m,i))
    if len(checked)!=len(NEW)*6:
        raise ValueError('Missing preprint coordinates')
    changes, flips = [], []
    def winner(doc,a,b,i):
        x,y = (float(doc['rows'][m][i]) for m in (a,b))
        return 'Tie' if x==y else a if x>y else b
    for i,(dataset,metric) in enumerate(COLS):
        for m in NEW:
            if old['rows'][m][i]!=new['rows'][m][i]:
                changes.append(dict(method=m,dataset=dataset,metric=metric))
        for a,b in combinations(NEW,2):
            x,y = (winner(doc,a,b,i) for doc in (old,new))
            if x!=y:
                flips.append(dict(dataset=dataset,metric=metric,methods=[a,b],v2=x,v3=y))
    return dict(work=WORK,conferenceMatches=len(source)*len(OLD),commonCells=len(NEW)*len(COLS),
                comparedPairs=len(NEW)*(len(NEW)-1)//2*len(COLS),removed=sorted(set(OLD)-set(NEW)),
                changed=changes,changedOutcomes=flips,ndcgChecked=len(checked),
                sameBackboneDifferences=sum(a!=b for a,b in zip(old['ablation'][new['model']],new['rows'][METHOD])))


def demo(history, experiments):
    result = {}
    for eid,e in experiments.items():
        if e['source_id']!=WORK or e['source_table']!='Table 2':
            continue
        i = COLS.index((e['dataset'],e['metric']))
        result[eid] = {v:dict(url=h['url'],table=h['table'],model=h['model'],
                              values={m:row[i] for m,row in h['rows'].items()})
                       for v,h in history.items()}
    return dict(method=METHOD,experiments=result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data',type=Path)
    parser.add_argument('--pdf-dir',type=Path)
    args = parser.parse_args()
    def read(name):
        return json.loads((args.data/'counterparts'/name).read_bytes())
    doc = read('edition-history.json')
    if args.pdf_dir and extract(args.pdf_dir)!=doc:
        raise ValueError('Physical PDF readings differ')
    print(json.dumps(compare(doc,json.loads((args.data/'blocks.json').read_bytes()),
                             read('addresses.json'),read('observations.json')), indent=2))
