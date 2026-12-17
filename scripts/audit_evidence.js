#!/usr/bin/env node
// Run against the same compiled corpus and comparison functions as the browser.
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const dist = path.resolve(__dirname, "../prototype/dist");
const noop = () => {};
const terra = process.argv.includes("--terra");
const [reportPath, blocksPath] = process.argv.slice(2).filter(arg => arg !== "--terra");
const arena = vm.createContext({document: {querySelector: () => ({}), querySelectorAll: () => [], addEventListener: noop},
  location: {hash: "#papers"}, window: {addEventListener: noop}, renderPapers: noop, URL, URLSearchParams});
const files = ["recsys-2026-agents.js", "data.js", "library-extra.js", "datasets.js", "ranking.js"];
if (terra) files.push("terra-evidence.js");
for (const file of [...files, "app.js"]) {
  vm.runInContext(fs.readFileSync(path.join(dist, file), "utf8"), arena, {filename: file});
}
if (terra) vm.runInContext("includeTerraEvidence(globalThis.terraEvidence)", arena);
const blocks = arena.entries();
const report = {domains: {}, aliasReview: [], modelReview: [], datasets: [], datasetReview: [], repeatedPanels: []};
// A canonical name with conflicting scores is suppressed even if other rows
// survive in the block. Keep those collisions separate from missing labels.
report.conflictingScores = [];
// Freeze the opportunity set *before* dropping rows and then dropping
// blocks without two methods. A table can disappear from the graph entirely.
if (!terra) {
  report.selection = [];
  report.retention = [];
}
const panels = [], aliases = new Map(), suggestions = new Map(), datasetWorks = new Map();
for (const [label, targets] of vm.runInContext("aliasTargets", arena)) {
  if (targets.size > 1) report.aliasReview.push({label, candidates: [...targets].sort()});
}
for (const {paper, source, experiment: e} of arena.rankingEvidence()) {
  const dim = arena.experimentDimensions(e, source.id);
  if (!terra && dim.benchmarkDomain === "Recommendation" && ["NDCG@10","NDCG@20"].includes(dim.metric)) {
    const active = arena.comparisonRows(source, e);
    const rejected = e.results.filter(r => !arena.isRankableResult(source, r));
    const disabled = e.rankingEligible === false || !["higher","lower"].includes(e.direction);
    const conflicts = disabled ? [] :
      e.results.filter(r => arena.isRankableResult(source, r) && !active.has(arena.modelName(r)));
    // Each excluded row could restore at most one method. A repeated identical
    // score under an accepted name is already represented by that method.
    const excluded = disabled ? e.results.length : rejected.length + conflicts.length;
    report.selection.push({work: paper.id, source: source.id, table: e.table, dataset: dim.dataset,
      metric: dim.metric, conflict: conflicts.length > 0,
      filtered: excluded > 0 || disabled, excluded, accepted: [...active.keys()].sort(),
      protocol: [dim.task, dim.protocol, dim.evalProtocol, dim.preprocessing,
        dim.language || "", dim.backbone || "", dim.trainingCondition || ""],
      direction: e.direction || ""});
  }
  if (e.rankingEligible === false || !arena.benchmarkTask(dim.reportedTask)) continue;
  const rows = arena.comparisonRows(source, e);
  const flags = new Set(e.results.filter(row => row.rankingEligible !== false && (!arena.modelName(row) || !rows.has(arena.modelName(row)))).map(row => row.label));
  if (flags.size) report.modelReview.push({source: source.id, table: e.table, dataset: e.dataset, metric: e.metric, labels: [...flags]});
  if (!flags.size) continue;
  const suppressed = new Map();
  for (const row of e.results) {
    if (!arena.isRankableResult(source, row)) continue;
    const name = arena.modelName(row);
    if (rows.has(name)) continue;
    if (!suppressed.has(name)) suppressed.set(name, []);
    suppressed.get(name).push({label: row.label, value: row.value, baseModel: row.baseModel});
  }
  const conflicts = [...suppressed].filter(([, group]) => new Set(group.map(row => row.value)).size > 1);
  if (conflicts.length) report.conflictingScores.push({source: source.id, table: e.table,
    url: arena.sourceTableUrl(source, e), dataset: e.dataset, metric: e.metric, survivingModels: rows.size,
    methods: Object.fromEntries(conflicts)});
}
const declared = new Set(blocks.flatMap(({experiment}) => experiment.results.map(row => row.model).filter(Boolean)));
for (const item of vm.runInContext("catalog", arena)) {
  for (const alias of item.aliases) {
    if (alias !== item.name && declared.has(alias)) report.aliasReview.push({label: alias, explicit: alias, catalogModel: item.name});
  }
}
for (const domain of ["Recommendation", "Search"]) {
  const scope = blocks.filter(entry => entry.experiment.benchmarkDomain === domain);
  const expected = new Map();
  let evaluated = 0;
  for (const entry of scope) {
    const {paper, source, experiment: e} = entry;
    const rows = arena.comparisonRows(source, e);
    if (!terra) report.retention.push(arena.rowRetention(source, e));
    const names = [...rows.keys()].sort();
    const label = e.reportedDataset;
    if (!aliases.has(e.dataset)) aliases.set(e.dataset, new Map());
    if (!datasetWorks.has(e.dataset)) datasetWorks.set(e.dataset, new Map());
    const domains = datasetWorks.get(e.dataset);
    if (!domains.has(domain)) domains.set(domain, new Set());
    domains.get(domain).add(paper.id);
    const forms = aliases.get(e.dataset);
    if (!forms.has(label)) forms.set(label, new Set());
    forms.get(label).add(paper.id);
    // Looser matching is used only to propose remaining names to a reviewer.
    const key = e.dataset.normalize("NFKD").toLowerCase().replace(/[^a-z0-9]/g, "");
    if (!suggestions.has(key)) suggestions.set(key, new Set());
    suggestions.get(key).add(e.dataset);
    panels.push({work: paper.id, source: source.id, venue: source.venue, year: source.year,
      sourceVersionBasis: source.sourceVersionBasis || null, inferredFields: e.inferredFields || [],
      table: e.table, url: arena.sourceTableUrl(source, e),
      domain, task: e.task, dataset: e.dataset, reported: label, preprocessing: e.preprocessing, split: e.evalProtocol,
      candidates: e.protocol, metric: e.metric, direction: e.direction, language: e.language || "", backbone: e.backbone || "", trainingCondition: e.trainingCondition || "",
      experimentOrigins: [...new Set([e.confirmedExperimentOrigin, ...[...rows.values()].map(r => r.confirmedExperimentOrigin)].filter(Boolean))], rows: names.map(n => [n, rows.get(n).value])});
    for (let i = 0; i < names.length; i++) {
      for (let j = i + 1; j < names.length; j++) {
        const a = names[i], b = names[j];
        const [row] = arena.pairEvidence(a, b, [entry]);
        const key = JSON.stringify([paper.id, a, b]);
        if (!expected.has(key)) expected.set(key, {sum: 0, blocks: 0});
        const item = expected.get(key);
        item.sum += row.outcome === a ? 1 : row.outcome === b ? 0 : .5;
        item.blocks++;
        evaluated++;
      }
    }
  }
  let differences = 0;
  const matches = arena.buildMatches(scope);
  for (const match of matches) {
    const key = JSON.stringify([match.paper.id, match.a, match.b]);
    const item = expected.get(key);
    if (!item || match.blocks !== item.blocks || match.point !== item.sum / item.blocks) differences++;
    expected.delete(key);
  }
  differences += expected.size;
  report.domains[domain] = {blocks: scope.length, blockPairs: evaluated, workPairs: matches.length, differences,
    ...(terra ? {terraPapers: new Set(scope.filter(row => row.source.terraDraft).map(row => row.paper.id)).size} : {})};
  if (differences) process.exitCode = 1;
}
for (const [canonical, forms] of aliases) {
  const papers = new Set([...forms.values()].flatMap(values => [...values]));
  report.datasets.push({canonical, papers: papers.size, labels: Object.fromEntries([...forms].map(([label, ids]) => [label, ids.size])),
    worksByDomain: Object.fromEntries([...datasetWorks.get(canonical)].map(([domain, ids]) => [domain, ids.size]))});
}
const byEdition = new Map();
for (const block of panels) {
  const year = arena.amazonDatasetEdition(block.dataset);
  if (!year) continue;
  if (!byEdition.has(year)) byEdition.set(year, {works: new Set(), labels: new Set(), blocks: 0});
  const group = byEdition.get(year);
  group.works.add(block.work); group.labels.add(block.dataset); group.blocks++;
}
report.amazonReleases = Object.fromEntries([...byEdition].sort().map(([year, group]) => [year,
  {works: group.works.size, datasets: group.labels.size, blocks: group.blocks}]));
