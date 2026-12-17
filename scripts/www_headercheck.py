"""Replay a score-masked header reading against the matched recommendation study.

The address plan and PDF reader have no dependence on the extracted scores.
Coordinates count lines of the page and decimal tokens within a line from one.
"""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from www_pdf_text import DECIMAL, physical_page

from www_matched import matched, summarize
from www_printed import printed_counts, author_groups
from www_rowcheck import targets
from validate_rankings import ARXIV_MANIFEST

METRICS = ('NDCG@10','NDCG@20')


def locations(plan):
    """Reject invalid or reused addresses, even across panels of a table."""
    seen = set()
    for panel in plan:
        url = panel['url']
        if not re.fullmatch(r'https://arxiv.org/pdf/\d{4}\.\d+v\d+#page=[1-9]\d*',url):
            raise ValueError('Unversioned source')
        if not panel['headers'] or not re.fullmatch('[a-f0-9]{64}',panel['sha256']):
            raise ValueError('Missing source metadata')
        for dataset, methods in panel['rows'].items():
            for method, addresses in methods.items():
                for metric,(line,column) in zip(METRICS,addresses,strict=True):
                    key = (url,line,column)
                    if key in seen or min(line,column)<1:
                        raise ValueError(f'Invalid or repeated coordinate {key}')
                    seen.add(key)
                    yield panel,dataset,method,metric,f'{line}:{column}'


def extract(plan, folder):
    """Recover numeric readings without loading the graph or matching by value."""
    result = {}
    pages = {}
    for panel,_,_,_,address in locations(plan):
        url = panel['url']
        if url not in pages:
            version,number = url.split('/')[-1].split('#page=')
            pdf = folder / (version+'.pdf')
            if sha256(pdf.read_bytes()).hexdigest()!=panel['sha256']:
                raise ValueError('Unexpected PDF edition '+url)
            if 'doiOnFirstPage' in panel:
                found = panel['work'][4:] in physical_page(pdf, '1')
                if found != panel['doiOnFirstPage']:
                    raise ValueError('Different first-page DOI evidence')
            lines = physical_page(pdf, number).split('\n')
            if not all(1<=n<=len(lines) for n in panel['headers']):
                raise ValueError('Missing header line')
            pages[url] = [DECIMAL.findall(s) for s in lines]
            result[url] = {}
        line,column = map(int,address.split(':'))
        result[url][address] = pages[url][line-1][column-1]
    return result


def compare(blocks,plan,observations,*,linked=False):
    cohort = {b['work'] for b in blocks}
    if {p['work'] for p in plan}!=cohort:
        raise ValueError('Header sample must cover the entire arXiv cohort')
    refs = defaultdict(dict)
    seen = set()
    discrepancies = []
    for panel,dataset,method,metric,addr in locations(plan):
        url = panel['url']
        graph_url = panel['graphUrl'] if linked else url
        rows = [b for b in blocks if b['work']==panel['work'] and b['url']==graph_url
                and b['table']==panel['table'] and b['reported']==dataset
                and b['metric']==metric and b['split']==panel.get('split',b['split'])
                and ('backbone' not in panel or b['backbone']==panel['backbone'])]
        if len(rows)!=1 or method in refs[id(rows[0])]:
            raise ValueError(f'Ambiguous graph coordinate {url} {dataset} {metric} {method}')
        b = rows[0]
        cell = observations[url][addr]
        if not DECIMAL.fullmatch(cell):
            raise ValueError('Invalid decimal token')
        value = float(cell)
        refs[id(b)][method] = value
        seen.add((url,addr))
        score = dict(b['rows']).get(method)
        if linked and score is None:
            raise ValueError('Mapped counterpart row absent from the graph')
        if value!=score:
            discrepancies.append(dict(url=url, address=addr, dataset=dataset, metric=metric,
                                      method=method, printed=value, graph=score))
    if seen!={(u,a) for u,items in observations.items() for a in items}:
        raise ValueError('Observation outside the header plan')

    checked = defaultdict(lambda:[0,0,0])
    corroborated = defaultdict(lambda:[0,0,0])
    alternative = defaultdict(lambda:[0,0,0])
    changed = {}
    ties = set()
    outcomes = set()
    same = set()
    def inspect(corners,values,a,b,ds,cutoff):
        work = corners[0]['work']
        if any(not {a,b}<=refs[id(c)].keys() for c in corners):
            return
        exact = True
        winners = []
        for c,v in zip(corners,values):
            printed = refs[id(c)]
            coordinate = (id(c),a,b)
            outcomes.add(coordinate)
            if printed[a]==printed[b]:
                ties.add(coordinate)
            else:
                winners.append(printed[a]>printed[b])
            if (printed[a]!=printed[b]) and (printed[a]>printed[b])==(v[a]>v[b]):
                same.add(coordinate)
            elif linked:
                changed[coordinate] = dict(work=work, table=c['table'], graphUrl=c['url'],
                        dataset=c['reported'], metric=c['metric'], methods=[a,b],
                        graph=[v[a],v[b]], preprint=[printed[a],printed[b]])
            if printed[a]!=v[a] or printed[b]!=v[b]:
                exact = False
        if len(winners)==4:
            x,y,z,t = winners
            row = alternative[work]
            row[0] += 1
            row[1] += int(x!=z)+int(y!=t)
            row[2] += int(x!=y)+int(z!=t)
        for report in ([checked,corroborated] if exact else [checked]):
            row = report[work]
            row[0] += 1
            row[1] += ds
            row[2] += cutoff

    eligible = matched(blocks,inspect=inspect)['all']
    report = dict(cells=len(seen), exactCells=len(seen)-len(discrepancies), discrepancies=discrepancies,
                outcomes=len(outcomes), exactOutcomes=len(same), eligible=eligible,
                tested=summarize(checked), exact=summarize(corroborated))
    if linked:
        report.update(tiedInPreprint=len(ties), reversed=len(outcomes)-len(same)-len(ties),
                      preprintStrict=summarize(alternative), changedOutcomes=list(changed.values()))
    return report


