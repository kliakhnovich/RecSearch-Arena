"""Reconcile the relational download with the graph a reader sees in the demo."""
from collections import Counter, defaultdict
from itertools import zip_longest
import math

from arena_tables import identifier, identity_page


def require(row, where, **expected):
    for field, value in expected.items():
        if field not in row or type(row[field]) is not type(value) or row[field] != value:
            raise ValueError(f'{where}: inconsistent {field}')


def check_publications(blocks, experiments, aliases):
    """Different keys serve publication history and linked-work aggregation."""
    for i, (b, e) in enumerate(zip_longest(blocks, experiments), 1):
        if (not b or not e or b['work'] != e['publication_id'] or b['source'] != e['source_id']
                or aliases.get(b['work']) != e['work_id'] or aliases.get(b['source']) != e['work_id']
                or b['url'] != e['source_url'] or b.get('sourceVersionBasis') != e['version_basis']):
            raise ValueError(f'Publication identity or version mismatch at experiment {i}')


def check_works(works, demo, ranked):
    aliases, versions = {}, {}
    papers = {p['id']: p['versions'] for p in demo['works']}
    if len(papers) != len(demo['works']):
        raise ValueError('Duplicate work in demo')
    for w in works:
        wid = w['work_id']
        source = papers.pop(wid, None)
        if not source or len(source) != len(w['versions']):
            raise ValueError(f'Unexpected work or version count for {wid}')
        require(w, wid, title=source[0]['title'], domains=sorted(ranked.get(wid, ())))
        versions[wid] = set()
        for v, raw in zip(w['versions'], source):
            require(v, wid, **{k: raw[k] for k in ('id', 'title', 'venue', 'year', 'status', 'url')},
                    library_id=raw.get('libraryId'), pending=bool(raw.get('possibleVersions')),
                    partial=bool(raw.get('scopedReview')))
            versions[wid].add(v['id'])
            key = v['library_id'] or v['id']
            if aliases.setdefault(key, wid) != wid:
                raise ValueError(f'Ambiguous publication {key}')
    if papers:
        raise ValueError('Missing work in export')
    return aliases, versions


