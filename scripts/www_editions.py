"""Audit paper-scoped Amazon labels and measure sensitivity to edition matching."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
from www_retrieval import before_retrieval


def encoded(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()


def restore(raw, register):
    """Undo only logged labels and their inference flags, preserving raw number bytes."""
    if sha256(raw).hexdigest() != register['blocksSha256']:
        raise ValueError('Unexpected edition audit input')
    edits = {}
    seen = set()
    for entry in register['sources']:
        source, version = entry['source'], entry['version']
        if (source in seen or not re.fullmatch(r'\d{4}\.\d{5}v\d+', version)
                or version.split('v')[0] != entry['listedVersion'].split('v')[0]
                or not re.fullmatch('[a-f0-9]{64}', entry['pdfSha256'])):
            raise ValueError('Ambiguous source or edition')
        seen.add(source)
        for edit in entry['labels']:
            key = source, edit['reported']
            if (key in edits or edit['blocks'] <= 0 or not edit['current'].startswith('Amazon 2023 ')
                    or edit['current'] == edit['previous'] or type(edit['inferred']) is not bool):
                raise ValueError('Invalid edition correction')
            edits[key] = edit
    counts = Counter()

    def undo(match):
        # Restore just the metadata prefix. Leave all numeric rows byte-identical.
        meta = json.loads(match[0] + b'}')
        key = meta['source'], meta['reported']
        edit = edits.get(key)
        if edit is None:
            return match[0]
        flags = meta['inferredFields']
        if meta['dataset'] != edit['current'] or flags.count('datasetEdition') != int(edit['inferred']):
            raise ValueError('Unexpected edition label or inference flag')
        meta['dataset'] = edit['previous']
        if edit['inferred']:
            flags.remove('datasetEdition')
        counts[key] += 1
        return encoded(meta)[:-1]

    previous = re.sub(rb'\{"work":.*?(?=,"rows":\[)', undo, raw)
    if counts != {k: v['blocks'] for k, v in edits.items()}:
        raise ValueError('Missing or duplicated edition assignments')
    if sha256(previous).hexdigest() != register['priorBlocksSha256']:
        raise ValueError('Unrelated evidence changed during edition audit')
    return previous


def before_editions(raw, data):
    raw = before_retrieval(raw, data)
    path = data / 'editions/amazon.json'
    if path.is_file():
        register = json.loads(path.read_bytes())
        if sha256(raw).hexdigest() == register['blocksSha256']:
            return restore(raw, register)
    return raw


def supported_groups(curve):
    """Keep groups with at least two strictly positive and two negative work votes."""
    groups = []
    for row in curve[-1]['groups']:
        votes = row['margins']
        left = sorted(w for w, v in votes.items() if v > 0)
        right = sorted(w for w, v in votes.items() if v < 0)
        if min(len(left), len(right)) >= 2:
            groups.append(dict(pair=row['pair'], protocol=row['protocol'], left=left, right=right,
                               tied=sorted(w for w, v in votes.items() if v == 0)))
    if len(groups) != curve[-1]['twoWorksPerSide']:
        raise ValueError('Work votes do not reproduce the strict disagreement count')
    return groups


def report(raw, register):
    from www_statistics import conflict_curve, indexed_pairs
    from www_matched import matched
    from www_panels import matching_panels

    def recommendation(blob):
        return [b for b in json.loads(blob) if b['domain'] == 'Recommendation']

    previous = recommendation(restore(raw, register))
    current = recommendation(raw)
    changes = [r for s in register['sources'] for r in s['labels']]
    out = dict(inspected=len(register['sources']), corrected=sum(bool(s['labels']) for s in register['sources']),
               labels=len(changes), blocks=sum(r['blocks'] for r in changes),
               inferred=sum(r['blocks'] for r in changes if r['inferred']), scenarios={})
    # Eliminate every Amazon-prefixed label, including Amazon-Book and combined
    # tasks, to avoid assuming that unversioned labels denote the same release.
    outside = [b for b in current if not re.match(r'^Amazon\b', b['dataset'], re.I)]
    for name, blocks in [('before', previous), ('current', current), ('withoutAmazonPrefix', outside)]:
        pairs = indexed_pairs(blocks)
        curve = conflict_curve(blocks, pairs)
        summary = {row['stage']: {k: row[k] for k in ('pairs','works','strata','conflictingStrata','twoWorksPerSide')}
                   for row in curve if row['stage'] in ('dataset','conditions')}
        summary.update(blocks=len(blocks), works=len({b['work'] for b in blocks}),
                       switches=matched(blocks)['all'])
        out['scenarios'][name] = summary
        if name == 'current':
            out['strict'] = supported_groups(curve)
            for key, threshold in [('withoutPanelMatches', 6), ('fourCoordinates', 4)]:
                omitted, reports = matching_panels(blocks, pairs, min_shared=threshold)
                remaining = {(a,b): [(i,v) for i,v in rows if (i,a,b) not in omitted]
                             for (a,b),rows in pairs.items()}
                reduced = conflict_curve(blocks, remaining)
                out[key] = dict(omitted=len(omitted), strata=reduced[-1]['strata'],
                                disagreements=reduced[-1]['conflictingStrata'],
                                strict=supported_groups(reduced))
                if threshold == 4:
                    out[key]['additionalMatches'] = [r for r in reports if r['matchedCells'] < 6]
    return out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('blocks', type=Path)
    parser.add_argument('register', type=Path)
    parser.add_argument('--pdf-dir', type=Path, help='Local copies named by versioned arXiv ID')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    register = json.loads(args.register.read_bytes())
    result = report(before_retrieval(args.blocks.read_bytes(), args.register.parent.parent), register)
    if args.pdf_dir:
        for record in register['sources']:
            path = args.pdf_dir / (record['version'] + '.pdf')
            if sha256(path.read_bytes()).hexdigest() != record['pdfSha256']:
                raise ValueError('Wrong PDF for ' + record['source'])
    args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
