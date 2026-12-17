"""Lossless exports of the scoped ranking evidence used in the paper."""
from collections import Counter, defaultdict
import hashlib
from itertools import combinations
import json
import math


def encode(obj):
    return json.dumps(obj, separators=(',', ':'), ensure_ascii=False, allow_nan=False)


# Preserve external references when the display language changes.
LEGACY_IDS = {
    "e_00d00c95e32e764de86fbe50": "e_9ac270c93f6e7a56b529ee84",
    "e_05b268c541ad0f8aaa76845e": "e_c9b1c4cc8624f8be27322e3e",
    "e_092d4de07a1e61c47891bd35": "e_4777b19f08beba973185833c",
    "e_0f757e9cde5e5a0f4c2089fa": "e_bd10f6c9e16dbc17d5a67597",
    "e_2a279bd0bae4b8c000f854cb": "e_c7bee69d075c29b4e7313570",
    "e_2d99654f84a3580ae6cdd5a3": "e_8b6bd23c4932d558b4b82a9a",
    "e_301ba02f55c653de5ae501b0": "e_b5162b4117dbdb5ce0fb7129",
    "e_30a61b0cdb4ae4c8b11ecd6b": "e_5182b989b57fccddf34b89ee",
    "e_3e0bb65cbb56d5ef757dfc17": "e_7c67c007c69f99114157e7f5",
    "e_431699087cbf73441db74726": "e_5fb6ea283c04a05e3fd2627a",
    "e_4e9b8da58fa0ba058de41d9e": "e_1eab449e1841d7d9881e5926",
    "e_559206c7a39d5655f5c418e4": "e_35252b0918719c53185af6bd",
    "e_55ad72ef4e35b37e13bb93af": "e_6a8a8965a0e323ae27010150",
    "e_660e05abc5bf719a183d39eb": "e_be1d9952cd0abf2fd4e1edc0",
    "e_70a917446b66c306f3a3079f": "e_999235350e06b76920cbd5cd",
    "e_77f191a88ea767fd6ee8aeea": "e_7c98a9555564451e0cfa2d24",
    "e_8ce2e35540b5bfade5ba828a": "e_6602c848e43da199c4aa6416",
    "e_8f97e4c38e08239a3b4c96fd": "e_27dbcfe5e1dd917003d1a068",
    "e_93aca2464151e4a09ef6509a": "e_a0375e70191c0d1ede1b08f4",
    "e_96ec8aa56d9c73ea0f165f4f": "e_117f901472c8af83353e4c2f",
    "e_a1be052440fc02e81bdf43de": "e_c55df7e1f8f01ed65446e4f4",
    "e_a25c226f867c348babf4de99": "e_44a1a95e69a7e93b538960cd",
    "e_aac727c38d183cc809b28d02": "e_c32d2d1b44bdbabb73514697",
    "e_b342b61325109664f088ef4b": "e_5366d8dcedc635a76a6a40b5",
    "e_b7ca5db425549d3390be7438": "e_e7dc55528c4ccb0b2cb27599",
    "e_cf02ad5befcb9fb9ab57946e": "e_dc633f2ac6896ea131c5dbf3",
    "e_da39c85612a468a3674ee33d": "e_6bb23c4e1d281a07a7c53297",
    "e_e123c8f2a85180cb3722d0f8": "e_1c68da7b2414a9ae2476ac69",
    "e_eea5d716ee96dc22bf3a8abb": "e_857adc62df5ee50fcd243cb4",
    "e_f00b1b27a9b591e16c47fcb4": "e_148072e992670ef5181c4c3a",
    "e_f476b1fea7deefa4f0a6858f": "e_f6f8136d5e1b233076521107"
}


def identifier(kind, *key):
    candidate = kind + '_' + hashlib.sha256(encode(key).encode()).hexdigest()[:24]
    return LEGACY_IDS.get(candidate, candidate)


def identity_page(source, table, page):
    """Keep existing experiment IDs when correcting a locator. Never used for display."""
    if (source, table, page) == ('arxiv:2602.18249', 'Table 5', 9):
        return 10
    return page


