"""Generate demo notes from the public audit records without changing the evidence."""
import json
from pathlib import Path


def load(path):
    return json.loads(path.read_bytes())


def rows(path):
    with path.open('rb') as stream:
        for line in stream:
            yield json.loads(line)


def training_topics(experiments):
    """Gen-PART v3, pp.8–9. DL-19 was used to train or tune five Table 2 baselines."""
    notes = {}
    for eid, row in experiments.items():
        if (row['source_id'] == 'arxiv:2604.09492' and row['source_table'] == 'Table 2'
                and row['reported_dataset'] == 'TREC-DL 2019'):
            notes[eid] = dict(source=row['source_id'],
                              cautionModels=['Greedy', 'BiCut', 'Choppy', 'AttnCut', 'MtCut'],
                              note='DL-19 topics were used to tune Greedy and train the supervised '
                                   'truncation baselines (Gen-PART v3, p. 8).')
    return notes


def source_notes(root):
    data = root/'data'
    observations = load(data/'holdout/observations.json')
    probes = {}
    for key, check in load(root/'reports/checks.json')['details'].items():
        observation = observations[key]
        probes[key] = dict(first=check['first'], followup=check.get('followup'),
                           sha256=observation['sha256'])
    supplements = {}
    access = load(root/'reports/access.json')
    for key in ('W017','W050'):
        doc = load(data/'source-followup'/(key+'.json'))
        dual = key=='W017'
        count = (access[key]['visual'] if dual else access[key])['matchedCells']
        url = doc['url'] if dual else doc['url']+'#page='+str(doc['pdfPage'])
        supplements[doc['work']] = dict(key=key, page=doc['pdfPage'], table=doc['table'],
            sha256=doc['sha256'], url=url, count=count, mode='blind' if dual else 'visible')
    methods = {r['model_id']:r['name'] for r in rows(data/'models.jsonl')}
    experiments = {e['experiment_id']:e for e in rows(data/'experiments.jsonl')}
    cells = {}
    for r in rows(data/'results.jsonl'):
        eid = r['experiment_id']
        e = experiments[eid]
        copy = supplements.get(e['source_id'])
        if copy and e['source_table']==copy['table']:
            # Both follow-up checks compare the complete set of released rows
            # in their respective tables. www_access rejects any additions.
            item = dict(source=e['source_id'], key=copy['key'])
            address = [None,None,True]
        elif r['header_agrees'] is not None:
            item = dict(source=e['source_id'], sha256=r['header_pdf_sha256'])
            address = [r['header_line'],r['header_token'],r['header_agrees']]
        else:
            continue
        if eid not in cells:
            cells[eid] = dict(**item,methods={})
        target = cells[eid]
        name = methods[r['model_id']]
        if any(target[k]!=v for k,v in item.items()) or name in target['methods']:
            raise ValueError('Ambiguous source check '+eid)
        target['methods'][name] = address
    for copy in supplements.values():
        if sum(len(r['methods']) for r in cells.values() if r.get('key')==copy['key'])!=copy['count']:
            raise ValueError('Follow-up counts disagree for '+copy['key'])
    conditions = load(data/'source-first/conditions.json')
    topic_notes = training_topics(experiments)
    if conditions.keys() & topic_notes.keys():
        raise ValueError('Conflicting protocol notes')
    conditions.update(topic_notes)
    from www_edition_history import demo
    editions = demo(load(data/'counterparts/edition-history.json'),experiments)
    return dict(cells=cells, supplements=supplements, probes=probes, conditions=conditions,
                editions=editions)


def javascript(root):
    return 'window.arenaSourceNotes='+json.dumps(source_notes(root),separators=(',',':'),sort_keys=True)+';\n'


def verify(root):
    content = (root/'prototype/dist/paper-index.js').read_text(encoding='utf-8')
    if not content.endswith(javascript(root)):
        raise ValueError('Demo source notes differ from the release evidence')
