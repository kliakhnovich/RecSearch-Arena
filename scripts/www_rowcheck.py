"""Cross-check matched panels on PDF rows, holding out each pair of methods."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import unicodedata

from www_matched import matched, summarize

# Keep signs, variant suffixes and punctuation. Ignore typography and a reference
# number. A row is usable only if the complete prefix maps to a single method.
def label(s):
    s = unicodedata.normalize("NFKC", s).casefold()
    s = re.sub(r"\s*\([a-z]+['’]\d{2}\)\s*$", "", s)
    return re.sub(r'\s+', '', re.sub(r'\[\d+\]\s*$', '', s)).rstrip('†‡')


def read_page(page, names, tables):
    captions = sorted(t for t in tables if re.fullmatch(r'Table \d+', t) and
                      re.search(r'(?im)^\s*' + re.escape(t) + r'\b', page))
    rows = defaultdict(list)
    methods = defaultdict(set)
    for name in names:
        methods[label(name)].add(name)
    for n, line in enumerate(page.split('\n'), 1):
        nums = list(re.finditer(r'(?<![.\w+-])(?:\d+\.\d+|\.\d+)(?![.\d])',line))
        if len(nums) < 4:
            continue
        key = label(line[:nums[0].start()])
        if len(methods.get(key, ())) == 1:
            name = next(iter(methods[key]))
            rows[name].append(dict(line=n, scores=[float(m[0]) for m in nums]))
    # Transposed layouts: only a complete single-line method header and
    # uniform rows explicitly labelled N@k or NDCG@k. Keep the line addresses
    # and cutoffs for checking the independently located positions.
    for n, line in enumerate(page.split('\n'), 1):
        header = line.split()
        while header and header[0].lower() in {'dataset','datasets','metric','metrics','model','models','method','methods'}:
            header.pop(0)
        indexes = {j:next(iter(methods[label(name)])) for j,name in enumerate(header)
                   if len(methods.get(label(name),()))==1}
        if len(set(indexes.values()))<4:
            continue
        vector = []
        for i, body in enumerate(page.split('\n')[n:n+50], n+1):
            if re.match(r'^\s*Table \d+',body):
                break
            cut = re.search(r'(?:^|\s)N(?:DCG)?@(10|20)\s+',body, re.I)
            if not cut:
                continue
            nums = re.findall(r'(?<![.\w+-])(?:\d+\.\d+|\.\d+)(?![.\d])',body[cut.end():])
            if len(nums)!=len(header):
                continue
            vector.append((i,int(cut[1]),nums))
        if len(vector)>=4:
            for j,name in indexes.items():
                rows[name].append(dict(line=n, column=j+1, lines=[v[0] for v in vector],
                                       cutoffs=[v[1] for v in vector],scores=[float(v[2][j]) for v in vector]))
    return dict(captions=captions, rows={k:v[0] for k,v in sorted(rows.items()) if len(v)==1})


def targets(blocks, archived_urls=()):
    """Keep earlier PDF readings auditable even if a protocol correction removes a panel."""
    group = [b for b in blocks if b['domain']=='Recommendation' and
             b['metric'] in ('NDCG@10','NDCG@20') and b['source']==b['work'] and
             b['source'].startswith('arxiv:')]
    cohort = matched(group)['all'].get('workCounts', {})
    return [b for b in group if b['work'] in cohort or b['url'] in archived_urls]


def extract(blocks, root):
    wanted = defaultdict(list)
    for b in blocks:
        wanted[b['url']].append(b)
    result = {}
    for url, subset in sorted(wanted.items()):
        token = re.fullmatch(r'https://arxiv.org/pdf/(\d{4}\.\d+v\d+)#page=(\d+)',url)
        if not token:
            raise ValueError(url)
        path = root / (token[1]+'.pdf')
        if not path.is_file():
            raise FileNotFoundError(path)
        page = subprocess.check_output(['pdftotext','-layout','-f',token[2],'-l',token[2],str(path),'-'])
        result[url] = dict(sha256=sha256(path.read_bytes()).hexdigest(),
                           **read_page(page.decode('utf-8'), {m for b in subset for m,_ in b['rows']},
                                       {b['table'] for b in subset}))
    return result


def locate(values, rows, left, right):
    """Estimate four decimal positions from at least two OTHER exact method rows.

    Require agreement on the entire four-position mapping. Reject a tied mode,
    unequal row widths and ambiguous (repeated) numbers in a calibration row.
    """
    width = len(rows[left]['scores'])
    lines = rows[left].get('lines')
    if rows[right].get('lines') != lines or len(rows[right]['scores']) != width:
        return
    votes = Counter()
    for model in rows.keys() - {left,right}:
        numbers = rows[model]['scores']
        if rows[model].get('lines') != lines:
            continue
        if len(numbers) != width or any(model not in v or numbers.count(v[model])!=1 for v in values):
            continue
        order = tuple(numbers.index(v[model]) for v in values)
        if lines and [rows[model]['cutoffs'][j] for j in order] != [10,20,10,20]:
            continue
        if len(set(order)) == 4:
            votes[order] += 1
    best = votes.most_common(2)
    if best and best[0][1] >= 2 and (len(best)==1 or best[0][1]>best[1][1]):
        return best[0][0]


def check(blocks, pages):
    if not set(pages) <= {b['url'] for b in blocks}:
        raise ValueError('PDF rows outside the target cohort')
    stats = Counter(sameCellOccurrences=0, sameWinners=0, acceptedSwaps=0)
    counts = defaultdict(lambda:[0,0,0])
    tested = defaultdict(lambda:[0,0,0])
    failures = []
    cells, outcomes = {}, {}

    def inspect(corners, values, a, b, ds, cutoff):
        first = corners[0]
        url, work = first['url'], first['work']
        if any(c['url']!=url for c in corners) or url not in pages:
            return
        page = pages[url]
        if first['table'] not in page['captions']:
            return
        rows = page['rows']
        if a not in rows or b not in rows:
            return
        positions = locate(values, rows, a, b)
        if not positions:
            return
        expected = [[v[name] for v in values] for name in (a,b)]
        observed = [[rows[name]['scores'][i] for i in positions] for name in (a,b)]
        for i, (block, pos) in enumerate(zip(corners,positions)):
            for name in (a,b):
                row = rows[name]
                addr = (url, row['lines'][pos], row['column']) if 'lines' in row else (url,row['line'],pos+1)
                cells[addr] = cells.get(addr, True) and row['scores'][pos]==values[i][name]
            key = (work,url,a,b,*(block[f] for f in ('table','dataset','metric','task','candidates',
                                                     'split','preprocessing','language','backbone','trainingCondition')))
            x,y = observed[0][i],observed[1][i]
            outcomes[key] = outcomes.get(key, True) and x!=y and (x>y)==(values[i][a]>values[i][b])
        same = sum(x==y for u,v in zip(expected,observed) for x,y in zip(u,v))
        stats['sameCellOccurrences'] += same
        stats['sameWinners'] += sum((x>y)==(u>v) and u!=v for x,y,u,v in zip(*expected,*observed))
        # One deliberately wrong comparison per panel. Swap the two strictly
        # different first-corner scores, without changing the calibration rows.
        swapped = [row.copy() for row in expected]
        swapped[0][0],swapped[1][0] = expected[1][0],expected[0][0]
        stats['acceptedSwaps'] += int(swapped==observed)
        for group in [tested, counts] if expected==observed else [tested]:
            group[work][0] += 1
            group[work][1] += ds
            group[work][2] += cutoff
        if same != 8:
            failures.append(dict(url=url, table=first['table'], datasets=[c['dataset'] for c in corners[::2]],
                                 methods=[a,b], positions=[i+1 for i in positions],
                                 expected=expected, observed=observed))
    full = matched(blocks, inspect=inspect)['all']
    return dict(eligible=full, pages=len(pages), pdfs=len({r['sha256'] for r in pages.values()}),
                tested=summarize(tested), exact=summarize(counts), mismatches=failures,
                cells=len(cells), exactCells=sum(cells.values()), outcomes=len(outcomes),
                exactOutcomes=sum(outcomes.values()), **stats)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('blocks', type=Path)
    parser.add_argument('pages', type=Path)
    parser.add_argument('--extract', type=Path, help='Local folder of versioned arXiv PDFs')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    archive = json.loads(args.pages.read_bytes()) if args.pages.exists() else {}
    blocks = targets(json.loads(args.blocks.read_bytes()), archive)
    if args.extract:
        pages = extract(blocks,args.extract)
        args.pages.write_text(json.dumps(pages,indent=2,ensure_ascii=False)+'\n')
    report = check(blocks,json.loads(args.pages.read_bytes()))
    args.output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')


if __name__ == '__main__':
    main()
