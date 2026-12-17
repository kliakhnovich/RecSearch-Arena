"""Find possible score omissions in decimal tables for a second look at the PDF.

Run on the unmodified extraction before accepting it for ranking. Never writes
to the extraction. An unflagged region is not a verified table.
"""
import argparse
from collections import Counter, defaultdict
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import subprocess


DECIMAL = re.compile(r"(?<![.\d])[-−+]?\d*\.\d+(?![.\d])")


def regions(page):
    """Yield neighboring rows as (line numbers, printed numeric multiset)."""
    numbers = Counter()
    lines = []
    for line_no, row in enumerate(page.splitlines(), 1):
        values = [
            Decimal(m[0].replace("−", "-"))
            for m in DECIMAL.finditer(row)
            if not m[0].startswith("+") and not row[: m.start()].rstrip().endswith("±")
        ]
        if len(values) < 2:
            continue
        if lines and line_no - lines[-1] > 2:
            if len(lines) >= 2:
                yield lines, numbers
            numbers = Counter()
            lines = []
        lines.append(line_no)
        numbers.update(values)
    if len(lines) >= 2:
        yield lines, numbers


def numeric_bag(scores):
    bag = Counter()
    for x in scores:
        if type(x) not in (int, float, Decimal) or not Decimal(str(x)).is_finite():
            raise ValueError("Expected finite numeric scores")
        bag[Decimal(str(x))] += 1
    return bag


def inspect_page(page, scores):
    return inspect_regions(regions(page), scores)


def inspect_regions(panels, scores):
    bag = numeric_bag(scores)
    options = []
    for lines, printed in panels:
        matched = sum((printed & bag).values())
        options.append((matched, lines, sum(printed.values())))
    extracted = sum(bag.values())
    if not options or max(option[0] for option in options) < 4:
        return dict(status="abstain", reason="insufficient_overlap", extracted=extracted)
    matched, lines, size = max(options, key=lambda x: x[0])
    if sum(count == matched for count, _, _ in options) != 1:
        return dict(status="abstain", reason="ambiguous_region", extracted=extracted)
    gap = size - matched
    return dict(
        status="inspect" if flagged(gap, size) else "below_threshold",
        extracted=extracted,
        lines=lines,
        printed=size,
        matched=matched,
        unexplained=gap,
    )


def flagged(gap, size):
    return gap >= 4 and 3 * gap >= size


def trace_gap(page, selected, stored):
    """Keep the original region fixed when inspecting pre-filter annotations."""
    return trace_regions(regions(page), selected, stored)


def trace_regions(panels, selected, stored):
    if selected["status"] != "inspect":
        return None
    printed = next(bag for lines, bag in panels if lines == selected["lines"])
    matched = sum((numeric_bag(stored) & printed).values())
    gap = selected["printed"] - matched
    return dict(
        stored=len(stored),
        matched=matched,
        unexplained=gap,
        inspect="source" if flagged(gap, selected["printed"]) else "filters",
    )


def pdf_text(pdf):
    return subprocess.check_output(["pdftotext", "-layout", str(pdf.resolve()), "-"]).decode(
        "utf-8"
    )


def screen_record(record, pdf, reader=pdf_text, *, source_url=None, expected_hash=None):
    """Check one document only, retaining explicit source overrides and exclusions."""
    paper = record.get("paper") or {}
    review = record.get("review") or {}
    main_url = paper.get("pdfUrl")
    url = source_url or main_url
    if not url:
        raise ValueError("A source URL is required")
    hashes = {expected_hash} if expected_hash else set()
    if url == main_url:
        hashes.update([review.get("pdfSha256"), paper.get("pdfSha256")])
    tables = defaultdict(list)
    stored = defaultdict(list)
    for entry in review.get("tableInventory") or []:
        if entry.get("pdfUrl", main_url) == url:
            hashes.add(entry.get("pdfSha256"))
            if entry["decision"] == "extracted":
                tables[entry["table"], entry["page"]] = []
    for b in paper.get("experiments") or []:
        source = (b.get("sourceTableUrl") or main_url or "").partition("#")[0]
        if source != url:
            continue
        key = b["table"], b["page"]
        stored[key].extend(r["value"] for r in b["results"] if type(r.get("value")) in (int, float))
        if b.get("reviewDecision") or b.get("rankingEligible") is False:
            continue
        tables[key].extend(
            r["value"]
            for r in b["results"]
            if not r.get("reviewDecision") and r.get("rankingEligible") is not False
        )
    if not tables:
        raise ValueError("No extracted tables for this document")
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    if any(h and h.lower() != digest for h in hashes):
        raise ValueError("The PDF hash differs from the extraction or requested source")
    pages = reader(pdf).split("\f")
    if pages and not pages[-1].strip():
        pages.pop()
    report = []
    for (name, page), scores in sorted(tables.items()):
        if type(page) is not int or not 1 <= page <= len(pages):
            raise ValueError(f"Invalid physical PDF page for {name}")
        text = pages[page - 1]
        result = inspect_page(text, scores)
        report.append(
            dict(
                table=name,
                page=page,
                **result,
                followup=trace_gap(text, result, stored[name, page]),
            )
        )
    return dict(pdf=url, sha256=digest, hashMatched=any(hashes), tables=report)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("record", type=Path)
    cli.add_argument("pdf", type=Path)
    cli.add_argument("--source-url", help="Exact PDF URL when the paper has several sources")
    cli.add_argument("--sha256", help="Expected PDF digest when missing from the extraction")
    args = cli.parse_args()
    print(
        json.dumps(
            screen_record(
                json.loads(args.record.read_bytes()),
                args.pdf,
                source_url=args.source_url,
                expected_hash=args.sha256,
            ),
            ensure_ascii=False,
            indent=2,
        )
    )
