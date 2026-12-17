"""Within-work repetition stress test. Equal printed scores cannot identify runs."""
from collections import defaultdict
from decimal import Decimal

from validate_rankings import Fit, comparisons
from www_influence import check_export, pairs_from_blocks, summarize
from www_matched import matched, summarize as contrast
from www_panels import indexed_pairs
from www_statistics import conflict_curve, direct, top

BASE = ('domain', 'work', 'source', 'dataset', 'metric', 'direction')
SETTINGS = ('task', 'reported', 'preprocessing', 'split', 'candidates', 'language',
            'backbone', 'trainingCondition', 'panelAxis', 'panelValue')


def screen(blocks, pairs, *, broad=False):
    """Keep the largest multiplicity from a single table in the main screen.

    A pair repeated twice in A and three times in B thus keeps three instances.
    The deliberately permissive alternative keeps one, ignoring all SETTINGS.
    Neither rule removes a pair from a work or changes another pair in the block.
    """
    fields = BASE if broad else BASE + SETTINGS
    keys = [tuple(b[k] for k in fields) for b in blocks]
    values = [dict(b['rows']) for b in blocks]
    omitted, works, changes = set(), set(), []
    affected = shares = ties = flips = total = 0
    for (a, b), observations in sorted(pairs.items()):
        by_work = defaultdict(list)
        for i, vote in observations:
            by_work[blocks[i]['domain'], blocks[i]['work']].append((i, vote))
        total += len(by_work)
        for (domain, work), rows in sorted(by_work.items()):
            if len(rows) < 2:
                continue
            groups = defaultdict(list)
            for i, vote in rows:
                groups[keys[i], values[i][a], values[i][b]].append(i)
            repeats = []
            for indices in groups.values():
                if len(indices) < 2:
                    continue
                tables = defaultdict(list)
                for i in sorted(indices, key=lambda x: blocks[x]['id']):
                    tables[blocks[i]['table']].append(i)
                if not broad and len(tables) == 1:
                    continue
                retained = {min(indices, key=lambda x: blocks[x]['id'])} if broad else set(
                    max(tables.values(), key=len))
                omitted.update((i, a, b) for i in indices if i not in retained)
                repeats.append(sorted(blocks[i]['id'] for i in indices))
            if not repeats:
                continue
            works.add(work)
            affected += 1
            keep = [(i, s) for i, s in rows if (i, a, b) not in omitted]
            x = sum(v for _, v in rows)
            y = sum(v for _, v in keep)
            shares += x * len(keep) != y * len(rows)
            if x*y < 0 or bool(x) != bool(y):
                flips += x*y < 0
                ties += bool(x) != bool(y)
                changes.append(dict(domain=domain, work=work, methods=[a, b],
                                    before=direct(blocks, rows)['byBlock'],
                                    after=direct(blocks, keep)['byBlock'],
                                    matches=sorted(repeats)))
    return omitted, dict(workPairs=total, extra=len(omitted), works=sorted(works),
                         affected=affected, changedShares=shares, toOrFromTie=ties,
                         reversed=flips, changes=changes)


def measures(blocks, pairs, omitted, *, broad=False):
    """Recompute the original work weights and direct summaries for retained pairs."""
    obs = {p: [(i,s) for i,s in rows if (i,*p) not in omitted] for p,rows in pairs.items()}
    matches = comparisons(blocks, omitted)
    names, _ = top(Fit(matches), matches, 1.5)
    domain = blocks[0]['domain']
    counts = defaultdict(dict)
    for (a,b), rows in obs.items():
        for i,s in rows:
            v = counts[domain,a,b].setdefault(blocks[i]['work'], [0,0,0])
            v[0 if s>0 else 1 if s<0 else 2] += 1
    summary = summarize(counts)[domain]
    curve = conflict_curve(blocks, obs)
    result = dict(observations=sum(map(len,obs.values())), workPairs=len(matches),
                  topTen=names, supported=summary['supported'], blocksVsShare=summary['blocksVsShare'],
                  blocksVsMajority=len(summary['reversals']), domainConflicts=curve[0]['conflictingPairs'])
    # An arbitrary representative of a broad match could belong to another stratum.
    if not broad:
        result.update(strictStrata=curve[-1]['strata'], strictConflicts=curve[-1]['conflictingStrata'])
    if domain == 'Recommendation':
        result['lightGCNvsSASRec'] = direct(blocks, obs['LightGCN','SASRec'])
    return result


