"""Replay the exploratory numeric-region screen without access to the private corpus."""
import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path

from check_table_coverage import inspect_regions, numeric_bag, pdf_text, regions, trace_regions
from www_page_screen import read_page


def read(path):
    return json.loads(path.read_bytes())


def page_regions(key, source, values, read_text, cache, replay):
    """Keep only occurrence counts for scores that can affect a comparison.

    The snapshot stores no article text or unextracted decimal values.
    Index -1 pools every printed value outside the candidate score vocabulary.
    """
    vocabulary = sorted(numeric_bag(values))
    digest = hashlib.sha256("\n".join(map(str, vocabulary)).encode()).hexdigest()
    address = dict(
        sha256=source["sha256"], page=source.get("followupPage", source["page"]), vocabulary=digest
    )
    if not replay:
        panels = list(regions(read_text()))
        if cache is not None:
            ids = {x: i for i, x in enumerate(vocabulary)}
            encoded = []
            for lines, counts in panels:
                bins = Counter()
                for x, n in counts.items():
                    bins[ids.get(x, -1)] += n
                encoded.append([lines, sorted(bins.items())])
            cache[key] = dict(address, regions=encoded)
        return panels
    entry = cache[key]
    if any(entry[k] != v for k, v in address.items()):
        raise ValueError("Source address or comparison values changed for " + key)
    panels = []
    for lines, bins in entry["regions"]:
        counts = Counter()
        for i, n in bins:
            if not -1 <= i < len(vocabulary) or type(n) is not int or n <= 0:
                raise ValueError("Invalid count for " + key)
            counts[None if i == -1 else vocabulary[i]] += n
        panels.append((lines, counts))
    return panels


def audited(root, pdfs, reader=pdf_text, *, cache=None, replay=False):
    qa = root / "data/quality"
    details = read(root / "reports/quality.json")["details"]
    readings = read(qa / "reads.json")
    inventories = {}
    for step, path in [("before", qa / "before.json"), ("after", root / "data/blocks.json")]:
        inventory = defaultdict(list)
        for b in read(path):
            inventory[b["source"], b["table"]].append(b)
        inventories[step] = inventory
    results = []
    for item in read(qa / "sample.json")["sample"]:
        key = item["key"]
        row = details[key]
        if "before" not in row:
            continue
        source = readings[key]["source"]

        def read_text():
            pdf = pdfs / (key + ".pdf")
            if hashlib.sha256(pdf.read_bytes()).hexdigest() != source["sha256"]:
                raise ValueError("Wrong audit PDF for " + key)
            return reader(pdf).split("\f")[source["page"] - 1]

        values = {}
        for step, inventory in inventories.items():
            blocks = inventory[item["source"], item["table"]]
            values[step] = [v for b in blocks for _, v in b["rows"]]
        areas = page_regions(
            key, source, values["before"] + values["after"], read_text, cache, replay
        )
        scores = {}
        for step, cells in values.items():
            # Apply the rule to raw scores before reading the assessment.
            found = inspect_regions(areas, cells)
            scores[step] = dict(found, missingCells=len(row[step]["missingCells"]))
        results.append(
            dict(
                key=key,
                cohort=item["cohort"],
                source=item["source"],
                table=item["table"],
                page=source["page"],
                sha256=source["sha256"],
                **scores,
            )
        )
    return results


def masks(rows):
    by_block = defaultdict(list)
    for item in rows:
        by_block[item["experiment"]].append((item["model"], item["value"]))
    ordered = [sorted(by_block[k]) for k in sorted(by_block)]
    return dict(
        original=[v for block in ordered for _, v in block],
        methods=[v for block in ordered for _, v in block[::2]],
        blocks=[v for block in ordered[::2] for _, v in block],
    )


def library_scores(root, targets):
    """Read the demo's allowlisted numeric table rows without executing JS."""
    prefix = "const published = "
    with (root / "prototype/dist/data.js").open(encoding="utf-8") as f:
        line = f.readline().rstrip()
    if not line.startswith(prefix) or not line.endswith(";"):
        raise ValueError("Unknown demo format")
    panels = defaultdict(list)
    ids = {w for w, _, _ in targets}
    papers = json.loads(line[len(prefix) : -1])
    with (root / "prototype/dist/library-extra.js").open(encoding="utf-8") as f:
        extra = f.readline().rstrip().removeprefix("const additionalExperiments = ")
    for p, i, block in json.loads(extra.removesuffix(";")):
        if papers[p]["experiments"][i] is not None:
            raise ValueError("Overlapping evidence")
        papers[p]["experiments"][i] = block
    for paper in papers:
        if paper["id"] not in ids:
            continue
        for b in paper["experiments"]:
            panel = paper["id"], b.get("table"), b.get("page")
            if panel in targets:
                panels[targets[panel]].extend(
                    r["value"] for r in b["results"] if type(r.get("value")) in (int, float)
                )
    return panels