def oriented_pairs(experiments):
    """Match the browser's average of outcomes followed by one unit per work."""
    totals = defaultdict(Counter)
    for work_id, block in experiments:
        if block['direction'] not in ('higher', 'lower'):
            raise ValueError(f"Unknown direction in {block['url']}")
        rows = block['rows']
        if len(rows) < 2 or len(dict(rows)) != len(rows) or not all(math.isfinite(x) for _, x in rows):
            raise ValueError(f"Malformed eligible rows in {block['url']}")
        for (left, x), (right, y) in combinations(sorted(rows), 2):
            winner = 'ties' if x == y else (
                'left_wins' if ((x > y) == (block['direction'] == 'higher')) else 'right_wins')
            totals[work_id, block['domain'], left, right][winner] += 1
    counts = Counter(k[:2] for k in totals)
    for (work_id, domain, left, right), values in sorted(totals.items()):
        n = sum(values.values())
        yield dict(work_id=work_id, domain=domain, left_id=identifier('m', left),
                   right_id=identifier('m', right), blocks=n, left_wins=values['left_wins'],
                   right_wins=values['right_wins'], ties=values['ties'],
                   left_point=(values['left_wins'] + .5 * values['ties']) / n,
                   weight=1 / counts[work_id, domain])


def tables(blocks, metadata):
    """IDs use the linked work index. Keep the representative publication ID separately."""
    aliases = {}
    for work in metadata['works']:
        for version in work['versions']:
            source = version.get('libraryId', version['id'])
            if aliases.setdefault(source, work['id']) != work['id']:
                raise ValueError('Non-unique source ID: ' + source)
    source_info = {s['id']: s for s in metadata['sources']}
    catalog = {s['name']: s for s in metadata['catalog']}
    labels, domains = defaultdict(set), defaultdict(set)
    experiments, results, metrics = [], [], []
    occurrences = Counter()
    dimensions = ('domain', 'task', 'dataset', 'metric', 'direction', 'preprocessing',
                  'split', 'candidates', 'language', 'backbone', 'trainingCondition')
    if len(blocks) != len(metadata['blocks']):
        raise ValueError('Block count differs from source metadata')
    for b, details in zip(blocks, metadata['blocks']):
        work_id = aliases[b['work']]
        if (aliases[b['source']] != work_id or details['source'] != b['source']
                or details['table'] != b['table']):
            raise ValueError('Source ID or table mismatch in ' + b['url'])
        if (b.get('inferredFields') or []) != (details.get('inferredFields') or []):
            raise ValueError('Protocol inference flags differ in ' + b['url'])
        if bool(details.get('panelAxis')) != bool(details.get('panelValue')):
            raise ValueError('Incomplete table setting for ' + b['source'])
        domains[work_id].add(b['domain'])
        metrics.append((work_id, b))
        key = (b['source'], b['table'], identity_page(b['source'], b['table'], details['page']), *(b[k] for k in dimensions))
        occurrences[key] += 1
        eid = identifier('e', *key, occurrences[key])
        source = source_info[b['source']]
        experiments.append(dict(
            experiment_id=eid, work_id=work_id, publication_id=b['work'], source_id=b['source'],
            source_url=b['url'], source_table=b['table'], pdf_page=details['page'],
            source_version=source.get('sourceVersion'), version_basis=source.get('sourceVersionBasis'),
            pdf_sha256=source.get('pdfSha256'), status=source.get('curationStatus', 'legacy'),
            extractor=(source.get('extractionModel') or {}).get('resolved'),
            reported_dataset=b['reported'], reported_metric=details.get('reportedMetric'),
            reported_task=details.get('reportedTask'), inferred_fields=details.get('inferredFields') or [],
            panel_axis=details.get('panelAxis'), panel_value=details.get('panelValue'),
            population_flag=details.get('populationFlag'),
            experiment_origins=b['experimentOrigins'],
            **{('training_condition' if k == 'trainingCondition' else k): b[k] for k in dimensions}))
        if len(b['rows']) != len(details['rows']):
            raise ValueError('Result count differs from source metadata')
        for (name, value), raw in zip(b['rows'], details['rows']):
            if name != raw['name'] or value != raw['value']:
                raise ValueError('Misaligned source coordinate in ' + b['url'])
            label = raw.get('label')
            if label:
                labels[name].add(label)
            else:
                labels.setdefault(name, set())
            results.append(dict(experiment_id=eid, model_id=identifier('m', name),
                                label=label, value=float(value), source_row=raw.get('row'),
                                source_column=raw.get('column'), source_address=raw.get('address'),
                                score_url=raw.get('scoreUrl'), score_table=raw.get('scoreTable')))
    models = []
    for name in sorted(labels):
        entry = catalog.get(name, {})
        origin = entry.get('url') if entry.get('originVerified') else None
        models.append(dict(model_id=identifier('m', name), name=name, labels=sorted(labels[name]),
                           family=entry.get('family'), origin_url=origin,
                           origin_status='verified' if origin else 'pending'))
    works = []
    for w in metadata['works']:
        versions = [dict(id=v['id'], title=v['title'], venue=v['venue'], year=v['year'],
                         status=v['status'], url=v['url'], library_id=v.get('libraryId'),
                         pending=bool(v.get('possibleVersions')), partial=bool(v.get('scopedReview')))
                    for v in w['versions']]
        works.append(dict(work_id=w['id'], title=versions[0]['title'],
                          domains=sorted(domains.get(w['id'], set())), versions=versions))
    return dict(works=works, models=models, experiments=experiments, results=results,
                comparisons=list(oriented_pairs(metrics)))


