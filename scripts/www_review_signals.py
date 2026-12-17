"""Reconstruct the original numeric alerts, then attach separate source review notes."""
import argparse
from collections import Counter
import csv
from hashlib import sha256
from pathlib import Path

from www_coverage_screen import holdout, read
from www_page_screen import read_page


def check_record(item, assessment, pdf_dir=None):
    key = item["key"]
    lines = assessment["lines"]
    if (
        item["sha256"] != assessment["sha256"]
        or item["page"] != assessment["page"]
        or not lines
        or sorted(set(lines)) != lines
        or min(lines) < 1
        or assessment["category"]
        not in {"excluded", "layout", "filters", "possible_gap", "uncertain"}
        or not assessment["note"].strip()
    ):
        raise ValueError("Invalid review or page for " + key)
    if pdf_dir is not None:
        _, text = read_page(pdf_dir / (key + ".pdf"), item)
        page = text.splitlines()
        normalized = "\n".join(" ".join(page[i - 1].split()) for i in lines)
        if sha256(normalized.encode()).hexdigest() != assessment["linesSha256"]:
            raise ValueError("Review evidence has changed for " + key)


def review(release, output, pdf_dir=None):
    data = release / "data"
    folder = data / "row-retention"
    notes = read(folder / "review.json")
    pages = read(folder / "regions.json")
    queries = {v["key"]: v for v in read(data / "holdout/sample.json")["sample"]}
    panels = holdout(release, None, cache=pages, replay=True, historical=True)
    signal = Counter(p["original"]["status"] for p in panels)
    if {p["key"] for p in panels if p["original"]["status"] != "below_threshold"} != notes.keys():
        raise ValueError("Review set differs from the original screen")
    with output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "key",
                "cohort",
                "source",
                "table",
                "page",
                "pdf",
                "pdf_sha256",
                "initial",
                "followup",
                "ranked_scores",
                "region_decimals",
                "matched",
                "review",
                "text_lines",
                "note",
            ]
        )
        for item in panels:
            key = item["key"]
            if key not in notes:
                continue
            n = notes[key]
            check_record(item, n, pdf_dir)
            original = item["original"]
            url = queries[key]["pdf"].partition("#")[0] + "#page=" + str(item["page"])
            writer.writerow(
                [
                    key,
                    item["cohort"],
                    item["source"],
                    item["table"],
                    item["page"],
                    url,
                    item["sha256"],
                    original["status"],
                    (item["followup"] or {}).get("inspect", ""),
                    original["extracted"],
                    original.get("printed"),
                    original.get("matched"),
                    n["category"],
                    " ".join(map(str, n["lines"])),
                    n["note"],
                ]
            )
    print("Screen", dict(signal), "Review", dict(Counter(n["category"] for n in notes.values())))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("release", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--pdf-dir", type=Path)
    args = cli.parse_args()
    review(args.release, args.output, args.pdf_dir)
