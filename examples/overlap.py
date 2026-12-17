"""Reproduce the short-panel example. Optionally compare to pinned PDF rows."""
import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import subprocess

METHODS = ['Caser', 'GRU4Rec', 'SASRec', 'BERT4Rec', 'HGN']
# Page, then 1-based layout lines in the order of the four conditions below.
SOURCES = [
    ('arxiv:2601.17438', '2601.17438v1', 8, [16, 19, 21, 24],
     '3c7d12f3794e01068c71f8709d3fb6d25cd6a883b25a578e35fec7fa73ce8f45'),
    ('doi:10.1145/3773078.3831770', '2603.00700v2', 4, [11, 14, 16, 19],
     '58e838e9d2382b890fb4ce29021bdbc226ac65b9ebb7672b8a8ab7261c9d5d55'),
]
CONDITIONS = [('Amazon 2014 ' + dataset, metric + '@10')
              for dataset in ('Beauty', 'Pet Supplies') for metric in ('Recall', 'NDCG')]


def read_panel(blocks, source):
    scores = []
    for dataset, metric in CONDITIONS:
        row, = [b for b in blocks if b['source'] == source and b['table'] == 'Table 2'
                and b['metric'] == metric and b['dataset'] == dataset]
        cells = dict(row['rows'])
        scores.append([cells[m] for m in METHODS])
    return scores


def check_page(folder, version, page, addresses, digest, expected):
    pdf = (folder / (version + '.pdf')).resolve()
    if sha256(pdf.read_bytes()).hexdigest() != digest:
        raise ValueError(f'Unexpected file for {version}')
    layout = subprocess.check_output(['pdftotext', '-layout', '-f', str(page), '-l',
                                      str(page), str(pdf), '-'], encoding='utf-8')
    lines = layout.split('\n')
    if not any(' '.join(t.split()[:5]) == ' '.join(METHODS) for t in lines[:min(addresses)-1]):
        raise ValueError(f'Recheck method headers for {version}')
    for (_, metric), line, values in zip(CONDITIONS, addresses, expected, strict=True):
        tokens = lines[line-1].split()
        if tokens[0] != metric or list(map(Decimal, tokens[1:6])) != values:
            raise ValueError(f'Recheck {version} page {page}, line {line}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf-dir', type=Path)
    folder = parser.parse_args().pdf_dir
    blocks = json.loads(Path('data/blocks.json').read_bytes(), parse_float=Decimal)
    left, right = [read_panel(blocks, r[0]) for r in SOURCES]
    if left != right:
        raise ValueError('The selected panels no longer agree')
    for source, version, page, addresses, digest in SOURCES:
        print(source, f'https://arxiv.org/pdf/{version}#page={page}')
        if folder:
            check_page(folder, version, page, addresses, digest, left)
    print('Dataset, metric,', ', '.join(METHODS))
    for (dataset, metric), row in zip(CONDITIONS, left, strict=True):
        print(dataset, metric, *row, sep=', ')
    print(len(METHODS) * len(CONDITIONS), 'equal scores. Run provenance is unresolved.')
