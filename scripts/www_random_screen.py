"""Reproduce the masked follow-up on the arXiv stratum of the whole-work sample."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from www_next_audit import candidates, order, SEED
from www_editions import before_editions


def read(path):
    return json.loads(path.read_bytes())


def draw(data):
    pins = read(data / 'next-audit/pins.json')
    first = read(data / 'next-audit/coordinator.json')
    rows = [v for v in candidates(data) if v['venue'] == 'arXiv']
    if set(pins) != {v['id'] for v in rows} or first['seed'] != SEED:
        raise ValueError('Different audit frame')
    selected, frame = [], {}
    for status, n in [('no_eligible_results', 56), ('extracted', 12)]:
        cohort = sorted((v['id'] for v in rows if v['status'] == status),
                        key=lambda w: order('sample', w))
        old = {r['work'] for r in first['targets'] if r['stratum'] == 'arXiv 2026 ' + status}
        if set(cohort[:5]) != old or len(cohort) < 5 + n:
            raise ValueError('Not a continuation of the earlier draw')
        frame[status] = len(cohort) - 5
        for work in cohort[5:5+n]:
            url = 'https://arxiv.org/pdf/' + work[6:] + pins[work]
            if not re.fullmatch(r'https://arxiv.org/pdf/26\d{2}\.\d{5}v[1-9]\d*', url):
                raise ValueError('Invalid edition '+work)
            selected.append(dict(work=work, url=url, status=status))
    selected.sort(key=lambda t: order('arxiv-extension-mask-v1', t['work']))
    return dict(seed=SEED, frame=frame, targets=[dict(key=f'X{i:02}', **row)
                for i, row in enumerate(selected, 1)],
                scopeSha256=sha256((data/'targeted-audit/scope.txt').read_bytes()).hexdigest(),
                policy='Work-level screen for at least one eligible comparison. Use the existing revised scope. '
                       'Keep inaccessible and uncertain cases. Inspect all disagreements, both readers’ '
                       'positive or uncertain calls, unexpected control failures and every tenth joint exclusion. '
                       'Report control detection separately. Never replace a target.')


def upper_count(population, sampled, hits):
    """Largest number of affected works not rejected by a one-sided 5% exact test."""
    from math import comb
    if not 0 <= hits <= sampled <= population or not sampled:
        raise ValueError('Invalid sample')
    denominator = comb(population, sampled)
    # P(X <= hits) decreases as the number of cases in the population grows.
    low, high = hits, population
    while low < high:
        cases = (low + high + 1) // 2
        tail = sum(comb(cases, k) * comb(population - cases, sampled - k)
                   for k in range(hits + 1))
        if tail * 20 < denominator:
            high = cases - 1
        else:
            low = cases
    return low


def verify_files(plan, access, pdf_dir=None):
    if {t['key'] for t in plan['targets']} != access.keys():
        raise ValueError('Missing or extra access records')
    pages = {}
    seen = set()
    for t in plan['targets']:
        k = t['key']
        record = access[k]
        if record['url'] != t['url']:
            raise ValueError('Changed edition '+k)
        if 'error' in record:
            if not record['error'] or 'sha256' in record:
                raise ValueError('Inconsistent access '+k)
            continue
        digest = record['sha256']
        if (not re.fullmatch('[0-9a-f]{64}', digest) or digest in seen or
                type(record['pages']) is not int or record['pages'] < 1):
            raise ValueError('Invalid or duplicate PDF '+k)
        seen.add(digest)
        pages[k] = record['pages']
        if pdf_dir is not None:
            pdf = pdf_dir / (k+'.pdf')
            if sha256(pdf.read_bytes()).hexdigest() != digest:
                raise ValueError('Different source bytes '+k)
    return pages


def check_response(key, row, pages):
    if (row['decision'] not in ('eligible','excluded','needs_review')
            or type(row['page']) is not int or not 1 <= row['page'] <= pages[key]
            or not isinstance(row['panel'], str) or not isinstance(row['reason'], str)
            or len(row['reason'].strip()) < 8
            or (row['decision']=='eligible' and not row['panel'].strip())):
        raise ValueError('Invalid source decision '+key)


def queue(targets, a, b):
    # Every tenth joint exclusion in the masked order, including controls.
    common = [t['key'] for t in targets if t['key'] in a and
              a[t['key']]['decision'] == b[t['key']]['decision'] == 'excluded']
    checks = set(common[9::10])
    return {t['key'] for t in targets if t['key'] in a and
            (t['key'] not in common or t['status']=='extracted')} | checks


def summarize(plan, pages, a, b, verdicts):
    targets = plan['targets']
    if (pages.keys() != a.keys() or pages.keys() != b.keys() or
            not pages.keys() <= {t['key'] for t in targets}):
        raise ValueError('Readings do not cover the same available works')
    for records in (a, b, verdicts):
        for k,r in records.items():
            check_response(k, r, pages)
    required = queue(targets, a, b)
    if not required <= verdicts.keys() <= pages.keys():
        raise ValueError('Incomplete adjudication')
    result = {}
    for status, population in plan['frame'].items():
        keys = [t['key'] for t in targets if t['status']==status]
        available = [k for k in keys if k in pages]
        counts = Counter(verdicts.get(k, a[k])['decision'] for k in available)
        missed = len(keys)-len(available)
        matrix = Counter(a[k]['decision']+'/'+b[k]['decision'] for k in available)
        summary = dict(population=population, drawn=len(keys), read=len(available),
                       agreement=sum(a[k]['decision']==b[k]['decision'] for k in available),
                       first=dict(Counter(a[k]['decision'] for k in available)),
                       second=dict(Counter(b[k]['decision'] for k in available)),
                       paired=dict(sorted(matrix.items())), reviewed=sum(k in verdicts for k in keys),
                       final=dict(counts), missing=missed,
                       bothPositive=matrix['eligible/eligible'])
        if status=='no_eligible_results':
            worst = counts['eligible'] + counts['needs_review'] + missed
            summary['possibleMisses'] = worst
            summary['conditionalUpperCount95'] = upper_count(population, len(keys), worst)
        result[status] = summary
    return result


def check_repair(plan, change, calls, blocks):
    """Reconcile the chart transcriptions against the ranked, post-screen release."""
    target, = (t for t in plan['targets'] if t['key'] == change['key'])
    first, second = change['firstTranscription'], change['secondTranscription']
    if (target['status']!='no_eligible_results' or target['work']!=change['source']
            or calls[target['key']]['decision']!='eligible' or
            calls[target['key']]['page'] != first['page'] or first['figure'] != 'Figure 1'
            or first['metrics']!=['Precision@20','Recall@1000']
            or list(first['values'])!=[r['label'] for r in second]
            or len(second)!=8 or len({r['model'] for r in second})!=8):
        raise ValueError('Chart source or row identity mismatch')
    if sha256(blocks).hexdigest()!=change['blocksSha256']:
        raise ValueError('Wrong post-screen snapshot')
    actual = [b for b in json.loads(blocks) if b['source']==target['work']]
    for i, (metric, block) in enumerate(zip(change['blockMetrics'],actual,strict=True)):
        if (block['metric']!=metric or block['table']!=first['figure'] or
                block['url']!=target['url']+'#page='+str(first['page']) or
                block['direction']!='higher' or block['domain']!='Search'):
            raise ValueError('Invalid correction provenance')
        expected = {}
        for r in second:
            score = float(r['values'][i])
            if first['values'][r['label']][i] != score:
                raise ValueError('Transcriptions disagree')
            expected[r['model']] = score
        if expected != dict(block['rows']):
            raise ValueError('Chart and ranking disagree')
    if len(actual)!=2:
        raise ValueError('Expected two chart metrics')
    return sum(len(b['rows']) for b in actual)


def verify_physical(directory, pages, decisions):
    """Optional offline check of physical indices and all PDFium text fingerprints."""
    import pypdfium2 as pdfium
    for key, count in pages.items():
        with pdfium.PdfDocument(directory/(key+'.pdf')) as doc:
            if len(doc) != count:
                raise ValueError('Different physical page count '+key)
            if key not in decisions:
                continue
            row = decisions[key]
            hashes = []
            for page in doc:
                text = page.get_textpage()
                raw = text.get_text_bounded().replace('\r\n', '\n')
                hashes.append(sha256(raw.encode()).hexdigest())
                text.close()
                page.close()
            if (hashes[row['page']-1] != row['anchorSha256']
                    or sha256(''.join(hashes).encode()).hexdigest() != row['textSha256']):
                raise ValueError('Different PDFium text or locator '+key)


def followup(path, record, plan, fragments, readings, calls, directory=None):
    """Preserve the first evaluation. Reconsider only unadjudicated joint exclusions."""
    frozen = ('plan.json', 'access.json', 'readings.json', 'resolutions.json')
    if ({n: sha256((path/n).read_bytes()).hexdigest() for n in frozen} != record['inputSha256']
            or sha256(record['protocol'].encode()).hexdigest() != record['protocolSha256']):
        raise ValueError('Changed follow-up inputs or protocol')
    pages, fixes, rows = (record[k] for k in ('physicalPages','corrections','decisions'))
    if (pages.keys() != fragments.keys()
            or any(type(n) is not int or n < 1 for n in pages.values())
            or fixes.keys() != {k for k in pages if pages[k] != fragments[k]}):
        raise ValueError('Incomplete physical page inventory')
    for k, fix in fixes.items():
        extras = fix['extraSeparators']
        if (any(not 1 <= int(i) <= pages[k] or type(n) is not int or n < 1 for i,n in extras.items())
                or pages[k]+sum(extras.values()) != fragments[k] or not fix['anchors']
                or any(type(p) is not int or not 1 <= p <= pages[k] for p in fix['anchors'].values())):
            raise ValueError('Unexplained page count or anchor '+k)
    first, second = (readings[m]['decisions'] for m in ('layout','text'))
    if rows.keys() != pages.keys()-calls.keys():
        raise ValueError('Incomplete or overlapping follow-up')
    status = {t['key']: t['status'] for t in plan['targets']}
    lines = []
    for k in sorted(rows):
        r = rows[k]
        if (status[k] != 'no_eligible_results' or
                first[k]['decision'] != 'excluded' or second[k]['decision'] != 'excluded'):
            raise ValueError('Expected a joint exclusion '+k)
        check_response(k, r, pages)
        categories = {'excluded': ('access','design','target'), 'needs_review': ('unclear',)}
        if (r['category'] not in categories.get(r['decision'], ()) or not r['panel'].strip()
                or (k in fixes and fixes[k]['anchors'].get(r['panel']) != r['page'])
                or any(not re.fullmatch('[a-f0-9]{64}', r[f]) for f in ('textSha256','anchorSha256'))):
            raise ValueError('Invalid follow-up evidence '+k)
        lines.append('|'.join([k, str(r['page']), r['panel'], r['category'], r['reason']])+'\n')
    if sha256(''.join(lines).encode()).hexdigest() != record['decisionsSha256']:
        raise ValueError('Changed follow-up decisions')
    if directory is not None:
        verify_physical(directory, pages, rows)
    # The original readers used text fragments. Validate new calls against physical
    # pages above before combining decisions under the original sampling design.
    revised = summarize(plan, fragments, first, second, calls | rows)['no_eligible_results']
    links = {t['key']: t['url']+'#page='+str(rows[t['key']]['page'])
             for t in plan['targets'] if t['key'] in rows}
    return dict(reviewed=len(rows), sourcePages=links, pages=sum(pages[k] for k in rows),
                decisions=dict(Counter(r['decision'] for r in rows.values())),
                categories=dict(Counter(r['category'] for r in rows.values())),
                unresolved=sorted(k for k,r in rows.items() if r['decision']=='needs_review'),
                negatives=revised)


def analyze(data, pdf_dir=None, *, block_path=None, verify_text=False):
    if verify_text and pdf_dir is None:
        raise ValueError('PDF directory required for physical checks')
    path = data/'random-screen'
    plan = read(path/'plan.json')
    if block_path is None and draw(data) != plan:
        raise ValueError('Changed random screen draw')
    if plan['scopeSha256'] != sha256((data/'targeted-audit/scope.txt').read_bytes()).hexdigest():
        raise ValueError('Changed scope rule')
    pages = verify_files(plan, read(path/'access.json'), pdf_dir)
    readings = read(path/'readings.json')
    if (set(readings) != {'layout','text'} or
            len({r['session'] for r in readings.values()}) != 2):
        raise ValueError('Expected two separate reader sessions')
    visual = readings['layout']['visualPages']
    for k,indices in visual.items():
        if k not in pages or any(type(v) is not int or not 1<=v<=pages[k] for v in indices):
            raise ValueError('Invalid rendered page '+k)
    calls = read(path/'resolutions.json')
    summary = summarize(plan, pages, readings['layout']['decisions'],
                        readings['text']['decisions'], calls)
    record = read(path/'followup.json')
    extra = followup(path, record, plan, pages, readings, calls, pdf_dir if verify_text else None)
    blocks = before_editions((block_path or data/'blocks.json').read_bytes(), data)
    restored = check_repair(plan, read(path/'repair.json'), calls, blocks)
    previous = {r['work'] for r in read(data/'targeted-audit/plan.json')['targets']}
    return dict(byStatus=summary, restoredScores=restored, visualWorks=sum(bool(v) for v in visual.values()),
                pages=sum(record['physicalPages'].values()), textFragments=sum(pages.values()),
                followup=extra, earlierTitleScreen=sum(
                    r['work'] in previous for r in plan['targets']))


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path)
    parser.add_argument('--pdf-dir', type=Path)
    parser.add_argument('--verify-physical', action='store_true',
                        help='Recheck page counts and text hashes with pypdfium2 and --pdf-dir')
    parser.add_argument('--output', type=Path)
    parser.add_argument('--blocks', type=Path, help='Internal build only, before export of works.jsonl')
    args = parser.parse_args()
    data = args.data.resolve()
    if args.blocks and data != Path(__file__).resolve().parents[1]/'artifacts/www2027':
        parser.error('A released dataset always verifies the draw')
    report = analyze(data, args.pdf_dir, block_path=args.blocks, verify_text=args.verify_physical)
    text = json.dumps(report, indent=2, allow_nan=False)+'\n'
    if args.output:
        args.output.write_text(text)
    else:
        print(text, end='')
