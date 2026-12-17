"""Generate manuscript macros from the same frozen reports shipped with the data."""
import argparse
import json
from pathlib import Path


def missing_work_threshold(counts):
    """Minimum new works to erase a positive mean when observed works are fixed.

    Each rectangle supplies two contrasts per axis. The worst additional work
    changes both cutoff winners but neither dataset winner, for a gap of -1.
    """
    from fractions import Fraction
    from math import ceil
    if not counts or any(n <= 0 or min(d, k) < 0 or max(d, k) > 2*n
                         for n, d, k in counts.values()):
        raise ValueError('Invalid complete-grid counts')
    return max(0, ceil(sum(Fraction(d - k, 2*n) for n, d, k in counts.values())))


def domain_results(stats, blocks):
    """Keep the paired examples and within-domain estimates tied to the same snapshot."""
    def pct(x):
        return f'{100*x:.1f}'

    ex = stats['examples']['Search'][0]
    if (ex['left'], ex['right']) != ('BM25', 'Contriever'):
        raise ValueError('Revisit the retrieval example in Figure 1')
    out = dict(RetrievalWorks=ex['works'], RetrievalBlocks=ex['blocks'],
               RetrievalShare=pct(ex['fractionalLeft']))
    for level in ('Block', 'Work'):
        for label, field in zip('LRT', ('left', 'right', 'tied')):
            out['Retrieval' + level + label] = ex['by' + level][field]

    labels = {}
    margins = {}
    for b in blocks:
        if (b['domain'], b['task'], b['metric'], b['direction']) != (
                'Search', 'Ad-hoc retrieval', 'NDCG@10', 'higher'):
            continue
        scores = dict(b['rows'])
        if not {ex['left'], ex['right']} <= scores.keys():
            continue
        work = b['work']
        labels.setdefault(b['dataset'], set()).add(work)
        x, y = scores[ex['left']], scores[ex['right']]
        margins[work] = margins.get(work, 0) + (x > y) - (x < y)
    if not labels or any(len(ws) > 1 for ws in labels.values()) or 0 in margins.values():
        raise ValueError('Recheck dataset overlap and tied works for BM25 vs Contriever')
    out.update(RetrievalLabels=len(labels), RetrievalMetricWorks=len(margins),
               RetrievalMetricL=sum(v > 0 for v in margins.values()),
               RetrievalMetricR=sum(v < 0 for v in margins.values()))

    for key, prefix in [('10-20', 'SearchSwitch'), ('5-10', 'SearchSmaller')]:
        r = stats['matched']['Search'][key]['all']
        out[prefix+'Works'] = r['works']
        out[prefix+'Dataset'] = pct(r['datasetSwitch'])
        out[prefix+'Cutoff'] = pct(r['cutoffSwitch'])
    shortlist = stats['shortlist']
    for domain, prefix in [('Recommendation', 'Rec'), ('Search', 'Search')]:
        study = shortlist['domainTask']['byDomain'][domain]
        out[prefix+'TestWorks'] = study['scoredWorks']
        out[prefix+'SameWorks'] = shortlist['domainTaskDataset']['byDomain'][domain]['scoredWorks']
        for method, suffix in [('bt', 'BT'), ('frequency', 'Freq'), ('direct', 'Win')]:
            out[prefix+'Test'+suffix] = pct(study['meanFractionalWinRate'][method])
        diff = study['pairedDifferences']['btMinusFrequency']
        out[prefix+'TestGain'] = pct(diff['mean'])
        out[prefix+'TestLo'], out[prefix+'TestHi'] = map(pct, diff['percentile95'])
    return out


