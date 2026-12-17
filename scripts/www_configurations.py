"""Reconcile table-specific configuration repairs with the original blinded probes."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import re


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def register(data):
    path = data / "row-retention/configurations.json"
    return json.loads(path.read_bytes()) if path.is_file() else {}


def restore(raw, log):
    """Replace only the registered table slices. Both sides have independent byte hashes."""
    if sha256(raw).hexdigest() != log["blocksSha256"]:
        raise ValueError("Unexpected configuration audit input")
    keys = {(p["source"], p["table"]): key for key, p in log["panels"].items()}
    if not keys or len(keys) != len(log["panels"]):
        raise ValueError("Duplicate or empty configuration register")
    pieces = re.split(rb'(?<=\}),(?=\{"work":)', raw[1:-1])
    indices = defaultdict(list)
    for i, piece in enumerate(pieces):
        b = json.loads(piece)
        key = keys.get((b["source"], b["table"]))
        if key:
            indices[key].append(i)
    for key, entry in log["panels"].items():
        ids = indices[key]
        if (not ids or len(ids) != len(entry["blocks"]) or ids[-1] - ids[0] + 1 != len(ids)
                or len(entry["prior"]) != len(entry["priorExperiments"])):
            raise ValueError("Incomplete panel " + key)
        for i, spec in zip(ids, entry["blocks"]):
            b = json.loads(pieces[i])
            scores = sorted([name, float(value)] for name, _, _, _, value in spec["rows"])
            if (sorted(b["rows"]) != scores or b["direction"] != "higher"
                    or b["reported"] != spec["dataset"] or len(dict(scores)) != len(scores)):
                raise ValueError("Configuration score drift in " + key)
            pieces[i] = None
        pieces[ids[0]] = encode(entry["prior"])[1:-1]
    result = b"[" + b",".join(b for b in pieces if b is not None) + b"]"
    if sha256(result).hexdigest() != log["priorBlocksSha256"]:
        raise ValueError("Unregistered changes outside configuration edits")
    return result


def before_location_correction(raw, data):
    """Recover the exact graph fingerprinted before the Table 5 URL repair."""
    path = data / 'source-first/location-correction.json'
    if not path.is_file():
        return raw
    change = json.loads(path.read_bytes())
    if sha256(raw).hexdigest() != change['afterSha256']:
        return raw  # Historical snapshots are checked against their own digest.
    url = change['url'].encode()
    if raw.count(url) != change['count']:
        raise ValueError('Unexpected number of repaired URLs')
    prior = raw.replace(url, change['oldUrl'].encode())
    if sha256(prior).hexdigest() != change['priorSha256']:
        raise ValueError('Unregistered changes outside repaired URLs')
    return prior


def before_sample_exclusion(raw, data):
    """Replay the pre-review sample. Never reinsert these scores into live comparisons."""
    raw = before_location_correction(raw, data)
    path = data / 'source-first/sample-correction.json'
    if not path.is_file():
        return raw
    patch = json.loads(path.read_bytes())
    if sha256(raw).hexdigest() != patch['afterSha256']:
        return raw  # Historical snapshots are checked against their own digest.
    pending = {(item['dataset'], item['metric']): item['score'] for item in patch['excluded']}
    if len(pending) != len(patch['excluded']):
        raise ValueError('Repeated exclusion coordinate')
    pieces = re.split(rb'(?<=\}),(?=\{"work":)', raw[1:-1])
    for n, piece in enumerate(pieces):
        if encode(patch['source']) not in piece:
            continue
        block = json.loads(piece)
        if block['source'] == patch['source'] and block['table'] == patch['table']:
            k = block['reported'], block['metric']
            if k not in pending or patch['model'] in dict(block['rows']):
                raise ValueError('Unexpected test-sample row')
            restored = encode([patch['model'], pending.pop(k)])
            pieces[n] = piece.replace(b'"rows":[', b'"rows":[' + restored + b',', 1)
    restored = b'[' + b','.join(pieces) + b']'
    if pending or sha256(restored).hexdigest() != patch['beforeSha256']:
        raise ValueError('Sample exclusion failed to reconstruct frozen graph')
    return restored


def before_configurations(raw, data):
    raw = before_sample_exclusion(raw, data)
    log = register(data)
    if log and sha256(raw).hexdigest() == log["blocksSha256"]:
        return restore(raw, log)
    return raw


def resolve_probe(target, entry):
    """Require the very same labels, method identities, and paired scores."""
    if target["experiment"] != entry["priorProbe"] or any(
        target[k] != entry[k] for k in ("source", "table", "page")
    ):
        raise ValueError("Stale configuration probe")
    old = entry["prior"][entry["priorExperiments"].index(entry["priorProbe"])]
    block, = [b for b in entry["blocks"] if b["experiment"] == entry["probe"]]
    cells = {(r[0], r[1]): float(r[-1]) for r in block["rows"]}
    for m, label in zip(target["methods"], target["printed"], strict=True):
        if cells.get((m, label)) != dict(old["rows"])[m]:
            raise ValueError("Configuration changed a probe cell")
    return dict(target, experiment=entry["probe"])


def original_panel(entry):
    """Recover the score multisets for the original alert, before any follow-up."""
    cells = {}
    for block in entry["blocks"] + entry.get("unranked", []):
        for name, label, line, col, printed in block["rows"]:
            identity = (name, label, printed)
            if cells.setdefault((line, col), identity) != identity:
                raise ValueError("Inconsistent shared reference")
    # Restore the raw multiset for the original screen. A full reference used
    # at two different budgets occurs once per metric in the PDF.
    # JS writes exact integers without a decimal point in the original demo.
    stored = [int(v) if v.is_integer() else v for _, _, token in cells.values()
              for v in [float(token)]]
    ranked = [dict(experiment=eid, model="m_" + sha256(encode([name])).hexdigest()[:24], value=v)
              for eid, block in zip(entry["priorExperiments"], entry["prior"], strict=True)
              for name, v in block["rows"]]
    if Counter(r["value"] for r in ranked) - Counter(stored):
        raise ValueError("Missing original score")
    return stored, ranked


def verify_addresses(log, observations, pdf_dir=None):
    """Check that the reported version, PDF page, token boundaries and ties agree."""
    from www_page_screen import read_page
    unique, appearances = set(), 0
    for key, entry in log["panels"].items():
        obs = observations[key]
        if (entry["sha256"] != obs["sha256"]
                or entry["page"] != obs.get("followupPage", obs["page"])):
            raise ValueError("Source version mismatch for " + key)
        if pdf_dir is not None:
            _, text = read_page(pdf_dir / (key + ".pdf"), obs)
            page = text.splitlines()
        original_panel(entry)
        for block in entry["blocks"]:
            for _, _, line, col, printed in block["rows"]:
                if min(line, col) < 1 or not re.fullmatch(r"\d*\.\d+", printed):
                    raise ValueError("Invalid address for " + key)
                if pdf_dir is not None:
                    text = page[line - 1]
                    if ((col > 1 and not text[col - 2].isspace())
                            or not re.match(re.escape(printed) + r"(?=\s|†|$)", text[col - 1:])):
                        raise ValueError(f"{key} score missing at {line}@{col}")
                unique.add((entry["sha256"], entry["page"], line, col))
                appearances += 1
    return dict(panels=len(log["panels"]), appearances=appearances, distinct=len(unique))


def export_cells(release, output, pdf_dir=None):
    """Join every configuration to the exact published experiment, method and value."""
    import csv
    from www_row_retention import records
    data = release / "data"
    log = register(data)
    if sha256(before_sample_exclusion((data / "blocks.json").read_bytes(), data)).hexdigest() != log["blocksSha256"]:
        raise ValueError("Wrong graph for configuration checks")
    observations = json.loads((data / "holdout/observations.json").read_bytes())
    summary = verify_addresses(log, observations, pdf_dir)
    names = {m["model_id"]: m["name"] for m in records(data, "models")}
    experiments = {e["experiment_id"]: e for e in records(data, "experiments")}
    actual = defaultdict(dict)
    targets = {(v["source"], v["table"], v["page"]) for v in log["panels"].values()}
    for row in records(data, "results"):
        eid, mid = row["experiment_id"], row["model_id"]
        e = experiments[eid]
        if (e["source_id"], e["source_table"], e["pdf_page"]) not in targets:
            continue
        if names[mid] in actual[eid]:
            raise ValueError("Duplicate method " + eid)
        actual[eid][names[mid]] = row
    addresses = set()
    with output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["key", "experiment_id", "model_id", "method", "printed_label",
                         "dataset", "metric", "score", "version_basis", "pdf", "sha256",
                         "page", "line", "character", "shared_reference"])
        for key, entry in log["panels"].items():
            for block in entry["blocks"]:
                eid = block["experiment"]
                e = experiments[eid]
                if (e["source_id"], e["source_table"], e["pdf_page"], e["reported_dataset"],
                    e["reported_metric"]) != (entry["source"], entry["table"], entry["page"],
                                              block["dataset"], block["metric"]):
                    raise ValueError("Misaligned source panel " + key)
                pending = actual.pop(eid)
                for method, label, line, col, token in block["rows"]:
                    r = pending.pop(method)
                    if r["value"] != float(token) or r["label"] != label:
                        raise ValueError("Mismatched published cell " + eid)
                    addr = (entry["sha256"], entry["page"], line, col)
                    safe = "'" + label if label.startswith(("=", "+", "-", "@")) else label
                    writer.writerow([key, eid, r["model_id"], method, safe, e["dataset"],
                                     e["metric"], token, entry["version"], entry["url"],
                                     entry["sha256"], entry["page"], line, col, addr in addresses])
                    addresses.add(addr)
                if pending:
                    raise ValueError("Missing address in " + eid)
    if actual:
        raise ValueError("Unaccounted experiments")
    return summary


if __name__ == "__main__":
    import argparse
    from pathlib import Path
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("release", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--pdf-dir", type=Path)
    args = cli.parse_args()
    print(export_cells(args.release, args.output, args.pdf_dir))
