"""Historical nominations chosen before looking at held-out methods."""
from collections import defaultdict
from hashlib import sha256
from itertools import combinations
import json
from math import comb

import numpy as np
from validate_rankings import PROTOCOL, block_pairs, comparisons, specified
from www_shortlist import (METHODS, QUARTERS, MIN_CANDIDATES, SCORE_TOLERANCE, REPEATS, SEED,
                           fit_history, summarize)

LIST_SIZE = 3


def key(block, scope):
    if scope == 'strict':
        if block.get('inferredFields') or not all(specified(block[k]) for k in
                                                   ('dataset','split','candidates','preprocessing')):
            return None
        return tuple(block[k] for k in PROTOCOL)
    fields = ('domain','task','dataset') if scope=='dataset' else ('domain','task')
    return tuple(block[k] for k in fields) if all(specified(block[k]) for k in fields) else None


def nomination_lists(blocks):
    """No held-out values, method names or authors enter the candidate choice."""
    history=defaultdict(list)
    opponents=defaultdict(set)
    for row in comparisons(blocks):
        history[row[0]].append(row)
        a,b = row[1:3]
        opponents[a].add(b)
        opponents[b].add(a)
    scores,_=fit_history(history, set())
    if len(scores)<MIN_CANDIDATES:
        return None
    def select(names, i):
        remaining = set(names)
        chosen = []
        for _ in range(LIST_SIZE):
            best = max(scores[n][i] for n in remaining)
            winner = min((n for n in remaining if best-scores[n][i] <= SCORE_TOLERANCE),
                         key=lambda n:sha256(n.encode()).digest())
            chosen.append(winner)
            remaining.remove(winner)
        return tuple(chosen)

    pools = {'all': frozenset(scores),
             'established': frozenset(n for n,s in scores.items() if s[1]>=3 and len(opponents[n])>=3)}
    return {p:(names, {m:select(names,i) for i,m in enumerate(METHODS)})
            for p,names in pools.items() if len(names)>=LIST_SIZE}


def first_choice(lists):
    names, rankings = lists['all']
    return names, tuple(rankings[m][0] for m in METHODS)


def nominate(blocks):
    lists = nomination_lists(blocks)
    return first_choice(lists) if lists else None


def recorded_hits(block, lists):
    """Keep absent nominations in the denominator. They have no recorded hit."""
    if 'established' not in lists:
        return None
    familiar = {n:v for n,v in block['rows'] if n in lists['all'][0]}
    if len(familiar)<MIN_CANDIDATES:
        return None
    best = {'higher':max,'lower':min}[block['direction']](familiar.values())
    leaders = {n for n,v in familiar.items() if v==best}
    out = {}
    for pool, (names, ranked) in lists.items():
        for size in (1, LIST_SIZE):
            for event, target in [('present',set(familiar)), ('best',leaders)]:
                # Uniform sampling without replacement from the historical pool.
                uniform = 1 - comb(len(names-target),size) / comb(len(names),size)
                out[pool,size,event] = [float(bool(set(ranked[m][:size]) & target))
                                        for m in METHODS] + [uniform]
    return out


def hit_summary(records, eligible):
    result = dict(eligibleWorks=len(set(eligible)), works=len(records), blocks=sum(map(len,records.values())))
    if not records:
        return result
    names = (*METHODS,'uniform')
    works = sorted(records)
    draws = np.random.default_rng(SEED).integers(len(works),size=(REPEATS,len(works)))
    def paired(x):
        limits = np.quantile(x[draws].mean(axis=1), [.025,.975]).tolist() if len(x)>1 else None
        return dict(difference=float(x.mean()), work95=limits)

    # Each block contributes once to every rule, including zero-hit blocks.
    means = {}
    for pool, size, event in sorted(records[works[0]][0]):
        key = pool,size,event
        values = np.asarray([np.mean([b[key] for b in records[w]],axis=0) for w in works])
        means[key] = values
        group = result.setdefault(pool,{}).setdefault(str(size),{})
        group[event] = dict(mean=dict(zip(names,values.mean(axis=0).tolist())),
                            worksWithHit={m:int((values[:,i]>0).sum()) for i,m in enumerate(METHODS)},
                            paired={f'{names[i]}-{names[j]}':paired(values[:,i]-values[:,j])
                                    for i,j in combinations(range(len(names)),2)})
    result['establishedMinusAll'] = {
        str(k):{m:paired(means['established',k,'best'][:,i]-means['all',k,'best'][:,i])
                for i,m in enumerate(names)} for k in (1,LIST_SIZE)}
    result['workSupport'] = [
        dict(work=w, blocks=len(records[w]), bestHits={
            pool:{m:sum(int(b[pool,LIST_SIZE,'best'][i]) for b in records[w])
                  for i,m in enumerate(METHODS)} for pool in ('all','established')}) for w in works]
    return result


