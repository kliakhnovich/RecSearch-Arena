"""Generate study tables and paired contrasts from the release reports."""
from pathlib import Path


def pct(x):
    return f'{100*x:.1f}'.replace('-', '−')


def interval(bounds):
    return ' to '.join(map(pct, bounds))


def comparison(item):
    return f"{pct(item['mean'])} ({interval(item['percentile95'])})"


def results(stats):
    main = stats['shortlist']['domainTask']
    same = stats['shortlist']['domainTaskDataset']
    first = stats['shortlist']['firstEdition']
    pool = stats['historicalPool']
    task = pool['task']
    trio = task['lists']['groups']['both']
    checks = main['testDependence']
    draws = stats['shortlist']['protocol']['bootstrap']['repeats']
    def later(sample):
        return sum(q['eligibleWorks'] for q in sample['quarters'] if q['potentialTrainingWorks'])
    n = later(main)
    if n != trio['eligibleWorks'] or n != task['common']['eligibleWorks']:
        raise ValueError('Historical analyses disagree on the test period')
    contrasts = main['pairedDifferences']
    uniform = main['versusUniform']
    scores = first['meanFractionalWinRate']
    freq = contrasts['btMinusFrequency']['influence']
    direct = contrasts['btMinusDirect']['influence']
    text = {}
    text['shortlist'] = f"""Of {main['eligibleWorks']} dated works, {n} had prior training data and {main['scoredWorks']} contributed {main['scoredBlocks']:,} scorable blocks. The Bradley–Terry advantage in percentage points was {comparison(contrasts['btMinusFrequency'])} over frequency and {comparison(contrasts['btMinusDirect'])} over prior win rate. Matching the dataset as well retained {same['scoredWorks']} works and gave {comparison(same['pairedDifferences']['btMinusFrequency'])} against frequency. Parentheses show paired work intervals.

**Uniform choice.** Every unordered pair awards one point across the two methods, including ties. Choosing uniformly among the same candidates therefore scores 50% in expectation. The work-averaged gains in points over this expectation were {comparison(uniform['bt'])} for Bradley–Terry, {comparison(uniform['direct'])} for win rate and {comparison(uniform['frequency'])} for frequency.

**First versions.** Later revisions can introduce results unavailable during the test quarter. Restrict both sides of each split to works with only v1 links and identical posting and update dates. Refit all rules and retain the same exclusion links. Of {first['eligibleWorks']} dated works, {later(first)} had a prior training quarter and {first['scoredWorks']} were scorable ({first['scoredBlocks']} blocks). Bradley–Terry scored {pct(scores['bt'])}%, win rate {pct(scores['direct'])}% and frequency {pct(scores['frequency'])}%. The gain over win rate was {comparison(first['pairedDifferences']['btMinusDirect'])} points. Revision status is known retrospectively. Manifest links can differ from the actual extraction version."""

    def limits(omit, key):
        values = [o['differences'][key] for o in checks[omit] if o['differences']]
        return interval([min(values), max(values)])
    rows = []
    for key, name in [('btMinusFrequency','BT − frequency'), ('directMinusFrequency','Win rate − frequency'),
                      ('btMinusDirect','BT − win rate'),
                      ('btMinusRare','BT − rare'), ('btMinusRecent','BT − recent'),
                      ('directMinusRare','Win rate − rare'), ('directMinusRecent','Win rate − recent')]:
        rows.append(' | '.join(['', name, pct(checks['observed']['differences'][key]),
                               interval(checks['clusteredPercentile95'][key]),
                               pct(checks['equalComponentMean'][key]),
                               limits('omitComponent', key), limits('omitDataset', key), '']).strip())
    controls = []
    for label, study in [('All',main), ('Recommendation',main['byDomain']['Recommendation']),
                         ('Search',main['byDomain']['Search']), ('Connected',main['connectedCandidates']),
                         ('v1 links',first), ('Same dataset',same)]:
        rates = study['meanFractionalWinRate']
        controls.append('| ' + ' | '.join([label, str(study['scoredWorks']), str(study['scoredBlocks'])]
                                          + [pct(rates[k]) for k in ('frequency','rare','recent','direct','bt')]) + ' |')
    text['dependence'] = f"""### What can we infer from the appearance of a method alone?

Frequency picks the most commonly reported method, a potentially weak comparator if authors select familiar baselines to improve on. Two post hoc rules use the same candidates and training exclusions. **Rare** chooses the fewest distinct prior works. **Recent** chooses the latest first observation. For each method take the earliest update date among its retained works, then maximize this date. Backdating a revised work to its first submission could expose a method that only appears in a later revision. This proxy depends on coverage and revisions. It cannot date a model's introduction.

| Test set | Works | Blocks | Frequency | Rare | Recent | Win rate | BT |
|---|---:|---:|---:|---:|---:|---:|---:|
{chr(10).join(controls)}

Scores are work means of the percentage of familiar rivals beaten. The last three restrictions apply separately. For recommendation, the difference between BT and Rare is {pct(main['byDomain']['Recommendation']['pairedDifferences']['btMinusRare']['mean'])} points. For search it is {pct(main['byDomain']['Search']['pairedDifferences']['btMinusRare']['mean'])} points. Domain comparisons are descriptive. Neither these differences nor performance on unreported candidates can be attributed to method age.

Run `python examples/exposure.py --work arxiv:2604.01417` to replay all three rules that ignore historical scores. It checks the dates, exclusions, counts and outcomes against the report for every scored work, then prints the first scorable block for the requested identifier. The example uses the released panel links and direct shared-name links between works. These scores are conditional on candidates and metadata from the observed studies. Training outcomes can still affect which comparisons pass the upstream eligibility checks.

### Can a group of related papers explain the gains?

We connected scored test works that share a normalized author name or an experiment cluster, taking transitive closure. The {checks['observed']['works']} works form {checks['components']} components. The largest contains {checks['largestComponent']} works. These are proxies for dependence. Author names can collide, and even disjoint groups can share implementations or training data.

| Difference in points | Work mean | Group bootstrap, 95% | Equal group weight | Omit one group | Omit one dataset |
|---|---:|---:|---:|---:|---:|
{chr(10).join(rows)}

The paper uses {draws:,} paired resamples of whole components, retaining the work weights within each draw. Equal group weight instead averages each component first. The last two columns give ranges over separate deletions of each group or each of {len(checks['omitDataset'])} normalized dataset labels from the test set. Recompute the work mean from surviving blocks and drop empty works. Training fits remain fixed throughout. The exploratory intervals are marginal and unadjusted for multiple testing. The lower bounds for the BT differences against Rare and Recent are both close to zero. See `shortlist.domainTask.testDependence` for component membership and all deletion results."""

    obs = task['observed']
    text['single'] = f"""Among {n} later works, the task-level nominations were observable in {obs['bt']['works']} works for Bradley–Terry, {obs['frequency']['works']} for frequency and {obs['direct']['works']} for prior win rate. Jointly observable work counts were {task['common']['scoredWorks']} for task, {pool['dataset']['common']['scoredWorks']} for dataset and {pool['strict']['common']['scoredWorks']} for strict matching. These counts give little basis for selecting an unrestricted policy."""
    established = trio['established']['3']
    unrestricted = trio['all']['3']
    rows = []
    for key, label in [('frequency','Frequency'), ('bt','Bradley–Terry'), ('direct','Prior win rate'),
                       ('uniform','Uniform expectation')]:
        rates = [pct(v['mean'][key]) + '%' for v in
                 (established['present'], established['best'], unrestricted['best'])]
        rows.append('| ' + ' | '.join([label] + rates) + ' |')
    def paired(pair):
        return f"{pct(pair['difference'])} ({interval(pair['work95'])})"
    text['lists'] = f"""Among {n} later works, {trio['works']} contribute {trio['blocks']} blocks. **Present** means at least one listed method appeared in the block. **Best** means at least one matched the best printed score among all familiar methods present, including ties and respecting metric direction. Average indicators over blocks within each work, then equally across works. An absent method provides no recorded hit. Its performance remains unknown.

| Three choices per rule | Present, established pool | Best, established pool | Best, unrestricted pool |
|---|---:|---:|---:|
{chr(10).join(rows)}

For established lists, Bradley–Terry minus frequency was {paired(established['present']['paired']['bt-frequency'])} points for presence and {paired(established['best']['paired']['bt-frequency'])} for retrieving a top score. Restricting the pool changed the Bradley–Terry hit rate by {paired(trio['establishedMinusAll']['3']['bt'])} points. Parentheses show 95% paired work intervals with fixed choices. For N eligible choices, h matching methods and budget k, the uniform expectation is 1 − C(N−h,k)/C(N,k) under sampling without replacement."""
    text['influence'] = f"""Bradley–Terry beats frequency in {freq['positive']} works, loses in {freq['negative']} and ties in {freq['equal']}. Against prior win rate the counts are {direct['positive']}, {direct['negative']} and {direct['equal']}. Ties concern the average score, even when choices differ. Removing the ten largest gains leaves {pct(freq['minimumAfterDeletion']['10'])} points over frequency."""
    return text


