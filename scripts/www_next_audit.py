"""Reproduce the whole-work draw without reading PDFs or reader responses."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from www_retrieval import before_domains

SEED = 'www27-whole-work-20261215-a'
ROOT = Path(__file__).resolve().parents[1]
COHORTS = {('RecSys',2025),('RecSys',2026),('SIGIR',2026),('WSDM',2026),('arXiv',2026)}
# Exclude work used to develop overlap detection and to investigate RQ1.
DIRECTED = {'arxiv:2601.16556','arxiv:2607.23762','arxiv:2602.08530','arxiv:2607.25329',
            'arxiv:2601.12301','arxiv:2601.10933','doi:10.1145/3773078.3831770','doi:10.1145/3805712.3809730'}


def order(stage, work):
    return sha256(f'{SEED}|{stage}|{work}'.encode()).hexdigest()


def read_rows(path):
    return map(json.loads,path.read_bytes().splitlines())


def sampling_frame(data):
    """Undo the CLIR domain change and chart addition, then verify the exact draw."""
    raw = before_domains((data/'works.jsonl').read_bytes(),data)
    repair = data/'random-screen/repair.json'
    if not repair.is_file():
        return raw
    change = json.loads(repair.read_bytes())
    old = change['previousWork']
    if not (old['work_id'] == change['source'] and old['domains'] == [] and
            len(old['versions']) == 1 and old['versions'][0]['status'] == 'no_eligible_results'
            and old['versions'][0]['library_id'] is None):
        raise ValueError('Unexpected original work')
    version = dict(old['versions'][0], status='extracted')
    current = dict(old, domains=['Search'], versions=[version])
    def line(w):
        return json.dumps(w, ensure_ascii=False, separators=(',', ':')).encode()+b'\n'
    if raw.count(line(current)) != 1:
        raise ValueError('Cannot identify the corrected work')
    prior = raw.replace(line(current),line(old),1)
    if sha256(prior).hexdigest() != change['priorWorksSha256']:
        raise ValueError('Other work records differ from the frozen draw')
    return prior


def candidates(data):
    excluded = set(DIRECTED)
    for folder in ('holdout','quality'):
        for item in json.loads((data/folder/'sample.json').read_bytes())['sample']:
            excluded.update(k for k in (item['source'],item.get('work')) if k)
    seen = set()
    for w in map(json.loads, sampling_frame(data).splitlines()):
        work=w['work_id']
        if work in seen:
            raise ValueError('Duplicate work '+work)
        seen.add(work)
        if work in excluded or any(v['id'] in excluded or v['pending'] or v['partial'] for v in w['versions']):
            continue
        primary=[v for v in w['versions'] if v['id']==work]
        if len(primary)!=1:
            continue
        v=primary[0]
        if (v['venue'],v['year']) not in COHORTS or v['status'] not in ('extracted','no_eligible_results'):
            continue
        if v['venue']=='arXiv' or work.startswith('doi:'):
            yield v


def version_pins(rows, manifest):
    """Keep only the edition numbers needed by the full arXiv sampling frame."""
    wanted = {v['id'] for v in rows if v['venue']=='arXiv'}
    pins = {}
    for r in read_rows(manifest):
        key = 'arxiv:'+r['arxivId']
        if key in wanted:
            if key in pins:
                raise ValueError('Repeated version pin '+key)
            pins[key] = r['version']
    if pins.keys() != wanted:
        raise ValueError('Incomplete arXiv version coverage')
    return pins


def sample(data):
    rows = list(candidates(data))
    path = data/'next-audit/pins.json'
    if path.exists():
        versions = json.loads(path.read_bytes())
        if versions.keys() != {v['id'] for v in rows if v['venue']=='arXiv'}:
            raise ValueError('Version pins differ from the arXiv sampling frame')
    else:
        raise ValueError('Missing packaged version pins')
    groups = defaultdict(list)
    for v in rows:
        work = v['id']
        if v['venue']=='arXiv':
            url='https://arxiv.org/pdf/'+work[6:]+versions[work]
            if not re.fullmatch(r'https://arxiv.org/pdf/\d{4}\.\d+v[1-9]\d*',url):
                raise ValueError(url)
        else:
            url='https://doi.org/'+work[4:]
        label=f"{v['venue']} {v['year']} {v['status']}"
        groups[label].append(dict(work=work, title=v['title'], url=url, stratum=label))
    if len(groups)!=2*len(COHORTS) or min(map(len,groups.values()))<5:
        raise ValueError('Insufficient eligible works in a stratum')
    targets=[x for group in groups.values() for x in sorted(group,key=lambda x:order('sample',x['work']))[:5]]
    targets.sort(key=lambda x:order('order',x['work']))
    if len(set(t['url'] for t in targets))!=len(targets):
        raise ValueError('Duplicate target')
    for i,t in enumerate(targets,1):
        t['key']=f'W{i:03}'
    return dict(seed=SEED,worksSha256=sha256(sampling_frame(data)).hexdigest(),
                population={k:len(groups[k]) for k in sorted(groups)}, targets=targets)


def blind(packet):
    return [{k:t[k] for k in ('key','title','url')} for t in packet['targets']]


def verify_draw(data):
    packet = sample(data)
    for name, result in [('coordinator',packet),('reader',blind(packet))]:
        if result != json.loads((data/'next-audit'/f'{name}.json').read_bytes()):
            raise ValueError('Whole-work draw differs from frozen '+name+' packet')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('data',type=Path)
    p.add_argument('destination',type=Path)
    args=p.parse_args()
    packet=sample(args.data)
    args.destination.mkdir(parents=True,exist_ok=False)
    for name,payload in [('coordinator',packet),('reader',blind(packet))]:
        (args.destination/(name+'.json')).write_text(json.dumps(payload,ensure_ascii=False,indent=2)+'\n')
    print(packet['population'])
