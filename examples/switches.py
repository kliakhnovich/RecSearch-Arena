"""Recompute the three strict switch rates directly from experiments and results."""
from decimal import Decimal
import json
from pathlib import Path
import sqlite3

# Independent of blocks.json, the graph code and the paper's matching function.
# Compute strict winners for a consistently ordered pair of model IDs in SQL.
PAIRS = """
WITH unique_blocks AS (
  SELECT work, settings, dataset, metric, MIN(id) AS id
  FROM experiments
  WHERE metric IN (:na, :nb, :ra, :rb)
  GROUP BY work, settings, dataset, metric
  HAVING COUNT(*) = 1 AND MIN(direction) = 'higher'
),
by_dataset AS (
  SELECT e.work, e.settings, e.dataset, a.model AS lhs, b.model AS rhs,
         MAX(CASE WHEN e.metric = :na THEN a.val > b.val END) AS na,
         MAX(CASE WHEN e.metric = :nb THEN a.val > b.val END) AS nb,
         MAX(CASE WHEN e.metric = :ra THEN a.val > b.val END) AS ra,
         MAX(CASE WHEN e.metric = :rb THEN a.val > b.val END) AS rb,
         MAX(CASE WHEN e.metric = :ra THEN a.val END) AS a1,
         MAX(CASE WHEN e.metric = :rb THEN a.val END) AS a2,
         MAX(CASE WHEN e.metric = :ra THEN b.val END) AS b1,
         MAX(CASE WHEN e.metric = :rb THEN b.val END) AS b2
  FROM unique_blocks e JOIN scores a ON e.id = a.id
                       JOIN scores b ON e.id = b.id
  WHERE a.model < b.model AND a.val != b.val
  GROUP BY e.work, e.settings, e.dataset, a.model, b.model
  HAVING COUNT(*) = 4
)
"""

QUERY = PAIRS + """
SELECT x.work, COUNT(*),
       SUM((x.na != y.na) + (x.nb != y.nb) + (x.ra != y.ra) + (x.rb != y.rb)),
       SUM((x.na != x.ra) + (x.nb != x.rb) + (y.na != y.ra) + (y.nb != y.rb)),
       SUM((x.na != x.nb) + (x.ra != x.rb) + (y.na != y.nb) + (y.ra != y.rb))
FROM by_dataset x JOIN by_dataset y USING(work, settings, lhs, rhs)
WHERE x.dataset < y.dataset
GROUP BY x.work
"""


BANDS = PAIRS + """
, increments AS (
    SELECT *, late_winner(a1,a2,b1,b2) AS late
    FROM by_dataset
    WHERE a1 <= a2 AND b1 <= b2 AND MIN(a1,b1) >= 0 AND MAX(a2,b2) <= 100
)
SELECT x.work, COUNT(*),
       SUM((x.ra != y.ra) + (x.rb != y.rb)),
       SUM((x.ra != x.rb) + (y.ra != y.rb)),
       SUM((x.ra != y.ra) + (x.late != y.late)),
       SUM((x.ra != x.late) + (y.ra != y.late))
FROM increments x JOIN increments y USING(work,settings,lhs,rhs)
WHERE x.dataset < y.dataset AND x.late IS NOT NULL AND y.late IS NOT NULL
  AND (MIN(x.a1,x.b1,y.a1,y.b1) > 1 OR MAX(x.a2,x.b2,y.a2,y.b2) <= 1)
GROUP BY x.work
"""


def late_winner(a1,a2,b1,b2):
    # Compare crossed sums in decimal arithmetic and omit tied increments.
    left = Decimal(str(a2)) + Decimal(str(b1))
    right = Decimal(str(b2)) + Decimal(str(a1))
    return None if left == right else int(left > right)


def load(db, data):
    def lines(name):
        with (data / (name + '.jsonl')).open('rb') as rows:
            yield from map(json.loads, rows)

    representatives = {}
    def inputs():
        for e in lines('experiments'):
            d = e['dataset']
            if e['domain'] != 'Recommendation' or not d.strip() or any(
                word in d.casefold() for word in ('unspecified','not reported','paper-defined')
            ):
                continue
            # Report keys in blocks.json are representative publication IDs.
            if representatives.setdefault(e['work_id'], e['publication_id']) != e['publication_id']:
                raise ValueError('Work has multiple representatives')
            settings = [e[k] for k in ('source_id','source_table','task','candidates','split',
                                       'preprocessing','language','backbone','training_condition',
                                       'panel_axis','panel_value')]
            yield e['experiment_id'], e['work_id'], json.dumps(settings), d, e['metric'], e['direction']

    db.execute('CREATE TABLE experiments(id TEXT PRIMARY KEY, work, settings, dataset, metric, direction)')
    db.execute('CREATE TABLE scores(id TEXT, model TEXT, val REAL NOT NULL, PRIMARY KEY(id,model))')
    db.executemany('INSERT INTO experiments VALUES (?,?,?,?,?,?)', inputs())
    db.executemany('INSERT INTO scores VALUES (?,?,?)',
                   ((r['experiment_id'],r['model_id'],r['value']) for r in lines('results')))
    if len(set(representatives.values())) != len(representatives):
        raise ValueError('Representative assigned to multiple works')
    return representatives


def counts(db, a, b, query=QUERY):
    metrics = dict(na=f'NDCG@{a}', nb=f'NDCG@{b}', ra=f'Recall@{a}', rb=f'Recall@{b}')
    return {work: row for work, *row in db.execute(query, metrics)}


def main():
    root = Path(__file__).resolve().parents[1]
    expected = json.loads((root / 'reports/panel-audit.json').read_bytes())['axes']
    db = sqlite3.connect(':memory:')
    db.create_function('late_winner', 4, late_winner, deterministic=True)
    representatives = load(db, root / 'data')
    for a,b in [(10,20),(5,10)]:
        rows = counts(db, a, b)
        if {representatives[w]: r for w,r in rows.items()} != expected[f'{a}-{b}']['strict']['workCounts']:
            raise ValueError('Work-level switches differ from the study')
        print(f'@{a} and @{b} across {len(rows)} works, {sum(r[0] for r in rows.values()):,} groups')
        for i,axis in enumerate(('dataset','metric','cutoff'), 1):
            # One work, one weight. Each group contributes four edges per axis.
            rate = sum(r[i] / (4*r[0]) for r in rows.values()) / len(rows)
            print(f'  {axis:9} {rate:.1%}')

        bands = counts(db, a, b, BANDS)
        checks = expected[f'{a}-{b}']['recallBands']['strict']['workCounts']
        if {representatives[w]: r for w,r in bands.items()} != checks:
            raise ValueError('Recall increments differ from the study')
        print(f'  Recall on {len(bands)} works, {sum(r[0] for r in bands.values()):,} groups')
        for i,axis in enumerate(('prefix dataset','prefix cutoff','band dataset','band rank'), 1):
            rate = sum(r[i] / (2*r[0]) for r in bands.values()) / len(bands)
            print(f'  {axis:15} {rate:.1%}')


if __name__ == '__main__':
    main()