def exclusion(rows, excluded):
    reduced = contrast({work: v for work,v in rows.items() if work not in excluded})
    return {k: reduced[k] for k in ('works','panels','difference','work95') if k in reduced}


# Targeted follow-up of both strict reversals. The tuples are transcriptions
# from the linked proceedings copies. Only the repeated columns were checked.
SOURCES = {
    'Recommendation': ('doi:10.1145/3705328.3748153', ['GMF + R-CE', 'GMF + UDT'],
                       'MovieLens-100K', ['Table 2', 'Table 3'],
                       {'Recall@5': ('0.0501','0.0420'), 'Recall@20': ('0.1196','0.1018'),
                        'NDCG@5': ('0.0628','0.0545'), 'NDCG@20': ('0.0794','0.0696')}),
    'Search': ('doi:10.1145/3805712.3808557', ['BM25', 'Qwen3-Embed-8B'],
               'BrowseComp-Plus', ['Table 3', 'Table 8', 'Table 11'],
               {'Recall': ('0.616','0.470'), 'Accuracy': ('0.572','0.417')}),
}


def check_examples(blocks, report):
    """Check transcribed columns and table coverage, including all occurrences."""
    lookup = {b['id']:b for b in blocks}
    if len(lookup) != len(blocks):
        raise ValueError('Duplicate experiment ID')
    for domain, (work, methods, dataset, tables, values) in SOURCES.items():
        changes = report[domain]['across']['changes']
        case, = (c for c in changes if c['work']==work and c['methods']==methods)
        seen = set()
        for match in case['matches']:
            for key in match:
                b = lookup[key]
                coord = b['metric'], b['table']
                expected = values.get(b['metric'], ())
                scores = dict(b['rows'])
                if (b['work'] != work or b['domain'] != domain or b['dataset'] != dataset or
                        coord in seen or [scores[m] for m in methods] != list(map(Decimal,expected))):
                    raise ValueError('Recheck the printed pair at '+key)
                seen.add(coord)
        if seen != {(m,t) for m in values for t in tables}:
            raise ValueError('Incomplete table coverage for '+work)
        case['sourceCheck'] = dict(dataset=dataset, tables=tables, printed=values)


def study(blocks, data, bands):
    check_export(pairs_from_blocks(blocks), data)
    result = {}
    for domain in sorted({b['domain'] for b in blocks}):
        group = [b for b in blocks if b['domain']==domain]
        pairs = indexed_pairs(group)
        original = measures(group, pairs, set())
        section = result[domain] = dict(original=original)
        if domain == 'Recommendation':
            # Drop whole works rather than forming partial rectangles from different tables.
            rectangles = matched(group)['all']['workCounts']
            increments = {w:[n,c,d] for w,(n,_,_,c,d) in bands.items()}
        for rule in ('across','broad'):
            broad = rule == 'broad'
            omitted, screen_result = screen(group, pairs, broad=broad)
            after = measures(group, pairs, omitted, broad=broad)
            if (original['workPairs'] != screen_result['workPairs'] or
                    after['workPairs'] != original['workPairs'] or
                    original['observations']-after['observations'] != len(omitted)):
                raise ValueError('Within-work exclusions changed the support')
            screen_result['after'] = after
            screen_result['topTenRetained'] = len(set(original['topTen']) & set(after['topTen']))
            if domain == 'Recommendation':
                excluded = set(screen_result['works'])
                screen_result['excludeWorks'] = dict(prefix=exclusion(rectangles,excluded),
                                                     increments=exclusion(increments,excluded))
            section[rule] = screen_result
    check_examples(blocks, result)
    return result
