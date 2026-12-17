"""Reconcile two independent panel inventories without re-running either reader."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import re


def load(path):
    return json.loads(path.read_bytes())


def read_inventory(plan, response):
    if (response.get('independent') is not True or response.get('readerType') not in ('human','agent')
            or not response.get('reviewer','').strip()):
        raise ValueError('Reader identity, type and independence declaration required')
    for key in ('blocksSha256','snapshot','seed'):
        if response[key]!=plan[key]:
            raise ValueError('Changed snapshot')
    rows = {}
    for expected,r in zip(plan['tables'],response['tables'],strict=True):
        if r['complete'] is not True or any(expected[k]!=r[k] for k in ('source','url','pdfSha256')):
            raise ValueError('Incomplete or changed paper')
        panels = {}
        for p in r['panels']:
            name = ' '.join(p['label'].split()).casefold()
            if (not name or name in panels or type(p['page']) is not int or p['page']<1 or
                    p['decision'] not in ('eligible','excluded','uncertain') or not p['reason'].strip()):
                raise ValueError('Invalid or ambiguous panel')
            panels[name] = (p['page'],p['decision'])
        if not panels and not r['notes'].strip():
            raise ValueError('Explain why no quantitative panels were found')
        rows[r['source']] = panels
    return rows


def label(text):
    text = ' '.join(text.lower().split()).removesuffix(' (continuation)')
    return re.sub(r'^fig(?:ure)?[.]? *', 'figure ', text).rstrip(':. ')


def panels(read):
    index = {}
    for raw, decision in read.items():
        name = label(raw)
        if name in index:
            raise ValueError(f'Ambiguous label {raw}')
        index[name] = decision
    return index


def scope_report(folder, results, jobs):
    """Apply the prior public-dataset table rule separately from the broader inventory."""
    intake, policy = load(folder/'intake.json'), load(folder/'policy.json')
    if set(intake)!=set(results):
        raise ValueError('Different intake and reader cohorts')
    matrix = defaultdict(Counter)
    target = {key for key,v in jobs.items() if v['label'].startswith('table ')}
    counts = Counter()
    mismatches = {}
    for sid, work in results.items():
        labels = {}
        for record in intake[sid]:
            name = label(record['table'])
            if labels.setdefault(name,record['decision']) != record['decision']:
                raise ValueError('Conflicting intake decisions for a multi-page table')
            target.add(sid+' / '+name)
        if sorted(k for k,v in labels.items() if v=='extracted')!=work['extracted']:
            raise ValueError('Intake decisions differ from extracted tables')
        for name in work['missing']:
            counts[labels.get(name,'outsideInventory')] += 1
    if set(policy)!=target:
        raise ValueError('Review all numbered tables under the historical policy')
    for key in sorted(target):
        sid,name = key.split(' / ')
        record = policy[key]
        active = record['decision']
        if (active not in ('eligible','excluded','uncertain') or type(record['page']) is not int
                or record['page']<1 or not record['reason'].strip()):
            raise ValueError('Incomplete second scope reading')
        prior = next((r['decision'] for r in intake[sid] if label(r['table'])==name),'unlisted')
        matrix[prior][active]+=1
        if active=='uncertain' or (prior=='extracted')!=(active=='eligible'):
            mismatches[key] = dict(prior=prior,reader=active)
    return dict(numberedTables=len(target), intakeByPolicy={k:dict(v) for k,v in matrix.items()},
                broadNotExtracted=dict(counts), check=mismatches)


def assess(folder, raw, *, queue=False):
    from www_checks import before_chart_repair
    raw = before_chart_repair(raw, folder)
    plan, snapshot, a, b = [load(folder/(n+'.json')) for n in ('plan','snapshot','layout','plain')]
    # This inventory predates the inference tags. Reconstruct the exact input
    # named in both readers' plans without changing either frozen annotation.
    history = folder.parent / 'holdout' / 'correction.json'
    if plan['blocksSha256'] != sha256(raw).hexdigest() and history.exists():
        from www_checks import undo_inference_flags
        flags = load(history).get('inferencePatch')
        if flags and flags['sha256'] == sha256(raw).hexdigest():
            raw = undo_inference_flags(raw, flags)
    if (plan['snapshot'] != sha256(json.dumps(snapshot,sort_keys=True).encode()).hexdigest()
            or plan['blocksSha256'] != sha256(raw).hexdigest()):
        raise ValueError('Inventory and corpus were frozen separately')
    if a['reviewer']==b['reviewer'] or a['readerType']!='agent' or b['readerType']!='agent':
        raise ValueError('Two distinct agent readers required')
    left,right = read_inventory(plan,a),read_inventory(plan,b)
    if set(left)!=set(snapshot) or len(left)!=len(plan['tables']):
        raise ValueError('Cohort mismatch')
    ranked = defaultdict(set)
    for row in json.loads(raw):
        ranked[row['source']].add(label(row['table']))
    checks, agreements, jobs = {}, [], {}
    results = {}
    for sid,answer in sorted(snapshot.items()):
        x,y = panels(left[sid]),panels(right[sid])
        tables = {label(t) for t in answer['tables']}
        if not ranked[sid]<=tables:
            raise ValueError('Unexpected ranked table')
        eligible = [{k for k,(_,v) in r.items() if v=='eligible'} for r in (x,y)]
        results[sid] = dict(status=answer['status'],layout=sorted(eligible[0]), plain=sorted(eligible[1]),
                            extracted=sorted(tables),ranked=sorted(ranked[sid]))
        for k in sorted(x.keys()|y.keys()|tables):
            key = sid+' / '+k
            first,second = x.get(k),y.get(k)
            agreement = first and first==second and first[1]!='uncertain'
            if agreement:
                agreements.append(key)
            if not agreement or (first[1]=='eligible')!=(k in tables):
                checks[key] = True
            jobs[key] = dict(label=k, pages=sorted({v[0] for v in (first,second) if v}))
    sample = sorted(agreements,key=lambda k:sha256((plan['seed']+' / '+k).encode()).digest())
    sampled = sample[:ceil(len(sample)/10)]
    for key in sampled:
        checks[key] = True
    if queue:
        return {key:jobs[key] for key in sorted(checks)}
    reviewed = load(folder/'decisions.json')
    if set(reviewed)!=set(checks):
        raise ValueError('Resolve every discrepancy and sampled agreement')
    totals = Counter(works=len(snapshot), panels=len(jobs), sameLabelPageDecision=len(agreements),
                     sourceChecks=len(checks), sampledAgreements=len(sampled))
    for sid,w in results.items():
        relevant, uncertain = set(), set()
        for key,panel in jobs.items():
            if not key.startswith(sid+' / '):
                continue
            if key in checks:
                r = reviewed[key]
                if (r['decision'] not in ('eligible','excluded','uncertain') or not r['reason'].strip()
                        or type(r['page']) is not int or r['page']<1):
                    raise ValueError('Missing source decision '+key)
                decision = r['decision']
            else:
                decision = 'eligible' if panel['label'] in w['layout'] else 'excluded'
            if decision=='eligible':
                relevant.add(panel['label'])
            if decision=='uncertain':
                uncertain.add(panel['label'])
        w.update(eligible=sorted(relevant), uncertain=sorted(uncertain),
                 missing=sorted(relevant-set(w['extracted'])), outsideRanking=sorted(relevant-set(w['ranked'])))
        negative = w['status']=='no_eligible_results'
        totals.update(eligible=len(relevant), unresolved=len(uncertain), missing=len(w['missing']),
                      outsideRanking=len(w['outsideRanking']), negative=int(negative),
                      broadEligibleInNegativeWorks=int(negative and bool(relevant)),
                      negativeUnresolved=int(negative and not relevant and bool(uncertain)),
                      worksMissingPanel=int(bool(w['missing'])), sameEligibleSet=int(w['layout']==w['plain']))
    return dict(counts=dict(totals),sampled=sampled,works=results,
                scope=scope_report(folder,results,jobs))


if __name__=='__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('blocks',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--queue',action='store_true')
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    args.output.write_text(json.dumps(assess(args.folder,args.blocks.read_bytes(),queue=args.queue),indent=2)+'\n')
