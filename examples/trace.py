"""Follow a Pairwise CSV experiment to both printed scores, optionally reading a local PDF."""
import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from www_pdf_text import DECIMAL, physical_page
from www_edition_history import COLS, OLD, NEW, WORK

DATA = Path(__file__).resolve().parents[1] / 'data'


def rows(table):
    with (DATA / (table+'.jsonl')).open('rb') as stream:
        yield from map(json.loads, stream)


def outcome(names, scores, direction):
    if direction not in ('higher','lower'):
        raise ValueError('Missing optimization direction')
    x,y = map(lambda value: Decimal(str(value)), scores)
    if not (x.is_finite() and y.is_finite()):
        raise ValueError('Non-finite score')
    return 'tie' if x==y else names[0] if (x>y)==(direction=='higher') else names[1]


def readings(exp, name, r):
    # The score-specific locator can override the experiment's primary table.
    for key,folder in [('header','headers'), ('preprint','counterparts')]:
        digest = r[key+'_pdf_sha256']
        if not digest:
            continue
        if key=='header':
            url = r['score_url'] or exp['source_url']
            table = r['score_table'] or exp['source_table']
        else:
            url,table = r['preprint_url'],r['preprint_table']
        line,token = r[key+'_line'],r[key+'_token']
        observed = json.loads((DATA/folder/'observations.json').read_bytes())
        text = observed[url][f'{line}:{token}']
        if key=='preprint' and Decimal(text)!=Decimal(str(r['preprint_value'])):
            raise ValueError('Different linked score')
        if (Decimal(text)==Decimal(str(r['value']))) != r[key+'_agrees']:
            raise ValueError('Agreement flag differs from the frozen reading')
        yield url,table,digest,line,token,text
    if exp['source_id']==WORK and exp['source_table']=='Table 2':
        history = json.loads((DATA/'counterparts/edition-history.json').read_bytes())
        i = COLS.index((exp['dataset'],exp['metric']))
        for v,labels in [('v2',OLD),('v3',NEW)]:
            if name in labels:
                h = history[v]
                yield h['url'],h['table'],h['sha256'],h['firstLine']+labels.index(name),i+1,h['rows'][name][i]


def trace(experiment, left, right, pdf=None):
    if left == right:
        raise ValueError('Choose two different model names')
    exp, = [e for e in rows('experiments') if e['experiment_id']==experiment]
    names = {m['model_id']:m['name'] for m in rows('models')}
    values = {names[r['model_id']]:r for r in rows('results') if r['experiment_id']==experiment}
    if not {left,right} <= values.keys():
        raise ValueError('Both canonical models must appear in this experiment')
    pair = (left,right)
    print('Work', exp['work_id'], 'representative', exp['publication_id'], 'source', exp['source_id'])
    print(exp['source_table'], exp['reported_dataset'], exp['reported_metric'], exp['direction'], exp['source_url'])
    print('Extraction version basis', exp['version_basis'])
    digest = sha256(pdf.read_bytes()).hexdigest() if pdf else None
    panels = {}
    for name in pair:
        r = values[name]
        locator = r['score_url'] or exp['source_url']
        print(name, 'label', r['label'], 'stored', r['value'], r['score_table'] or exp['source_table'], locator)
        found = False
        for url,table,sha,line,token,text in readings(exp, name, r):
            if min(line,token)<1 or not DECIMAL.fullmatch(text):
                raise ValueError('Invalid PDF coordinates or decimal')
            panel = panels.setdefault((url,table,sha),{})
            cell = (line,token,text)
            if panel.setdefault(name,cell)!=cell:
                raise ValueError('Conflicting readings in one edition')
            found = True
        if not found:
            print(name, 'no checked PDF address')
    verified = False
    for (url,table,sha), cells in panels.items():
        print('Checked copy', table, url)
        lines = None
        if digest==sha and len(cells)==2:
            page = re.search(r'#page=([1-9]\d*)$',url)
            if not page:
                raise ValueError('Missing physical PDF page')
            lines = physical_page(pdf.resolve(),page[1]).split('\n')
            verified = True
            print('Reading local PDF',sha)
        for name,(line,token,text) in cells.items():
            if lines is not None:
                tokens = DECIMAL.findall(lines[line-1]) if line<=len(lines) else []
                if token>len(tokens) or tokens[token-1]!=text:
                    raise ValueError('PDF text at the recorded address differs from the frozen reading')
            print(name, 'score',text, 'line',line, 'decimal token',token)
        if len(cells)==2:
            print('Copy outcome',outcome(pair,[cells[n][2] for n in pair],exp['direction']))
        else:
            print('No mapped pair in this copy')
    if pdf and not verified:
        raise ValueError('Both cells require the checked PDF hash for this edition')
    return outcome(pair,[values[n]['value'] for n in pair],exp['direction'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment', default='e_767cf0f61ee00d60bd970d49')
    parser.add_argument('--left', default='SKNN')
    parser.add_argument('--right', default='Pop')
    parser.add_argument('--pdf', type=Path, help='Local PDF of the checked edition. Requires Poppler.')
    args = parser.parse_args()
    print('Block outcome', trace(args.experiment, args.left, args.right, args.pdf))
