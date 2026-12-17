"""Replay a title-directed audit of negative records with masked positive controls."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import re

from www_next_audit import candidates, order


def read(path):
    return json.loads(path.read_bytes())


def verify_targets(data):
    """Run on the actual exported work table. Never exclude targets by PDF access."""
    plan = read(data/'targeted-audit/plan.json')
    earlier = {t['work'] for t in read(data/'next-audit/coordinator.json')['targets']}
    pins = read(data/'next-audit/pins.json')
    pool = [v['id'] for v in candidates(data) if v['status']=='no_eligible_results'
            and v['id'] in pins and v['id'] not in earlier and re.search(plan['query'],v['title'])]
    pool.sort(key=lambda work: order(plan['orderStage'],work))
    expected = [dict(key=f'N{i:02}',work=w,url='https://arxiv.org/pdf/'+w[6:]+pins[w])
                for i,w in enumerate(pool[:plan['limit']],1)]
    if len(pool)!=plan['pool'] or expected!=plan['targets']:
        raise ValueError('Different directed screen sample or editions')


def verify_mix(data, checks, pdfs=None):
    folder = data/'targeted-audit'
    plan, first = read(folder/'plan.json'), read(folder/'screen.json')
    if set(first) != {t['key'] for t in plan['targets']}:
        raise ValueError('Missing or extra directed reading')
    controls = [r for r in read(data/'holdout/sample.json')['sample']
                if r['cohort']=='arxiv' and r['domain']=='Recommendation'
                and checks['details'][r['key']]['first']=='exact']
    controls.sort(key=lambda r:order('direct-control-v1',r['work']))
    targets = plan['targets']+controls[:10]
    if len(controls)<10 or len({t['work'] for t in targets})!=len(targets):
        raise ValueError('Insufficient controls or overlapping works')
    sources = first | read(data/'holdout/observations.json')
    targets.sort(key=lambda r:order('masked-mix-v1',r['work']))
    mix = []
    for i,t in enumerate(targets,1):
        key = t['key']
        digest = sources[key]['sha256']
        code = f'R{i:02}'
        if not re.fullmatch('[a-f0-9]{64}',digest):
            raise ValueError('Missing edition digest '+key)
        if pdfs and sha256((pdfs/(code+'.pdf')).read_bytes()).hexdigest()!=digest:
            raise ValueError('Different PDF '+code)
        mix.append(dict(key=key,code=code,work=t['work'],sha256=digest))
    if mix!=read(folder/'mapping.json'):
        raise ValueError('Different masked PDF order or digest')
    return first, mix


def score(first, mix, answers):
    if set(answers)!={row['code'] for row in mix}:
        raise ValueError('Incomplete masked screen')
    strata = {'directed':Counter(), 'controls':Counter()}
    flags = []
    for row in mix:
        key, code = row['key'], row['code']
        r = answers[code]
        decision = r['decision']
        if (decision not in ('eligible','excluded','uncertain') or type(r['page']) is not int
                or r['page']<1 or not r['panel'].strip() or not r['reason'].strip()):
            raise ValueError('Invalid reading '+code)
        if decision=='eligible':
            if (len(r['methods'])!=2 or len(set(r['methods']))!=2 or len(r['scores'])!=2
                    or not all(type(x) in (float,int) and isfinite(x) for x in r['scores'])
                    or not r['metric'].strip() or not r['dataset'].strip()):
                raise ValueError('Missing example pair '+code)
        if key in first:
            a = first[key]
            if (not 1<=a['page']<=a['pages'] or r['page']>a['pages'] or not a['reason'].strip()
                    or a['category'] not in ('scope','chart','custom','online','boundary')):
                raise ValueError('Invalid source screen '+key)
            strata['directed'][decision]+=1
            if decision!='excluded' or a['category']=='boundary':
                flags.append(key)
        else:
            strata['controls'][decision]+=1
            if decision!='eligible':
                flags.append(key)
    return dict(masked=strata, review=sorted(flags),
                byReason=Counter(a['category'] for a in first.values()),
                urlOnly=sorted(k for k,a in first.items() if not a['stamp']))


def analyze(data,checks,pdfs=None):
    first,mix = verify_mix(data,checks,pdfs)
    folder = data/'targeted-audit'
    answers = read(folder/'response.json')
    result = score(first,mix,answers)
    decisions = read(folder/'resolutions.json')
    if sorted(decisions)!=result['review']:
        raise ValueError('Every disagreement and boundary needs a resolution')
    final = {'controls':Counter(),'directed':Counter()}
    for row in mix:
        key = row['key']
        r = decisions.get(key,answers[row['code']])
        if (r['decision'] not in ('eligible','excluded','uncertain') or not r['reason'].strip()
                or not 1<=r['page']<=first.get(key,{}).get('pages',float('inf'))):
            raise ValueError('Invalid resolution '+key)
        final['directed' if key in first else 'controls'][r['decision']]+=1
    result['afterReview'] = final
    # Post hoc scope test. Keep both readings separate from adjudication above.
    selected = ['R04','R12','R10','R15','R23','R27','R29','R05']
    selected.sort(key=lambda code:sha256(('scope-patch-v1|'+code).encode()).hexdigest())
    mapping = {f'P{i:02}':k for i,k in enumerate(selected,1)}
    if mapping!=read(folder/'policy-map.json'):
        raise ValueError('Changed scope test assignment')
    masked = {row['code']:row for row in mix}
    subset = [dict(masked[k],code=p) for p,k in mapping.items()]
    repeat = read(folder/'policy-response.json')
    for r in repeat.values():
        if r['decision']=='needs_review':
            r['decision']='uncertain'
    result['policyTest'] = dict(
        before=score(first,subset,{p:answers[k] for p,k in mapping.items()})['masked'],
        after=score(first,subset,repeat)['masked'],
        scopeSha256=sha256((folder/'scope.txt').read_bytes()).hexdigest())
    return result


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data',type=Path)
    parser.add_argument('checks',type=Path)
    parser.add_argument('--pdf-dir',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    if (args.data/'works.jsonl').is_file():
        verify_targets(args.data)
    result = analyze(args.data,read(args.checks),args.pdf_dir)
    args.output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
