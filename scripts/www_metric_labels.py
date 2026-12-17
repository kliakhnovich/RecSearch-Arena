"""Reconcile corrected dataset labels with frozen experiment references."""
from hashlib import sha256
import json
import re

from www_configurations import before_configurations, register, resolve_probe


def before_metric_labels(raw, data):
    """Undo only registered metadata edits. Do not round-trip the score bytes."""
    raw = before_configurations(raw, data)
    path = data / "editions/metric-labels.json"
    if not path.is_file():
        return raw
    log = json.loads(path.read_bytes())
    if sha256(raw).hexdigest() != log["blocksSha256"]:
        return raw  # Historical inputs are checked by the next snapshot.
    pending = {(r["source"], r["table"], r["reported"], r["metric"]): r for r in log["edits"]}
    if len(pending) != len(log["edits"]) or {k[0] for k in pending} != set(log["sources"]):
        raise ValueError("Ambiguous dataset edit")

    def undo(m):
        b = json.loads(m[0] + b"}")
        key = b["source"], b["table"], b["reported"], b["metric"]
        if key not in pending:
            return m[0]
        edit = pending.pop(key)
        if b["dataset"] != edit["current"] or edit["previous"] == edit["current"]:
            raise ValueError("Wrong current dataset")
        b["dataset"] = edit["previous"]
        return json.dumps(b, ensure_ascii=False, separators=(",", ":")).encode()[:-1]

    old = re.sub(rb'\{"work":.*?(?=,"rows":\[)', undo, raw)
    if pending or sha256(old).hexdigest() != log["priorBlocksSha256"]:
        raise ValueError("Unrelated evidence changed alongside dataset labels")
    return old


def current_probes(sample, log, experiments, data=None):
    """Resolve the original probe IDs only after validating their target records."""
    panels = register(data).get("panels", {}) if data else {}
    edits = log["edits"]
    targets = {r["currentId"]: r for r in edits}
    old = {r["previousId"]: r for r in edits}
    if len(old) != len(edits) or len(targets) != len(edits) or old.keys() & targets.keys():
        raise ValueError("Ambiguous experiment ID change")
    for row in experiments:
        eid = row["experiment_id"]
        if eid in old:
            raise ValueError("Obsolete experiment ID")
        if eid not in targets:
            continue
        edit = targets.pop(eid)
        for field, attr in [
            ("source_id", "source"),
            ("source_table", "table"),
            ("pdf_page", "page"),
            ("reported_dataset", "reported"),
            ("dataset", "current"),
            ("metric", "metric"),
        ]:
            if row[field] != edit[attr]:
                raise ValueError("Wrong experiment for dataset correction")
    if targets:
        raise ValueError("Missing corrected experiment")
    out = []
    for target in sample:
        edit = old.get(target["experiment"])
        if edit:
            if any(target[k] != edit[k] for k in ("source", "table", "page")):
                raise ValueError("Holdout source mismatch")
            target = dict(target, experiment=edit["currentId"])
        if target.get("key") in panels:
            target = resolve_probe(target, panels[target["key"]])
        out.append(target)
    if len({t["experiment"] for t in out}) != len(out):
        raise ValueError("Two probes point to one experiment")
    return out
