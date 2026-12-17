"""Check physical locations in three repaired sources using local versioned PDFs.

A decimal on the page is necessary for these text tables. A hit does not
establish which row, column or protocol the decimal describes.
"""
import argparse
from collections import Counter
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess


# Physical PDF pages, target tables or sections, expected number of graph scores.
TARGETS = {
    '2602.18249v2': ('61b2b070b05a31d2d8acb580fb855f262ff9fbf85623a3d3a6554c0875282f2b',
                     {(9, 'Table 5'): 102}),
    '2602.03422v2': ('e81d0fa27ff5fc5b5d12ad77d5511e3e41858a16ada3a1e92131f7a516642d66',
                     {(6, 'Table 1'): 243, (15, 'Table 7'): 81}),
    '2605.29630v1': ('24444f450341f904dcd38010a26b7945f11c10825861cdd82967ba3c60c7e242',
                     {(26, '§A.14.4'): 2, (28, '§A.14.5'): 1}),
}


@lru_cache(maxsize=5)
def numbers(pdf, page):
    text = subprocess.check_output(['pdftotext', '-layout', '-f', str(page), '-l', str(page),
                                    str(pdf), '-']).decode('utf-8')
    return {Decimal(v.replace('−', '-')) for v in re.findall(r'(?<!\d)[−-]?(?:\d*\.\d+|\d+)', text)}


def verify(data, folder):
    counts, expected = Counter(), Counter()
    for version, (digest, panels) in TARGETS.items():
        pdf = folder / (version + '.pdf')
        if sha256(pdf.read_bytes()).hexdigest() != digest:
            raise ValueError(f'Unexpected edition for {version}')
        for (page, table), n in panels.items():
            expected[version, page, table] = n
    with (data / 'experiments.jsonl').open() as stream:
        index = {e['experiment_id']: e for e in map(json.loads, stream)
                 if e['source_url'].split('#')[0].split('/')[-1] in TARGETS}
    with (data / 'results.jsonl').open() as stream:
        for r in map(json.loads, stream):
            e = index.get(r['experiment_id'])
            if not e:
                continue
            url = r['score_url'] or e['source_url']
            table = r['score_table'] or e['source_table']
            base, page = url.split('#page=')
            version = base.split('/')[-1]
            key = version, int(page), table
            if key not in expected and not r['score_url']:
                continue  # Another table in a target work.
            if (key not in expected or base != e['source_url'].split('#')[0]
                    or (not r['score_url'] and e['pdf_page'] != int(page))
                    or Decimal(str(r['value'])) not in numbers(folder / (version + '.pdf'), int(page))):
                raise ValueError(f"Check score {r['experiment_id']} {r['model_id']} on {url}")
            counts[key] += 1
    if counts != expected:
        raise ValueError(f'Unexpected location counts {counts}')
    return sum(counts.values())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path)
    parser.add_argument('--pdf-dir', type=Path, required=True)
    args = parser.parse_args()
    print(verify(args.data, args.pdf_dir), 'scores located on the specified pages')
