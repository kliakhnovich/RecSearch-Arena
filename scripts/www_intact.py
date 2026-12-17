"""Prespecified draw for a source-first audit of complete printed panels."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import json
import re

SEED = 'www27-intact-panels-20261217'
TAKE = {'Recommendation': 4, 'Search': 4, 'negative': 2}


def digest(raw):
    return sha256(raw).hexdigest()


def priority(key, name):
    return digest(f'{SEED}|{key}|{name}'.encode())


def candidates(root):
    data = root/'data'
    from www_next_audit import DIRECTED
    # Prior local probes outside the release's audit lists (including the GLM pilot).
    extra = ('2601.02591', '2601.08360', '2601.18009', '2602.18929', '2604.23568',
             '2608.01315', '2601.09523', '2602.01239')
    used = set(DIRECTED) | {'arxiv:'+code for code in extra}
    for path in (root/'STUDY.md',root/'QUALITY.md',root/'reports/population.json'):
        used.update('arxiv:'+x for x in re.findall(r'(?<!\d)(26[01]\d\.\d{5})(?!\d)', path.read_text()))
    for path in sorted(data.rglob('*')):
        if (path.suffix not in {'.json', '.jsonl', '.csv', '.md', '.txt'}
                or path.relative_to(data).as_posix() in {
                    'next-audit/pins.json', 'blocks.json', 'works.jsonl', 'dates.jsonl',
                    'experiments.jsonl', 'results.jsonl', 'models.jsonl', 'comparisons.jsonl'}):
            continue
        text = path.read_text(encoding='utf-8')
        used.update('arxiv:'+x for x in re.findall(r'(?<!\d)(26[01]\d\.\d{5})(?!\d)', text))
        used.update('doi:'+x for x in re.findall(r'10\.\d{4,9}/[.\d]+', text))
    pins = json.loads((data/'next-audit/pins.json').read_bytes())
    groups = defaultdict(list)
    for work in map(json.loads,(data/'works.jsonl').read_bytes().splitlines()):
        key = work['work_id']
        versions = work['versions']
        if (key not in pins or key in used or len(work['domains']) > 1
                or any(v['id'] in used or v['pending'] or v['partial'] for v in versions)):
            continue
        source, = [v for v in versions if v['id']==key]
        if source['status']=='no_eligible_results' and not work['domains']:
            group = 'negative'
        elif source['status']=='extracted' and work['domains']:
            group, = work['domains']
        else:
            continue
        if not re.fullmatch(r'arxiv:26[01]\d\.\d{5}v[1-9]\d*', key+pins[key]):
            raise ValueError('Unpinned work '+key)
        groups[group].append(key)
    return groups, pins


def draw(root):
    groups, pins = candidates(root)
    picked, frames = [], {}
    for group, n in TAKE.items():
        ids = sorted(groups[group], key=lambda x: priority('draw',x))
        if len(set(ids)) != len(ids) or len(ids) < n:
            raise ValueError('Insufficient unique works')
        frames[group] = dict(count=len(ids), sha256=digest('\n'.join(ids).encode()))
        picked.extend(dict(work=key, domain=group, pdf='https://arxiv.org/pdf/'+key[6:]+pins[key])
                      for key in ids[:n])
    picked.sort(key=lambda t: priority('mask',t['work']))
    return dict(seed=SEED, blocksSha256=digest((root/'data/blocks.json').read_bytes()),
                frame=frames, targets=[dict(key=f'G{i:02}', **row) for i,row in enumerate(picked,1)])


if __name__ == '__main__':
    import sys
    print(json.dumps(draw(Path(sys.argv[1])),indent=2))
