"""Cross-check a reported rerun against the original BRIGHT benchmark.

No added graph votes. The two tables come from pinned arXiv editions.
"""
from collections import Counter
from hashlib import sha256
from itertools import combinations
import argparse
import json
from pathlib import Path
import subprocess

ORIGINAL, RERUN = '2407.12883v4', '2604.03676v1'
SOURCE = 'doi:10.1145/3805712.3808566'
HEAD = 'Bio. Earth. Econ. Psy. Rob. Stack. Sus. Leet. Pony AoPS TheoQ. TheoT.'.split()
TASKS = ['Biology','Earth Science','Economics','Psychology','Robotics','Stack Overflow',
         'Sustainable Living','LeetCode','Pony','AoPS','TheoremQA Questions','TheoremQA Theorems']
DATASETS = [f'BRIGHT ({d})' for d in TASKS]+['BRIGHT (12-task average)']
# Original Table 2 and Appendix A.1 -> rerun Tables 2 and 3. No score-based matching.
SHARED = {'BM25':'BM25','BGE':'BGE-Large','Inst-L':'Instructor-L','SBERT':'SBERT',
          'E5':'E5-Mistral','SFR':'SFR-Mistral','Inst-XL':'Instructor-XL','Qwen':'GTE-Qwen1.5'}
ORIGINAL_ROWS = (18,20,21,22,24,25,26,28)
RERUN_ROWS = (12,14,15,16,17,18,20,21,22,23,24,26,27,28)
LABELS = ['BM25','BGE','Instructor-L','SBERT','Contriever','Nomic','E5-Mistral',
          'SFR-Mistral','Instructor-XL','GTE-Qwen1.5','GTE-Qwen2','ReasonIR','RaDeR','Diver']


def digest(matrix):
    # Canonicalize whole-valued scores (e.g. 13.0 in the PDF, 13 in JSON).
    payload = {m:list(map(float,row)) for m,row in matrix.items()}
    return sha256(json.dumps(payload,sort_keys=True,allow_nan=False).encode()).hexdigest()


def read_page(folder, edition, page):
    path=folder/(edition+'.pdf')
    lines=subprocess.check_output(['pdftotext','-layout',str(path),'-']).decode().split('\f')[page-1]
    return lines.splitlines(),sha256(path.read_bytes()).hexdigest()


def transcribe(folder):
    a,ha=read_page(folder,ORIGINAL,7)
    b,hb=read_page(folder,RERUN,4)
    if (a[15].split()!=HEAD or b[9].split()!=['Model',*HEAD,'Avg.','Rpt.']
            or 'Table 2:' not in a[5] or 'Table 3:' not in b[4]):
        raise ValueError('Different BRIGHT headers or page layout')
    original={}
    for n,(label,name) in zip(ORIGINAL_ROWS,SHARED.items(),strict=True):
        model,*scores=a[n-1].split()
        if model!=label or len(scores)!=13:
            raise ValueError('Unexpected original row '+label)
        original[name]=list(map(float,scores))
    rerun={}
    for n,label in zip(RERUN_ROWS,LABELS,strict=True):
        model,*scores,reported=b[n-1].split()
        name='BGE-Large' if model=='BGE' else model
        if model!=label or len(scores)!=13:
            raise ValueError('Unexpected rerun row '+label)
        if (name in original and float(reported)!=original[name][-1]) or (name not in original and reported!='–'):
            raise ValueError('Different reported-average column')
        rerun[name]=list(map(float,scores))
    return dict(originalVersion=ORIGINAL, originalPdfSha256=ha, originalScores=original,
                rerunVersion=RERUN, rerunPdfSha256=hb, rerunScoresSha256=digest(rerun))


def matrix(blocks):
    selected=[b for b in blocks if b['source']==SOURCE and b['table']=='Table 3']
    cols={b['dataset']:dict(b['rows']) for b in selected}
    if set(cols)!=set(DATASETS) or len(cols)!=len(selected):
        raise ValueError('Missing or repeated BRIGHT column')
    names=set(LABELS)-{'BGE'}|{'BGE-Large'}
    for b in selected:
        if (b['domain']!='Search' or b['metric']!='NDCG@10' or b['direction']!='higher'
            or b['url']!='https://dl.acm.org/doi/pdf/'+SOURCE[4:]+'#page=4'
            or set(cols[b['dataset']])!=names or len(b['rows'])!=len(names)):
            raise ValueError('Different BRIGHT method, metric or source')
    return {m:[cols[d][m] for d in DATASETS] for m in sorted(names)}


def sign(x,y):
    return int(x>y)-int(x<y)


def compare(original,rerun):
    """The reported means are not thirteenth observations."""
    changes=[]
    for m in sorted(original):
        for i,task in enumerate(TASKS):
            x,y=original[m][i],rerun[m][i]
            if x!=y:
                changes.append(dict(model=m,task=task,original=x,rerun=y))
    pair_hist=Counter()
    ties=flips=0
    for a,b in combinations(sorted(original),2):
        matches=0
        for i in range(len(TASKS)):
            x,y=original[a][i],original[b][i]
            u,v=rerun[a][i],rerun[b][i]
            matches+=int((x,y)==(u,v))
            before,after=sign(x,y),sign(u,v)
            flips+=int(before*after<0)
            ties+=int((before==0)!=(after==0))
        pair_hist[str(matches)]+=1
    total=len(TASKS)*sum(pair_hist.values())
    return dict(sharedModels=len(original),tasks=len(TASKS),changedScores=changes,
                scores=len(TASKS)*len(original), equalScores=len(TASKS)*len(original)-len(changes),
                equalMeans=sum(original[m][-1]==rerun[m][-1] for m in original),
                pairedCoordinates=dict(sorted(pair_hist.items())),directions=total,
                sameDirections=total-ties-flips,strictFlips=flips,tieChanges=ties)


def report(blocks,record):
    rerun=matrix(blocks)
    original=record['originalScores']
    if (record['originalVersion']!=ORIGINAL or record['rerunVersion']!=RERUN
        or set(original)!=set(SHARED.values()) or any(len(v)!=len(DATASETS) for v in original.values())
        or digest(rerun)!=record['rerunScoresSha256']):
        raise ValueError('Recheck pinned BRIGHT editions, columns and methods')
    return dict(linkedScores=sum(map(len,rerun.values())),**compare(original,rerun))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('blocks',type=Path)
    p.add_argument('record',type=Path)
    p.add_argument('--pdf-dir',type=Path)
    p.add_argument('--output',type=Path,required=True)
    opt=p.parse_args()
    record=json.loads(opt.record.read_bytes())
    if opt.pdf_dir and transcribe(opt.pdf_dir)!=record:
        raise ValueError('Source file or transcription differs')
    result=report(json.loads(opt.blocks.read_bytes()),record)
    opt.output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