def axis_section(panels):
    axes = panels['axes']
    rows = ['| Cutoffs | Selection | Works | Groups | Dataset | Metric | Cutoff |',
            '| --- | --- | ---: | ---: | ---: | ---: | ---: |']
    for pair in ('10-20','5-10'):
        for name, label in [('strict','Strict'), ('includingTies','Count a tie as a third outcome'),
                            ('specified','Strict, specified protocol')]:
            values = axes[pair][name]
            rates = ' | '.join(pct(values['rates'][a]) + '%' for a in ('dataset','metric','cutoff'))
            rows.append(f"| {pair.replace('-', ', ')} | {label} | {values['works']} | {values['groups']:,} | {rates} |")
    def gap(pair, contrast):
        diff = axes[pair]['strict']['differences'][contrast]
        return f"{pct(diff['difference'])} points (95% interval {interval(diff['work95'])})"
    rows.extend(['', f"""At 10 and 20 the dataset minus metric gap is {gap('10-20','dataset-metric')}. The metric minus cutoff gap is {gap('10-20','metric-cutoff')}. At 5 and 10 the corresponding metric minus cutoff gap is {gap('5-10','metric-cutoff')}. The cohorts differ. The intervals are descriptive and unadjusted for multiple comparisons."""])
    rows.extend(['', '### Do nested lists hide changes in the winner?', '',
        'The next check uses Recall in the same complete, strict groups as above. '
        'For a fixed ranking, relevance set, query weights and normalization, Recall@2k minus '
        'Recall@k measures the contribution of ranks k+1 through 2k. These assumptions can fail. '
        'Separate ranks can still be statistically dependent. We cannot measure uncertainty '
        'from the original test queries or random seeds.', '',
        'Each row uses the same groups for both designs. Compare the first k positions with '
        'the first 2k (prefix) or with the next k alone (bands). A reversal between prefixes '
        'requires a reversal between bands because the two contributions add. A small late '
        'advantage can be hidden by an earlier lead. A larger switch rate for bands is therefore '
        'mechanically possible. Its size and the comparison with dataset switches are empirical.', '',
        '| k | Filter | Works | Groups | Prefix dataset | Prefix cutoff | Band dataset | Band rank | '
        'Band dataset minus rank [95%] | Change in gap [95%] |',
        '| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |'])
    notes = []
    for pair in ('10-20','5-10'):
        bands = axes[pair]['recallBands']
        for view,label in [('strict','Matched'), ('stable','Stable to rounding'),
                           ('specified','Specified protocol'), ('withoutDecreases','Drop works with decreases')]:
            view = bands[view]
            rates = ' | '.join(pct(view['rates'][key])+'%' for key in
                               ('prefixDataset','prefixCutoff','bandDataset','bandRank'))
            gaps = ' | '.join(pct(d['mean'])+' ['+interval(d['work95'])+']'
                              for d in (view['contrasts']['bandGap'],view['contrasts']['gapChange']))
            rows.append(f"| {pair.split('-')[0]} | {label} | {view['works']} | {view['groups']:,} | {rates} | {gaps} |")
        flow = bands['eligibility']
        notes.append(f"At {pair} we dropped {flow.get('scale',0):,} groups for scale, "
                     f"{flow.get('decreasing',0):,} for decreasing recall and "
                     f"{flow.get('tiedIncrement',0):,} for a tied increment.")
    rows.extend(['', ' '.join(notes), '',
        'Exclusions apply in that order. We skip groups with values outside 0 to 100 or spanning '
        'both sides of the scale boundary (at most one and above one). This can also exclude '
        'valid percentages. Decreases are diagnostic flags and may reflect a changed protocol. '
        'The rounding analysis requires all within-pair Recall margins, including differences of '
        'increments, to exceed the sum of half-units at the last stored decimal of each input. '
        'Trimmed trailing zeros can make this conservative. Filters apply separately.', '',
        'Rates average two contrasts per axis within a group, then groups within works and '
        'finally works equally. Gaps are in percentage points. Change subtracts the prefix gap '
        'from the band gap, with the same 5,000 paired work resamples for all contrasts. '
        'These exploratory intervals do not account for multiple testing. In panel-audit.json '
        'each workCounts vector gives group count followed by switch counts in the four rate '
        'columns in table order.'])
    return '\n'.join(rows)