report.datasets.sort((a, b) => b.papers - a.papers || a.canonical.localeCompare(b.canonical));
for (const variants of suggestions.values()) {
  if (variants.size > 1) report.datasetReview.push({variants: [...variants].sort().map(label => {
    const ids = new Set([...aliases.get(label).values()].flatMap(values => [...values]));
    return {label, works: ids.size, examples: [...ids].sort().slice(0, 3)};
  })});
}
for (const [label, forms] of aliases) {
  if (!["MovieLens", "Beauty", "Sports", "Toys", "Games", "Book", "Books", "Office", "Clothing", "Baby", "Electronics"].includes(label)) continue;
  report.datasetReview.push({label, sources: [...new Set([...forms.values()].flatMap(x => [...x]))].sort()});
}
const pair = arena.pairEvidence("SASRec", "BERT4Rec");
for (const [row, ref] of arena.repeatedPanels(pair)) {
  report.repeatedPanels.push({source: row.source.id, reference: ref.source.id, dataset: row.experiment.dataset, metric: row.experiment.metric});
}
if (!reportPath) throw new Error("Usage: node scripts/audit_evidence.js [--terra] REPORT.json [BLOCKS.json]");
fs.writeFileSync(reportPath, JSON.stringify(report, null, 2) + "\n");
if (blocksPath) fs.writeFileSync(blocksPath, JSON.stringify(panels));
console.log(JSON.stringify(report.domains));
