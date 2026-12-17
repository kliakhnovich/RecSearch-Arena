"""Read fixed decimal addresses without access to the graph, then audit four-score checks."""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

VERSION = re.compile(r'https://arxiv\.org/pdf/(\d{4}\.\d+v[1-9]\d*)#page=([1-9]\d*)')
TOKEN = re.compile(r'(?<![.\w])(?:\d+\.\d+|\.\d+)(?![.\d])')


def positions(plan):
    """Enforce a one-to-one mapping between source tokens and graph locations."""
    seen, graph, pages = set(), set(), {}
    for p in plan:
        url = p['pdf']
        if not VERSION.fullmatch(url) or not re.fullmatch('[a-f0-9]{64}', p['sha256']):
            raise ValueError('Missing PDF edition or digest')
        if pages.setdefault(url.split('#')[0], p['sha256']) != p['sha256']:
            raise ValueError('Inconsistent edition')
        if not p['rows'] or not p['headers'] or min(p['headers']) < 1:
            raise ValueError('Missing headers or coordinates')
        if url == p['url']:
            if p['table'] != p['pdfTable'] or p['work'] != 'arxiv:'+url.split('/')[-1].split('v')[0]:
                raise ValueError('Wrong source identity')
        elif not (p['work'].startswith('doi:10.1145/') and
                  p['url'].split('#')[0] == 'https://dl.acm.org/doi/pdf/'+p['work'][4:]):
            raise ValueError('Only a linked conference paper can use a counterpart')
        for dataset, axis, setting, method, cells in p['rows']:
            if not cells or bool(axis) != bool(setting):
                raise ValueError('Missing cells or setting')
            for metric, (line, col) in cells.items():
                key = (p['work'], p['url'], p['table'], dataset, axis, setting, method, metric)
                address = f'{line}:{col}'
                if (key in graph or (url, address) in seen or min(line, col) < 1
                        or not re.fullmatch(r'(?:HR|Recall|NDCG)@[1-9]\d*', metric)):
                    raise ValueError('Invalid or reused source address')
                graph.add(key)
                seen.add((url, address))
                yield key, p, address


def extract(plan, pdfs):
    """Run with only a directory of versioned PDFs and the coordinate plan."""
    result, pages = {}, {}
    for _, panel, address in positions(plan):
        url = panel['pdf']
        if url not in pages:
            version, page = VERSION.fullmatch(url).groups()
            path = pdfs / (version + '.pdf')
            if sha256(path.read_bytes()).hexdigest() != panel['sha256']:
                raise ValueError('Unexpected PDF digest '+url)
            text = subprocess.check_output(['pdftotext', '-layout', '-f', page, '-l', page,
                                            str(path), '-']).decode('utf-8')
            pages[url] = [TOKEN.findall(s) for s in text.split('\n')]
            result[url] = {}
        line, col = map(int, address.split(':'))
        if max(panel['headers']) > len(pages[url]) or line > len(pages[url]) or col > len(pages[url][line-1]):
            raise ValueError(f'Address outside page {url} {address}')
        result[url][address] = pages[url][line-1][col-1]
    return result


def compare(warnings, plan, observations, *, prefix_only=False):
    """Attach a printed pair or quartet in the same order as the screen, with explicit missingness."""
    cells = {}
    pending = {(u, a) for u, values in observations.items() for a in values}
    for key, p, address in positions(plan):
        pdf = p['pdf']
        if (pdf, address) not in pending or not TOKEN.fullmatch(observations[pdf][address]):
            raise ValueError('Missing or invalid observation')
        pending.remove((pdf, address))
        cells[key] = (pdf, p['pdfTable'], address, observations[pdf][address])
    if pending:
        raise ValueError('Extra source observations')
    used, totals, tables, works = set(), defaultdict(Counter), defaultdict(set), defaultdict(set)
    for r in warnings:
        loc = r['work'], r['url'], r['table']
        prefix = (*loc, r['reported'], r['panelAxis'], r['panelValue'], r['model'])
        metrics = r['metrics'] if prefix_only else [
            f'{m}@{k}' for m in (r['metric'], 'NDCG') for k in r['cutoffs']]
        keys = [(*prefix, metric) for metric in metrics]
        if len(keys) != (2 if prefix_only else 4) or len(set(keys)) != len(keys):
            raise ValueError('Need distinct metric coordinates')
        group = 'unresolved'
        if any(k in cells for k in keys):
            if not all(k in cells for k in keys) or len({cells[k][:2] for k in keys}) != 1:
                raise ValueError('Partial or mixed source panel')
            pdf, table = cells[keys[0]][:2]
            group = 'cited' if pdf == r['url'] else 'counterpart'
            readings = [cells[k][3] for k in keys]
            matches = [Decimal(a) == Decimal(b) for a,b in zip(readings,r['scores'],strict=True)]
            totals[group]['matchingChecks'] += int(all(matches))
            totals[group]['distinctCells'] += len(set(keys)-used)
            used.update(keys)
            r['reading'] = dict(basis=group, pdf=pdf, table=table, scores=readings,
                                addresses=[cells[k][2] for k in keys], agrees=matches)
        else:
            r['reading'] = dict(basis=group)
        works[group].add(r['work'])
        tables[group].add(loc)
        totals[group]['checks'] += 1
    if len(used) != len(cells):
        raise ValueError('Unused PDF addresses')
    return {g:dict(checks=totals[g]['checks'], works=len(works[g]), tables=len(tables[g]),
                   matchingChecks=totals[g]['matchingChecks'], distinctCells=totals[g]['distinctCells'])
            for g in ('cited', 'counterpart', 'unresolved')}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plan', type=Path)
    parser.add_argument('pdfs', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    readings = extract(json.loads(args.plan.read_bytes()), args.pdfs)
    if args.output:
        args.output.write_text(json.dumps(readings, indent=2, sort_keys=True)+'\n')
    elif json.loads(args.plan.with_name('observations.json').read_bytes()) != readings:
        raise ValueError('Printed observations differ')
    print(f'{len(readings)} pages, {sum(map(len,readings.values()))} decimal tokens')