def render(markdown, sections):
    for name, body in sections.items():
        start, end = f'<!-- begin {name} -->', f'<!-- end {name} -->'
        if markdown.count(start) != 1 or markdown.count(end) != 1:
            raise ValueError('Missing or duplicated study section ' + name)
        prefix, rest = markdown.split(start)
        _, suffix = rest.split(end)
        markdown = prefix + start + '\n\n' + body + '\n\n' + end + suffix
    return markdown


def dataset_section(study):
    """Report each estimand with its own denominators and selection space."""
    lines = ['', '#### What if we chose other datasets from the same tables?', '',
             f"After examining the influential examples we read {study['extraCells']} more HR, Recall and NDCG "
             "values. We retained the original methods, tables, backbones and auxiliary metric. Each extra dataset "
             "must have all four scores for the same methods. We screened each unordered pair of datasets with "
             "the same compatibility, tie and rounding checks as before. No new papers were sampled.", '',
             "Fixed holds the original supported papers for that row's rounding rule. Expanded admits any "
             "of the nine single-target panels with a supported dataset pair. Average all eligible rectangles "
             "within paper for the two gap columns. The next column instead weights dataset pairs equally within "
             "paper. Each paper always gets one vote. Gaps are in percentage points.", '',
             '| Selection | Works | Dataset pairs | Rectangles | Nested | Disjoint | Equal pairs, disjoint |',
             '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    bounds = ['', 'Now choose exactly one supported dataset pair per paper. We count the sign of the mean '
              'disjoint gap for every such selection, retaining ties and repeated values. This describes the '
              'space of choices in the observed panels. It assigns no probabilities to researcher decisions.', '',
              '| Selection | Choices | Negative | Zero | Positive | Minimum | Maximum |',
              '| --- | ---: | ---: | ---: | ---: | ---: | ---: |']
    for kind,label in [('matched','Matched'),('stable','Stable')]:
        for key,name in [('sameWorks','fixed'),('allWorks','expanded')]:
            view = study['results'][kind][key]
            count = view['disjointSelections']
            lines.append(f"| {label}, {name} | {view['works']} | {view['pairs']} | {view['rectangles']} | "
                         f"{100*view['pooled'][0]:.2f} | {100*view['pooled'][1]:.2f} | {100*view['equal'][1]:.2f} |")
            bounds.append(f"| {label}, {name} | {count['total']:,} | {count['negative']:,} | {count['zero']:,} | "
                          f"{count['positive']:,} | {100*view['lower'][1]:.2f} | {100*view['upper'][1]:.2f} |")
    lines += bounds + ['', 'The additional supported study is [IADSR, Table 2](https://arxiv.org/pdf/2510.04239v1#page=7). '
                        'Only two matched rectangles qualify there. Its gap of −100 points receives a full work vote. '
                        'This explains why the expanded mean can differ substantially from the fixed mean.', '',
                        'Inspect `datasetChoice.choices` in [transfer.json](reports/transfer.json) for every panel, '
                        'including unsupported pairs. Each count vector gives the number of rectangles followed by the '
                        'two nested and two disjoint switch counts in dataset then rank order. '
                        '[The script](scripts/www_dataset_choice.py) locates the additional cells using the same '
                        'physical PDF pages. Values in `extraDatasets` in the [readings](data/transfer.json) follow the '
                        'original method order, with Hit or Recall at 10 and 20 then NDCG at 10 and 20. '
                        'This check leaves table selection, method selection and dependence between papers unresolved.']
    return lines


