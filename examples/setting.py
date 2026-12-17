"""Reproduce the two SASRec contrasts in MusicRec Table VI on a fixed cutoff."""
import json
from pathlib import Path

data = Path(__file__).resolve().parents[1] / 'data'
source = 'arxiv:2606.00125'
names = ('E4SRec (SASRec)', 'MusicRec (SASRec)')


def rows(name):
    with (data / (name + '.jsonl')).open('rb') as stream:
        yield from map(json.loads, stream)


methods = {m['model_id']: m['name'] for m in rows('models') if m['name'] in names}
target = {e['experiment_id']: e for e in rows('experiments')
          if e['source_id'] == source and e['source_table'] == 'Table VI'
          and e['metric'] == 'Recall@5' and e['panel_axis'] == 'Backbone'}
scores = {e: {} for e in target}
for r in rows('results'):
    if r['experiment_id'] in target and r['model_id'] in methods:
        scores[r['experiment_id']][methods[r['model_id']]] = r['value']

# In this paper the two rows are ID alone and ID with audio, lyrics and metadata.
expected = {'LLaMA-2-13B': (0.030, 0.038), 'Qwen2.5-7B-Instruct': (0.033, 0.024)}
if len(target) != len(expected) or {e['panel_value'] for e in target.values()} != expected.keys():
    raise ValueError('Missing or duplicated table setting')
for eid, e in target.items():
    config = e['panel_value']
    a, b = [scores[eid][m] for m in names]
    if (a, b) != expected[config] or e['direction'] != 'higher' or e['pdf_page'] != 8:
        raise ValueError('MusicRec Table VI differs from the checked edition')
    print(eid, e['dataset'], config, f'ID {a:.3f}, enriched {b:.3f}, difference {b-a:+.3f}')