def observed(block, names, picks):
    rows=[row for row in block['rows'] if row[0] in names]
    if len(rows)<MIN_CANDIDATES:
        return (None,)*len(picks)
    points=defaultdict(float)
    for left,right,p in block_pairs({**block,'rows':rows}):
        points[left]+=p
        points[right]+=1-p
    return tuple(points[n]/(len(rows)-1) if n in points else None for n in picks)


def evaluate(blocks, metadata, clusters, scope):
    targets, common, decisions = [], [], []
    list_decisions = []
    hits = defaultdict(lambda:defaultdict(list))
    available={m:defaultdict(list) for m in METHODS}
    overlaps=set()
    for start,end in zip(QUARTERS,QUARTERS[1:]):
        training=defaultdict(list)
        for b in blocks:
            _,updated,authors=metadata[b['work']]
            k=key(b,scope)
            if updated<start and authors and k:
                training[k].append(b)
        if not training:
            continue
        model={}
        for k,history in sorted(training.items()):
            result=nomination_lists(history)
            if result is None:
                continue
            names,picks=first_choice(result)
            works={b['work'] for b in history}
            authors=set().union(*(metadata[w][2] for w in works))
            model[k]=(result,authors,{clusters[w] for w in works})
            decisions.append([str(start),k,len(names),picks])
            if scope=='task' and 'established' in result:
                list_decisions.append([str(start),k,{p:[len(ns),rank] for p,(ns,rank) in result.items()}])
        for b in blocks:
            work=b['work']
            published,_,authors=metadata[work]
            if not start<=published<end:
                continue
            targets.append(b)
            decision=model.get(key(b,scope))
            if decision is None or not authors:
                continue
            lists,seen,links=decision
            if authors&seen or clusters[work] in links:
                overlaps.add(work)
                continue
            names,picks=first_choice(lists)
            if scope=='task' and (events := recorded_hits(b,lists)) is not None:
                hits['both'][work].append(events)
                hits[b['domain']][work].append(events)
            scores=observed(b,names,picks)
            for m,s in zip(METHODS,scores):
                if s is not None:
                    available[m][work].append(s)
            if None not in scores:
                common.append((work,scores,sum(n in names for n,_ in b['rows']),False))
    def detail(group):
        means=[sum(v)/len(v) for v in group.values()]
        return dict(works=len(group), blocks=sum(map(len,group.values())),
                    mean=sum(means)/len(means) if means else None)
    matched=summarize(targets,common,include_work_support=True)
    del matched['blocksWithDisconnectedCandidates']
    report = dict(historyDecisions=len(decisions),choicesSha256=sha256(json.dumps(decisions).encode()).hexdigest(),
                worksWithOverlapInAnyContext=len(overlaps),observed={m:detail(g) for m,g in available.items()},
                common=matched)
    if scope=='task':
        report['lists'] = dict(budget=LIST_SIZE, choicesSha256=sha256(json.dumps(list_decisions).encode()).hexdigest(),
                               choices=list_decisions, groups={
            d:hit_summary(hits[d],[b['work'] for b in targets if d=='both' or b['domain']==d])
            for d in ['both', 'Recommendation', 'Search']})
    return report


def fixed_pool(blocks,metadata,clusters):
    valid=[b for b in blocks if b['work']==b['source'] and b['work'] in metadata]
    return {scope:evaluate(valid,metadata,clusters,scope) for scope in ('task','dataset','strict')}