def check_graph(blocks, demo, works, models, experiments, results, ranked_count):
    """Join through both foreign keys so that a row swap cannot preserve a win."""
    experiments = list(experiments)
    ranked = defaultdict(set)
    for e in experiments:
        ranked[e['work_id']].add(e['domain'])
    if len(ranked) != ranked_count:
        raise ValueError('Wrong number of ranked works')
    aliases, versions = check_works(works, demo, ranked)
    check_publications(blocks, experiments, aliases)
    names = {}
    catalog = {c['name']: c for c in demo['catalog']}
    for m in models:
        name, mid = m['name'], m['model_id']
        if mid in names or mid != identifier('m', name):
            raise ValueError(f'Invalid or duplicate model ID {mid}')
        c = catalog.get(name, {})
        origin = c.get('url') if c.get('originVerified') else None
        require(m, mid, family=c.get('family'), origin_url=origin,
                origin_status='verified' if origin else 'pending')
        names[mid] = (name, m['labels'])

    sources = {s['id']: s for s in demo['sources']}
    keys, wanted, occurrences = {}, {}, Counter()
    dimensions = ('domain', 'task', 'dataset', 'metric', 'direction', 'preprocessing',
                  'split', 'candidates', 'language', 'backbone', 'training_condition')
    for e, b, d in zip(experiments, blocks, demo['blocks'], strict=True):
        eid, sid = e['experiment_id'], e['source_id']
        key = (sid, e['source_table'], identity_page(sid, e['source_table'], e['pdf_page']), *(e[k] for k in dimensions))
        occurrences[key] += 1
        if eid != identifier('e', *key, occurrences[key]):
            raise ValueError(f'Invalid experiment ID or protocol {eid}')
        position = str(d['sourceIndex'])
        if position in keys.setdefault(sid, {}):
            raise ValueError(f'Duplicate source position {eid}')
        keys[sid][position] = eid
        src = sources[sid]
        require(d, eid, source=sid, table=b['table'])
        require(e, eid, source_table=b['table'], pdf_page=d['page'],
                panel_axis=d.get('panelAxis'), panel_value=d.get('panelValue'),
                population_flag=d.get('populationFlag'),
                reported_task=d.get('reportedTask'), reported_metric=d.get('reportedMetric'),
                reported_dataset=b['reported'], inferred_fields=b['inferredFields'],
                experiment_origins=b['experimentOrigins'], training_condition=b['trainingCondition'],
                source_version=src.get('sourceVersion'), pdf_sha256=src.get('pdfSha256'),
                status=src.get('curationStatus', 'legacy'),
                extractor=(src.get('extractionModel') or {}).get('resolved'),
                **{k: b[k] for k in dimensions if k != 'training_condition'})
        for (name, value), raw in zip(b['rows'], d['rows'], strict=True):
            if (name != raw['name'] or value != raw['value'] or (eid, name) in wanted
                    or type(value) not in (int, float) or not math.isfinite(value)):
                raise ValueError(f'Invalid graph cell {eid} / {name}')
            wanted[eid, name] = raw
    if keys != demo['keys']:
        raise ValueError('Demo experiment links differ from export')

    labels = defaultdict(set)
    for r in results:
        eid, mid = r['experiment_id'], r['model_id']
        if mid not in names:
            raise ValueError(f'Unknown model ID {mid} in {eid}')
        name = names[mid][0]
        raw = wanted.pop((eid, name), None)
        where = f'Result {eid} / {name}'
        if raw is None:
            raise ValueError(f'{where}: duplicate or unexpected cell')
        require(r, where, value=float(raw['value']), label=raw.get('label'),
                source_row=raw.get('row'), source_column=raw.get('column'),
                source_address=raw.get('address'), score_url=raw.get('scoreUrl'),
                score_table=raw.get('scoreTable'))
        labels[mid].update([r['label']] if r['label'] else [])
    if wanted:
        raise ValueError(f'Missing result {next(iter(wanted))}')
    if labels.keys() != names.keys() or any(sorted(labels[mid]) != names[mid][1] for mid in names):
        raise ValueError('Model inventory or labels differ from observed results')
    return aliases, versions


def check_claims(experiments, sample, reads, decisions, probes, observations, hints, links):
    """Only mark the specific audited source, edition and experimental panel."""
    by_panel = {(t['source'], t['table'], t['page']): t['key']
                for t in sample if 'table' in t}
    targets = {t['experiment']: t for t in probes}
    if len(targets) != len(probes) or set(targets) != set(links):
        raise ValueError('Demo probes do not cover the holdout')
    for e in experiments:
        eid = e['experiment_id']
        key = by_panel.get((e['source_id'], e['source_table'], e['pdf_page']))
        decision = decisions.get(key, {})
        digest = reads[key]['source']['sha256'] if decision.get('status') == 'same' else None
        require(e, eid, audit_key=key, audit_state=decision.get('decision', 'outside sample'),
                audit_pdf_sha256=digest)
        query = targets.pop(eid, None)
        if not query:
            require(e, eid, probe_key=None, probe_locator=None, probe_source_url=None,
                    probe_pdf_sha256=None)
            continue
        key = query['key']
        obs = observations[key]
        page = obs.get('followupPage', obs['page'])
        url = f"{query['pdf']}#page={page}"
        require(e, eid, probe_key=key, probe_locator=hints.get(key), probe_source_url=url,
                probe_pdf_sha256=obs['sha256'], work_id=query['work'], domain=query['domain'],
                source_id=query['source'], source_table=query['table'], pdf_page=query['page'])
        require(links[eid], eid, key=key, methods=query['methods'], locator=hints.get(key),
                url=url, alternate=query['cohort'] == 'sigir-preprint')
    if targets:
        raise ValueError('Missing holdout experiments')