def conference(blocks,plan,observations):
    """Compare graph values with other editions. Never promote a linked copy to ground truth."""
    group = [b for b in blocks if b['domain']=='Recommendation' and b['metric'] in METRICS
             and b['work']==b['source'] and b['work'].startswith('doi:')]
    eligible = matched(group)['all']
    ids = set(eligible.get('workCounts',{}))
    links = {}
    for p in plan:
        w = p['work']
        if (w not in ids or not p['graphUrl'].startswith('https://dl.acm.org/doi/pdf/'+w[4:]+'#page=')
                or type(p['doiOnFirstPage']) is not bool):
            raise ValueError('Invalid conference counterpart')
        source = (p['url'].split('#')[0],p['sha256'],p['doiOnFirstPage'])
        if links.setdefault(w,source)!=source:
            raise ValueError('Mixed preprint editions')
    if len({u for u,_,_ in links.values()})!=len(links):
        raise ValueError('A preprint cannot stand for two distinct works')
    linked = {w for w in links}
    report = dict(eligible=eligible, unavailable=sorted(ids-linked))
    for label,subset in [('linked',linked),('doiPrinted',{w for w in linked if links[w][2]}),
                         ('noDoiOnFirstPage',{w for w in linked if not links[w][2]})]:
        pp = [p for p in plan if p['work'] in subset]
        urls = {p['url'] for p in pp}
        observed = observations if label=='linked' else {u:observations[u] for u in urls}
        report[label] = compare([b for b in group if b['work'] in subset],pp,observed,linked=True)
    conflict = {p['work'] for p in plan if any(d['url']==p['url'] for d in report['linked']['discrepancies'])}
    report['discordantWorks'] = sorted(conflict)
    report['withoutDiscordantWorks'] = matched([b for b in blocks if b['domain']=='Recommendation'
                                                 and b['work'] not in conflict])['all']
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('blocks',type=Path)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--extract',type=Path)
    parser.add_argument('--conference',action='store_true')
    parser.add_argument('--manifest',type=Path,default=ARXIV_MANIFEST)
    parser.add_argument('--output',type=Path,required=True)
    args = parser.parse_args()
    plan = json.loads((args.folder/'addresses.json').read_bytes())
    obs = (args.folder/'observations.json')
    if args.extract:
        recovered = extract(plan,args.extract)
        if obs.exists() and json.loads(obs.read_bytes())!=recovered:
            raise ValueError('PDF readings differ from frozen coordinates')
        if not obs.exists():
            obs.write_text(json.dumps(recovered,indent=2)+'\n')
    blocks = json.loads(args.blocks.read_bytes())
    observations = json.loads(obs.read_bytes())
    if args.conference:
        report = conference(blocks,plan,observations)
        history = args.folder/'edition-history.json'
        if history.exists():
            from www_edition_history import compare as compare_editions
            report['editionHistory'] = compare_editions(json.loads(history.read_bytes()), blocks, plan, observations)
    else:
        independent = printed_counts(plan,observations)
        report = compare(targets(blocks,observations),plan,observations)
        if independent != report['eligible'].get('workCounts',{}):
            raise ValueError('Address-only and graph counts disagree by work. Check panel labels and scores.')
        report['addressOnly'] = dict(readWorks=len({p['work'] for p in plan}),
                                     counts=independent, groups=author_groups(independent,args.manifest))
    args.output.write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')


if __name__=='__main__':
    main()
