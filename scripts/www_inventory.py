"""Reconcile the blind whole-work inventories with extracted panels and ranked blocks."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from www_checks import agreement, load

ROOT = Path(__file__).resolve().parents[1]
# A's first named example in each adjudicated panel, falling back to B when A abstained.
# Addresses are aligned by printed headers, not by nearest score. Offsets are zero-based.
ANCHORS = {
    'W004': {'Table 2': (0, 4)},
    'W005': {'Table 2': (0, 1), 'Table 3': (0, 1)},
    'W006': {'Table 2': (0, 10)},
    'W013': {'Table 2': (0, 1), 'Table 4': (0, 1), 'Figure 6': (9, 10)},
    'W026': {'Table 2': (2, 5)},
    'W027': {'Table 1': (0, 1)},
    'W034': {'Table 2': (0, 7)},
    'W039': {'Table 1': (0, 1), 'Table 3': (0, 1)},
    'W042': {'Table 2': (0, 1)},
    'W046': {'Table 2': (0, 1)},
    'W047': {'Table 3': (0, 1), 'Table 4': (0, 1)},
    'W050': {'Table 1': (0, 5)},
}
EXCLUSIONS = {
    ('W004','Table 3'): 'Aggregate feedback ablation excluded by the extractor.',
    ('W006','Table 8'): 'LLM backend comparison excluded as a component experiment.',
    ('W006','Table 9'): 'Backbone variants and repeated base rows excluded by the extractor.',
    ('W013','Table 6'): 'ESConv scores repeated from Table 2 with significance statistics.',
}


def contains(label, panel):
    return bool(re.search(r'\b'+re.escape(panel)+r'\b',label))


def cohort(source):
    return {'arxiv':'pinned', 'repository-copy':'repository', 'linked-preprint':'alternate',
            'web-text':'textOnly'}[source['edition']]


def assess(folder,blocks):
    targets={t['key']:t for t in load(folder/'coordinator.json')['targets']}
    reads, inventory=load(folder/'readings.json'),load(folder/'inventory.json')
    if set(reads)!=set(inventory) or not set(reads)<=set(targets):
        raise ValueError('Unlinked reading or source')
    totals={k:Counter() for k in ('pinned','repository','alternate','textOnly')}
    decisions={}
    for k,r in sorted(reads.items()):
        source,raw=r['source'],inventory[k]
        group=cohort(source)
        target=targets[k]
        if (source['key']!=k or raw['work']!=target['work'] or
            (group=='pinned' and source['url']!=target['url']) or
            (group=='repository' and not source['doiPrinted']) or
            (group!='textOnly' and not re.fullmatch('[a-f0-9]{64}',source['sha256']))):
            raise ValueError('Invalid source '+k)
        labels=r['decision']['panels']
        if set(labels)!=set(raw['anchors']) or len(labels)!=len(set(labels)):
            raise ValueError('Decisions and anchors differ '+k)
        first,second=(r[reader]['eligible'] for reader in ('A','B'))
        for reader in ('A','B'):
            if r[reader]['key']!=k:
                raise ValueError('Misassigned reader '+k)
        c=totals[group]
        c['works']+=1
        c['readerWorkAgreement']+=int(bool(first)==bool(second))
        c['readerPanelAgreement']+=int({i['id'] for i in first}=={i['id'] for i in second})
        c['positive']+=int(bool(labels))
        c['negativeRecords']+=int(raw['status']=='no_eligible_results')
        c['missedPositiveWorks']+=int(bool(labels) and raw['status']=='no_eligible_results')
        ranked={b['table'] for b in blocks if b['source']==raw['work']}
        findings={}
        for panel in labels:
            a=raw['anchors'][panel]
            c['panels']+=1
            if 'excluded' in a:
                findings[panel]='excluded'
                c['excluded']+=1
                continue
            observed=next(x for x in first+second if x['id']==panel)
            state=agreement([observed['x'],observed['y']],observed['direction'],a)
            findings[panel]=state
            c['extracted']+=1
            c['exactExamples']+=int(state=='exact')
            c['ranked']+=int(any(contains(label,panel) for label in ranked))
        decisions[k]=findings
    return dict(sample=len(targets),read=len(reads),unavailable=sorted(set(targets)-set(reads)),
                byEdition=totals,panels=decisions,
                readingsSha256=hashlib.sha256((folder/'readings.json').read_bytes()).hexdigest())


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('blocks',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    def write(path,obj):
        path.write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False,sort_keys=True)+'\n')
    report=assess(args.folder,load(args.blocks))
    write(args.output,report)
    print(json.dumps(report['byEdition']))
