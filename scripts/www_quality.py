"""Replay the source audit from frozen annotations. No PDFs or LLM calls required."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
import math
from pathlib import Path
import random
import re
import unicodedata


def norm(s):
    return re.sub(r'[^\w+★]|_', '', unicodedata.normalize('NFKC', s).casefold())


def dataset(k, name):
    s = norm(name)
    if k in ('T03','T06','T09'):
        s = s.removeprefix('amazon')
    if k == 'T06' and s == 'toysandgames':
        s = 'toys'
    if k == 'T26':
        s = s.replace('paperaverage','').removeprefix('mteb')
        return {'engv2':'english','multilingualv2':'multilingual'}.get(s,s)
    if k == 'T30' and 'contrafaustum' in s:
        return 'contrafaustum'
    if k == 'T48' and ('kindle' in s or s == 'akindle'):
        return 'akindle'
    if k == 'T38' and s.startswith('synthetic'):
        return 'synthetic'
    return re.sub('^movielens', 'ml', s)


def metric(name):
    s = norm(name)
    m = re.fullmatch(r'(n|p|r|m|h|hits?|hitrate)(\d+)',s)
    if not m:
        return s
    return {'n':'ndcg','p':'precision','r':'recall','m':'map'}.get(m[1],'hr') + m[2]


def model(k, label, panel=''):
    name = norm(label)
    if k == 'T02':
        if 'ccexpand' in name and ('--' in label or '−−' in label):
            name += 'minusminus'
        name = name.replace('docexpours','docexpansionccqgenqueries').replace(
            'docexpbestqgen','docexpansionpairwisegenerationqueries').replace('ours','')
        if not name.startswith(('contriever','specter')):
            name = panel + ('' if name == 'retriever' else '+' + name)
    if k == 'T04' and name == 'tiger+ours':
        return 'tokenweightedmultitargetlearning'
    if k == 'T14' and name in ('ours','causaldpoours'):
        return 'causaldpo'
    if k == 'T26':
        name = name.replace('splare7b','splare').removesuffix('englishtrained').removesuffix('multilingualtrained')
    if k == 'T48' and name == 'multvae':
        return 'multivae'  # MultVAE [21], Liang et al.
    if k == 'T45':
        if name.startswith('dragon'):
            if any(x in label for x in ('*','∗')) or 'selfattention' in name:
                return 'dragonselfattentionbeforegcn'
            if 'gat' in name:
                return 'dragongatsbert+kewer+cs'
            if 'colbert' in name:
                return 'dragongcnsbert+kewer+colbert'
            if 'sbert+cs' in name:
                return 'dragongcnsbert+cs'
            if 'bert+kewer+cs' in name and 'sbert' not in name:
                return 'dragongcnbert+kewer+cs'
            if 'sbert+kewer+cs' in name:
                return 'dragon'
        if name == 'see+monobertpt':
            return 'see+monobert'
    if k == 'T50':
        if name in ('full','base'):
            name = norm(panel) + name
        name = name.replace('frozenbge','bgererankerbase').replace('rearank7b','rearank')
        if name.endswith('full'):
            return name[:-4] + '+findecrowdrag'
        if name.endswith('base') and name != 'bgererankerbase':
            name = name[:-4]
    return name


def condition(k, p, index=None):
    reading = index is not None
    c = p.get('condition','')
    if k == 'T01':
        return norm(c if reading else p['language'])
    if k == 'T06':
        core = re.search(r'\b(10|5|3)\b', p['preprocessing'] + ' ' + c)
        if not core:
            raise ValueError('missing filtering threshold')
        return core[1]
    if k == 'T46':
        # The two identically named triplets are ordered Evaluation then Test in Table 1.
        if reading:
            label = (p.get('split','') + ' ' + c).lower()
            if 'evaluation' in c.lower() or 'validation' in c.lower():
                return 'eval'
            if 'test' in c.lower():
                return 'test'
            if 'test' in label and 'eval' not in label and 'valid' not in label:
                return 'test'
            return ('eval','test')[index]
        return 'eval' if 'validation (evaluation)' in p['split'] else 'test'
    return ''


def put(grid, key, label, direction, value):
    if value is None:
        return
    if not label or direction not in (-1,1) or type(value) not in (int,float) or not math.isfinite(value):
        raise ValueError('malformed observation')
    if label in grid[key]:
        raise ValueError('nonunique method in panel')
    grid[key][label] = (direction,value)


def reference(k, read):
    if read['state'] != 'ok' or not read.get('panels'):
        raise ValueError('unresolved layout or missing table')
    grid = defaultdict(dict)
    for i, p in enumerate(read['panels']):
        d, c = dataset(k,p['dataset']), condition(k,p,i)
        if k == 'T09' and d == 'meituan':
            continue  # private industrial dataset
        for label, row in zip(p['methods'],p['values'],strict=True):
            if k == 'T01' and norm(label) == 'saereconstructed':
                continue  # no-mask ablation is visible only in the source
            if k == 'T45' and norm(label).startswith('nacer'):
                continue  # Section 4.1.1 explicitly takes this result from reference 39
            if k == 'T03' and 'noevo' in norm(label):
                continue  # ablation
            if k == 'T02':
                c = 'contrieverms' if 'contriever' in norm(p['condition']) else 'specterv2'
            if k == 'T26':
                c = 'en' if 'english' in p['condition'].lower() or 'ms marco' in p['condition'].lower() else 'multi'
            name = model(k,label,p['condition'] if k == 'T50' else c)
            for met,sign,x in zip(p['metrics'],p['directions'],row,strict=True):
                m = metric(met)
                if k == 'T30' and not m.startswith('hr'):
                    continue  # separate text detection task
                put(grid,(d,c,m),name,sign,x)
    if not any(len(g)>1 for g in grid.values()):
        raise ValueError('no eligible comparison')
    return dict(grid)


def observed(k, rows):
    grid = defaultdict(dict)
    for b in rows:
        d,m = dataset(k,b['reported']), metric(b['metric'])
        for name,value in b['rows']:
            c = condition(k,b)
            if k == 'T02':
                c = 'contrieverms' if 'contriever' in norm(name) else 'specterv2'
            if k == 'T26':
                c = 'en' if 'english' in (name + ' ' + b.get('trainingCondition','')).lower() else 'multi'
            put(grid,(d,c,m),model(k,name),1 if b['direction']=='higher' else -1,value)
    return dict(grid)


def flatten(grid):
    cells, pairs = {}, {}
    for block, g in sorted(grid.items()):
        for name, (direction,v) in g.items():
            cells[block+(name,)] = (direction,v)
        for a,b in combinations(sorted(g),2):
            (dir_a,x),(dir_b,y) = g[a],g[b]
            if dir_a != dir_b:
                raise ValueError('mixed direction')
            pairs[block+(a,b)] = dir_a * ((x>y)-(x<y))
    return cells, pairs


def compare(gold, pred):
    cells, pairs = flatten(gold)
    obs, votes = flatten(pred)
    common = sorted(cells.keys() & obs.keys())
    shared = pairs.keys() & votes.keys()
    wrong = [k for k in common if cells[k] != obs[k]]
    return dict(cells=len(cells), found=len(obs), aligned=len(common),
                values=sum(cells[k][1] == obs[k][1] for k in common),
                directions=sum(cells[k][0] == obs[k][0] for k in common),
                pairs=len(pairs), predicted=len(votes), shared=len(shared),
                correct=sum(pairs[k] == votes[k] for k in shared),
                wrongCells=[dict(address=k,expected=cells[k],actual=obs[k]) for k in wrong],
                missingCells=sorted(cells.keys()-obs.keys()), extraCells=sorted(obs.keys()-cells.keys()))


METRICS = dict(value=('values','aligned'), direction=('directions','aligned'),
               model=('aligned','cells'), modelPrecision=('aligned','found'),
               coverage=('shared','pairs'), winner=('correct','pairs'),
               winnerOnShared=('correct','shared'), pairPrecision=('shared','predicted'))


def aggregate(rows):
    out = {}
    for name,(num,den) in METRICS.items():
        counts = [(r[num],r[den]) for r in rows if r[den]]
        if not counts:
            continue
        def rates(sample):
            x,y = zip(*sample)
            return sum(x)/sum(y), sum(a/b for a,b in sample)/len(sample)
        rng = random.Random(42)
        samples = [rates(rng.choices(counts,k=len(counts))) for _ in range(500)]
        def ci(i):
            vals=sorted(v[i] for v in samples)
            return [vals[12],vals[487]]
        micro,macro = rates(counts)
        out[name] = dict(correct=sum(x for x,y in counts), total=sum(y for x,y in counts),
                         micro=micro,macro=macro,micro95=ci(0),macro95=ci(1),works=len(counts))
    return dict(works=len(rows), metrics=out, bootstrap=500)


def perturbations(grid):
    from copy import deepcopy
    variants = {}
    block = next(b for b,g in sorted(grid.items()) if len(g)>=3 and len(set(g.values()))>1)
    first,second = next((a,b) for a,b in combinations(sorted(grid[block]),2) if grid[block][a]!=grid[block][b])
    g = deepcopy(grid)
    del g[block][first]
    variants['missingValue'] = g
    g = deepcopy(grid)
    for panel in g.values():
        if first in panel and second in panel:
            del panel[second]
    variants['mergedMethods'] = g
    g = deepcopy(grid)
    g[block] = {a:(-d,x) for a,(d,x) in g[block].items()}
    variants['direction'] = g
    g = deepcopy(grid)
    a,b = next((a,b) for a,b in combinations(sorted(grid),2)
               if a[:2]==b[:2] and set(grid[a])==set(grid[b]) and grid[a]!=grid[b])
    g[a],g[b] = g[b],g[a]
    variants['swappedColumns'] = g
    return {name:dict(detected=bool(r['wrongCells'] or r['missingCells'] or r['extraCells']),
                      affectedWinners=r['pairs']-r['correct'])
            for name,v in variants.items() for r in [compare(grid,v)]}


def evaluate(blocks, folder):
    def load(name):
        return json.loads((folder / (name+'.json')).read_bytes())
    packet, reads, calls = load('sample'),load('reads'),load('calls')
    samples = packet['sample']
    if len({s['source'] for s in samples}) != len(samples):
        raise ValueError('work bootstrap expects one sample per source')
    details = {}
    counts = Counter()
    inventory = Counter()
    references = {}
    old = load('before')
    extracted = load('work-tables')
    metrics = {name:defaultdict(list) for name in ('before','after')}
    for t in samples:
        k = t['key']
        read = reads.get(k, {})
        meta = read.get('source',{})
        status = meta.get('kind','unavailable')
        info = details[k] = dict(source=t['source'],status=status,cohort=t['cohort'])
        if k.startswith('T'):
            counts[status] += 1
        same_copy = meta.get('pdf')==t['pdf'] or (t['source'].startswith('doi:') and meta.get('doi')==t['source'][4:])
        if status == 'same' and (not same_copy or meta.get('page')!=t.get('page')):
            raise ValueError('invalid locator: '+k)
        if not {'A','B'} <= read.keys():
            info['decision']='unread'
            continue
        if status != 'same':
            info['decision']='separate edition'
            continue
        judge = read.get('judge')
        if k.startswith('W'):
            agree = read['A'].get('eligible') == read['B'].get('eligible')
            info['sameEligibility'] = agree
            if not judge or judge['state']!='ok' or type(judge.get('eligible')) is not bool:
                info['decision']='unresolved'
                continue
            inventory['resolved'] += 1
            expected = judge['eligible']
            got = t['stratum']=='extracted'
            inventory['agree'] += expected == got
            inventory['missedWorks'] += expected and not got
            accepted = {norm(x['table']) for x in judge['tables'] if x['eligible']}
            scoped = {norm(x['table']) for x in blocks if x['source']==t['source']}
            raw = {norm(x) for x in extracted[k]}
            inventory['rankedAgree'] += expected == bool(scoped)
            inventory['missingFromExtraction'] += len(accepted-raw)
            info.update(extractedTables=sorted(raw),missingFromExtraction=sorted(accepted-raw))
            info.update(decision='assessed',referenceEligible=expected,recordedExtraction=got,
                        eligibleTables=sorted(accepted),missingFromRanking=sorted(accepted-scoped),
                        rankingTables=sorted(scoped))
            inventory['eligibleTables'] += len(accepted)
            inventory['missingFromRanking'] += len(accepted-scoped)
            continue
        views = {}
        for role in ('A','B','judge'):
            if role in read:
                try:
                    views[role] = reference(k,read[role])
                except (KeyError,ValueError,TypeError,IndexError) as err:
                    info[role+'Issue'] = str(err)
        info['readerAgreement'] = 'A' in views and views['A']==views.get('B')
        if 'judge' not in views:
            info['decision']='unresolved'
            continue
        gold = views['judge']
        info['judgeMatches'] = [r for r in ('A','B') if views.get(r)==gold]
        info['decision']='assessed'
        references[k]=gold
        for label, src in [('before',old),('after',blocks)]:
            selected = [r for r in src if r['source']==t['source'] and r['table']==t['table']]
            score=compare(gold,observed(k,selected))
            info[label]=score
            metrics[label][t['cohort']].append(score)
    mutations = perturbations(references['T04']) if 'T04' in references else {}
    usage = calls['totals']
    if (usage['calls'] != len(calls['calls']) or
            usage['tokens'] != usage['input_tokens'] + usage['output_tokens']):
        raise ValueError('Inconsistent aggregate token accounting')
    out = dict(sourcePacketSha256=packet['sourcePacketSha256'],inventorySize=load('inventory'),
               coverage=counts,inventory=inventory,attempts=usage,
               checks=mutations,details=details,adjudicated=sum('judge' in x for x in reads.values()),
               paired=sum('A' in x and 'B' in x for x in reads.values()))
    for label, samples in metrics.items():
        out[label]={cohort:aggregate(rows) for cohort,rows in samples.items()}
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('blocks',type=Path)
    parser.add_argument('quality',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    opt = parser.parse_args()
    result = evaluate(json.loads(opt.blocks.read_bytes()),opt.quality)
    opt.output.write_text(json.dumps(result,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
