"""Replay a targeted, score-visible check of SASRec on MovieLens-1M."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

from shortlist import ROOT, sample, targeted_checks


def verify_pdf(row, directory):
    path = directory / (row['ref'] + '.pdf')
    if hashlib.sha256(path.read_bytes()).hexdigest() != row['sha256']:
        raise ValueError(f'Unexpected edition or changed bytes for {path.name}')
    text = subprocess.check_output(['pdftotext', '-layout', str(path), '-']).decode()
    pages = [page.splitlines() for page in text.split('\f')]
    page = pages[row['page'] - 1]
    if not any(re.search(rf"Table {row['table']}\b", line) for line in page):
        raise ValueError(f'Table caption missing for {path.name}')
    for index, anchor in row['anchors']:
        if anchor not in ' '.join(page[index - 1].split()):
            raise ValueError(f'Check layout of {path.name}, line {index}')
    tokens = re.findall(r'(?<!\d)\d*\.\d+', page[row['line'] - 1])
    if tokens[row['decimal'] - 1] != row['printed']:
        raise ValueError(f'Score mismatch for {path.name}')
    if row['poolEvidence']:
        p, line, anchor = row['poolEvidence']
        if anchor not in ' '.join(pages[p - 1][line - 1].split()):
            raise ValueError(f'Candidate pool anchor missing for {path.name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf-dir', type=Path, help='Optionally check the versioned PDFs with Poppler')
    args = parser.parse_args()
    checks = json.loads(Path(__file__).with_suffix('.json').read_bytes())
    _, _, evidence = sample(ROOT, 'MovieLens-1M', False)
    remaining = {row['experiment'] for row in checks} - targeted_checks(evidence).keys()
    if remaining:
        raise ValueError(f"Unmatched experiments {sorted(remaining)}")
    for row in checks:
        url = f"https://arxiv.org/pdf/{row['ref']}#page={row['page']}"
        if args.pdf_dir:
            verify_pdf(row, args.pdf_dir)
        print(url, row['printed'], 'inferred' if not row['poolEvidence'] else 'stated', row['note'])


if __name__ == '__main__':
    main()
