"""Replay the two external NDCG checks from frozen readings, outside the graph."""
import argparse
from decimal import Decimal
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from random import Random
import re
from statistics import mean
import unicodedata


DRAWS = {'pdf': ('wave-switch-20261216|', 24), 'html': ('arena-html-20261217|', 30)}


def title(name):
    return 'title:' + ''.join(c for c in unicodedata.normalize('NFKC', name).casefold() if c.isalnum())


def ranked_ids(path, pinned):
    data = path.read_bytes()
    if sha256(data).hexdigest() != pinned:
        raise ValueError('Different graph snapshot for external comparison')
    result = set()
    for r in map(json.loads, data.splitlines()):
        if r['domains']:
            result.add(title(r['title']))
            for v in r['versions']:
                result.update((v['id'].lower(), title(v['title'])))
    return result


def identities(row):
    ref = row['ref']
    if not re.fullmatch(r'\d{4}\.\d{4,5}v[1-9]\d*', ref) or not re.fullmatch('[a-f0-9]{64}', row['sha256']):
        raise ValueError('Missing edition or digest')
    keys = {'arxiv:'+ref.split('v')[0], title(row['title']), 'sha:'+row['sha256']}
    if row.get('alternate'):
        keys.add(title(row['alternate']))
    if row.get('doi'):
        keys.add('doi:'+row['doi'].lower())
    return keys


def distinct(indices, size):
    return len(indices) == size and len(set(indices)) == size and all(type(i) is int and i >= 0 for i in indices)


def validate(kind, r):
    ref = r['ref']
    base = f'https://arxiv.org/{kind}/{ref}'
    if kind == 'html':
        if r['id'] != ref or not r['url'].startswith(base+'#') or not r['support']:
            raise ValueError('Incorrect HTML fragment')
    elif r['url'] != (base if 'exclude' in r else base+'#page='+str(r['page'])):
        raise ValueError('Incorrect physical page')
    if 'exclude' in r:
        if not r['exclude'] or 'values' in r or 'correction' in r:
            raise ValueError('Ambiguous exclusion')
        return
    n = len(r['methods'])
    if (not 2 <= n <= 6 or len(r['values']) != n or len(set(r['methods'])) != n or
            len(r['datasets']) != 2 or len(set(r['datasets'])) != 2 or not r['setting']):
        raise ValueError('Incomplete table labels')
    if kind == 'pdf':
        slots = [tuple(a) for line in r['addresses'] for a in line]
        if (len(r['addresses']) != n or any(len(line) != 4 for line in r['addresses'])
                or any(len(a) != 2 or any(type(i) is not int or i < 0 for i in a) for a in slots)
                or len(set(slots)) != n*4 or min(r['page'], r['fragment'], r['table']) < 1
                or not re.fullmatch('[a-f0-9]{64}', r['fragmentSha256'])):
            raise ValueError('Invalid PDF coordinates')
    else:
        metrics = [s.lower().replace(' ', '').replace('ndcg', 'n') for s in r['headings']]
        if (metrics != ['n@10', 'n@20']*2 or not distinct(r['columns'], 4)
                or not distinct(r['rows'], n) or min(r['rows']) <= r['header']
                or not re.fullmatch(r'H[\w.]+\.\d+', r['grid'])):
            raise ValueError('Invalid HTML coordinates or cutoff order')


def count(row):
    # A rectangle has four strict outcomes, one per dataset and cutoff combination.
    values = [[Decimal(v) for v in scores] for scores in row['values']]
    if any(len(s) != 4 or any(not x.is_finite() or not 0 <= x <= 100 for x in s) for s in values):
        raise ValueError('Invalid NDCG scores')
    strict = ties = d = k = 0
    for a, b in combinations(values, 2):
        delta = [x-y for x, y in zip(a, b)]
        if 0 in delta:
            ties += 1
            continue
        strict += 1
        d += sum(delta[i]*delta[i+2] < 0 for i in (0, 1))
        k += sum(delta[i]*delta[i+1] < 0 for i in (0, 2))
    return dict(ref=row['ref'], strict=strict, ties=ties, dataset=d, cutoff=k)