def transfer_section(data):
    lines = ['| Scope | Works | Strict pairs | Dataset | Cutoff | Gap in points [95% interval] |',
             '| --- | ---: | ---: | ---: | ---: | ---: |']
    for k, label in [('pdf', 'PDF'), ('html', 'HTML')]:
        for field, note in [('beforeCorrection', 'initial'), ('primary', 'retained'),
                            ('withoutMatches', 'excluding flagged panels')]:
            if field not in data[k]:
                continue
            r = data[k][field]
            low, high = r['interval']
            lines.append(f"| {label}, {note} | {r['works']} | {r['strict']} | {r['datasetPct']:.2f}% | "
                         f"{r['cutoffPct']:.2f}% | {r['gapPoints']:.2f} [{low:.2f}, {high:.2f}] |")
    follow = data['pdfCompletion']
    for key, label in [('additional', 'remaining hits'), ('combined', 'entire screen'),
                       ('withoutPdfMatches', 'entire screen excluding within-PDF matches'),
                       ('withoutAttackStudy', 'entire screen excluding the attack study')]:
        case = follow[key]
        lo, hi = case['interval']
        lines.append(f"| PDF, {label} | {case['works']} | {case['strict']} | {case['datasetPct']:.2f}% | "
                     f"{case['cutoffPct']:.2f}% | {case['gapPoints']:.2f} [{lo:.2f}, {hi:.2f}] |")
    hits = data['hitFollowUp']
    for key,label in [('withoutWarnings','excluding HR alerts'),
                      ('withoutWarningsOrMatches','excluding HR alerts and panel matches'),
                      ('withoutHitPages','excluding all mapped Hit pages')]:
        case = hits[key]
        lo,hi = case['interval']
        lines.append(f"| PDF, {label} | {case['works']} | {case['strict']} | {case['datasetPct']:.2f}% | "
                     f"{case['cutoffPct']:.2f}% | {case['gapPoints']:.2f} [{lo:.2f}, {hi:.2f}] |")
    extra = follow['additional']
    lines.extend(['', f"Of the remaining {follow['drawn']} hits, {extra['works']} qualified. "
                  f"Dataset switches were more frequent in {extra['positive']} works and less frequent "
                  f"in {extra['negative']}. The remaining {extra['works']-extra['negative']-extra['positive']} "
                  f"had equal rates. We omitted {extra['ties']} rectangles with a printed tie.", '',
                  f"Matched explicit Hit columns on {len(hits['mapped'])} of {hits['pages']} original PDF pages. "
                  f"Of {hits['tested']} profiles checked in {hits['worksTested']} works, "
                  f"{hits['flagged']} triggered an alert in {len(hits['warnings'])} works.",'',
                  '| Edition | Setup | Profiles checked | Alerts |',
                  '| --- | --- | ---: | ---: |'])
    for ref,record in hits['mapped'].items():
        setup = f"https://arxiv.org/pdf/{ref}#page={record['setupPage']}"
        basis = 'Single target' if record['basis']=='single' else 'Insufficient evidence of one target'
        lines.append(f"| [{ref}]({setup}) | {basis} | {len(record['profiles'])} | {record['flagged']} |")
    rank = data['rankFollowUp']
    omitted = rank['withoutWarnings']
    lines.extend(['', '#### Disjoint ranks in the full PDF sample', '',
                  f"Across {rank['pages']} retained PDFs we mapped {len(rank['mapped'])} tables "
                  f"with auxiliary scores. In {rank['worksTested']} single-target studies, "
                  f"{rank['flagged']} of {rank['tested']} profiles were incompatible with the ranking assumptions. "
                  f"Removing all {len(rank['warnings'])} affected works from the original nested contrast "
                  f"leaves {omitted['gapPoints']:.2f} points in {omitted['works']} works.", '',
                  '| Study and protocol | Auxiliary metric | Profiles checked | Incompatible |',
                  '| --- | --- | ---: | ---: |'])
    for ref,entry in rank['mapped'].items():
        setup = f"https://arxiv.org/pdf/{ref}#page={entry['setupPage']}"
        n = len(entry['profiles'])
        k = sum(not p['compatible'] for p in entry['profiles'])
        lines.append(f"| [{ref}]({setup}) | {entry['metric']} | {n} | {k} |")
    lines.extend(['', '| Selection | Works | Rectangles | Nested gap | Disjoint gap | Change [95%] |',
                  '| --- | ---: | ---: | ---: | ---: | ---: |'])
    for key,label in [('matched','Matched'),('stable','Stable to rounding'),
                      ('withoutWarningsOrMatches','Exclude flagged works and within-PDF matches'),
                      ('multipleRectangles','More than one retained rectangle per study')]:
        case = rank[key]
        contrasts = case['contrasts']
        first,last,delta = [100*contrasts[k]['mean'] for k in ('prefixGap','bandGap','gapChange')]
        lo,hi = [100*x for x in contrasts['gapChange']['work95']]
        lines.append(f"| {label} | {case['works']} | {case['groups']} | {first:.2f} | {last:.2f} | "
                     f"{delta:.2f} [{lo:.2f}, {hi:.2f}] |")
    lines.extend(dataset_section(data['datasetChoice']))
    lines.extend(['', 'Potential dependence, measured on the retained sample', ''])
    for match in data['possibleRepeats']:
        names = ' and '.join(f'[{ref}](https://arxiv.org/abs/{ref})' for ref in match['refs'])
        lines.append(f"- {names} share {match['equal']} identical printed scores of {match['shared']} "
                     "with the same method, dataset and cutoff labels.")
    return '\n'.join(lines)