def write_tables(folder, records):
    import pyarrow as pa
    import pyarrow.parquet as pq
    for name, rows in records.items():
        if not rows:
            raise ValueError('Empty release table: ' + name)
        with (folder / (name + '.jsonl')).open('w', encoding='utf-8') as out:
            for row in rows:
                out.write(encode(row) + '\n')
        # Explicit list types also retain empty lists in cohorts without any confirmed reuse.
        cols = {}
        for k, first in rows[0].items():
            dtype = pa.list_(pa.string()) if isinstance(first, list) and k != 'versions' else None
            col = pa.array([r[k] for r in rows], type=dtype)
            cols[k] = col.cast(pa.string()) if pa.types.is_null(col.type) else col
        pq.write_table(pa.table(cols), folder / (name + '.parquet'), compression='zstd')


def header_coordinates(experiments, results, folder, *, verify=False, linked=False):
    """Attach or verify point-in-time PDF locators without changing source fields.

    Use the original dataset string to retain the encoder panel and filter on
    split where the table repeats an identical header for a second population.
    """
    plan = json.loads((folder/'addresses.json').read_bytes())
    scores = json.loads((folder/'observations.json').read_bytes())
    idx = defaultdict(list)
    for exp in experiments:
        idx[exp['source_id'],exp['source_url'],exp['source_table'],
            exp['reported_dataset'],exp['metric']].append(exp)
    expected = {}
    preview = {}
    for panel in plan:
        url = panel['url']
        primary = panel['graphUrl'] if linked else url
        for dataset,methods in panel['rows'].items():
            for method,coords in methods.items():
                for metric,(line,token) in zip(('NDCG@10','NDCG@20'),coords,strict=True):
                    candidates = idx[panel['work'],primary,panel['table'],dataset,metric]
                    found = [e for e in candidates if e['split']==panel.get('split',e['split'])
                             and ('backbone' not in panel or e['backbone']==panel['backbone'])]
                    if len(found)!=1:
                        raise ValueError(f'Ambiguous PDF header at {url} {dataset} {metric}')
                    key = found[0]['experiment_id'],identifier('m',method)
                    if key in expected:
                        raise ValueError(f'Duplicate PDF header for {key}')
                    printed = scores[url][f'{line}:{token}']
                    value = float(printed)
                    if not math.isfinite(value):
                        raise ValueError(f'Invalid PDF score at {url}')
                    expected[key] = (panel['sha256'],line,token,value)
                    if linked:
                        row = preview.setdefault(key[0],dict(url=url,table=panel['sourceTable'],values={}))
                        if row['url']!=url or row['table']!=panel['sourceTable']:
                            raise ValueError('Preprint cells in one block must use the same PDF panel')
                        row['values'][method] = printed
    for result in results:
        match = expected.pop((result['experiment_id'],result['model_id']),None)
        digest,line,token,score = match or (None,None,None,None)
        agrees = score==result['value'] if match else None
        if linked:
            row = preview[result['experiment_id']] if match else {}
            fields = dict(preprint_url=row.get('url'), preprint_table=row.get('table'),
                          preprint_pdf_sha256=digest, preprint_line=line, preprint_token=token,
                          preprint_value=score, preprint_agrees=agrees)
        else:
            fields = dict(header_pdf_sha256=digest, header_line=line, header_token=token,
                          header_agrees=agrees)
        if verify:
            if any(result[k]!=v for k,v in fields.items()):
                raise ValueError('PDF coordinate mismatch for '+result['experiment_id'])
        else:
            result.update(fields)
    if expected:
        raise ValueError('Unlinked PDF coordinates in results')
    return preview