def estimate(rows):
    pairs = [count(r) for r in rows]
    valid = [p for p in pairs if p['strict']]
    if len(valid) < 2:
        raise ValueError('Insufficient works for a work bootstrap')
    d, k = [[50*p[axis]/p['strict'] for p in valid] for axis in ('dataset', 'cutoff')]
    gap = [x-y for x, y in zip(d, k)]
    rng = Random(20261216)
    n = len(gap)
    bootstrap = sorted(sum(rng.choices(gap, k=n))/n for _ in range(5000))
    leave = [(sum(gap)-v)/(n-1) for v in gap]
    return dict(works=n, strict=sum(p['strict'] for p in pairs), ties=sum(p['ties'] for p in pairs),
                datasetPct=round(mean(d), 4), cutoffPct=round(mean(k), 4), gapPoints=round(mean(gap), 4),
                interval=[round(bootstrap[i], 4) for i in (124, 4874)],
                leaveOneOut=[round(x, 4) for x in (min(leave), max(leave))],
                positive=sum(x > 0 for x in gap), negative=sum(x < 0 for x in gap))


def repeated(rows):
    # Same two literal dataset labels, method name, cutoff and printed score.
    panels = {r['ref']: {(m, i): v for m, nums in zip(r['methods'], r['values'])
                         for i, v in enumerate(nums)} for r in rows}
    for a, b in combinations(rows, 2):
        if a['datasets'] != b['datasets']:
            continue
        x, y = panels[a['ref']], panels[b['ref']]
        shared = x.keys() & y.keys()
        equal = sum(x[k] == y[k] for k in shared)
        if equal >= 8:
            yield dict(refs=[a['ref'], b['ref']], shared=len(shared), equal=equal)


def pdf_completion(frame, seen, original):
    """The extension exhausts only the original label screen. Keep the primary analysis fixed."""
    prefix, size = DRAWS['pdf']
    order = sorted(frame['candidates'], key=lambda k: sha256((prefix+k).encode()).hexdigest())
    remaining = frame['remaining']
    if [r['id'] for r in remaining] != order[size:]:
        raise ValueError('Incomplete PDF extension or wrong order')
    rows = []
    for r in remaining:
        if 'ref' not in r:
            # One rejected screen hit is a Cambridge repository PDF, without an arXiv edition.
            if (r['id'] != 'www26-3b63ef7c18e33c' or not r.get('exclude')
                    or set(r) != {'id','title','doi','url','sha256','exclude'}
                    or r['url'] != 'https://www.repository.cam.ac.uk/bitstreams/e66026eb-4568-49f9-8378-99943e004ac1/download'
                    or r['sha256'] != '16172ee48eff92df91a4a5ba6f9a80f556bb0dd28a7bbaac8479a01b0987c372'):
                raise ValueError('Invalid repository PDF exclusion')
            continue
        validate('pdf', r)
        if 'correction' in r:
            raise ValueError('Unexpected extension correction')
        if 'exclude' in r:
            continue
        keys = identities(r)
        if seen & keys:
            raise ValueError('Repeated work or graph overlap for '+r['ref'])
        seen.update(keys)
        rows.append(r)
    combined = original + rows
    matches = list(repeated(combined))
    flagged = {ref for m in matches for ref in m['refs']}
    return dict(screen=len(order), drawn=len(remaining), counts=[count(r) for r in rows],
                additional=estimate(rows), combined=estimate(combined), pdfMatches=matches,
                withoutPdfMatches=estimate([r for r in combined if r['ref'] not in flagged]),
                withoutAttackStudy=estimate([r for r in combined if r['ref'] != '2504.06586v1']))