def macros(reports, blocks):
    def load(name):
        return json.loads((reports / (name + '.json')).read_bytes())
    s, q, audit = load('statistics'), load('quality'), load('source-audit')['ranking']
    if q['paired']!=q['adjudicated'] or q['paired']!=len(q['details'])-q['coverage'].get('unavailable',0):
        raise ValueError('incomplete PDF audit. Finish the readings or declare source gaps before typesetting')
    if any(s[k] != audit[k] for k in ('works', 'blocks', 'values')) or s['blocks'] != len(blocks):
        raise ValueError('inconsistent release snapshots')
    m = {k.title(): s[k] for k in ('works', 'blocks', 'values', 'models', 'datasets')}
    m.update(Library=q['inventorySize']['library'], Indexed=q['inventorySize']['indexed'],
             Incomplete=audit['incompleteProtocol'], Inferred=sum(bool(b.get('inferredFields')) for b in blocks),
             Tables=audit['tables'],
             ManifestPins=audit['arXivSourcesByVersionBasis']['manifest'], ArxivSources=audit['arXivSources'],
             OriginBlocks=audit['blocksWithConfirmedOrigin'], Draws=s['bootstrap']['Recommendation']['repeats'])
    domains = ('Recommendation', 'Search')
    retention = load('retention')
    all_rows = retention['all']
    if all_rows['all']['blocks'] != len(blocks) or all_rows['all']['ranked'] != s['values']:
        raise ValueError('Different row-retention graph')
    m.update(BestLost=all_rows['strict']['blocks'], RowLost=all_rows['lost']['blocks'])
    for mode, prefix in [('keepBest','Best'), ('keepAllRows','AllRows')]:
        for field in ('supported','reversals'):
            m[prefix + field.title()] = sum(retention[d]['sensitivity'][mode][field] for d in domains)
    reversals = [row for d in domains for row in retention[d]['sensitivity']['keepAllRows']['changedPairs']
                 if (row['before'][0]-row['before'][2])*(row['after'][0]-row['after'][2]) < 0]
    if (m['BestReversals'] or len(reversals) != 1 or reversals[0]['models'] != ['DeepFM', 'DCNv2']
            or reversals[0]['before'][0] >= reversals[0]['before'][2]):
        raise ValueError('Revisit the row retention example in the manuscript')
    for label, key in [('Before', 'before'), ('After', 'after')]:
        left, _, right = reversals[0][key]
        m['DeepFM'+label] = left
        m['DCNv'+label] = right
    for prefix, d in zip(('Rec', 'Search'), domains):
        r, b = s['rq2'][d], s['bootstrap'][d]
        stage = s['rq1'][d][0]
        data = dict(Works=s['domains'][d]['works'], Blocks=s['domains'][d]['blocks'],
                    WorkPairs=s['domains'][d]['workPairs'], Pairs=stage['pairs'], Conflicts=stage['conflictingPairs'],
                    Two=stage['twoWorksPerSide'],
                    Reversals=r['blockVsWorkReversals'], MapReversals=r['workVsBtMapReversals'],
                    BootstrapOverlap=f"{b['meanTop10Overlap']:.1f}",
                    PriorLow=r['priorSigma']['1.0']['overlap'], PriorHigh=r['priorSigma']['2.0']['overlap'],
                    Matched=r['withoutMatchingCells']['omittedBlockPairs'], MatchedOverlap=r['withoutMatchingCells']['overlap'])
        m.update({prefix + key: v for key, v in data.items()})
    rows = []
    for a, b in zip(*(s['rq1'][d] for d in domains), strict=True):
        if a['stage'] != b['stage']:
            raise ValueError('protocol stages differ')
        parts = [a['stage'].capitalize()]
        for x in (a, b):
            parts.extend([str(x['pairs']), str(x['works']), f"{x['conflictingStrata']}/{x['strata']}" if x['strata'] else '--'])
        rows.append(' & '.join(parts) + r' \\')
    m['CurveRows'] = '\n'.join(rows)
    coverage = load('domain-support')
    for prefix, domain in zip(('Rec','Search'), domains, strict=True):
        detail = coverage['domains'][domain]
        curve = {row['stage']: row for row in s['rq1'][domain]}
        repeated = detail['thresholds'][str(s['minWorks'])]
        if (coverage['minWorks'] != s['minWorks'] or detail['works'] != s['domains'][domain]['works']
                or any(repeated[k] != curve['dataset'][k] for k in ('pairs','strata'))):
            raise ValueError('Coverage does not reproduce the dataset row for '+domain)
        m[prefix+'MetricPairs'] = curve['metric']['pairs']
        m[prefix+'DatasetPairs'] = repeated['pairs']
        m[prefix+'Settings'] = detail['settings']
        m[prefix+'Shared'] = detail['withPair']
        m[prefix+'Frequent'] = detail['withTwoFrequentMethods']
    trial = coverage['matchedSizeRecommendation']
    if (trial['works'] != m['SearchWorks'] or sum(trial['histogram'].values()) != trial['draws']
            or m['SearchShared'] != 0 or coverage['searchDLStress']['withPair'] != 0):
        raise ValueError('Revisit the repeated-pair comparison before typesetting')
    m.update(SupportDraws=trial['draws'], SupportMedian=trial['median'],
             SupportLo=trial['central95'][0], SupportHi=trial['central95'][1])
    strict = s['rq1']['Recommendation'][-1]
    m.update(StrictTotal=strict['strata'], StrictConflicts=strict['conflictingStrata'],
             StrictTwo=strict['twoWorksPerSide'], LoneWorks=strict['singletonWorks'])
    editions = load('editions')
    strong, reduced = editions['strict'], editions['withoutPanelMatches']
    def identifiers(rows):
        return {(tuple(r['pair']), tuple(sorted(r['protocol'].items()))) for r in rows}
    if (len(strong) != strict['twoWorksPerSide'] or
            {r['protocol']['dataset'] for r in strong} != {'Amazon 2014 Beauty'} or
            identifiers(strong) != identifiers(reduced['strict']) or
            reduced['omitted'] != s['rq2']['Recommendation']['withoutMatchingCells']['omittedBlockPairs']):
        raise ValueError('Revisit the concentration and overlap claims in RQ1')
    m.update(StrictPairCount=len({tuple(r['pair']) for r in strong}),
             StrictWorkCount=len({w for r in strong for k in ('left','right','tied') for w in r[k]}),
             ReducedTotal=reduced['strata'], ReducedConflicts=reduced['disagreements'])
    short = editions['fourCoordinates']
    if {(tuple(r['pair']), r['protocol']['metric']) for r in short['strict']} != {
            (('BERT4Rec', 'SASRec'), 'NDCG@10'), (('BERT4Rec', 'SASRec'), 'NDCG@20')}:
        raise ValueError('Recheck the short-panel result')
    methods = ('BERT4Rec','Caser','GRU4Rec','HGN','SASRec')
    shared = []
    for source in ('arxiv:2601.17438','doi:10.1145/3773078.3831770'):
        values = {}
        for dataset in ('Amazon 2014 Beauty','Amazon 2014 Pet Supplies'):
            for metric in ('Recall@10','NDCG@10'):
                row, = [b for b in blocks if b['source']==source and b['table']=='Table 2'
                        and b['dataset']==dataset and b['metric']==metric]
                for method in methods:
                    values[method,dataset,metric] = dict(row['rows'])[method]
        shared.append(values)
    if shared[0] != shared[1]:
        raise ValueError('Recheck UniGRec and SODA')
    m.update(ShortPanelScores=len(shared[0]), ShortPanelMethods=len(methods),
             ShortPanelTotal=short['strata'], ShortPanelBoth=len(short['strict']))
    stability=load('influence')
    bright=load('bright')
    if bright['strictFlips'] or bright['equalMeans']!=bright['sharedModels']:
        raise ValueError('Recheck the BRIGHT reproduction description')
    m.update(BrightEqual=bright['equalScores'], BrightTotal=bright['scores'],
             BrightMeans=bright['equalMeans'], BrightSame=bright['sameDirections'],
             BrightDirections=bright['directions'], BrightCrosscheck=bright['linkedScores'])
    for domain,prefix in [('Recommendation','Rec'),('Search','Search')]:
        r=stability[domain]
        if (r['supported']!=m[prefix+'Pairs'] or len(r['reversals'])!=m[prefix+'Reversals']
                or r['sameAfterEveryDeletion']):
            raise ValueError('Recheck the aggregation reversal and deletion claims')
        m[prefix+'ShareReversals']=r['blocksVsShare']
    case=stability['example']
    ex, pair = s['examples']['Recommendation'][:2]
    if (case['works']!=ex['works'] or abs(case['leftShare']-ex['fractionalLeft'])>1e-12
            or case['blockMargin']<=0 or case['without'][case['work']]['blockMargin']>=0
            or any(t['fractionalDirection']!=-1 for t in case['without'].values())):
        raise ValueError('Revisit LightGCN versus SASRec sensitivity')
    m.update(MemLeft=case['counts'][0], MemRight=case['counts'][1],
             OmitLeft=case['withoutCounts'][0], OmitRight=case['withoutCounts'][1],
             ExampleRightShare=f"{100*(1-case['leftShare']):.1f}")
    assert (ex['left'], ex['right']) == ('LightGCN', 'SASRec')
    assert (pair['left'], pair['right']) == ('SASRec', 'BERT4Rec')
    m.update(ExampleBlocks=ex['blocks'], ExampleWorks=ex['works'])
    for k in ('Block', 'Work'):
        for label, field in zip('LRT', ('left', 'right', 'tied')):
            m['Example' + k + label] = ex['by' + k][field]
    for prefix, protocol in [('Full', 'Full catalog'), ('Sampled', 'Sampled candidates')]:
        for label, field in zip(('Wins', 'Losses', 'Ties'), ('left', 'right', 'tied')):
            m[prefix + label] = pair['nextItemNdcg10'][protocol]['byWork'][field]
    for panel in s['rq2']['Recommendation']['matchedPanels']:
        if set(panel['models']) == {'SASRec', 'BERT4Rec'} and set(panel['works']) == {'arxiv:2601.16556','arxiv:2607.23762'}:
            m['RepeatedValues'] = 2 * panel['matchedCells']
    test = s['forward']['test']
    f, g = test['all'], test['noKnownAuthorOrOriginOverlap']
    m.update(BTcorrect=f['btSharedCorrect'], FrequencyCorrect=f['frequencySharedCorrect'],
             DirectCorrect=f['directCorrect'], SharedTotal=f['sharedCovered'], SharedWorks=f['sharedWorks'],
             ForwardTotal=f['total'], NoOverlapCovered=g['btCovered'], NoOverlapTotal=g['total'])
    def pct(x):
        return f'{100*x:.1f}'
    panel = s['matched']['Recommendation']['10-20']
    a, f = panel['all'], panel['specified']
    population = load('population')
    changes = population['changes']
    example = [r for r in population['reversals'] if r['work'] == 'arxiv:2601.18009' and
               (r['left'], r['right']) == ('DeepSeek few-shot-2', 'Mistral few-shot-2')]
    if (len(example) != 1 or population['exampleCells'] != 108 or
            population['blocks'] != len(blocks) or changes.get('lost') or
            example[0]['before'][0] >= example[0]['before'][1] or
            example[0]['after'][0] <= example[0]['after'][1]):
        raise ValueError('Recheck the comparison on denoised profiles')
    m.update(PopulationAffected=changes['affected'], PopulationFlips=changes['reversed'],
             PopulationBlocks=population['flagged'], PopulationScores=population['exampleCells'])
    for condition in ('before', 'after'):
        l, r, _ = example[0][condition]
        m['Population'+condition.title()] = f'{l}--{r}'
    joint = load('joint')
    last = joint['stages']['margin']
    if (joint['stages']['all']['workCounts'] != a['workCounts'] or
            joint['stages']['specified']['workCounts'] != f['workCounts'] or
            last['works'] < 2 or last['influence']['negative'] or last['difference'] <= 0 or
            any(not policy.startswith('Full catalog') for w in last['workCounts']
                for policy in joint['candidateLabels'][w])):
        raise ValueError('Revisit the joint sensitivity statement')
    m.update(JointWorks=last['works'], JointPanels=f"{last['panels']:,}",
             JointDataset=pct(last['datasetSwitch']), JointCutoff=pct(last['cutoffSwitch']),
             JointGap=pct(last['difference']), JointLo=pct(last['work95'][0]),
             JointHi=pct(last['work95'][1]), JointPositive=last['influence']['positive'])
    follow = joint['populationFollowup']
    omitted = follow['withoutTable']['margin']
    if (sum(v[2] for v in last['workCounts'].values()) != 1 or
            sum(v[2] for v in omitted['workCounts'].values()) or
            not follow['experimentIds'] or omitted['works'] != last['works']):
        raise ValueError('Revisit the follow-up on the single cutoff switch')
    m.update(JointOmitted=pct(omitted['difference']))
    labels = panel['labelSensitivity']
    bounds = labels['datasetBounds']
    witness = labels['reverseOrder']
    if len(witness['labels']) != 4 or bounds['3']['lower'] <= 0 or witness['difference'] >= 0:
        raise ValueError('Revisit the manuscript claim about three and four corrupted dataset labels')
    m.update(SwitchLabels=len(labels['omitOne']['dataset']),
             LabelFloor=pct(bounds['3']['lower']), LabelReverse=pct(witness['difference']))
    selection = load('selection')
    if selection['works']!=a['works'] or selection['difference']!=a['difference']:
        raise ValueError('Selection analysis and matched comparison differ')
    collision = selection['conflict']
    broader = selection['filtered']
    added = selection['additions']
    m.update(AddedLimit=added['maxAdded'], AddedWorks=added['additional'],
             AddedFloor=pct(added['lower']), AddedCeiling=pct(added['upper']))
    m.update(ConflictWorks=len(collision['affected']), ConflictFloor=pct(collision['lower']),
             FilteredWorks=len(broader['affected']), FilteredFloor=pct(broader['lower']),
             FilteredCeiling=pct(broader['upper']))
    m.update(SwitchWorks=a['works'], SwitchPanels=a['panels'], DatasetSwitch=pct(a['datasetSwitch']),
             CutoffSwitch=pct(a['cutoffSwitch']), SwitchLo=pct(a['work95'][0]), SwitchHi=pct(a['work95'][1]),
             SwitchDiff=pct(a['difference']), SwitchKnown=f['works'], SwitchKnownDiff=pct(f['difference']))
    corroboration = load('headercheck')
    if corroboration['eligible']!=load('rowcheck')['eligible']:
        raise ValueError('Different inputs in the two PDF checks')
    eligible = corroboration['eligible']
    if any(a['workCounts'].get(w) != v for w,v in eligible['workCounts'].items()):
        raise ValueError('The PDF row check and matched study disagree on the input cohort')
    if (eligible!=corroboration['exact'] or corroboration['exactCells']!=corroboration['cells']
            or corroboration['exactOutcomes']!=corroboration['outcomes']):
        raise ValueError('The full-agreement statement must be revised for this header check')
    raw = corroboration['addressOnly']
    if raw['counts'] != eligible['workCounts']:
        raise ValueError('Address-only reconstruction differs from the graph')
    groups = raw['groups']
    grouped = [w for c in groups['components'] for w in c]
    if len(grouped)!=groups['works'] or sorted(grouped+groups['missing'])!=sorted(raw['counts']):
        raise ValueError('Author component and paper cohorts disagree')
    m.update(RowRead=raw['readWorks'], RowTargets=eligible['works'], RowEligible=eligible['panels'],
             RowDiff=pct(eligible['difference']), RowLo=pct(eligible['work95'][0]),
             RowHi=pct(eligible['work95'][1]),
             GroupWorks=groups['works'], GroupCount=groups['groups'], GroupDiff=pct(groups['difference']),
             GroupLo=pct(groups['group95'][0]),GroupHi=pct(groups['group95'][1]),
             RowTests=corroboration['cells'], RowOutcomes=corroboration['outcomes'])
    counterpart = load('counterparts')
    proceedings, linked = counterpart['eligible'], counterpart['linked']
    if (set(proceedings['workCounts']) & set(eligible['workCounts'])
            or {**proceedings['workCounts'],**eligible['workCounts']} != a['workCounts']):
        raise ValueError('The two source checks must partition the matched cohort')
    m.update(ConfWorks=proceedings['works'], LinkedWorks=linked['tested']['works'],
             LinkedCells=linked['cells'], LinkedDiff=linked['cells']-linked['exactCells'],
             LinkedOutcomes=linked['outcomes'], LinkedFlips=linked['reversed'],
             GapExcluding=pct(counterpart['withoutDiscordantWorks']['difference']))
    if len(counterpart['discordantWorks'])!=1 or linked['tiedInPreprint']:
        raise ValueError('Revise the statement about the single discordant work')
    history = counterpart['editionHistory']
    if (counterpart['discordantWorks'] != [history['work']]
            or {c['method'] for c in history['changed']} != {'MLLMRec'}
            or len([c for c in history['changed'] if c['metric'].startswith('NDCG@')])!=m['LinkedDiff']
            or len(history['changedOutcomes'])!=m['LinkedFlips'] or not history['sameBackboneDifferences']):
        raise ValueError('Revisit the MLLMRec edition follow-up')
    m.update(EarlierCells=history['conferenceMatches'])
    inf = a['influence']
    robust = panel['margin5pct']
    nearby = s['matched']['Recommendation']['5-10']['all']
    m.update(SwitchPositive=inf['positive'], SwitchEqual=inf['equal'], SwitchNegative=inf['negative'],
             MissingThreshold=missing_work_threshold(a['workCounts']),
             SmallerWorks=nearby['works'], SmallerDataset=pct(nearby['datasetSwitch']),
             SmallerCutoff=pct(nearby['cutoffSwitch']),
             SwitchTrimmed=pct(inf['minimumAfterDeletion']['10']),
             MarginWorks=robust['works'], MarginDiff=pct(robust['difference']))
    t = s['shortlist']['domainTask']
    direct = t['pairedDifferences']['btMinusDirect']['influence']
    m.update(DirectEqual=direct['equal'], DirectAhead=direct['positive'], DirectBehind=direct['negative'])
    score = t['meanFractionalWinRate']
    m.update(ShortWorks=t['scoredWorks'], ShortBlocks=t['scoredBlocks'], ShortTotal=t['eligibleWorks'],
             ShortPool=sum(x['eligibleWorks'] for x in t['quarters'] if x['potentialTrainingWorks']),
             ShortBT=pct(score['bt']), ShortRare=pct(score['rare']), ShortFreq=pct(score['frequency']), ShortDirect=pct(score['direct']),
             ShortSpecific=s['shortlist']['domainTaskDataset']['scoredWorks'],
             PairedDraws=s['shortlist']['protocol']['bootstrap']['repeats'])
    for suffix, key in [('Freq', 'btMinusFrequency'), ('Direct', 'btMinusDirect'),
                        ('Rare', 'btMinusRare'), ('Recent', 'btMinusRecent')]:
        diff=t['pairedDifferences'][key]
        m[suffix+'Gain']=pct(diff['mean'])
        m[suffix+'Lo'],m[suffix+'Hi']=map(pct,diff['percentile95'])
    dependency = t['testDependence']
    if dependency['observed']['works'] != t['scoredWorks']:
        raise ValueError('Different test works in cluster sensitivity analysis')
    m['TestGroups'] = dependency['components']
    for suffix, key in [('Freq','btMinusFrequency'), ('Direct','btMinusDirect'),
                        ('Rate','directMinusFrequency'), ('Rare','btMinusRare'), ('Recent','btMinusRecent')]:
        interval = dependency['clusteredPercentile95'][key]
        m['Group'+suffix+'Lo'], m['Group'+suffix+'Hi'] = map(pct, interval)
    for domain, prefix in [('Recommendation', 'Rec'), ('Search', 'Search')]:
        m[prefix+'RareGain'] = pct(t['byDomain'][domain]['pairedDifferences']['btMinusRare']['mean'])
    m['RateGain'] = pct(dependency['observed']['differences']['directMinusFrequency'])
    v1 = s['shortlist']['firstEdition']
    cohort = {row['work'] for row in v1['workSupport']}
    if any(b['sourceVersionBasis']!='manifest' for b in blocks
           if b['work'] in cohort and b['work']==b['source']):
        raise ValueError('Recheck manuscript statement about v1 link provenance')
    m['FirstChecked'] = len(cohort.intersection(eligible['workCounts']))
    m['FirstPool'] = sum(q['eligibleWorks'] for q in v1['quarters'] if q['potentialTrainingWorks'])
    m['UniformLo'],m['UniformHi'] = map(pct,t['versusUniform']['bt']['percentile95'])
    scenarios = [('Both domains', t), ('Recommendation', t['byDomain']['Recommendation']),
                 ('Search', t['byDomain']['Search']), ('Connected only', t['connectedCandidates']),
                 ('v1 links', v1),
                 ('Same dataset', s['shortlist']['domainTaskDataset'])]
    rows = []
    for label, study in scenarios:
        values = study['meanFractionalWinRate']
        row = [label, str(study['scoredWorks'])] + [pct(values[k]) for k in ('frequency', 'rare', 'recent', 'direct', 'bt')]
        rows.append(' & '.join(row) + r' \\')
    m['ChoiceRows'] = '\n'.join(rows)
    interval = scenarios[-1][1]['pairedDifferences']['btMinusFrequency']['percentile95']
    m['SameLo'],m['SameHi'] = map(pct, interval)
    pool=s['historicalPool']
    observed=pool['task']['observed']
    assert pool['task']['common']['eligibleWorks']==m['ShortPool']
    m.update(FixedBT=observed['bt']['works'], FixedFrequency=observed['frequency']['works'],
             FixedDirect=observed['direct']['works'], FixedShared=pool['task']['common']['scoredWorks'],
             FixedDataset=pool['dataset']['common']['scoredWorks'], FixedStrict=pool['strict']['common']['scoredWorks'])
    lists = pool['task']['lists']['groups']['both']
    if lists['eligibleWorks'] != m['ShortPool'] or pool['task']['lists']['budget'] != 3:
        raise ValueError('Check the three-method historical comparison and its work denominator')
    trio = lists['established']['3']
    delta = trio['best']['paired']['bt-frequency']
    m.update(ListWorks=lists['works'], ListBlocks=lists['blocks'],
             ListPresentBT=pct(trio['present']['mean']['bt']),
             ListPresentFreq=pct(trio['present']['mean']['frequency']),
             ListBestBT=pct(trio['best']['mean']['bt']),
             ListBestFreq=pct(trio['best']['mean']['frequency']),
             ListBestDirect=pct(trio['best']['mean']['direct']),
             ListBestUniform=pct(trio['best']['mean']['uniform']),
             ListDelta=pct(delta['difference']), ListLo=pct(delta['work95'][0]), ListHi=pct(delta['work95'][1]))
    checks=load('checks')
    inv=load('inventory')
    groups=inv['byEdition']
    def assessed(field):
        return sum(groups[k][field] for k in ('pinned','repository'))
    corrected=next(b for b in blocks if b['source']=='arxiv:2604.23336' and b['table']=='Figure 6')
    m.update(WholeSample=inv['sample'], WholeRead=inv['read'], WholePinned=groups['pinned']['works'],
             WholeCopies=groups['repository']['works'], WholeAlt=groups['alternate']['works'],
             WholeText=groups['textOnly']['works'], WholeAgreed=assessed('readerPanelAgreement'),
             WholePrimary=assessed('works'), WholeNeg=assessed('negativeRecords'),
             WholeMiss=assessed('missedPositiveWorks'), WholeExtracted=assessed('extracted'),
             WholeAnchors=assessed('exactExamples'), WholePanels=assessed('panels'), WholeRanked=assessed('ranked'),
             CorrectedBars=len(corrected['rows']))
    a, b = checks['arxiv']['first'], checks['sigir-preprint']['first']
    m.update(CheckTarget=a['targets'],CheckExact=a['exact'],CheckRead=a['resolved'],
             CheckWinners=a['winner'], CheckUnknown=a['unresolved'], CheckAlt=b['targets'], CheckAltExact=b['exact'],
             CheckRechecks=sum(c['first']['targets']-c['first']['exact'] for c in (checks['arxiv'],checks['sigir-preprint'])),
             CheckFixed=sum(c['withLocator']['exact']-c['first']['exact'] for c in (checks['arxiv'],checks['sigir-preprint'])))
    pilot = load('pilot-inventory')
    access = load('access')
    followup = access['followup']['all']
    if (access['original']['all']['primary']!=m['WholePrimary'] or followup['sampled']!=m['WholeSample']
            or access['W017']['text']!=access['W017']['visual']):
        raise ValueError('Check whole-work follow-up counts')
    m.update(EditionCount=followup['primary'], ArrowScores=access['W017']['text']['matchedCells'])
    negative, screen = access['original']['negative'], access['negativeScreen']
    if (screen['missed'] != m['WholeMiss'] or screen['unassessed']+m['WholeNeg'] != negative['sampled']
            or negative['primary'] != m['WholeNeg']):
        raise ValueError('Whole-work negative record counts disagree')
    m.update(NegativeDraw=negative['sampled'], NegativeUnknown=screen['unassessed'],
             NegativeWeight=pct(1-negative['weightedAccess']))
    masked = load('screen')['masked']
    extension = load('random-screen')
    negative, controls = [extension['byStatus'][k] for k in ('no_eligible_results','extracted')]
    if negative['missing'] or controls['missing'] or negative['final'].get('eligible') != 1:
        raise ValueError('Revisit the new screen and its figure correction in the manuscript')
    supplement = extension['followup']
    revised = supplement['negatives']
    if revised['reviewed'] != negative['drawn'] or revised['final']['eligible'] != 1:
        raise ValueError('Revisit complete negative review')
    m.update(ScreenRechecked=supplement['reviewed'], ScreenFinalUnclear=revised['final']['needs_review'],
             ScreenFinalExcluded=revised['final']['excluded'], ScreenDraw=negative['drawn'], ScreenControl=controls['drawn'],
             ScreenN=negative['read']+controls['read'],
             ScreenSame=negative['agreement']+controls['agreement'],
             ScreenUnclear=negative['final']['needs_review'], ScreenExcluded=negative['final']['excluded'],
             ScreenRestored=extension['restoredScores'], ScreenAgreed=controls['bothPositive'])
    reach=load('retrieval')
    for stage in ('before','after'):
        subset=[r for r in reach[stage] if r['key'].startswith('X')]
        if len(subset)!=controls['drawn'] or sum(r['eligible'] for r in subset)!=controls['final']['eligible']:
            raise ValueError('Different controls in graph and reader audit')
        m['GraphControl'+stage.title()]=sum(r['eligible'] and r['rankedBlocks']>0 for r in subset)
    m['ControlEligible']=controls['final']['eligible']
    m.update(DirectedNegative=sum(masked['directed'].values()),
             DirectedUncertain=masked['directed']['uncertain'],
             DirectedControls=sum(masked['controls'].values()),
             DirectedFound=masked['controls']['eligible'],
             DirectedRejected=masked['controls']['excluded'])
    h, scope = pilot['counts'], pilot['scope']
    policy = scope['intakeByPolicy']
    m.update(PilotN=h['works'], PilotNegative=h['negative'], PilotAgree=h['sameEligibleSet'],
             PilotRecheck=h['sourceChecks'], PilotEligible=h['eligible'],
             PilotFound=h['eligible']-h['outsideRanking'], PilotUncertain=h['unresolved'],
             PilotTables=scope['numberedTables'],
             PilotNarrow=sum(v.get('eligible', 0) for v in policy.values()),
             PilotIn=policy['extracted']['eligible'], PilotExcluded=scope['broadNotExtracted']['excluded'])
    m.update(domain_results(s, blocks))
    return m


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('reports', type=Path)
    p.add_argument('--blocks', type=Path, default=Path('data/blocks.json'))
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    numbers = macros(args.reports, json.loads(args.blocks.read_bytes()))
    from www_configurations import register, verify_addresses
    root = Path(__file__).resolve().parents[1]
    # The downloadable release also carries the intact audit under artifacts/.
    # The configuration readings, however, ship under data/.
    data = root / 'data' if (root / 'data/blocks.json').is_file() else root / 'artifacts/www2027'
    log = register(data)
    checks = verify_addresses(log, json.loads((data / 'holdout/observations.json').read_bytes()))
    numbers.update(ConfigPanels=checks['panels'], ConfigNew=checks['appearances'],
                   ConfigCells=checks['distinct'],
                   ConfigOld=sum(len(b['rows']) for p in log['panels'].values() for b in p['prior']))
    variants = json.loads((args.reports/'variants.json').read_bytes())
    numbers.update(VariantBlocks=variants['blocks'], VariantBest=variants['higherBest'],
                   VariantScores=variants['restored'], VariantWorks=variants['affectedWorks'])
    from www_refit import findings
    refit = json.loads((args.reports / 'refit.json').read_bytes())
    perturb = findings(refit)
    choices = refit['testChoices']
    direct = choices['btMinus']['direct']
    neutral = choices['btMinus']['neutral']
    numbers.update(DirectDifferent=direct['differentWorks'], DirectSame=direct['sameBlocks'],
                   DirectBTAhead=direct['btAhead'], DirectWinAhead=direct['otherAhead'],
                   DirectNoMirage=f"{100*direct['omitTestWork']['arxiv:2607.23762']:.3f}",
                   NeutralScore=f"{100*choices['neutral']:.1f}", NeutralSame=neutral['sameBlocks'],
                   NeutralGain=f"{100*neutral['mean']:.1f}",
                   NeutralLo=f"{100*neutral['clustered95'][0]:.1f}",
                   NeutralHi=f"{100*neutral['clustered95'][1]:.1f}")
    control = json.loads((args.reports/'pick-controls.json').read_bytes())['summary']['Both']['bt']['count']
    all_picks, subset = control['all'], control['withAlternative']
    if (all_picks['works'] != numbers['ShortWorks'] or all_picks['blocks'] != numbers['ShortBlocks']
            or f"{100 * all_picks['score']:.1f}" != numbers['ShortBT']):
        raise ValueError('Different evaluation cohort in the publication-count check')
    lower, upper = all_picks['clustered95']
    numbers.update(PeerWorks=subset['works'], PeerBlocks=subset['blocks'],
                   PeerScore=f"{100 * all_picks['control']:.1f}", PeerGap=f"{100 * all_picks['difference']:.1f}",
                   PeerLo=f"{100 * lower:.1f}", PeerHi=f"{100 * upper:.1f}",
                   PeerSubsetGain=f"{100 * subset['difference']:.1f}")
    labels = json.loads((args.reports/'choice-labels.json').read_bytes())
    literal = labels['strictFitOnStrictPools']
    numbers.update(LiteralPickWorks=literal['works'], LiteralPickBlocks=literal['blocks'],
                   LiteralPickChanges=labels['changedPicksOnSamePools']['bt'],
                   LiteralPickFreq=f"{100*literal['btMinus']['frequency']:.1f}",
                   LiteralPickWin=f"{100*literal['btMinus']['direct']:.1f}")
    same = perturb['fixedPool']
    low, high = same['deltaPoints']['direct']
    numbers.update(RefitHistories=perturb['trainingWorks'],
                   RefitBlocks=same['baseline']['blocks'], RefitWorks=same['baseline']['works'],
                   RefitChangedWorks=perturb['sensitivity']['bt']['worksWithChanges'],
                   RefitUnique=perturb['sensitivity']['bt']['uniqueChanges'],
                   RefitFreqMin=f"{same['deltaPoints']['frequency'][0]:.1f}",
                   RefitWinLo=f"{low:.1f}", RefitWinHi=f"{high:.1f}")
    intact = json.loads((args.reports / 'intact.json').read_bytes())
    totals = intact['total']
    numbers.update(IntactWorks=len(intact['papers']), IntactControls=len(intact['experimentsInControls']),
                   IntactCells=totals['cells'], IntactExact=totals['exact'],
                   IntactPairs=totals['pairs'], IntactCorrect=totals['correct'],
                   IntactColumns=totals['columns'], IntactTies=totals['sourceTies'])
    first = json.loads((args.reports / 'source-first.json').read_bytes())
    correction = json.loads((data / 'source-first/sample-correction.json').read_bytes())
    numbers['SampleRows'] = len(correction['excluded'])
    limits = json.loads((args.reports / 'audit-limits.json').read_bytes())
    for name, report in [('column', first['all']['works']), ('panel', len(intact['papers']))]:
        if limits[name]['results']['Both']['sampled'] != report:
            raise ValueError('Different sampled work counts')
    panels = limits['panel']['results']['Both']
    numbers.update(FirstComplete=limits['column']['results']['Both']['complete'],
                   IntactComplete=panels['complete'], IntactFrame=panels['frame'],
                   IntactLower=f"{100 * panels['lower95'] / panels['frame']:.1f}")
    original = first['all']
    recall = original['metrics']['outcomeRecall']
    low, high = recall['micro95']
    numbers.update(FirstWorks=original['works'], FirstControls=len(first['works']) - original['works'],
                   FirstPanelMatch=original['matchedPanels'], FirstAgree=first['agreedSequences'],
                   FirstCells=original['counts']['methods'], FirstExact=original['counts']['exact'],
                   FirstCorrect=recall['n'], FirstPairs=recall['d'],
                   FirstMacro=f"{100 * recall['macro']:.1f}", FirstMicro=f"{100 * recall['micro']:.1f}",
                   FirstLo=f"{100 * low:.1f}", FirstHi=f"{100 * high:.1f}",
                   FirstScope=first['scopeCheck']['counts']['correct'],
                   FirstComparable=first['scopeCheck']['counts']['pairs'],
                   FirstResolved=first['withNotes']['counts']['correct'],
                   FirstMatched=original['counts']['matched'],
                   FirstRemovedCorrect=recall['n'] - first['scopeCheck']['counts']['correct'],
                   FirstRecovered=first['withNotes']['counts']['correct'] - first['scopeCheck']['counts']['correct'],
                   FirstFinalMacro=f"{100 * first['withNotes']['metrics']['outcomeRecall']['macro']:.1f}")
    changed = [key for key, row in first['works'].items() if row.get('scopeCheck', {}).get('correct')
               != row.get('withNotes', {}).get('correct')]
    if changed != ['S08']:
        raise ValueError('Recheck the single-backbone recovery claim in the manuscript')
    panels = json.loads((args.reports / 'panel-audit.json').read_bytes())
    across = panels['acrossTables']['total']
    if across['separated'] + across['unresolved'] != across['reversed']:
        raise ValueError('Incomplete accounting of cross-table reversals')
    numbers.update(TableReversals=across['reversed'], TableSeparated=across['separated'],
                   TableGroups=across['pairs'], AllPanelLabels=sum(panels['settings'].values()))
    augmented = panels['recommendation']['withSettings']
    removed = panels['recommendation']['omittingGroups']
    numbers.update(PanelLabels=panels['labeled'], PanelStudies=panels['original']['works'],
                   PanelPairs=panels['original']['pairs'], PanelFlips=panels['original']['reversed'],
                   PanelAugmented=augmented['works'], PanelRemoved=removed['works'],
                   PanelData=f"{100 * augmented['datasetSwitch']:.1f}",
                   PanelCutoff=f"{100 * augmented['cutoffSwitch']:.1f}",
                   PanelRemovedGap=f"{100 * removed['difference']:.1f}")
    axes = panels['axes']['10-20']['strict']
    rates = axes['rates']
    gap = axes['differences']['dataset-metric']
    lo, hi = gap['work95']
    numbers.update(AxisWorks=axes['works'], AxisGroups=axes['groups'],
                   AxisDataset=f"{100*rates['dataset']:.1f}", AxisMetric=f"{100*rates['metric']:.1f}",
                   AxisCutoff=f"{100*rates['cutoff']:.1f}", AxisGap=f"{100*gap['difference']:.1f}",
                   AxisLo=f"{100*lo:.1f}", AxisHi=f"{100*hi:.1f}")
    bands = panels['axes']['10-20']['recallBands']
    band = bands['strict']
    if (sum(bands['eligibility'].values()) != axes['groups']
            or band['groups'] != bands['eligibility']['stable'] + bands['eligibility']['sensitive']):
        raise ValueError('Recall diagnostic cohort changed')
    low, high = band['contrasts']['bandGap']['work95']
    numbers.update(BandWorks=band['works'], BandGroups=f"{band['groups']:,}",
                   PrefixDs=f"{100*band['rates']['prefixDataset']:.1f}",
                   PrefixK=f"{100*band['rates']['prefixCutoff']:.1f}",
                   BandDs=f"{100*band['rates']['bandDataset']:.1f}",
                   BandK=f"{100*band['rates']['bandRank']:.1f}",
                   RecallPrefixGap=f"{100*band['contrasts']['prefixGap']['mean']:.1f}",
                   BandGap=f"{100*band['contrasts']['bandGap']['mean']:.1f}",
                   BandLow=f"{100*low:.1f}", BandHigh=f"{100*high:.1f}")
    cross = json.loads((args.reports / 'cross_protocol.json').read_bytes())['Recommendation']
    exact = cross['exact']
    support = [item['after']['works'] for item in exact['tracked']]
    if (len(support) != numbers['StrictTwo'] or max(support) >= 5
            or cross['original']['switches']['works'] != numbers['SwitchWorks']
            or cross['original']['strict']['strata'] != numbers['StrictTotal']):
        raise ValueError('Recheck cross-protocol support statement')
    low, high = exact['switches']['work95']
    numbers.update(CrossExcluded=exact['flaggedWorks'], CrossPairs=exact['workPairs'],
                   CrossLow=f"{100*low:.1f}", CrossHigh=f"{100*high:.1f}",
                   CrossMin=min(support), CrossMax=max(support),
                   CrossRemain=exact['switches']['works'],
                   CrossGap=f"{100*exact['switches']['difference']:.1f}")
    names = json.loads((args.reports / 'method-names.json').read_bytes())['Recommendation']
    if names['all']['matched']['works'] != numbers['SwitchWorks']:
        raise ValueError('Different starting cohort for the name check')
    strict = names['literal']['matched']
    numbers.update(NameWorks=strict['works'], NameGap=f"{100*strict['difference']:.1f}")
    metrics = json.loads((args.reports / 'metric_consistency.json').read_bytes())
    overlaps = {p['work'] for kind in ('exact','expanded') for pair in cross[kind]['matches']
                for p in pair['panels']}
    if sorted(overlaps) != metrics['overlapWorks']:
        raise ValueError('Different overlap exclusions for the discounted rank analysis')
    bands = metrics['ndcgBands']['10-20']
    precision = metrics['scorePrecision']
    repeats = metrics['withinWork']
    for label, domain in [('Rec','Recommendation'), ('Search','Search')]:
        base = repeats[domain]['original']
        row = repeats[domain]['across']
        reduced = row['after']
        for field, suffix in [('workPairs','WorkPairs'), ('supported','Pairs'),
                              ('domainConflicts','Conflicts'), ('blocksVsMajority','Reversals'),
                              ('blocksVsShare','ShareReversals')]:
            if base[field] != numbers[label+suffix] or reduced[field] != base[field]:
                raise ValueError('Recheck the aggregation results after the within-work screen')
        if (base['topTen'] != reduced['topTen'] or len(base['topTen']) != 10 or
                len(row['changes']) != row['reversed']+row['toOrFromTie']):
            raise ValueError('Recheck the within-work sensitivity statement')
    for key, field in [('Instances','extra'),('Reversals','reversed'),('Ties','toOrFromTie'),
                       ('Affected','affected'),('Total','workPairs')]:
        numbers['Repeat'+key] = sum(v['across'][field] for v in repeats.values())
    restricted = repeats['Recommendation']['across']['excludeWorks']['increments']
    numbers.update(RepeatGap=f"{restricted['difference']*100:.1f}", RepeatWorks=restricted['works'])
    limits = bands['rounding']['bounds']['disjoint']
    early = metrics['ndcgBands']['5-10']['rounding']['bounds']['disjoint']
    numbers.update(PrecisionRestored=precision['restored'], PrecisionRead=f"{precision['checked']:,}",
                   RoundingLo=f"{100*limits[0]:.1f}", RoundingHi=f"{100*limits[1]:.1f}",
                   EarlyRoundingLo=f"{100*early[0]:.1f}", EarlyRoundingHi=f"{100*early[1]:.1f}")
    for label, key in [('Discount','matched'),('ScreenedDiscount','withoutEither')]:
        view = bands[key]
        if view['works'] < 2 or view['works'] != len(view['workCounts']):
            raise ValueError('Revisit support for the discounted rank contrast')
        numbers[label+'Works'] = view['works']
        numbers[label+'Groups'] = f"{view['groups']:,}"
        movement = view['transitions']
        if (movement['order']!=[[1,1],[1,0],[0,0],[0,-1],[-1,-1]] or
                abs(sum(movement['workShares'][1::2])+view['contrasts']['gapChange']['mean'])>1e-10):
            raise ValueError('Check the paired gap decomposition')
        numbers[label+'Crossings'] = len(movement['positiveToNegative'])
        if label == 'Discount':
            numbers[label+'Falls'] = f"{sum(movement['totals'][1::2]):,}"
            for field,value in view['rates'].items():
                numbers[label+field[0].upper()+field[1:]] = f"{100*value:.1f}"
        for name, field in [('Prefix','prefixGap'),('Gap','bandGap'),('Change','gapChange')]:
            effect = view['contrasts'][field]
            lo,hi = effect['work95']
            numbers[label+name] = f"{100*effect['mean']:.1f}"
            numbers[label+name+'Lo'] = f"{100*lo:.1f}"
            numbers[label+name+'Hi'] = f"{100*hi:.1f}"
    prefix = metrics['prefix']
    found = prefix['sources']['cited']
    if (prefix['original'] != metrics['original'] or not found['checks'] or
            found['checks'] != found['matchingChecks']):
        raise ValueError('Revisit prefix checks against the NDCG cohort and cited pages')
    numbers.update(OrderAlerts=len(prefix['warnings']), OrderWorks=prefix['flaggedWorks'],
                   OrderTrials=sum(prefix['checked'].values()), OrderRead=found['checks'],
                   OrderCells=found['distinctCells'], OrderSources=found['works'],
                   OrderGap=f"{100*prefix['withoutFlaggedWorks']['difference']:.1f}")
    screened = metrics['withoutAnyWarnings']
    if metrics['original']['works'] != numbers['SwitchWorks']:
        raise ValueError('Different starting cohort for the metric check')
    cited = metrics['sources']['cited']
    if not cited['checks'] or cited['checks'] != cited['matchingChecks']:
        raise ValueError('Revisit the cited-PDF agreement statement')
    numbers.update(MetricRead=cited['checks'], MetricReadCells=f"{cited['distinctCells']:,}")
    numbers.update(MetricAlerts=metrics['flagged'], MetricTrials=f"{metrics['checked']['HR'] + metrics['checked']['Recall']:,}",
                   MetricFlagWorks=metrics['flaggedWorks'], MetricWorks=metrics['works'],
                   MetricSurvive=screened['works'], MetricGap=f"{100*screened['difference']:.1f}")
    external = json.loads((args.reports / 'transfer.json').read_bytes())
    for key, prefix in [('pdf', 'PdfCheck'), ('html', 'HtmlCheck')]:
        group = external[key]
        full = group['primary']
        numbers[prefix+'Draw'] = group['drawn']
        numbers[prefix+'Works'] = full['works']
        numbers[prefix+'Pairs'] = full['strict']
        names = ('Dataset', 'Cutoff', 'Gap', 'Lo', 'Hi', 'Reduced')
        vals = (full['datasetPct'], full['cutoffPct'], full['gapPoints'],
                *full['interval'], group['withoutMatches']['gapPoints'])
        for name, value in zip(names, vals, strict=True):
            numbers[prefix+name] = f'{value:.1f}'
    numbers['ExternalRepeats'] = len({ref for pair in external['possibleRepeats'] for ref in pair['refs']})
    numbers['ExternalInitial'] = external['html']['initiallyIncluded']
    completion = external['pdfCompletion']
    extra, pooled = completion['additional'], completion['combined']
    if (pooled['strict'] != extra['strict'] + external['pdf']['primary']['strict'] or
            completion['screen'] != completion['drawn'] + external['pdf']['drawn']):
        raise ValueError('Inconsistent extension of the PDF screen')
    numbers.update(ExternalReviewed=completion['screen'] + external['html']['drawn'],
                   PdfExtraDraw=completion['drawn'], PdfExtraWorks=extra['works'],
                   PdfExtraPairs=extra['strict'], PdfExtraDataset=f"{extra['datasetPct']:.1f}",
                   PdfExtraCutoff=f"{extra['cutoffPct']:.1f}", PdfExtraLo=f"{extra['interval'][0]:.1f}",
                   PdfExtraHi=f"{extra['interval'][1]:.1f}",
                   PdfExtraNegative=extra['negative'], PdfExtraGap=f"{extra['gapPoints']:.1f}",
                   PdfAllWorks=pooled['works'], PdfAllGap=f"{pooled['gapPoints']:.1f}")
    hits = external['hitFollowUp']
    if (hits['pages']!=external['pdf']['primary']['works'] or not hits['warnings']
            or hits['withoutWarnings']['works']!=hits['pages']-len(hits['warnings'])):
        raise ValueError('Different external HR sensitivity sample')
    numbers.update(OutsideHitWorks=hits['worksTested'], OutsideHitChecks=hits['tested'],
                   OutsideHitAlerts=hits['flagged'], OutsideHitHolds=len(hits['warnings']),
                   OutsideHitGap=f"{hits['withoutWarnings']['gapPoints']:.1f}")
    ranks = external['rankFollowUp']
    paired = ranks['matched']
    if (ranks['pages'] != pooled['works'] or ranks['tested'] != sum(
            len(m['profiles']) for m in ranks['mapped'].values()) or
            paired['groups'] != sum(ranks['eligibility'][key] for key in ('stable','sensitive'))):
        raise ValueError('Different external rank sample')
    variation = external['datasetChoice']['results']['matched']
    fixed, expanded = variation['sameWorks'], variation['allWorks']
    space = fixed['disjointSelections']
    if (variation['original']['rectangles']!=paired['groups'] or fixed['works']!=paired['works'] or
            space['total']!=sum(space[s] for s in ('negative','zero','positive'))):
        raise ValueError('Different dataset selection frame')
    numbers.update(ChoicePairs=fixed['pairs'],ChoiceMean=f"{100*fixed['pooled'][1]:.1f}",
                   ChoiceTotal=f"{space['total']:,}",ChoicePositive=f"{space['positive']:,}",
                   ExpandedWorks=expanded['works'],ExpandedMean=f"{100*expanded['pooled'][1]:.1f}")
    numbers.update(OutsideRankWorks=ranks['worksTested'], OutsideRankChecks=ranks['tested'],
                   OutsideRankAlerts=ranks['flagged'], OutsideRankHolds=len(ranks['warnings']),
                   OutsideRankReduced=f"{ranks['withoutWarnings']['gapPoints']:.1f}",
                   OutsideMultipleGap=f"{ranks['multipleRectangles']['contrasts']['bandGap']['mean']*100:.1f}",
                   OutsideBandCrossings=len(paired['transitions']['positiveToNegative']),
                   OutsideBandWorks=paired['works'], OutsideBandPairs=paired['groups'],
                   OutsideBandPrefix=f"{paired['contrasts']['prefixGap']['mean']*100:.1f}",
                   OutsideBandGap=f"{paired['contrasts']['bandGap']['mean']*100:.1f}",
                   OutsideBandStable=f"{ranks['stable']['contrasts']['bandGap']['mean']*100:.1f}")
    # Generated definitions referenced by this edition of the manuscript.
    used = set("""
Works Blocks Values Models Datasets Indexed Incomplete
Inferred ManifestPins ArxivSources Draws RecWorks RecBlocks RecWorkPairs
RecPairs RecConflicts RecTwo RecReversals RecBootstrapOverlap RecMatched SearchWorks
SearchBlocks SearchWorkPairs SearchPairs SearchConflicts SearchTwo SearchReversals SearchBootstrapOverlap
CurveRows RecMetricPairs RecDatasetPairs SearchMetricPairs SearchSettings SearchFrequent SupportDraws
SupportMedian SupportLo SupportHi StrictTotal StrictConflicts StrictTwo BrightEqual
BrightTotal MemLeft MemRight OmitLeft OmitRight ExampleRightShare ExampleBlocks
ExampleBlockL ExampleBlockR ExampleBlockT ExampleWorkL ExampleWorkR ExampleWorkT FullWins
FullLosses FullTies SampledWins SampledLosses SwitchWorks DatasetSwitch CutoffSwitch
SwitchLo SwitchHi SwitchDiff ShortWorks ShortBlocks ShortTotal ShortPool
ShortBT PairedDraws TestGroups GroupFreqLo GroupFreqHi GroupDirectLo GroupDirectHi
ChoiceRows ListWorks ListBlocks ListPresentBT ListPresentFreq ListBestBT ListBestFreq
ListDelta ListLo ListHi WholeSample WholeRead WholeAgreed WholePrimary
WholeExtracted WholePanels WholeRanked RetrievalWorks RetrievalBlocks RetrievalShare RetrievalBlockL
RetrievalBlockR RetrievalBlockT RetrievalWorkL RetrievalWorkR RetrievalWorkT RetrievalLabels RetrievalMetricWorks
RetrievalMetricL RetrievalMetricR SearchSwitchWorks SearchSwitchDataset SearchSwitchCutoff RecSameWorks RecTestGain
SearchSameWorks SearchTestGain DirectDifferent DirectSame DirectBTAhead DirectWinAhead PeerWorks
PeerBlocks PeerScore PeerGap PeerLo PeerHi PeerSubsetGain LiteralPickWorks
LiteralPickBlocks LiteralPickChanges IntactWorks IntactExact IntactCorrect SampleRows FirstComplete
IntactComplete IntactFrame IntactLower FirstWorks FirstControls FirstAgree FirstCells
FirstCorrect FirstPairs FirstMacro FirstMicro FirstLo FirstHi FirstScope
FirstComparable FirstResolved FirstMatched FirstRemovedCorrect FirstRecovered DiscountWorks DiscountPrefixCutoff
DiscountBandRank
""".split())
    if used - numbers.keys():
        raise ValueError("Missing manuscript definition")
    def fmt(x):
        return f'{x:,}' if isinstance(x, int) else x
    args.output.write_text('% Generated by scripts/www_numbers.py\n' + ''.join(
        '\\newcommand{\\' + k + '}{' + str(fmt(v)) + '}\n' for k,v in numbers.items() if k in used))
