"""Measure sensitivity to the reported method label without introducing any new edges."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import unicodedata

from www_matched import matched
from validate_rankings import block_pairs

MODES = ('all', 'cited', 'literal')
SPACE = re.compile(r'[ \t\r\n\f\v]+')
CITE = re.compile(r' *\[[0-9]+(?: *, *[0-9]+)*\]$')


def normalize(text):
    """Match the Pairwise filter. Keep punctuation, flags, sizes and version numbers."""
    return SPACE.sub(' ', unicodedata.normalize('NFC',text or '')).strip(' ').lower()


def classify(name, label):
    n, t = normalize(name), normalize(label)
    if not t:
        return 'missing'
    if t == n:
        return 'literal'
    if n and CITE.sub('', t) == n:
        return 'citation'
    return 'other'


def project(data):
    """Use the frozen work and block identities. Reject misaligned observations."""
    def read(table):
        with (data/(table+'.jsonl')).open('rb') as stream:
            yield from map(json.loads,stream)
    names = {m['model_id']:m['name'] for m in read('models')}
    rows = {}
    for r in read('results'):
        key = r['experiment_id'], names[r['model_id']]
        if key in rows:
            raise ValueError('Duplicate result')
        rows[key] = r['value'], r['label']
    blocks = json.loads((data/'blocks.json').read_bytes())
    for b,e in zip(blocks,read('experiments'),strict=True):
        if (b['work'], b['source'], b['domain'], b['metric'], b['dataset'], b['table']) != (
                e['publication_id'], e['source_id'], e['domain'], e['metric'], e['dataset'], e['source_table']):
            raise ValueError('Unexpected block order')
        b['labels'] = {}
        for n,v in b['rows']:
            key = e['experiment_id'], n
            if key not in rows or rows[key][0] != v:
                raise ValueError('Result does not match the block')
            b['labels'][n] = rows.pop(key)[1]
    if rows:
        raise ValueError('Unexpected extra result')
    return blocks


def restrict(blocks, mode):
    """Keep blocks even with no rows. A duplicate coordinate must stay ambiguous."""
    if mode not in MODES:
        raise ValueError(mode)
    for b in blocks:
        if mode == 'all':
            yield b
            continue
        def keep(n):
            kind = classify(n,b['labels'][n])
            return kind == 'literal' or (mode == 'cited' and kind == 'citation')
        yield dict(b,rows=[(n,v) for n,v in b['rows'] if keep(n)])


def count(blocks):
    """A tied block contributes zero net wins and a mixed paper can still support a pair."""
    margins = defaultdict(Counter)
    labels = Counter()
    retained = set()
    for b in blocks:
        if len(b['rows']) < 2:
            continue
        retained.add(b['work'])
        labels.update(classify(n,b['labels'][n]) for n,_ in b['rows'])
        for a,c,point in block_pairs(b):
            margins[a,c][b['work']] += int(2*point-1)
    votes = {}
    for pair,m in margins.items():
        w = sum(x>0 for x in m.values())
        l = sum(x<0 for x in m.values())
        votes[pair] = dict(works=len(m), left=w, right=l, tied=len(m)-w-l)
    return dict(works=len(retained), labels=dict(labels), scores=sum(labels.values())), votes


def direction(d):
    return (d['left']>d['right']) - (d['left']<d['right'])


def summarize(blocks, domain, minimum=5):
    """Recompute majority decisions, support and switch rates on each nested view."""
    result = {}
    for mode in MODES:
        view = list(restrict(blocks,mode))
        item, votes = count(view)
        supported = {k:v for k,v in votes.items() if v['works'] >= minimum}
        if mode == 'all':
            original = supported
        if not supported.keys() <= original.keys():
            raise ValueError('Support grew after restriction')
        changes = []
        for pair,after in sorted(supported.items()):
            before = original[pair]
            d,e = direction(before),direction(after)
            if d != e:
                changes.append(dict(models=pair,before=before,after=after,
                                    change='reversal' if d*e<0 else 'tie'))
        item.update(supported=len(supported), lost=len(original)-len(supported),
                    disputed=sum(min(v['left'],v['right'])>0 for v in supported.values()),
                    reversals=sum(x['change']=='reversal' for x in changes), changes=changes)
        if domain == 'Recommendation':
            study = matched(view)['all']
            item['matched'] = {k:study[k] for k in ('works','panels','datasetSwitch','cutoffSwitch',
                                                    'difference','work95') if k in study}
        result[mode] = item
    return result


def report(data):
    blocks = project(data)
    return {d:summarize([b for b in blocks if b['domain']==d],d)
            for d in ('Recommendation','Search')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    args.output.write_text(json.dumps(report(args.data),indent=2,ensure_ascii=False,allow_nan=False)+'\n')