def verify_pdf_scores(frame, folder):
    """Optional independent physical-page replay of every retained PDF decimal."""
    from www_pdf_text import physical_page
    cells = pages = 0
    for r in frame['sample'] + frame['remaining']:
        if 'exclude' in r:
            continue
        ref = r['ref']
        pdf = folder / (ref + '.pdf')
        if sha256(pdf.read_bytes()).hexdigest() != r['sha256']:
            raise ValueError('Different source edition '+ref)
        page = physical_page(pdf, str(r['page']))
        grid = [re.findall(r'\d+\.\d+', line) for line in page.split('\n')]
        for addresses, scores in zip(r['addresses'], r['values'], strict=True):
            for (line, offset), score in zip(addresses, scores, strict=True):
                if line >= len(grid) or offset >= len(grid[line]) or grid[line][offset] != score:
                    raise ValueError(f'Different PDF score {ref} at {line}/{offset}')
                cells += 1
        pages += 1
    return pages, cells


def report(packet, works=None):
    seen = ranked_ids(works, packet['worksHash']) if works else set()
    output, chosen = {}, []
    for kind, (prefix, size) in DRAWS.items():
        frame = packet[kind]
        candidates = set(frame['candidates'])
        order = sorted(candidates, key=lambda x: sha256((prefix+x).encode()).hexdigest())
        if (len(candidates) != len(frame['candidates']) or len(order) < size or
                [r['id'] for r in frame['sample']] != order[:size]):
            raise ValueError('External sample order changed')
        for r in frame['sample']:
            validate(kind, r)
            if 'exclude' in r:
                continue
            keys = identities(r)
            if seen & keys:
                raise ValueError('Repeated work or graph overlap for '+r['ref'])
            seen.update(keys)
        first = [r for r in frame['sample'] if 'exclude' not in r]
        rows = [r for r in first if 'correction' not in r]
        chosen.extend(rows)
        output[kind] = dict(candidates=len(order), drawn=size, initiallyIncluded=len(first),
                            primary=estimate(rows), counts=[count(r) for r in rows])
        if len(first) != len(rows):
            output[kind]['beforeCorrection'] = estimate(first)
    matches = list(repeated(chosen))
    flagged = {ref for m in matches for ref in m['refs']}
    for group in DRAWS:
        rows = [r for r in packet[group]['sample'] if r in chosen and r['ref'] not in flagged]
        if len(rows) < len(output[group]['counts']):
            output[group]['withoutMatches'] = estimate(rows)
    from www_transfer_hits import audit
    pdfs = [r for r in packet['pdf']['sample'] if r in chosen]
    output['hitFollowUp'] = audit(pdfs,packet['hitFollowUp'],flagged,estimate)
    output['possibleRepeats'] = matches
    output['pdfCompletion'] = pdf_completion(packet['pdf'], seen, pdfs)
    from www_transfer_hits import rank_follow_up
    extended = pdfs+[r for r in packet['pdf']['remaining'] if 'values' in r]
    matches = {item for m in output['pdfCompletion']['pdfMatches'] for item in m['refs']}
    output['rankFollowUp'] = rank_follow_up(extended,packet['hitFollowUp'],packet['extraRankReadings'],
                                           matches,estimate)
    from www_dataset_choice import report as dataset_report
    output['datasetChoice'] = dataset_report(packet, output['rankFollowUp'])
    return output


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('packet', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--works', type=Path, help='Also verify disjointness against the ranked graph')
    p.add_argument('--pdf-dir', type=Path, help='Also verify every retained PDF score using versioned PDFs')
    args = p.parse_args()
    packet = json.loads(args.packet.read_bytes())
    result = report(packet, args.works)
    if args.pdf_dir:
        from www_dataset_choice import extract, inputs
        panels,_ = inputs(packet,result['rankFollowUp'])
        if extract(panels,args.pdf_dir)!=packet['extraDatasets']:
            raise ValueError('Different extra dataset scores')
        print('Checked',result['datasetChoice']['extraCells'],'additional HR, Recall and NDCG scores.')
        pages, cells = verify_pdf_scores(packet['pdf'], args.pdf_dir)
        print(f'Checked {cells} NDCG scores in {pages} source PDFs.')
    args.output.write_text(json.dumps(result, indent=2)+'\n', encoding='utf-8')
