"""Recompute the independent, score-hidden two-cell checks for the frozen WWW release."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re


def load(path):
    return json.loads(path.read_bytes())


def rows(path):
    return map(json.loads, path.read_bytes().splitlines())


def read_calls(paths):
    answers={}
    for path in paths:
        for key,x,y,direction,reason in rows(path):
            if key in answers:
                raise ValueError(f'Duplicate check {key}')
            if reason == 'ok':
                if direction not in ('higher','lower') or not all(type(v) in (float,int) and math.isfinite(v) for v in (x,y)):
                    raise ValueError('Malformed pair '+key)
                answers[key] = dict(values=[x,y], direction=direction)
            else:
                if x is not None or y is not None or direction!='unknown':
                    raise ValueError('Do not score partial guesses')
                answers[key]=dict(unresolved=reason)
    return answers


def freeze(cache, data, folder):
    sample=load(folder/'sample.json')['sample']
    ids={e['experiment_id']:i for i,e in enumerate(rows(data/'experiments.jsonl'))}
    first=read_calls(sorted(cache.glob('terra-*.jsonl')))
    second=read_calls([cache/'sol.jsonl'])
    probes={t['key']:t for t in sample}
    if set(first)!=set(probes) or set(second)!={q['key'] for q in rows(cache/'review.jsonl')}:
        raise ValueError('Incomplete batch')
    out={}
    for key,t in probes.items():
        raw=load(cache/'probes'/f'{key}.json')
        pdf_hash=hashlib.sha256((cache/'sources'/f'{key}.pdf').read_bytes()).hexdigest()
        if raw['pdf_sha256']!=pdf_hash or raw['methods']!=t['printed'] or raw['table']!=t['table']:
            raise ValueError('Different target or source '+key)
        out[key]=dict(blockIndex=ids[t['experiment']], sha256=pdf_hash, page=raw['page'],
                      prompt={k:v for k,v in raw.items() if k not in ('pdf_sha256','key','page')}, first=first[key])
        if key in second:
            out[key]['followup']=second[key]
            out[key]['followupPage']=8 if key=='H076' else raw['page']
    with (folder/'observations.json').open('x') as stream:
        json.dump(out, stream,ensure_ascii=False,indent=2)
        stream.write('\n')


def win(values, direction):
    if direction not in ('higher','lower'):
        raise ValueError('Unknown metric direction')
    x,y=values
    return ((x>y)-(x<y)) * (1 if direction=='higher' else -1)


def agreement(reference, direction, reading):
    if 'unresolved' in reading:
        return 'unresolved'
    if reference == reading['values'] and direction == reading['direction']:
        return 'exact'
    if win(reference,direction)==win(reading['values'], reading['direction']):
        return 'sameWinner'
    return 'differentWinner'


def summarize(items):
    counts=Counter(items)
    n=sum(counts.values())
    resolved=n-counts['unresolved']
    return dict(targets=n,resolved=resolved,exact=counts['exact'],winner=counts['exact']+counts['sameWinner'],
                unresolved=counts['unresolved'],differentWinner=counts['differentWinner'])


def undo_backbone_split(raw, patch, sample):
    """Reconstruct the original base-only rows for the untouched lookup sample."""
    source = patch['source']
    if source in {e['source'] for e in sample}:
        raise ValueError('Backbone split overlaps the holdout')
    names = patch['backbones']
    selected = [r for r in json.loads(raw) if r['source']==source and r['table']==patch['table']]
    if len(selected)!=patch['blocks'] or not selected or len(selected)%len(names):
        raise ValueError('Unexpected backbone count')
    old = []
    for i in range(0,len(selected),len(names)):
        group = selected[i:i+len(names)]
        if [b['backbone'] for b in group]!=names:
            raise ValueError('Unexpected backbone order')
        base = []
        for b in group:
            if {**b,'rows':[],'backbone':''}!={**group[0],'rows':[],'backbone':''}:
                raise ValueError('Backbone split mixes conditions')
            base.append([b['backbone'],dict(b['rows'])[b['backbone']]])
        old.append({**group[0],'backbone':'','rows':sorted(base),'sourceVersionBasis':patch['previousBasis']})
    def sequence(rows):
        return json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode()[1:-1]
    portion = sequence(selected)
    if raw.count(portion)!=1:
        raise ValueError('Ambiguous backbone split')
    return raw.replace(portion,sequence(old),1)


def undo_preprocessing(raw, patch, sample):
    """Only restore the four recorded labels, leaving every score and ID intact."""
    if patch['source'] in {s['source'] for s in sample}:
        raise ValueError('Preprocessing correction overlaps the holdout')
    rules = patch['rules']
    counts = Counter()
    def encode(row):
        return json.dumps(row,ensure_ascii=False,separators=(',',':')).encode()
    for row in json.loads(raw):
        if row['source']!=patch['source'] or row['table']!=patch['table']:
            continue
        key = row['reported']
        if key not in rules or row['preprocessing']!=rules[key]['corrected']:
            raise ValueError('Unexpected preprocessing condition')
        current = encode(row)
        if raw.count(current)!=1:
            raise ValueError('Ambiguous preprocessing correction')
        raw = raw.replace(current,encode({**row,'preprocessing':rules[key]['previous']}),1)
        counts[key] += 1
    if counts!={k:v['count'] for k,v in rules.items()}:
        raise ValueError('Unexpected preprocessing count')
    return raw


def undo_inference_flags(raw, patch):
    """Reconstruct only the changed metadata arrays, preserving JS number formatting."""
    replacements = {}
    for edit in patch['changes']:
        previous, current = edit['previous'], edit['current']
        added = set(current) - set(previous)
        if (not added or not added <= {'protocol', 'evalProtocol'} or
                [field for field in current if field not in added] != previous):
            raise ValueError('Invalid inference flag edit')
        for index in edit['indices']:
            if index in replacements:
                raise ValueError('Duplicate inference flag edit')
            replacements[index] = (current, previous)
    positions = iter(range(len(json.loads(raw))))

    def restore(match):
        edit = replacements.pop(next(positions), None)
        if edit is None:
            return match[0]
        if json.loads(match[1]) != edit[0]:
            raise ValueError('Unexpected inference flags')
        return b'"inferredFields":' + json.dumps(edit[1], separators=(',', ':')).encode()

    result = re.sub(rb'"inferredFields":(\[[^]]*\])', restore, raw)
    if replacements or next(positions, None) is not None:
        raise ValueError('Unexpected inference flag scope')
    return result


def before_chart_repair(raw, folder):
    """Reconstruct the snapshot preceding the edition review and chart repair."""
    from www_editions import before_editions
    raw = before_editions(raw, folder.parent)
    path = folder.parent/'random-screen/repair.json'
    if not path.is_file():
        return raw
    patch = load(path)
    if hashlib.sha256(raw).hexdigest() != patch['blocksSha256']:
        return raw
    rows = [b for b in json.loads(raw) if b['source']==patch['source']]
    if len(rows)!=2 or any(b['table']!='Figure 1' or len(b['rows'])!=8 for b in rows):
        raise ValueError('Unexpected post-draw correction')
    segment = json.dumps(rows,ensure_ascii=False,separators=(',',':')).encode()[1:-1]
    if raw.count(segment)!=1:
        raise ValueError('Ambiguous post-draw correction')
    old = raw.replace(segment + b',',b'',1) if segment+b',' in raw else raw.replace(b','+segment,b'',1)
    if hashlib.sha256(old).hexdigest()!=patch['priorBlocksSha256']:
        raise ValueError('Unrelated evidence changed during chart correction')
    return old


def frozen_blocks(raw, folder, packet):
    """Reverse metadata flags and out-of-sample edits, verifying every snapshot."""
    raw=before_chart_repair(raw,folder)
    digest=hashlib.sha256(raw).hexdigest()
    if digest!=packet['blocksSha256'] and (folder/'correction.json').exists():
        change=load(folder/'correction.json')
        patch=change.get('dimensionPatch')
        split=change.get('backboneSplit')
        conditions=change.get('preprocessingPatch')
        flags=change.get('inferencePatch')
        if flags and digest==flags['sha256']:
            raw=undo_inference_flags(raw,flags)
            digest=hashlib.sha256(raw).hexdigest()
            if digest!=conditions['sha256']:
                raise ValueError('Unexpected snapshot after undoing inference flags')
        if conditions and digest==conditions['sha256']:
            raw=undo_preprocessing(raw,conditions,packet['sample'])
            digest=hashlib.sha256(raw).hexdigest()
            if digest!=split['sha256']:
                raise ValueError('Unexpected snapshot after undoing protocol corrections')
        if split and digest==split['sha256']:
            raw=undo_backbone_split(raw,split,packet['sample'])
            digest=hashlib.sha256(raw).hexdigest()
            if digest!=patch['sha256']:
                raise ValueError('Unexpected snapshot after undoing the backbone split')
        if patch and digest==patch['sha256']:
            rules=patch['restoreReportedLabels']
            if set(rules) & {e['source'] for e in packet['sample']}:
                raise ValueError('Dimension correction overlaps the holdout')
            counts=Counter()
            def encode(row):
                return json.dumps(row,ensure_ascii=False,separators=(',',':')).encode()
            for row in json.loads(raw):
                source=row['source']
                if source not in rules or row['table'] not in rules[source]['tables']:
                    continue
                field=rules[source]['condition']
                if field not in ('trainingCondition','backbone') or not row[field]:
                    raise ValueError('Unexpected dimension edit')
                current=encode(row)
                if raw.count(current)!=1:
                    raise ValueError('Ambiguous dimension correction')
                raw=raw.replace(current,encode({**row,'dataset':row['reported'],field:''}),1)
                counts[source]+=1
            digest=hashlib.sha256(raw).hexdigest()
            if digest!=change['correctedSha256'] or counts!={k:v['blocks'] for k,v in rules.items()}:
                raise ValueError('Unexpected snapshot after reversing dimension edits')
        if digest==change['correctedSha256']:
            before,after=(change[k].encode() for k in ('before','after'))
            new=json.loads(after)
            if (new['source'] in {e['source'] for e in packet['sample']}
                    or new['source']!=json.loads(before)['source'] or raw.count(after)!=1):
                raise ValueError('Correction overlaps the holdout or is ambiguous')
            raw=raw.replace(after,before,1)
    if hashlib.sha256(raw).hexdigest()!=packet['blocksSha256']:
        raise ValueError('Holdout requires the frozen pre-review evidence, do not rescore on a different snapshot')
    return json.loads(raw)


def evaluate(blockfile, folder):
    packet=load(folder/'sample.json')
    observations=load(folder/'observations.json')
    hints=load(folder/'locators.json')
    blocks=frozen_blocks(blockfile.read_bytes(),folder,packet)
    details={}
    works=set()
    for t in packet['sample']:
        key=t['key']
        r=observations[key]
        block=blocks[r['blockIndex']]
        if (r['prompt']['methods']!=t['printed'] or r['prompt']['table']!=t['table']
                or t['cohort'] not in ('arxiv','sigir-preprint')
                or t['domain'] not in ('Recommendation','Search')
                or not re.fullmatch(r'https://arxiv.org/pdf/\d{4}\.\d+v\d+',t['pdf'])):
            raise ValueError('Different target or edition '+key)
        if (key in details or t['work'] in works or block['source']!=t['source'] or block['domain']!=t['domain']
                or block['table']!=t['table'] or len(set(t['methods']))!=2 or not re.fullmatch('[a-f0-9]{64}',r['sha256'])):
            raise ValueError('Invalid source or sampling unit '+key)
        if t['cohort']=='arxiv' and block['url']!=t['pdf']+'#page='+str(t['page']):
            raise ValueError('Wrong arXiv edition '+key)
        works.add(t['work'])
        values=[dict(block['rows'])[m] for m in t['methods']]
        initial=agreement(values,block['direction'],r['first'])
        outcome=dict(cohort=t['cohort'],domain=t['domain'],first=initial,expected=values,
                     direction=block['direction'],dataset=block['dataset'],metric=block['metric'])
        if 'followup' in r:
            outcome['followup']=agreement(values,block['direction'],r['followup'])
        if (key in hints)!=(initial!='exact') or (key in hints and 'followup' not in outcome):
            raise ValueError('Recheck all and only discrepancies with added panel locators: '+key)
        outcome['withLocator']=outcome.get('followup',initial) if key in hints else initial
        details[key]=outcome
    if set(observations)!=set(details) or set(hints)-set(details):
        raise ValueError('Unlinked observation')
    report={'details':details}
    for group in ('arxiv','sigir-preprint'):
        target=[row for row in details.values() if row['cohort']==group]
        report[group]={stage:summarize(row[stage] for row in target) for stage in ('first','withLocator')}
        report[group]['repeatExact']=summarize(row['followup'] for row in target
                                                if 'followup' in row and row['first']=='exact')
        report[group]['byDomain']={d:summarize(row['first'] for row in target if row['domain']==d)
                                   for d in ('Search','Recommendation')}
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('blocks',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--freeze',type=Path)
    parser.add_argument('--data',type=Path)
    args=parser.parse_args()
    if args.freeze:
        freeze(args.freeze,args.data,args.folder)
    report=evaluate(args.blocks,args.folder)
    args.output.write_text(json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
