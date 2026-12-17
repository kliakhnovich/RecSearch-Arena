"use strict";
// Project the rows actually visible to Pairwise, in audit_evidence.js order.
// The builder reads the original corpus. Replay only has the sanitized demo.
function details(arena) {
  const evidence = arena.scopedRankingEntries();
  const blocks = [];
  for (const domain of ["Recommendation", "Search"]) {
    for (const {source, experiment: e} of evidence) {
      if (e.benchmarkDomain !== domain) continue;
      const rows = arena.comparisonRows(source, e);
      const sourceIndex = source.experiments.findIndex(raw => raw.results === e.results);
      if (sourceIndex < 0) throw new Error("Missing experiment in source " + source.id);
      blocks.push({source: source.id, sourceIndex, table: e.table, page: e.page, reportedMetric: e.reportedMetric,
        panelAxis: e.panelAxis, panelValue: e.panelValue, populationFlag: e.populationFlag,
        reportedTask: e.reportedTask, inferredFields: e.inferredFields,
        rows: [...rows.keys()].sort().map(name => {
          const r = rows.get(name);
          const loc = arena.scoreLocator(e, r);
          if (!loc && (r.sourcePage != null || r.sourceTable != null)) throw new Error("Incomplete score locator " + source.id);
          return {name, value: r.value, label: r.label, column: r.sourceColumn || e.sourceColumn,
            row: r.sourceRow, address: r.sourceAddress, scoreUrl: loc?.url, scoreTable: loc?.table};
        })});
    }
  }
  return blocks;
}

module.exports = details;

if (require.main === module) {
  const fs = require("node:fs");
  const path = require("node:path");
  const vm = require("node:vm");
  const arena = vm.createContext({window: {}});
  for (const name of ["recsys-2026-agents",
      "data", "library-extra", "datasets", "ranking", "paper-index"]) {
    const file = path.join(__dirname, "../prototype/dist", name + ".js");
    vm.runInContext(fs.readFileSync(file, "utf8"), arena, {filename: name});
  }
  const sources = vm.runInContext("published", arena).map(p => ({
    id: p.id, sourceVersion: p.sourceVersion, sourceVersionBasis: p.sourceVersionBasis,
    pdfSha256: p.pdfSha256, extractionModel: p.extractionModel, curationStatus: p.curationStatus
  }));
  fs.writeFileSync(process.argv[2], JSON.stringify({
    works: arena.window.paperWorkIndex, keys: arena.window.arenaExperimentKeys,
    probes: arena.window.arenaPairProbes,
    blocks: details(arena), catalog: vm.runInContext("catalog", arena), sources
  }));
}
