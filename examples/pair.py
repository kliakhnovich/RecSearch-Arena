"""Compare block and publication votes for one pair in each domain."""
from collections import Counter
import json
from pathlib import Path

data = Path(__file__).resolve().parents[1] / 'data'
pairs = {'Search': ('BM25', 'Contriever'), 'Recommendation': ('LightGCN', 'SASRec')}
names = {r['model_id']: r['name'] for r in map(json.loads, (data / 'models.jsonl').read_bytes().splitlines())}
counts = {domain: (Counter(), Counter()) for domain in pairs}
with (data / 'comparisons.jsonl').open('rb') as rows:
    for r in map(json.loads, rows):
        domain = r['domain']
        a, b = names[r['left_id']], names[r['right_id']]
        if domain not in pairs or {a, b} != set(pairs[domain]):
            continue
        blocks, works = counts[domain]
        blocks.update({a: r['left_wins'], b: r['right_wins'], 'tie': r['ties']})
        works[a if r['left_wins'] > r['right_wins'] else
              b if r['left_wins'] < r['right_wins'] else 'mixed/tied'] += 1

for domain, (blocks, works) in counts.items():
    if not works:
        raise ValueError(f'Missing example for {domain}')
    print(domain, 'by block', dict(blocks))
    print(domain, 'by work', dict(works))
