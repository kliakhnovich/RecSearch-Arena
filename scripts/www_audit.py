"""Audit the ranked blocks exported by audit_evidence.js.

Checks are offline. A valid locator means the expected ID and page are present,
not that the source is reachable or its contents have been independently read.
"""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
STATUSES = ("extracted", "reference_only", "no_eligible_results", "needs_review")
PROTOCOL = ("preprocessing", "split", "candidates")
INCOMPLETE = re.compile(r"unspecified|not reported|paper-defined", re.I)
DIMENSIONS = ("domain", "task", "dataset", "metric", "direction", *PROTOCOL,
              "language", "backbone", "trainingCondition")
INVALID_RECORD = (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError)


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def numeric(value):
    return type(value) in (float, int) and math.isfinite(value)


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def locator(source, url, page=None):
    link = urlsplit(url)
    require(link.scheme == "https" and link.hostname and link.username is None,
            "expected HTTPS table link")
    require(re.fullmatch(r"page=[1-9]\d*", link.fragment), "missing PDF page")
    if page is not None:
        require(link.fragment == f"page={page}", "table page mismatch")
    if source.startswith("arxiv:"):
        require(link.hostname == "arxiv.org" and re.fullmatch(
            r"/pdf/" + re.escape(source[6:]) + r"(?:v[1-9]\d*)?(?:\.pdf)?", link.path),
            "different arXiv source")
    elif source.startswith("doi:"):
        require(re.fullmatch(r"doi:10\.\d{4,9}/\S+", source) and
                link.hostname == "dl.acm.org" and link.path.lower() == "/doi/pdf/" + source[4:].lower(),
                "missing or different DOI")
    else:
        # The hand-curated WWW 2024 seed predates the DOI/arXiv naming scheme.
        require(source == "sda:www2024" and link.hostname in {"assets.amazon.science", "cdn.amazon.science"}
                and re.fullmatch(r"/[0-9a-f]{2}/[0-9a-f]{2}/[0-9a-f]+/rethinking-sequential-relationships-"
                                 r"improving-sequential-recommenders-with-inter-sequence-data-augmentation"
                                 r"(?:-updated)?\.pdf", link.path), "unrecognized source")
    return link


def audit_blocks(blocks):
    require(isinstance(blocks, list) and blocks, "expected non-empty ranked blocks")
    counts, errors, unknown, hosts = Counter(), [], Counter(), Counter()
    tables, sources, works, arxiv, unpinned = set(), set(), set(), set(), set()
    basis = defaultdict(set)
    labels = defaultdict(lambda: defaultdict(list))
    domains, directions = defaultdict(set), defaultdict(lambda: defaultdict(set))
    pairs, fingerprints, duplicates = defaultdict(set), {}, []
    for index, block in enumerate(blocks):
        try:
            require(all(nonempty(block[k]) for k in
                        ("work", "source", "url", "table", "task", "dataset", "metric")),
                    "missing ranked dimension")
            source, domain, metric = block["source"], block["domain"], block["metric"]
            require(domain in ("Recommendation", "Search"), "unknown domain")
            require(block["direction"] in ("higher", "lower"), "unknown direction")
            link = locator(source, block["url"])
            rows = block["rows"]
            require(isinstance(rows, list) and len(rows) >= 2, "fewer than two result rows")
            require(all(isinstance(row, list) and len(row) == 2 and nonempty(row[0]) and
                        numeric(row[1]) for row in rows), "invalid ranked model or value")
            names = sorted({row[0] for row in rows})
            require(len(names) == len(rows), "multiple ranked rows for the same model")
            require(all(isinstance(block.get(k, ""), str) for k in DIMENSIONS), "invalid condition")
            require(block.get("sourceVersionBasis") is None or nonempty(block["sourceVersionBasis"]),
                    "invalid version basis")
        except INVALID_RECORD as error:
            errors.append({"block": index, "error": str(error)})
            continue
        counts["values"] += len(rows)
        if nonempty(block.get("reported")):
            label = source, block["table"], block["reported"]
            labels[label][block["dataset"]].append(index)
        counts["blocksWithConfirmedOrigin"] += bool(block.get("experimentOrigins"))
        counts["blocksWithInference"] += bool(block.get("inferredFields"))
        missing = [k for k in PROTOCOL if not nonempty(block.get(k)) or INCOMPLETE.search(block[k])]
        unknown.update(missing)
        counts["incompleteProtocol"] += bool(missing)
        hosts[link.hostname] += 1
        if link.hostname == "arxiv.org":
            arxiv.add(source)
            basis[block.get("sourceVersionBasis") or "unknown"].add(source)
            if not re.search(r"v[1-9]\d*(?:\.pdf)?$", link.path):
                unpinned.add(source)
        works.add(block["work"])
        sources.add(source)
        domains[domain].add(block["work"])
        pairs[domain].update(combinations(names, 2))
        directions[metric][block["direction"]].add(source)
        table = (source, block["table"], block["url"])
        tables.add(table)
        signature = (table, tuple(block.get(k, "") for k in DIMENSIONS), tuple(sorted(map(tuple, rows))))
        if signature in fingerprints:
            duplicates.append(dict(source=source, table=block["table"], metric=metric,
                                   first=fingerprints[signature], repeated=index))
        else:
            fingerprints[signature] = index

    return dict(counts, blocks=len(blocks), valid=len(blocks) - len(errors), works=len(works),
                sources=len(sources), tables=len(tables), arXivSources=len(arxiv),
                versionedArXivSources=len(arxiv - unpinned), blocksByHost=hosts,
                arXivSourcesByVersionBasis={k: len(v) for k, v in basis.items()},
                incompleteByField=unknown, worksByDomain={k: len(v) for k, v in domains.items()},
                pairsInBothDomains=len(pairs["Recommendation"] & pairs["Search"]),
                mixedDirections={k: {d: sorted(ids) for d, ids in v.items()}
                                 for k, v in directions.items() if len(v) > 1},
                splitDatasetLabels=[
                    dict(source=src, table=table, reported=reported, blocksByDataset=resolved)
                    for (src, table, reported), resolved in sorted(labels.items()) if len(resolved) > 1
                ],
                repeatedWithinTable=duplicates, errors=errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("blocks", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ranked-only", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    report = {"ranking": audit_blocks(json.loads(args.blocks.read_bytes()))}
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                           encoding="utf-8")
    if any(part["errors"] for part in report.values()):
        raise SystemExit(f"Invalid sources or blocks. Inspect {args.output}")


if __name__ == "__main__":
    main()