def holdout(root, folder, reader=None, *, cache=None, replay=False, historical=False):
    data = root / "data"
    obs = read(data / "holdout/observations.json")
    targets = read(data / "holdout/sample.json")["sample"]
    by_panel = {(t["source"], t["table"], t["page"]): t["key"] for t in targets}
    if len(by_panel) != len(targets):
        raise ValueError("Duplicate target")
    stored = library_scores(root, by_panel)
    selected = {}
    with (data / "experiments.jsonl").open("rb") as f:
        for e in map(json.loads, f):
            k = by_panel.get((e["source_id"], e["source_table"], e["pdf_page"]))
            if k:
                selected[e["experiment_id"]] = k
    panels = defaultdict(list)
    with (data / "results.jsonl").open("rb") as f:
        for r in map(json.loads, f):
            eid = r["experiment_id"]
            if eid in selected:
                panels[selected[eid]].append(
                    dict(experiment=eid, model=r["model_id"], value=r["value"])
                )
    results = []
    if historical:
        from www_configurations import original_panel, register
        for key, entry in register(data).get("panels", {}).items():
            stored[key], panels[key] = original_panel(entry)
    for item in targets:
        key = item["key"]
        if not panels[key]:
            raise ValueError("Missing control panel " + key)

        def read_text():
            pdf = folder / (key + ".pdf")
            return (read_page(pdf, obs[key], reader) if reader else read_page(pdf, obs[key]))[1]

        page = obs[key].get("followupPage", obs[key]["page"])
        areas = page_regions(key, obs[key], stored[key], read_text, cache, replay)
        arms = masks(panels[key])
        scores = {
            name: inspect_regions(areas, values)
            for name, values in arms.items()
            if name == "original" or len(values) < len(arms["original"])
        }
        if not stored[key] or numeric_missing(stored[key], arms["original"]):
            raise ValueError("Ranked cells missing from the source library " + key)
        scores["followup"] = trace_regions(areas, scores["original"], stored[key])
        results.append(
            dict(
                key=key,
                cohort=item["cohort"],
                source=item["source"],
                table=item["table"],
                page=page,
                sha256=obs[key]["sha256"],
                **scores,
            )
        )
    return results


def numeric_missing(stored, selected):
    return bool(Counter(selected) - Counter(stored))


def summarize(qa, panels):
    assessment, sensitivity = {}, {}
    for cohort in sorted({p["cohort"] for p in qa}):
        rows = [p for p in qa if p["cohort"] == cohort]
        assessment[cohort] = {
            step: {
                flag: Counter(
                    p[step]["status"] for p in rows if bool(p[step]["missingCells"]) == missing
                )
                for flag, missing in [("missing", True), ("complete", False)]
            }
            for step in ("before", "after")
        }
    for cohort in ["all", *sorted({p["cohort"] for p in panels})]:
        rows = [p for p in panels if cohort == "all" or p["cohort"] == cohort]
        sensitivity[cohort] = {
            "original": Counter(p["original"]["status"] for p in rows),
            "followup": Counter(p["followup"]["inspect"] for p in rows if p["followup"]),
            **{
                name: {
                    status: Counter(
                        p[name]["status"]
                        for p in rows
                        if name in p and p["original"]["status"] == status
                    )
                    for status in ("inspect", "abstain", "below_threshold")
                }
                for name in ("methods", "blocks")
            },
        }
    return dict(audit=assessment, masks=sensitivity)


def save(path, qa, panels):
    summary = summarize(qa, panels)
    path.write_text(
        json.dumps(
            dict(summary=summary, audit=qa, holdout=panels),
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
        + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary["audit"]))
    print(json.dumps(summary["masks"]["all"]))


def export_queue(root, panels, path):
    targets = {t["key"]: t for t in read(root / "data/holdout/sample.json")["sample"]}
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "key",
                "cohort",
                "source",
                "table",
                "pdf_page",
                "pdf",
                "sha256",
                "screen",
                "check",
                "lines",
                "printed",
                "ranked",
                "ranked_matched",
                "stored",
                "stored_matched",
                "still_unexplained",
                "reason",
            ]
        )
        for item in panels:
            s = item["original"]
            if s["status"] == "below_threshold":
                continue
            follow = item["followup"] or {}
            k, page = item["key"], item["page"]
            url = targets[k]["pdf"].split("#")[0] + f"#page={page}"
            writer.writerow(
                [
                    k,
                    item["cohort"],
                    item["source"],
                    item["table"],
                    page,
                    url,
                    item["sha256"],
                    s["status"],
                    follow.get("inspect", "layout"),
                    " ".join(map(str, s.get("lines", []))),
                    s.get("printed"),
                    s["extracted"],
                    s.get("matched"),
                    follow.get("stored"),
                    follow.get("matched"),
                    follow.get("unexplained"),
                    s.get("reason"),
                ]
            )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("release", type=Path)
    cli.add_argument("audit_pdfs", type=Path)
    cli.add_argument("probe_pdfs", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--queue", type=Path)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument("--snapshot", type=Path, help="Record numeric region counts during a PDF run")
    mode.add_argument(
        "--replay", type=Path, help="Use recorded counts and ignore both PDF directories"
    )
    args = cli.parse_args()
    cache = read(args.replay) if args.replay else {}
    opts = dict(cache=cache, replay=bool(args.replay))
    qa = audited(args.release, args.audit_pdfs, **opts)
    panels = holdout(args.release, args.probe_pdfs, **opts)
    if set(cache) != {item["key"] for item in qa + panels}:
        raise ValueError("Unexpected pages in the snapshot")
    save(args.output, qa, panels)
    if args.snapshot:
        args.snapshot.write_text(json.dumps(cache, separators=(",", ":")) + "\n", encoding="utf-8")
    if args.queue:
        export_queue(args.release, panels, args.queue)
