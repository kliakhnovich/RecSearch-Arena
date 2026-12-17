"""Keep direct shared-name exclusions without releasing per-author identifiers."""
from collections import defaultdict
import json

FIELDS = ('arxivId', 'published', 'updated')


def rows(path):
    for line in path.read_text(encoding='utf-8').splitlines():
        if line.strip():
            yield json.loads(line)


def normalized_names(row):
    return frozenset(' '.join(s.casefold().split()) for s in row.get('authors') or [] if s.strip())


def write_manifest(path, input_file, ids):
    """Project the private source before looking for overlaps. Keep manifest order."""
    selected, by_name = {}, defaultdict(set)
    for row in rows(input_file):
        work = 'arxiv:' + row['arxivId']
        if work not in ids:
            continue
        if work in selected or 'authorOverlaps' in row:
            raise ValueError(f'Expected a unique source record for {work}')
        names = normalized_names(row)
        selected[work] = {k: row[k] for k in FIELDS}, names
        for name in names:
            by_name[name].add(work)
    with path.open('w', encoding='utf-8') as out:
        for work, (record, names) in selected.items():
            peers = {w for name in names for w in by_name[name] if w != work}
            record['authorOverlaps'] = sorted(peers) if names else None
            out.write(json.dumps(record, separators=(',', ':')) + '\n')


def author_records(path, *, public_only=False):
    """Return membership keys for presence, intersection and union tests only.

    A pair gets one shared key, regardless of how many names matched. Using
    neighbours themselves as keys would turn A-B-C into a false A-C overlap.
    """
    data = list(rows(path))
    if not public_only and not any('authorOverlaps' in row for row in data):
        for row in data:
            yield row, normalized_names(row)
        return

    graph = {}
    for row in data:
        if set(row) != {*FIELDS, 'authorOverlaps'}:
            raise ValueError('Unexpected public date fields')
        work = 'arxiv:' + row['arxivId']
        peers = row['authorOverlaps']
        if work in graph or (peers is not None and (
                not isinstance(peers, list) or not all(isinstance(p, str) for p in peers)
                or work in peers or peers != sorted(set(peers)))):
            raise ValueError(f'Invalid overlap list for {work}')
        graph[work] = peers
    for row in data:
        work = 'arxiv:' + row['arxivId']
        peers = graph[work]
        if peers is None:
            yield row, frozenset()
        elif not peers:
            # Observed author list with no shared names. Keep this work eligible.
            yield row, frozenset([(work, work)])
        else:
            if any(work not in (graph.get(peer) or ()) for peer in peers):
                raise ValueError(f'Unreciprocated overlap for {work}')
            yield row, frozenset(tuple(sorted((work, peer))) for peer in peers)