def overlap_section(results):
    rows = ['| Recommendation | Work pairs flagged | Works set aside | Supported strata | Both directions | Two wins each way | Works with rectangles | Rectangles | Gap in points [95%] |',
            '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    rec = results['Recommendation']
    for label, key in [('Original','original'), ('Exact labels','exact'), ('Expanded warnings','expanded')]:
        case = rec[key]
        s, r = case['strict'], case['switches']
        rows.append(f"| {label} | {case['workPairs']} | {case['flaggedWorks']} | "
                    f"{s['strata']} | {s['conflictingStrata']} | {s['twoWorksPerSide']} | "
                    f"{r['works']} | {r['panels']:,} | {pct(r['difference'])} [{interval(r['work95'])}] |")
    counts = sorted(g['after']['works'] for g in rec['exact']['tracked'])
    rows.extend(['', 'Remaining work counts for the original strata with two wins each way, '
                 'after removing both works in each exact-label match, in ascending order — '
                 + ', '.join(map(str, counts)) + '.'])
    return '\n'.join(rows)


def across_section(panel):
    from urllib.parse import quote, urlencode
    study = panel['acrossTables']
    rows = ['| Domain | Works | Repeated pairs by protocol | Opposite wins | Different settings | Unresolved |',
            '|---|---:|---:|---:|---:|---:|']
    for name,x in [*study['domains'].items(), ('Both', study['total'])]:
        rows.append(f"| {name} | {x['works']} | {x['pairs']:,} | {x['reversed']:,} | "
                    f"{x['separated']:,} | {x['unresolved']:,} |")
    rows += ['', 'Open each setting to see the underlying rows in Pairwise. Scores follow the method '
             'order in the second column. The higher score wins in all three examples.', '',
             '| Source | Methods | Dataset and metric | First setting | Second setting |',
             '|---|---|---|---|---|']
    for c in study['sourceChecks']:
        choices = []
        for s in c['settings']:
            params = dict(benchmarkDomain=c['domain'], left=c['left'], right=c['right'],
                          dataset=c['dataset'], metric=c['metric'], preprocessing=c['preprocessing'],
                          setting=s['axis']+' · '+s['value'])
            href = 'prototype/dist/index.html#pairs?' + urlencode(params,quote_via=quote)
            choices.append(f"[{s['value']}]({href}) {' / '.join(s['scores'])}")
        rows.append(f"| [{c['label']}]({c['source']}) | {c['left']} / {c['right']} | "
                    f"{c['dataset']}, {c['metric']} | {' | '.join(choices)} |")
    return '\n'.join(rows)


def repetition_section(report):
    rows = report['withinWork']
    main = [v['across'] for v in rows.values()]
    total = sum(v['original']['observations'] for v in rows.values())
    extra = sum(v['extra'] for v in main)
    n = sum(v['workPairs'] for v in main)
    affected = sum(v['affected'] for v in main)
    changed = {c['work'] for v in main for c in v['changes']}
    lines = [f"The across-table screen removes {extra:,} of {total:,} pair observations "
             f"({100*extra/total:.2f}%). It affects {affected:,} of {n:,} work-pairs. "
             f"Changes in majority or tie status occur in {len(changed)} works.", '',
             '| Domain | Rule | Works affected | Extra observations | Work-pairs affected | Share changed | To/from tie | Winner reversed | Top ten retained |',
             '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for domain,v in rows.items():
        for key in ('across','broad'):
            x = v[key]
            lines.append(f"| {domain} | {key} | {len(x['works'])} | {x['extra']:,} | "
                         f"{x['affected']} | {x['changedShares']} | {x['toOrFromTie']} | "
                         f"{x['reversed']} | {x['topTenRetained']} |")
    lines += ['', '#### Which direct results reverse?', '',
              '| Dataset | Left vs right | All blocks, W–L–T | Across tables, W–L–T | Repeated columns |',
              '|---|---|---:|---:|---|']
    def tally(x):
        return f"{x['left']}–{x['right']}–{x['tied']}"
    for v in main:
        for c in v['changes']:
            if 'sourceCheck' in c:
                src = c['sourceCheck']
                lines.append(f"| {src['dataset']} | {' vs '.join(c['methods'])} | "
                             f"{tally(c['before'])} | {tally(c['after'])} | {', '.join(src['printed'])} |")
    lines += ['', '#### Does this change the main contrast?', '',
              'As a separate test, remove **every recommendation work** touched by a rule, even '
              'if the matching pair used another metric. Keep complete rectangles in the remaining '
              'works. Each entry gives the work-mean difference in switch rates (dataset minus rank, '
              'percentage points), its 95% work bootstrap interval and the number of works.', '',
              '| Exclusion | NDCG at 10 vs 20 | NDCG on ranks 1–10 vs 11–20 |',
              '|---|---:|---:|']
    def cell(n, value, bounds):
        return f"{pct(value)} [{interval(bounds)}], n={n}"
    a = report['original']
    b = report['ndcgBands']['10-20']['matched']
    gap = b['contrasts']['bandGap']
    lines.append(f"| None | {cell(a['works'], a['difference'], a['work95'])} | "
                 f"{cell(b['works'], gap['mean'], gap['work95'])} |")
    for rule in ('across','broad'):
        x = rows['Recommendation'][rule]['excludeWorks']
        cells = [cell(z['works'],z['difference'],z['work95']) for z in (x['prefix'],x['increments'])]
        lines.append(f"| {rule} | {' | '.join(cells)} |")
    return '\n'.join(lines)


def consistency_section(report):
    checks = report['checked']
    rows = [f"The screen flags {report['flagged']:,} of {checks['HR'] + checks['Recall']:,} "
            f"method and cutoff combinations in {report['flaggedWorks']} of {report['works']} tested works. "
            f"It skips {checks['skippedScaleOrZero']} combinations for scale or zero values. "
            f"Only {report['overlap']} tested works also enter the switch analysis.", '',
            '| Recommendation | Works | Rectangles | Dataset | Cutoff | Gap in points [95%] |',
            '| --- | ---: | ---: | ---: | ---: | ---: |']
    for label, key in [('Original', 'original'), ('Remove HR warnings', 'withoutHRWarnings'),
                       ('Remove HR and Recall warnings', 'withoutAnyWarnings'),
                       ('Tested works with no warning', 'screenedWithoutWarning')]:
        item = report[key]
        rows.append(f"| {label} | {item['works']} | {item['panels']:,} | "
                    f"{pct(item['datasetSwitch'])}% | {pct(item['cutoffSwitch'])}% | "
                    f"{pct(item['difference'])} [{interval(item['work95'])}] |")
    rows += ['', '| Evidence for a flagged check | Works | Tables | Checks | All four equal | Distinct cells |',
             '| --- | ---: | ---: | ---: | ---: | ---: |']
    for group, label in [('cited','Cited arXiv version'), ('counterpart','Linked preprint only'),
                         ('unresolved','No reading')]:
        v = report['sources'][group]
        readings = f"{v['matchingChecks']} | {v['distinctCells']}" if group!='unresolved' else '— | —'
        rows.append(f"| {label} | {v['works']} | {v['tables']} | {v['checks']} | {readings} |")
    return '\n'.join(rows)


def transition_section(ndcg, recall, external):
    lines = [
        '#### How many papers reverse the ordering?', '',
        'A crossing requires a positive nested gap and a negative disjoint gap in the same paper. '
        'Zeros on either side are excluded from the crossing count. Columns +1 → 0 and 0 → −1 '
        'count rectangles. The drop is their combined share averaged over papers, in percentage points. '
        'The last column reports the range of disjoint gaps after removing each paper in turn.', '',
        '| Sample (10 and 20) | Papers | Crossings | Rectangles | +1 → 0 | 0 → −1 | Drop | Omit one paper |',
        '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    for label,view in [
            ('Graph NDCG',ndcg['matched']), ('Stable to rounding',ndcg['stable']),
            ('No incompatible works or flagged matches',ndcg['withoutEither']),
            ('External PDF NDCG',external['matched']), ('Stable external',external['stable']),
            ('External with multiple rectangles',external['multipleRectangles']),
            ('Graph Recall',recall['strict']), ('Stable Recall',recall['stable'])]:
        movement = view['transitions']
        if movement['order'] != [[1,1],[1,0],[0,0],[0,-1],[-1,-1]]:
            raise ValueError('Unexpected order of rank transitions')
        counts = movement['totals']
        shares = movement['workShares']
        drop = shares[1]+shares[3]
        if abs(drop+view['contrasts']['gapChange']['mean'])>1e-10:
            raise ValueError('Transition shares disagree with the paired change')
        gaps = movement['bandGapWithout'].values()
        extent = f'{100*min(gaps):.2f} to {100*max(gaps):.2f}' if gaps else 'Unavailable'
        lines.append(f"| {label} | {view['works']} | {len(movement['positiveToNegative'])} | "
                     f"{view['groups']:,} | {counts[1]:,} | {counts[3]:,} | {100*drop:.2f} | {extent} |")
    refs = external['matched']['transitions']['positiveToNegative']
    links = ', '.join(f'[{ref}](https://arxiv.org/abs/{ref})' for ref in refs)
    lines += ['', 'External studies with a strict crossing within paper — '+(links or 'none')+'.']
    return '\n'.join(lines)


def discounted_section(data):
    lines = ['| k | Filter | Works | Rectangles | Prefix dataset | Prefix cutoff | '
             'Band dataset | Band rank | Prefix gap | Band gap [95%] | Change [95%] |',
             '| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    flow = []
    for key in ('10-20','5-10'):
        item = data[key]
        for field,label in (('matched','Compatible'),('stable','Stable to rounding'),
                            ('withoutIncompatibleWorks','Drop incompatible works'),
                            ('withoutOverlaps','Drop overlaps'),('withoutEither','Drop both')):
            case = item[field]
            rates = ' | '.join(pct(case['rates'][v])+'%' for v in
                               ('prefixDataset','prefixCutoff','bandDataset','bandRank'))
            delta = case['contrasts']
            gaps = ' | '.join(pct(c['mean'])+' ['+interval(c['work95'])+']'
                              for c in (delta['bandGap'],delta['gapChange']))
            lines.append(f"| {item['cutoffs'][0]} | {label} | {case['works']} | {case['groups']:,} | "
                         f"{rates} | {pct(delta['prefixGap']['mean'])} | {gaps} |")
        n = item['eligibility']
        if (n.get('stable',0)+n.get('sensitive',0) != item['matched']['groups']
                or sum(item['auxiliary'].values()) != item['matched']['groups']):
            raise ValueError('Discounted band denominator mismatch')
        flow.append(f"At {key}, {sum(n.values()):,} candidate rectangles lose "
                    f"{n.get('tiedPrefix',0):,} to a prefix tie, {n.get('noCommonHitMetric',0):,} "
                    f"to missing common hit evidence, {n.get('scaleOrZero',0):,} to scale or zero values, "
                    f"{n.get('incompatible',0):,} to incompatible rank distributions, "
                    f"{n.get('scale',0):,} to mixed scales, {n.get('decreasing',0):,} to decreasing NDCG "
                    f"and {n.get('tiedIncrement',0):,} to tied increments. "
                    f"Of the retained rectangles, {item['auxiliary'].get('HR',0):,} use HR and "
                    f"{item['auxiliary'].get('Recall',0):,} use Recall.")
    return '\n'.join(lines+['',flow[0],'',flow[1]])


def precision_section(report):
    """Report the denominator change, rounding envelope and work leverage separately."""
    p = report['scorePrecision']
    def points(x):
        return f'{100*x:.2f}'.replace('-', '−')
    def span(x):
        return ' to '.join(map(points,x))
    lines = [f"Of {p['checked']:,} distinct score cells on {p['pages']} cited pages, "
             f"{p['restored']:,} had more decimal places in the PDF. These counts cover "
             "the source checks, including cells outside the retained comparisons.",
             '', '| k | Precision | Works | Matched | Stable | Disjoint gap | Positive to negative |',
             '| ---: | --- | ---: | ---: | ---: | ---: | ---: |']
    limits = ['| k | Nested | Disjoint | Change |','| ---: | ---: | ---: | ---: |']
    support = ['| k | Minimum per work | Matched works | Gap | Stable works | Gap |',
               '| ---: | ---: | ---: | ---: | ---: | ---: |']
    for key in ('10-20','5-10'):
        item = report['ndcgBands'][key]
        k = item['cutoffs'][0]
        for label,view in [('Stored',p['storedOnly'][key]),('With PDF precision',item)]:
            case = view['matched']
            lines.append(f"| {k} | {label} | {case['works']} | {case['groups']:,} | "
                         f"{view['stable']['groups']:,} | {points(case['contrasts']['bandGap']['mean'])} | "
                         f"{len(case['transitions']['positiveToNegative'])} |")
        bounds = item['rounding']['bounds']
        limits.append(f'| {k} | '+ ' | '.join(span(bounds[name]) for name in
                                              ('nested','disjoint','change'))+' |')
        for n in (1,2,5,10,50,100):
            row = []
            for field in ('matched','stable'):
                case = item[field]
                gaps = [(c-d)/(2*m) for m,_,_,c,d in case['workCounts'].values() if m>=n]
                avg = sum(gaps)/len(gaps) if gaps else None
                if n==1 and (len(gaps)!=case['works'] or abs(avg-case['contrasts']['bandGap']['mean'])>1e-10):
                    raise ValueError('Work sensitivity disagrees with the matched sample')
                row.extend([str(len(gaps)),points(avg) if gaps else '—'])
            support.append(f"| {k} | {n} | "+' | '.join(row)+' |')
    return '\n'.join(lines+['','Outer bounds under rounding, in percentage points, with the matched sample fixed.',
                             '']+limits+['','Sensitivity to the minimum number of rectangles per work. '
                             'Each column applies the minimum after its own filter. Gaps are in points.',
                             '']+support)


def method_section(report):
    rows = ['| Domain | Method labels | Works | Scores | Pairs | Lost | Both directions | Reversals | To or from tie |',
            '| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
    modes = [('all','All mapped names'),('cited','Allow citation numbers'),('literal','Names only')]
    for domain, views in report.items():
        for key,label in modes:
            item = views[key]
            rows.append(f"| {domain} | {label} | {item['works']} | {item['scores']:,} | "
                        f"{item['supported']} | {item['lost']} | {item['disputed']} | "
                        f"{item['reversals']} | {len(item['changes']) - item['reversals']} |")
    rows += ['', '| Recommendation | Works | Rectangles | Dataset | Cutoff | Gap in points [95%] |',
             '| --- | ---: | ---: | ---: | ---: | ---: |']
    for key,label in modes:
        item = report['Recommendation'][key]['matched']
        rows.append(f"| {label} | {item['works']} | {item['panels']:,} | "
                    f"{pct(item['datasetSwitch'])}% | {pct(item['cutoffSwitch'])}% | "
                    f"{pct(item['difference'])} [{interval(item['work95'])}] |")
    rows.extend(['', '| Pair in the demo | LightGCN wins | NCF wins | Ties |',
                 '| --- | ---: | ---: | ---: |'])
    views = report['Recommendation']
    pair = ['LightGCN','NCF']
    changes = {mode:next(c for c in views[mode]['changes'] if c['models']==pair)
               for mode in ('literal','cited')}
    before = changes['literal']['before']
    for key,label in modes:
        d = before if key=='all' else changes[key]['after']
        url = 'prototype/dist/index.html#pairs?benchmarkDomain=Recommendation&left=LightGCN&right=NCF'
        if key!='all':
            url += '&names='+key
        rows.append(f"| [{label}]({url}) | {d['left']} | {d['right']} | {d['tied']} |")
    return '\n'.join(rows)


def joint_section(report):
    labels = dict(all='Original', specified='Protocol labels', setting='Same page and panel',
                  edition='Complete score agreement', names='Method labels',
                  overlap='No overlap flags', alerts='No metric flags', margin='At least 5% apart')
    rows = ['| Cumulative step | Works | Rectangles | Dataset % | Cutoff % | Gap in points (95%) |',
            '| --- | ---: | ---: | ---: | ---: | ---: |']
    for step in report['order']:
        item = report['stages'][step]
        gap = pct(item['difference']) if item['works'] else '–'
        if item.get('work95'):
            gap += ' (' + interval(item['work95']) + ')'
        dataset, cutoff = (pct(item[k]) if item['works'] else '–' for k in ('datasetSwitch', 'cutoffSwitch'))
        rows.append(f"| {labels[step]} | {item['works']} | {item['panels']:,} | {dataset} | {cutoff} | {gap} |")
    final = report['stages']['margin']
    kept, dropped = report['retainedOriginal'], report['excludedOriginal']
    if kept['works'] and dropped['works']:
        full = sum(all(label.startswith('Full catalog') for label in policies)
                   for policies in report['candidateLabels'].values())
        switches = sum(r[2] for r in final['workCounts'].values())
        noun = 'switch' if switches == 1 else 'switches'
        rows += ['', f"Of {len(report['candidateLabels'])} works passing the protocol screen, "
                 f"{full} use full-catalog labels throughout their surviving rectangles. "
                 f"Before any exclusions the final {kept['works']} works contributed {kept['panels']:,} "
                 f"rectangles with a {pct(kept['difference'])} point gap. The other {dropped['works']} "
                 f"works averaged {pct(dropped['difference'])} points. Within the final works the gap "
                 f"moves to {pct(final['difference'])} after filtering. "
                 f"{final['influence']['positive']} works have a positive gap, "
                 f"{final['influence']['equal']} zero and {final['influence']['negative']} negative. "
                 f"The surviving rectangles contain {switches:,} cutoff {noun} "
                 f"across {2*final['panels']:,} opportunities before work weighting."]
    note = report['populationFollowup']
    if note['experimentIds']:
        full, last = (note['withoutTable'][s] for s in ('all', 'margin'))
        if full['works'] and last['works']:
            rows += ['', f"**Source follow-up.** The final rectangles use {note['distinctCells']:,} distinct "
                     f"method scores. After dropping [Table 3]({note['url']}) we retain "
                     f"{last['panels']:,} rectangles from {last['works']} works and {note['retainedCells']:,} "
                     f"distinct scores. The gap is {pct(last['difference'])} points "
                     f"({interval(last['work95'])}), with "
                     f"{sum(row[2] for row in last['workCounts'].values())} cutoff switches. "
                     f"Dropping just that table from the original sample leaves {full['panels']:,} rectangles "
                     f"in {full['works']} works and a gap of {100*full['difference']:.2f} points."]
    return '\n'.join(rows)


def choice_label_section(report):
    """Distinguish changes in support from refitting on fewer comparisons."""
    rows = ['| Training labels | Test candidates | Papers | Blocks | BT | Frequency | Win | BT − Freq. [95%] | BT − Win [95%] |',
            '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for key, fit, pool in [('original','All','Original'),
                           ('originalFitOnStrictPools','All','Strict'),
                           ('strictFitOnStrictPools','Strict','Strict')]:
        case = report[key]
        cells = [fit, pool, str(case['works']), str(case['blocks'])]
        cells.extend(f"{100*case['scores'][m]:.1f}" for m in ['bt','frequency','direct'])
        for m in ('frequency','direct'):
            lo,hi = case['clustered95'][m]
            cells.append(f"{100*case['btMinus'][m]:+.1f} [{100*lo:.1f}, {100*hi:.1f}]")
        rows.append('| ' + ' | '.join(cells) + ' |')
    change = report['pairedChange']
    picks = report['changedPicksOnSamePools']
    rows.extend(['', f"Of the retained blocks, {report['blocksWithSmallerPool']} had fewer candidates. "
                 f"On identical strict pools, refitting changed the set of top choices in {picks['bt']} blocks for BT, "
                 f"{picks['direct']} for Win and {picks['frequency']} for Frequency.", ''])
    for m, name in [('frequency','Frequency'),('direct','Win')]:
        lo,hi = change['clustered95'][m]
        rows.append(f"The paired shift in BT minus {name} was {100*change['mean'][m]:+.1f} points "
                    f"(95% interval [{100*lo:.1f}, {100*hi:.1f}]).")
    return '\n'.join(rows)


def coverage_section(report):
    trial = report['matchedSizeRecommendation']
    rows = []
    for name in ('Search', 'Recommendation'):
        data = report['domains'][name]
        cells = [name, data['settings'], data['withTwoFrequentMethods'], data['withPair']]
        cells.extend(data['thresholds'][str(n)]['pairs'] for n in range(2, 6))
        rows.append('| ' + ' | '.join(map(str, cells)) + ' |')
    table = '\n'.join(rows)
    pooled = report['searchDLStress']
    stress = pooled['thresholds']
    return f"""A setting here fixes the task, metric (including cutoff and direction) and dataset label. The first three counts use settings with at least five works. Two frequent methods each appear in five or more works. A frequent pair must occur in the **same block** in five or more distinct works. The last four columns count distinct model pairs at each threshold across **all** settings. Each pair counts once even if it qualifies on several datasets.

| Domain | Settings | Two frequent methods | Frequent pair | Pairs ≥2 works | ≥3 | ≥4 | ≥5 |
|---|---:|---:|---:|---:|---:|---:|---:|
{table}

For example, filter [BM25 and Contriever on TREC DL 2019](prototype/dist/index.html#pairs?benchmarkDomain=Search&left=BM25&right=Contriever&task=Ad-hoc+retrieval&metric=NDCG%4010&dataset=TREC+DL+2019) and inspect the source table. Look up the setting in [the support report](reports/domain-support.json). `frequentMethods` gives the separate counts. In `frequentOverlaps`, compare `sameWork` with `sameBlock`. A paper can run different candidate pools for the two methods.

**Corpus size.** In {trial['draws']:,} uniform subsets of {trial['works']} recommendation works drawn without replacement, the median number of pairs meeting the five-work cutoff was {trial['median']} (central 95% of draws {trial['central95'][0]} to {trial['central95'][1]}, {trial['zero']} empty draws). Each draw keeps all blocks from the selected works. This checks only the number of works. Venue mix, label granularity, publication overlap and task coverage still differ. The range describes these subsets and is not a confidence interval for a domain effect.

**Dataset names.** As a stress test we pooled {len(pooled['aliases'])} alternate single-year TREC DL labels into the 2019 or 2020 key, even across passage and document settings. This left {stress['2']['pairs']} search pairs at two works, {stress['3']['pairs']} at three and {stress['5']['pairs']} at five. This deliberately broad pooling applies only to this check.

Run `python scripts/domain_support.py` from the archive root using the Python standard library. The [full report](reports/domain-support.json) lists settings, thresholds, the exact label map and the distribution over draws (seed {trial['seed']})."""


def matched_section(report):
    """Report differences on the original denominator and the changeable subset."""
    lines = [
        "To isolate comparisons at the same publication count, take a rule's pick, then draw uniformly from that block's candidates with the same number of earlier works, including the pick itself. The stricter check requires the same **set** of prior works. A singleton group keeps the pick unchanged. For tied picks, average over the tied methods and then over each method's own group.",
        "",
        "**This is a diagnostic conditional on the original choice.** It uses that choice to define the group and cannot serve as a standalone baseline. Even equal counts can hide differences in method age, opponents and training protocols.",
        "",
        "| Domain | Rule | Match | Original | Redraw | Gap [95%] | Works with peers | Blocks with peers | Gap with peers [95%] |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    def gap(row):
        ci = row['clustered95']
        return pct(row['difference']) + (f" [{interval(ci)}]" if ci else "")
    for domain, rules in report['summary'].items():
        for key, label in [('bt', 'BT'), ('direct', 'Win')]:
            for match, name in [('count', 'Count'), ('sameWorks', 'Same works')]:
                group = rules[key][match]
                a, b = group['all'], group['withAlternative']
                lines.append(f"| {domain} | {label} | {name} | {pct(a['score'])} | {pct(a['control'])} | {gap(a)} | "
                             f"{b['works'] if b else 0}/{a['works']} | {b['blocks'] if b else 0}/{a['blocks']} | "
                             f"{gap(b) if b else '—'} |")
    lines += ["", "Scores are percentages of familiar rivals beaten in the original block, with half credit for ties. Gaps are original minus expected redraw in percentage points. The last column keeps only blocks where at least one picked method has a peer, then averages blocks within works and works equally again. The subset depends on the rule and match.",
              "",
              f"Intervals resample groups of test works linked by author names or panels ({report['draws']:,} draws, fixed fits). These are exploratory comparisons. The [report](reports/pick-controls.json) lists the earlier works per candidate and the held-out scores. Join `experiment_id` to [the experiments](data/experiments.jsonl) for the source table. Run `python scripts/www_pick_controls.py` from the archive root to repeat the checks."]
    return '\n'.join(lines)


def update(path: Path, stats, *, controls=None, coverage=None, choice_labels=None, joint=None, names=None, panels=None, transfer=None, cross=None, consistency=None, check=False):
    old = path.read_text(encoding='utf-8')
    sections = results(stats)
    if controls is not None:
        sections['pick-controls'] = matched_section(controls)
    if coverage is not None:
        sections['domain-support'] = coverage_section(coverage)
    if choice_labels is not None:
        sections['choice-labels'] = choice_label_section(choice_labels)
    if joint is not None:
        sections['joint'] = joint_section(joint)
    if names is not None:
        sections['names'] = method_section(names)
    if panels is not None:
        sections['switches'] = axis_section(panels)
        sections['across'] = across_section(panels)
    if transfer is not None:
        sections['transfer'] = transfer_section(transfer)
    if cross is not None:
        sections['cross'] = overlap_section(cross)
    if consistency is not None:
        sections['consistency'] = consistency_section(consistency)
        sections['repetition'] = repetition_section(consistency)
        sections['discounted'] = discounted_section(consistency['ndcgBands'])
        sections['discounted'] += '\n\n'+precision_section(consistency)
    if consistency is not None and transfer is not None and panels is not None:
        sections['transitions'] = transition_section(
            consistency['ndcgBands']['10-20'], panels['axes']['10-20']['recallBands'],
            transfer['rankFollowUp'])
    new = render(old, sections)
    if check and old != new:
        raise ValueError('STUDY.md disagrees with computed results')
    if not check:
        path.write_text(new, encoding='utf-8')
