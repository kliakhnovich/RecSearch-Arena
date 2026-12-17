"""Count pairs for which different papers report wins in both directions."""
from collections import defaultdict
import json
from pathlib import Path

groups = defaultdict(lambda: defaultdict(list))
path = Path(__file__).resolve().parents[1] / 'data/comparisons.jsonl'
with path.open('rb') as stream:
    for row in map(json.loads, stream):
        groups[row['domain']][row['left_id'], row['right_id']].append(row['left_point'])
for domain, pairs in sorted(groups.items()):
    eligible = [v for v in pairs.values() if len(v) >= 5]
    print(domain, sum(min(v) < .5 < max(v) for v in eligible), 'conflicting pairs among', len(eligible))
