const content = document.querySelector("#content");
const dialog = document.querySelector("#dialog");
const dialogBody = document.querySelector("#dialog-body");
const filters = {benchmarkDomain: "Recommendation", task: "", dataset: "", preprocessing: "", evalProtocol: "", protocol: "", metric: "", population: ""};
let rankingSort = "conservative";
let minimumPapers = 1;
let graphDomain = "Recommendation";
let graphNodeLimit = 50;
let graphMinimumPapers = 3;
let graphMode = "contradictions";
let graphFocus = "";
let analysisDomain = "Recommendation";
let analysisModelName = "SASRec";
let analysisPaperId = "";
const modelAnalysisMemo = new Map();
const paperAuditMemo = new Map();
const rankingMemo = new Map();
let normalizedEntryCache = null;
let appearanceIndex = null;
let graphCachePromise = null;
const catalogByName = new Map(catalog.map(item => [item.name, item]));
for (const item of catalog) {
  const name = canonicalModel(item.name);
  if (!catalogByName.has(name)) catalogByName.set(name, item);
}
const INITIAL_RANKING_ROWS = 100;
const INITIAL_EVIDENCE_ROWS = 80;
const labels = {
  rankings: ["Model rankings", "Compare recommendation and search models under the same evaluation conditions."],
  graph: ["Comparison graph", "Explore which models beat each other in direct published comparisons."],
  analysis: ["Evidence analysis", "Inspect a model's record or audit a paper against the rest of the literature."],
  pairs: ["Pairwise leaderboard", "Head-to-head rankings for any two models, with every result traced to its source."],
  papers: ["Paper library", "Find processed papers, source versions, and available work."],
  models: ["Model registry", "Find original papers, aliases, and every indexed benchmark appearance."],
  methodology: ["Methodology", "How RecSearch-Arena turns benchmark tables into comparable evidence."],
};
let activePair = null;
function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, character => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}
const esc = escapeHtml;
function safeUrl(value) {
  try {
    const url = new URL(value);
    return url.protocol === "https:" ? url.href : "";
  } catch {
    return "";
  }
}
function sourceLink(url, label) {
  const href = safeUrl(url);
  return href ? `<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>` : "";
}
function paperSources(paper) {
  const doi = paper.id?.startsWith("doi:") ? paper.id.slice(4) : "";
  const landingUrl = paper.landingUrl ?? (doi ? `https://doi.org/${doi}` : paper.url);
  const pdfUrl = paper.pdfUrl ?? (doi.startsWith("10.1145/") ? `https://dl.acm.org/doi/pdf/${doi}` : paper.url);
  return {landingUrl, pdfUrl};
}
function loadPaperDetails() { return Promise.resolve(); }
function loadGraphCache() {
  if (window.precomputedGraphCache) return Promise.resolve(window.precomputedGraphCache);
  if (!graphCachePromise) graphCachePromise = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = terraEvidenceDigest ? "terra-graph-cache.js?v=20261215a" : "graph-cache.js?v=20261215a";
    script.onload = () => resolve(window.precomputedGraphCache);
    script.onerror = () => reject(new Error("Could not load graph cache"));
    document.head.append(script);
  });
  return graphCachePromise;
}
function modelAppearances(name) {
  if (!appearanceIndex) {
    appearanceIndex = new Map();
    const byPaper = new Map();
    for (const {source: paper, experiment} of entries()) {
      if (!byPaper.has(paper)) byPaper.set(paper, new Set());
      const names = byPaper.get(paper);
      [...comparisonRows(paper, experiment).keys()].forEach(name => names.add(name));
    }
    for (const [paper, names] of byPaper) {
      for (const model of names) {
        if (!appearanceIndex.has(model)) appearanceIndex.set(model, []);
        appearanceIndex.get(model).push(paper);
      }
    }
  }
  return appearanceIndex.get(name) ?? [];
}
function modelProvenance(name, compact = false) {
  const item = catalogByName.get(name);
  if (item?.originVerified) return `${esc(item.family)} · ${sourceLink(item.url, item.origin)}`;
  return "Origin pending";
}
// Label sensitivity only removes existing comparisons. Never reinterpret a method.
function reportedName(name, label) {
  const clean = s => typeof s === "string" ?
    s.normalize("NFC").replace(/[ \t\r\n\f\v]+/g, " ").replace(/^ | $/g, "").toLowerCase() : "";
  const n = clean(name), t = clean(label);
  if (!t) return "missing";
  if (t === n) return "literal";
  return n && t.replace(/ *\[[0-9]+(?: *, *[0-9]+)*\]$/, "") === n ? "citation" : "other";
}
function filterNames(rows, left, right, mode) {
  if (mode !== "literal" && mode !== "cited") return rows;
  const keep = kind => kind === "literal" || (mode === "cited" && kind === "citation");
  return rows.filter(r => keep(reportedName(left, r.leftResult.label)) &&
    keep(reportedName(right, r.rightResult.label)));
}
function linkedScore(experiment, result, name) {
  const loc = scoreLocator(experiment, result);
  const note = loc ? sourceLink(loc.url, loc.table + " · p. " + loc.page) : "";
  const raw = result.label || "";
  const label = raw === name ? "" : "<small>" + (raw ? "Reported as " + esc(raw) : "No label recorded") + "</small>";
  return esc(result.value) + label + (note ? "<small>" + note + "</small>" : "");
}
function sourceTableUrl(paper, experiment) {
  if (safeUrl(experiment.sourceTableUrl)) return experiment.sourceTableUrl;
  const {pdfUrl, landingUrl} = paperSources(paper);
  if (!pdfUrl) return landingUrl;
  const base = pdfUrl.replace(/#.*$/, "");
  return experiment.page ? `${base}#page=${experiment.page}` : base;
}
function entries() {
  if (!normalizedEntryCache) normalizedEntryCache = scopedRankingEntries();
  return normalizedEntryCache;
}
function unique(values) {
  return [...new Set(values)].sort();
}
const aliasIndex = new Map();
function filterAliases(key, value) {
  const reported = {dataset: "reportedDataset", metric: "reportedMetric", protocol: "reportedProtocol",
    preprocessing: "reportedPreprocessing", evalProtocol: "reportedEvalProtocol", task: "reportedTask"};
  if (!value || (!reported[key] && key !== "model")) return [];
  if (!aliasIndex.has(key)) {
    const byValue = new Map();
    const add = (name, alias) => {
      if (!alias || alias === name) return;
      if (!byValue.has(name)) byValue.set(name, new Set());
      byValue.get(name).add(alias);
    };
    if (key === "model") {
      for (const [alias, name] of modelSpellings) add(name, alias);
      for (const item of catalog) for (const alias of item.aliases) add(canonicalModel(item.name), alias);
    } else {
      for (const {experiment} of entries()) add(experiment[key], experiment[reported[key]]);
    }
    aliasIndex.set(key, byValue);
  }
  return aliasIndex.get(key).get(value) || [];
}
function filterOptions(key, values, selected) {
  const options = values.map(option => typeof option === "string" ? {value: option} : option);
  const render = ({value, count}) => `<option value="${esc(value)}" ${value === selected ? "selected" : ""}>${esc(value)}${count === undefined ? "" : ` (${count})`}</option>`;
  if (key !== "dataset") return options.map(render).join("");
  const editions = new Map(), other = [];
  for (const option of options) {
    const year = amazonDatasetEdition(option.value);
    if (!year) { other.push(option); continue; }
    if (!editions.has(year)) editions.set(year, []);
    editions.get(year).push(option);
  }
  if (!editions.size) return other.map(render).join("");
  const group = (title, items) => `<optgroup label="${esc(title)}">${items.map(render).join("")}</optgroup>`;
  return [...editions.keys()].sort().map(year => group(
    "Amazon Reviews · " + (year === "unspecified" ? "Release unspecified" : year),
    editions.get(year).sort((a, b) => a.value.localeCompare(b.value, "en"))
  )).join("") + (other.length ? group("Other datasets", other) : "");
}
function selectFilter(key, title, values, placeholder) {
  if (!values.length) return "";
  return `<label class="filter">${title}<arena-picker><select data-filter="${key}">
    <option value="">${placeholder}</option>${filterOptions(key, values, filters[key])}</select></arena-picker></label>`;
}
const domainExamples = {Recommendation: ["LightGCN", "SASRec"], Search: ["BM25", "Contriever"]};

function selectDomain(domain) {
  if (!Object.hasOwn(domainExamples, domain)) return;
  if (filters.benchmarkDomain !== domain) {
    for (const key of Object.keys(filters)) filters[key] = key === "benchmarkDomain" ? domain : "";
    minimumPapers = 1;
    rankingSort = "conservative";
  }
  if (graphDomain !== domain) {
    graphDomain = domain;
    graphFocus = "";
  }
  if (analysisDomain !== domain) {
    analysisDomain = domain;
    analysisModelName = domain === "Search" ? "BM25" : "SASRec";
    analysisPaperId = "";
    modelAnalysisMemo.clear();
    paperAuditMemo.clear();
  }
}

function domainFilter(all) {
  // Always offer both fields, even if a dataset is specific to one of them.
  const counts = new Map(Object.keys(domainExamples).map(domain => [domain, new Set()]));
  for (const {paper, experiment} of all) counts.get(experiment.benchmarkDomain)?.add(paper.id);
  return `<div class="domain-tabs" role="group" aria-label="Ranking domain">${[...counts].map(([domain, works]) =>
    `<button type="button" data-ranking-domain="${domain}" aria-pressed="${domain === filters.benchmarkDomain}">
      ${domain}<small>${works.size.toLocaleString("en")} papers</small></button>`).join("")}</div>`;
}
function facetOptions(all, facetKey) {
  const papersByValue = new Map();
  for (const {paper, experiment} of all.filter(({experiment}) => Object.entries(filters).every(([key, value]) =>
    key === facetKey || !value || experiment[key] === value
  ))) {
    const value = experiment[facetKey];
    if (value === undefined || value === null || value === "") continue;
    if (!papersByValue.has(value)) papersByValue.set(value, new Set());
    papersByValue.get(value).add(paper.id);
  }
  return [...papersByValue].map(([value, papers]) => ({value, count: papers.size}))
    .sort((a, b) => b.count - a.count || a.value.localeCompare(b.value));
}
function thresholdControl(title, key, value, max) {
  const attribute = key === "rank" ? "data-min-papers" : 'data-graph-control="papers"';
  return `<div class="filter paper-threshold"><label>${title}<input type="number" class="threshold-number" min="1" max="${max}" step="1" value="${value}" data-threshold-number="${key}"></label>
    <input type="range" min="1" max="${max}" step="1" value="${value}" ${attribute} aria-label="${title} slider"></div>`;
}
function stat(label, value) {
  return `<div class="stat"><strong>${value}</strong><span>${label}</span></div>`;
}
function conferenceStats() {
  const eligible = new Set(entries().map(({paper}) => paper.id));
  const groups = new Map();
  for (const paper of published) {
    const label = `${paper.venue || "Unknown venue"}${paper.year ? ` ${paper.year}` : ""}`;
    if (!groups.has(label)) groups.set(label, {label, total: 0, ranking: 0, evidenceOnly: 0});
    const row = groups.get(label);
    row.total += 1;
    if (eligible.has(paper.id)) row.ranking += 1;
    else row.evidenceOnly += 1;
  }
  return [...groups.values()].sort((a, b) => b.total - a.total || a.label.localeCompare(b.label));
}
function sortedRanking(group) {
  return [...group].sort((a, b) => {
    if (rankingSort === "conservative" && a.status !== b.status) return a.status === "Established" ? -1 : 1;
    if (rankingSort === "papers") return b.papers.size - a.papers.size || b.matches - a.matches || b.conservative - a.conservative;
    if (rankingSort === "pairs") return b.matches - a.matches || b.papers.size - a.papers.size || b.conservative - a.conservative;
    if (rankingSort === "score") return b.rating - a.rating || b.conservative - a.conservative;
    return b.conservative - a.conservative || b.rating - a.rating || a.name.localeCompare(b.name);
  });
}
function sortHeader(key, label) {
  return `<button class="sort-button ${rankingSort === key ? "active" : ""}" data-ranking-sort="${key}">${label}<span aria-hidden="true">${rankingSort === key ? "↓" : "↕"}</span></button>`;
}
function hydrateRanking(groups) {
  return groups.map(group => group.map(row => ({
    ...row,
    papers: new Set(row.papers),
    opponents: new Set(row.opponents),
  })));
}
function activeRankingCache() {
  const cache = terraEvidenceDigest ? window.terraRankingCache
    : typeof precomputedRankingCache === "undefined" ? null : precomputedRankingCache;
  const unfiltered = Object.entries(filters).every(([name, value]) => name === "benchmarkDomain" || !value);
  return unfiltered && cache?.entries[filters.benchmarkDomain] &&
    cache.signature === currentCorpusSignature() ? cache : null;
}
function cachedRankings(matches, cache) {
  const key = JSON.stringify(filters);
  if (rankingMemo.has(key)) return rankingMemo.get(key);
  const components = cache
    ? hydrateRanking(cache.entries[filters.benchmarkDomain])
    : fitRankings(matches);
  rankingMemo.set(key, components);
  return components;
}
function populationFilter(mode, pair = false) {
  return `<label class="filter">Evaluation population<arena-picker><select ${pair ? "data-pair-filter" : "data-filter"}="population">
    <option value="">All blocks</option>
    <option value="unflagged" ${mode === "unflagged" ? "selected" : ""}>Omit flagged blocks</option>
    <option value="flagged" ${mode === "flagged" ? "selected" : ""}>Flagged blocks only</option>
  </select></arena-picker></label>`;
}

function populationWarning(e) {
  const note = {
    candidate_users: "Different users per method, even at equal group size.",
    denoised_users: "Each method is scored on the users whose profiles it changed.",
    covered_queries: "Each retriever is scored on queries where it covers all required periods."
  }[e.populationFlag];
  return note ? `<small class="pair-quality caution">${esc(note)}</small>` : "";
}

function renderRankings() {
  const all = entries();
  const selected = all.filter(({experiment}) => Object.entries(filters).every(([key, value]) => !value || experiment[key] === value));
  const cache = activeRankingCache();
  const matches = cache ? null : buildMatches(selected);
  const components = cachedRankings(matches, cache);
  const maximumPapers = Math.max(1, ...components.flat().map(row => row.papers.size));
  minimumPapers = Math.min(minimumPapers, maximumPapers);
  const visibleComponents = components
    .map(group => group.filter(row => row.papers.size >= minimumPapers))
    .filter(group => group.length);
  const papers = [...new Set(selected.map(entry => entry.paper))];
  const datasets = unique(selected.map(entry => entry.experiment.dataset));
  const totalModels = visibleComponents.reduce((count, group) => count + group.length, 0);
  const matchCount = cache ? cache.matchCounts[filters.benchmarkDomain] : matches.length;
  content.innerHTML = `
    ${domainFilter(all)}
    <div class="stats">${stat("Models in view", totalModels)}${stat("Source papers", papers.length)}${stat("Datasets", datasets.length)}${stat("Pairwise comparisons", matchCount.toLocaleString("en"))}</div>
    <div class="filters">
      ${selectFilter("task", "Task", facetOptions(all, "task"), "All tasks")}
      ${selectFilter("dataset", "Dataset", facetOptions(all, "dataset"), "All datasets")}
      ${selectFilter("preprocessing", "Preprocessing", facetOptions(all, "preprocessing"), "All preprocessing")}
      ${selectFilter("evalProtocol", "Evaluation split", facetOptions(all, "evalProtocol"), "All evaluation splits")}
      ${selectFilter("protocol", "Candidate set", facetOptions(all, "protocol"), "All candidate sets")}
      ${selectFilter("metric", "Metric", facetOptions(all, "metric"), "All metrics")}
      ${populationFilter(filters.population)}
      ${thresholdControl("Minimum source papers", "rank", minimumPapers, maximumPapers)}
      <button class="secondary reset danger" data-action="reset">Reset</button>
    </div>
    ${filters.population ? '<p class="pair-note">Flagged blocks evaluate methods on different users or queries. Unflagged blocks may still have population differences.</p>' : ""}
    <div class="dashboard">
      <section class="panel ranking-panel">
        <div class="panel-heading"><div><h2>Leaderboard</h2><p>${filters.benchmarkDomain ? esc(filters.benchmarkDomain) : "Recommendation + Search"} · ${filters.task ? esc(filters.task) : "All tasks"} · ${filters.dataset ? esc(filters.dataset) : "All datasets"} · ${filters.metric ? esc(filters.metric) : "All metrics"}</p></div><span class="tag accent">Bradley–Terry</span></div>
        ${!matchCount ? '<div class="empty">No comparisons match these filters. Try a broader slice.</div>' : !visibleComponents.length ? `<div class="empty">No models have been evaluated in at least ${minimumPapers} source papers. Lower the minimum to see more models.</div>` :
          visibleComponents.map((group, i) => `<div class="scroll">
          ${visibleComponents.length > 1 ? `<p class="component">Connected group ${i + 1} · Ratings are local to this group</p>` : ""}
          <table><thead><tr><th scope="col">Rank</th><th scope="col">Model</th><th scope="col">${sortHeader("conservative", "Conservative")}</th><th scope="col">${sortHeader("score", "BT rating")}</th><th scope="col">${sortHeader("pairs", "Pairs")}</th><th scope="col">${sortHeader("papers", "Papers")}</th></tr></thead>
          <tbody>${sortedRanking(group).slice(0, INITIAL_RANKING_ROWS).map((row, rank) => `<tr><td><span class="rank ${rank < 3 ? "top-rank" : ""}">${rank + 1}</span></td>
          <td><button class="text-button model-name" data-model="${esc(row.name)}">${esc(row.name)}</button><small>${modelProvenance(row.name, true)} · <span class="status ${row.status === "Provisional" ? "provisional" : ""}">${row.status}</span> · ${row.opponents.size} opponents</small></td>
          <td><strong>${row.conservative.toFixed(0)}</strong><small>Approx. 95% lower bound</small></td>
          <td><div class="score"><strong>${row.rating.toFixed(0)}</strong><span aria-hidden="true"><i style="width:${(100 / (1 + Math.exp(-row.theta))).toFixed(1)}%"></i></span></div><small>±${(1.64 * (400 / Math.log(10)) * row.se).toFixed(0)}</small></td><td>${row.matches}</td><td>${row.papers.size}</td></tr>`).join("")}</tbody></table>
          </div>${group.length > INITIAL_RANKING_ROWS ? `<p class="empty">Showing the first ${INITIAL_RANKING_ROWS.toLocaleString("en")} of ${group.length.toLocaleString("en")} models. Use filters or the model registry to narrow the view.</p>` : ""}`).join("")}
      </section>
      <aside class="right">
        <section class="panel source-panel"><div class="panel-heading"><div><h2>Evidence in this view</h2><p>Open a paper to inspect its tables.</p></div></div>
        ${papers.length ? papers.slice(0, INITIAL_EVIDENCE_ROWS).map(paper => `<button class="source-row" data-paper="${esc(paper.id)}">
          <span class="paper-icon" aria-hidden="true">▤</span><span><strong>${esc(paper.short)}</strong><small>${esc(paper.venue)} ${paper.year} · ${selected.filter(entry => entry.paper === paper).length} slices</small></span><span class="source-chevron" aria-hidden="true">›</span></button>`).join("") : '<p class="empty">No source papers in this slice.</p>'}
          ${papers.length > INITIAL_EVIDENCE_ROWS ? `<p class="empty">Showing ${INITIAL_EVIDENCE_ROWS} of ${papers.length} papers.</p>` : ""}<a class="browse" href="#papers">Browse paper library</a>
        </section>
        <section class="context"><h3>Reading the ranking</h3><p>Each pair comes from one paper and a homogeneous task, dataset, preprocessing, evaluation split, candidate set, and metric. The general view pools those outcomes and gives each contributing paper equal total weight.</p><a href="#methodology">How scores are computed</a></section>
      </aside>
    </div>`;
}
function renderModels(query = "") {
  const names = unique(entries().flatMap(({source: paper, experiment}) =>
    [...comparisonRows(paper, experiment).keys()]));
  const found = names.filter(name => {
    return [name, ...filterAliases("model", name)].some(label => normalizeLabel(label).includes(normalizeLabel(query)));
  });
  const result = document.querySelector("#model-results");
  if (result) {
    result.innerHTML = modelRows(found);
    return;
  }
  content.innerHTML = `<section class="panel library"><div class="panel-heading"><div><h2>Canonical models</h2><p>${names.length} models with indexed evidence</p></div><label class="search"><span class="sr-only">Search models</span><input id="model-search" type="search" placeholder="Search models"></label></div><div id="model-results">${modelRows(found)}</div></section>`;
}
function pairUrl(left, right, scope = {}) {
  const query = new URLSearchParams({left, right});
  for (const [key, value] of Object.entries(scope)) if (value) query.set(key, value);
  return `#pairs?${query}`;
}
function pairEvidence(left, right, evidence = entries()) {
  const rows = [];
  for (const {paper, source, experiment} of evidence) {
    const eligible = comparisonRows(source, experiment);
    const leftResult = eligible.get(left), rightResult = eligible.get(right);
    if (!leftResult || !rightResult || left === right) continue;
    const point = comparisonPoint(experiment, leftResult, rightResult);
    rows.push({paper, source, experiment, leftResult, rightResult, outcome: point === 0.5 ? "Tie" : point ? left : right});
  }
  return rows;
}
// Look for identical multi-dataset, multi-metric panels for this selected pair.
// Identical numbers are a review signal; they do not establish shared runs.
function panelSetting(e) {
  return e.panelAxis && e.panelValue ? e.panelAxis + " · " + e.panelValue : "";
}
function pairCondition(e) {
  return [e.task, e.dataset, e.preprocessing, e.evalProtocol, e.protocol, e.metric, e.direction,
    e.language, e.backbone, e.trainingCondition];
}
function repeatedPanels(rows) {
  const tables = new Map(), repeated = new Map();
  for (const row of rows) {
    const {paper, source, experiment: e} = row;
    const table = JSON.stringify([paper.id, source.id, e.table, sourceTableUrl(source, e)]);
    if (!tables.has(table)) tables.set(table, {paper, source, cells: new Map()});
    const group = tables.get(table);
    const cell = JSON.stringify([e.benchmarkDomain, ...pairCondition(e)]);
    if (group.cells.has(cell)) group.ambiguous = true;
    // MIRAGE Table 2 reports percentages. Preserve the printed value in the UI.
    const percent = source.id === "arxiv:2607.23762" && e.table === "Table 2" &&
      ["NDCG@10", "NDCG@20"].includes(e.metric);
    const scale = e.valueScale ?? (percent ? .01 : 1);
    const normalized = value => scale === .01 ? Number(value + "e-2") : value * scale;
    group.cells.set(cell, {row, a: normalized(row.leftResult.value), b: normalized(row.rightResult.value)});
  }
  const ordered = [...tables.values()].filter(g => !g.ambiguous && g.cells.size >= 6)
    .sort((a, b) => a.source.year - b.source.year || (a.source.id < b.source.id ? -1 : a.source.id > b.source.id ? 1 : 0));
  for (const [i, group] of ordered.entries()) {
    for (const prior of ordered.slice(0, i)) {
      if (group.paper.id === prior.paper.id) continue;
      const matches = [];
      for (const [key, cell] of group.cells) {
        const original = prior.cells.get(key);
        if (original && original.a === cell.a && original.b === cell.b) matches.push([cell.row, original.row]);
      }
      if (matches.length < 6 || new Set(matches.map(([r]) => r.experiment.dataset)).size < 2 ||
          new Set(matches.map(([r]) => r.experiment.metric)).size < 2) continue;
      for (const [row, ref] of matches) if (!repeated.has(row)) repeated.set(row, ref);
    }
  }
  // A verified source link can also identify an individual reused comparison.
  const sourceCells = new Map();
  function cell(row, url) {
    const e = row.experiment;
    return JSON.stringify([url, ...pairCondition(e), row.leftResult.value, row.rightResult.value]);
  }
  for (const row of rows) {
    const key = cell(row, sourceTableUrl(row.source, row.experiment));
    if (!sourceCells.has(key)) sourceCells.set(key, row);
  }
  for (const row of rows) {
    const leftOrigin = row.leftResult.confirmedExperimentOrigin;
    const origin = row.experiment.confirmedExperimentOrigin ||
      (leftOrigin && leftOrigin === row.rightResult.confirmedExperimentOrigin && leftOrigin);
    if (!origin) continue;
    const original = sourceCells.get(cell(row, origin));
    if (original && original.paper.id !== row.paper.id) {
      repeated.delete(original);
      repeated.set(row, original);
    }
  }
  return repeated;
}

function pairSelect(name, value, names) {
  return `<label class="filter">${name}<arena-picker><select data-pair-select="${name.toLowerCase()}">${names.map(model =>
    `<option value="${esc(model)}" ${model === value ? "selected" : ""}>${esc(model)}</option>`).join("")}</select></arena-picker></label>`;
}
const candidateGroups = new Map([
  ["Full catalog (all variants)", "full catalog"],
  ["Sampled candidates (all variants)", "sampled candidates"],
]);
function pairCandidateMatches(label, requested) {
  const prefix = candidateGroups.get(requested);
  return prefix ? label.toLowerCase().startsWith(prefix) : label === requested;
}
function pairFilterSelect(key, title, value, values, placeholder) {
  if (key === "protocol") {
    const groups = [...candidateGroups.keys()].filter(group => values.some(label => pairCandidateMatches(label, group)));
    values = [...groups, ...values];
  }
  if (value && !values.includes(value)) values = [{value, count: 0}, ...values];
  return `<label class="filter">${title}<arena-picker><select data-pair-filter="${key}"><option value="">${placeholder}</option>${filterOptions(key, values, value)}</select></arena-picker></label>`;
}
function pairDomain(domains, requested) {
  if (domains.includes(requested)) return requested;
  return domains.includes("Recommendation") ? "Recommendation" : domains[0] || "";
}
// Compute signs exactly. Summing floating-point win shares can break an exact tie.
function pairInfluence(summary) {
  function gcd(a, b) {
    while (b) [a, b] = [b, a % b];
    return a;
  }
  const denominator = summary.reduce((n, r) => n / gcd(n, BigInt(r.blocks)) * BigInt(r.blocks), 1n);
  const votes = summary.map(r => {
    const margin = r.leftCount - r.rightCount;
    return {margin, vote: Math.sign(margin), fraction: BigInt(margin) * (denominator / BigInt(r.blocks))};
  });
  const net = votes.reduce((s, v) => ({
    margin: s.margin + v.margin, vote: s.vote + v.vote, fraction: s.fraction + v.fraction
  }), {margin: 0, vote: 0, fraction: 0n});
  function directions(margin, vote, fraction) {
    return [Math.sign(margin), Math.sign(vote), fraction > 0n ? 1 : fraction < 0n ? -1 : 0];
  }
  const baseline = directions(net.margin, net.vote, net.fraction);
  const omissions = summary.length < 2 ? [] : votes.map((v, i) => {
    const after = directions(net.margin - v.margin, net.vote - v.vote, net.fraction - v.fraction);
    const changed = after.map((sign, j) => sign !== baseline[j]);
    return {...summary[i], after, changed};
  });
  return {baseline, omissions};
}

function renderPairInfluence({baseline, omissions}, left, right) {
  if (!omissions.length) return "";
  const name = sign => sign === 0 ? "Tie" : esc(sign > 0 ? left : right);
  const labels = ["Block wins", "Work majority", "Paper-weighted score"];
  const changes = labels.map((_, j) => omissions.filter(row => row.changed[j]).length);
  const counts = new Map();
  for (const {paper} of omissions) counts.set(paper.short, (counts.get(paper.short) || 0) + 1);
  const sourceLabel = paper => counts.get(paper.short) > 1 ? paper.short + " · " + paper.id : paper.short;
  const detailed = [...omissions].sort((a,b) =>
    Number(b.changed.some(Boolean)) - Number(a.changed.some(Boolean)) || b.blocks - a.blocks);
  const summary = changes[2] ? "Paper-weighted leader changes in " + changes[2] + " of " + omissions.length + " checks"
    : "Paper-weighted " + (baseline[2] ? "leader" : "tie") + " holds in all " + omissions.length + " checks";
  return `<details class="pair-stability">
    <summary>Leave one work out <span>${summary}</span></summary>
    <p>Each row omits one work from the current selection. Block wins count every result. Work majority counts one vote per work. The paper-weighted score averages within-work win shares, giving ties half credit.</p>
    <div class="scroll"><table><thead><tr><th>Omitted work</th>${labels.map((label,j) =>
      `<th>${label}<small>${changes[j]} change${changes[j]===1?"":"s"} including ties</small></th>`).join("")}</tr></thead>
    <tbody><tr><td>None · all works</td>${baseline.map(v => `<td><strong>${name(v)}</strong></td>`).join("")}</tr>
    ${detailed.map(r => `<tr><td><button class="text-button model-name" data-paper="${esc(r.paper.id)}" title="${esc(r.paper.title || r.paper.id)}">${esc(sourceLabel(r.paper))}</button><small>${r.blocks} omitted block${r.blocks===1?"":"s"}</small></td>
      ${r.after.map((v,j) => `<td>${name(v)}${r.changed[j]?'<small class="change">Changed</small>':''}</td>`).join("")}</tr>`).join("")}
    </tbody></table></div></details>`;
}

// Use a common decimal unit for both differences. A float subtraction can
// manufacture a winner for equal increments such as .3 - .1 and .4 - .2.
function recallUnits(values) {
  if (!values.every(Number.isFinite) || Math.min(...values) < 0 || Math.max(...values) > 100 ||
      (Math.min(...values) <= 1 && Math.max(...values) > 1)) return null;
  const decimals = values.map(value => {
    const [digits, exponent = 0] = String(value).split("e");
    const places = (digits.split(".")[1] || "").length - Number(exponent);
    return {digits: BigInt(digits.replace(".", "")), places};
  });
  const precision = Math.max(0, ...decimals.map(d => d.places));
  const units = decimals.map(d => 10n ** BigInt(precision - d.places));
  return {precision, units, digits: decimals.map((v, i) => v.digits * units[i])};
}

function recallIncrements(values) {
  const scaled = recallUnits(values);
  if (!scaled) return null;
  const {digits:[a,b,c,d], precision, units} = scaled;
  if (c < a || d < b) return null;
  const format = value => {
    const s = String(value).padStart(precision + 1, "0");
    return precision ? (s.slice(0, -precision) + "." + s.slice(-precision)).replace(/0+$/, "").replace(/\.$/, "") : s;
  };
  const margins = [a - b, c - d, (c - a) - (d - b)];
  const r = units[0] + units[1], s = units[2] + units[3];
  return {increments: [format(c - a), format(d - b)],
    leads: margins.map(x => x > 0n ? 1 : x < 0n ? -1 : 0),
    sensitive: margins.some((x, i) => x !== 0n && 2n * (x < 0n ? -x : x) <= [r, s, r + s][i])};
}

// Resolve duplicate blocks before applying user filters. A hidden or incomplete
// duplicate must not cause two rows from different panels to be joined.
function recallRanges(rows, evidence = entries()) {
  const visible = new Map(rows.map(row => [row.experiment, row]));
  const sources = new Set(rows.filter(r => /^Recall@(5|10|20)$/.test(r.experiment.metric)).map(r => r.source));
  const groups = new Map(), matches = [];
  if (!sources.size) return matches;
  for (const {paper, source, experiment: e} of evidence) {
    if (!sources.has(source) || source.terraDraft || !e.table || !e.dataset?.trim() ||
        /unspecified|not reported|paper-defined/i.test(e.dataset) ||
        !/^Recall@(5|10|20)$/.test(e.metric)) continue;
    const key = JSON.stringify([paper.id, source.id, e.table, e.benchmarkDomain, e.task,
      e.dataset, e.preprocessing, e.evalProtocol, e.protocol, e.language, e.backbone,
      e.trainingCondition, e.panelAxis, e.panelValue]);
    if (!groups.has(key)) groups.set(key, new Map());
    const slots = groups.get(key), k = Number(e.metric.slice(7));
    slots.set(k, slots.has(k) || e.direction !== "higher" ? null : visible.get(e));
  }
  for (const slots of groups.values()) for (const k of [5, 10]) {
    const first = slots.get(k), total = slots.get(2 * k);
    if (!first || !total) continue;
    const a = first.experiment, b = total.experiment;
    const url = sourceTableUrl(first.source, a);
    if (!url || url !== sourceTableUrl(total.source, b) || a.page !== b.page ||
        a.reportedDataset !== b.reportedDataset || a.valueScale !== b.valueScale) continue;
    const cells = [first, total].flatMap(row => [row.leftResult, row.rightResult]);
    if (cells.some(r => r.sourcePage || r.sourceTable) ||
        cells[0].label !== cells[2].label || cells[1].label !== cells[3].label) continue;
    const result = recallIncrements(cells.map(cell => cell.value));
    if (result) matches.push({k, first, total, url, ...result});
  }
  return matches;
}

function recallCsv({left, right, ranges}) {
  const header = ["source_id", "publication_id", "source_url", "table", "page", "domain", "task",
    "dataset", "reported_dataset", "preprocessing", "split", "candidates", "language", "backbone",
    "training_condition", "panel_axis", "panel_value", "first_experiment_id", "total_experiment_id",
    "k", "2k", "left", "right", "reported_left", "reported_right", "left_at_k", "right_at_k",
    "left_at_2k", "right_at_2k", "left_increment", "right_increment", "first_winner",
    "total_winner", "increment_winner", "rounding_sensitive"];
  const quote = value => {
    const text = String(value ?? "").replaceAll('"', '""');
    return '"' + (/^\s*[=+@-]/.test(text) ? "'" : "") + text + '"';
  };
  return [header, ...ranges.map(({first, total, k, url, increments, leads, sensitive}) => {
    const {paper, source, experiment: e} = first;
    return [source.id, paper.id, url, e.table, e.page, e.benchmarkDomain, e.task, e.dataset,
      e.reportedDataset, e.preprocessing, e.evalProtocol, e.protocol, e.language, e.backbone,
      e.trainingCondition, e.panelAxis, e.panelValue, exportedExperimentId(source, e),
      exportedExperimentId(source, total.experiment), k, 2 * k, left, right,
      first.leftResult.label, first.rightResult.label, first.leftResult.value, first.rightResult.value,
      total.leftResult.value, total.rightResult.value, ...increments,
      ...leads.map(sign => sign > 0 ? left : sign < 0 ? right : "Tie"), sensitive];
  })].map(row => row.map(quote).join(",")).join("\n");
}

function renderRecallRanges({left, right, ranges}, open) {
  if (!ranges.length) return open ? '<p class="pair-note">No matched Recall cutoffs in this selection. Try All metrics. Only unambiguous rows in the default corpus qualify.</p>' : "";
  const works = new Set(ranges.map(r => r.first.paper.id)).size;
  const tables = [5, 10].map(k => {
    const group = ranges.filter(r => r.k === k);
    if (!group.length) return "";
    return `<div class="scroll"><table aria-label="Recall at ${k} and ${2*k}">
      <thead><tr><th>Paper and protocol</th><th>Method</th>
        <th>Ranks 1–${k}<small>Recall@${k}</small></th><th>Ranks 1–${2*k}<small>Recall@${2*k}</small></th>
        <th>Ranks ${k+1}–${2*k}<small>Recall@${2*k} − Recall@${k}</small></th></tr></thead>
      ${group.map(({first, total, url, increments, leads, sensitive}) => {
        const {source, experiment: e} = first;
        const conditions = [e.task, panelSetting(e), e.backbone, e.language, e.trainingCondition,
          e.preprocessing, e.evalProtocol, e.protocol].filter(Boolean).map(esc).join(" · ");
        const link = sourceLink(url, [e.table, e.page && "p. " + e.page].filter(Boolean).join(", "));
        const method = (name, i, key) => {
          const values = [first[key].value, total[key].value, increments[i]];
          return `<td>${esc(name)}</td>` + values.map((value, j) =>
            `<td>${leads[j] === (i ? -1 : 1) ? "<strong>" + esc(value) + "</strong>" : esc(value)}</td>`).join("");
        };
        return `<tbody><tr><td rowspan="2"><strong>${esc(source.short)} · ${esc(e.dataset)}</strong> · ${link}
          <small>${conditions}</small>${leads[0] * leads[2] < 0 ? '<small class="change">Leader changes between rank ranges</small>' : ""}
          ${sensitive ? '<small class="terra-source">Sensitive to rounding</small>' : ""}</td>
          ${method(left, 0, "leftResult")}</tr><tr>${method(right, 1, "rightResult")}</tr></tbody>`;
      }).join("")}</table></div>`;
  }).join("");
  return `<details class="pair-stability recall-ranges" ${open ? "open" : ""}>
    <summary>Recall by rank range <span>${ranges.length} matched cutoff pair${ranges.length === 1 ? "" : "s"} · ${works} work${works === 1 ? "" : "s"}</span></summary>
    <p>The last column isolates the next ranks if lists are nested and queries, relevance sets, weights and denominators stay fixed. Bold marks the larger stored value or increment. These differences add no votes.</p>
    ${tables}
    <p>Both cutoffs must survive the filters in the same source table and protocol. This view uses individual datasets from the default corpus. The study also requires a second dataset and strict winners on both Recall and NDCG.${ranges.some(r => r.sensitive) ? " Rounding flags use half a unit in the last stored digit of each input." : ""}</p>
    <div class="pair-actions"><button class="secondary" data-action="export-recall">Download rank ranges CSV</button></div>
  </details>`;
}

function pairShareUrl() {
  const url = new URL(location.href);
  const scope = {...activePair.scope};
  if (content.querySelector(".recall-ranges[open]")) scope.ranges = "1";
  url.hash = pairUrl(activePair.left, activePair.right, scope);
  return url.href;
}

// These are conditional checks, not edits to published values. Match against the
// complete table before metric filters can hide the other end of a warning.
function prefixWarnings(evidence) {
  const groups = new Map(), warnings = new Map();
  for (const {paper, source, experiment: e} of evidence) {
    const m = /^(Recall|HR)@([1-9]\d*)$/.exec(e.metric);
    if (!m || source.terraDraft) continue;
    const key = JSON.stringify([paper.id, source.id, sourceTableUrl(source, e), e.table, e.benchmarkDomain,
      e.task, e.dataset, e.reportedDataset, e.preprocessing, e.evalProtocol, e.protocol, e.language,
      e.backbone, e.trainingCondition, e.panelAxis, e.panelValue]);
    if (!groups.has(key)) groups.set(key, new Map());
    const slots = groups.get(key);
    slots.set(e.metric, slots.has(e.metric) || e.direction !== "higher" ? null :
      {e, metric:m[1], k:Number(m[2]), scores:comparisonRows(source, e)});
  }
  for (const slots of groups.values()) {
    const ordered = [...slots.values()].filter(Boolean);
    for (const a of ordered) for (const b of ordered) {
      if (!(a.metric === b.metric && a.k < b.k || a.metric === "Recall" && b.metric === "HR" && a.k === b.k)) continue;
      for (const [model, row] of a.scores) {
        const second = b.scores.get(model);
        if (!second) continue;
        const values = recallUnits([row.value, second.value]);
        if (!values) continue;
        const {digits:[x,y], units:[u,v]} = values;
        if (2n * (x-y) <= u+v) continue;
        const reason = `${model} · ${a.e.metric} ${row.value} > ${b.e.metric} ${second.value}`;
        for (const {e} of [a,b]) {
          if (!warnings.has(e)) warnings.set(e, new Map());
          const methods = warnings.get(e);
          if (!methods.has(model)) methods.set(model, []);
          methods.get(model).push(reason);
        }
      }
    }
  }
  return warnings;
}

const prefixCache = new WeakMap();
function pairWarnings(rows, left, right, evidence = entries()) {
  if (!prefixCache.has(evidence)) prefixCache.set(evidence, prefixWarnings(evidence));
  const warnings = prefixCache.get(evidence), flagged = new Map();
  for (const row of rows) {
    const methods = warnings.get(row.experiment);
    const notes = [left,right].flatMap(model => methods?.get(model) || []);
    if (notes.length) flagged.set(row, notes);
  }
  return flagged;
}

function renderPairs() {
  const names = unique(entries().flatMap(({source: paper, experiment}) => [...comparisonRows(paper, experiment).keys()]));
  const query = new URLSearchParams(location.hash.split("?")[1] ?? "");
  const [first, second] = domainExamples[filters.benchmarkDomain];
  let left = canonicalModel(query.get("left") || "") || (names.includes(first) ? first : names[0]);
  let right = canonicalModel(query.get("right") || "") || (names.includes(second) ? second : names.find(name => name !== left));
  if (!names.includes(left)) left = names[0];
  if (!names.includes(right) || right === left) right = names.find(name => name !== left);
  const allRows = pairEvidence(left, right);
  const scope = Object.fromEntries(["benchmarkDomain", "task", "dataset", "preprocessing", "evalProtocol", "protocol", "metric"]
    .map(key => [key, query.get(key) || ""]));
  scope.dataset = canonicalDataset(scope.dataset);
  for (const key of ["evalProtocol", "protocol", "metric"]) scope[key] = canonicalDimensionValue(key, scope[key]);
  const domains = unique(allRows.map(row => row.experiment.benchmarkDomain));
  scope.benchmarkDomain = pairDomain(domains, scope.benchmarkDomain || filters.benchmarkDomain);
  selectDomain(scope.benchmarkDomain);
  const settings = unique(allRows.filter(r => r.experiment.benchmarkDomain === scope.benchmarkDomain)
    .map(r => panelSetting(r.experiment)).filter(Boolean));
  const setting = query.get("setting") || "";
  const repeated = repeatedPanels(allRows);
  const reuse = query.get("reuse") || "";
  const scopedRows = allRows.filter(({experiment}) =>
    (!setting || setting === panelSetting(experiment)) && Object.entries(scope).every(([key, value]) =>
    !value || (key === "protocol" ? pairCandidateMatches(experiment[key], value) : experiment[key] === value)));
  const beforeRetention = reuse === "unique" ? scopedRows.filter(row => !repeated.has(row)) : scopedRows;
  const retention = query.get("retention") || "";
  const retained = filterRetention(beforeRetention, retention);
  const namesMode = ["literal", "cited"].includes(query.get("names")) ? query.get("names") : "";
  const named = filterNames(retained, left, right, namesMode);
  const alerts = pairWarnings(named, left, right);
  const prefix = ["omit","only"].includes(query.get("prefix")) ? query.get("prefix") : "";
  const screened = prefix ? named.filter(row => alerts.has(row) === (prefix === "only")) : named;
  const population = ["flagged", "unflagged"].includes(query.get("population")) ? query.get("population") : "";
  const populationCount = screened.filter(row => row.experiment.populationFlag).length;
  const rows = population ? screened.filter(row => row.experiment.population === population) : screened;
  const linkScope = {...scope, benchmarkDomain: scope.benchmarkDomain || filters.benchmarkDomain,
    setting, reuse, retention, names: namesMode, prefix, population};
  const hasFilters = Object.entries(linkScope).some(([key, value]) => key !== "benchmarkDomain" && value);
  activePair = {left, right, scope: linkScope, rows, repeated, namesMode, alerts, prefix, population, ranges: recallRanges(rows)};
  const papers = new Set(rows.map(row => row.paper.id));
  const leftWins = rows.filter(row => row.outcome === left).length;
  const rightWins = rows.filter(row => row.outcome === right).length;
  const ties = rows.length - leftWins - rightWins;
  const conditions = unique(rows.map(row => JSON.stringify([...pairCondition(row.experiment), panelSetting(row.experiment)])));
  const paperSummary = [...papers].map(id => {
    const sourceRows = rows.filter(row => row.paper.id === id);
    const leftCount = sourceRows.filter(row => row.outcome === left).length;
    const rightCount = sourceRows.filter(row => row.outcome === right).length;
    return {paper: sourceRows[0].paper, blocks: sourceRows.length, leftCount, rightCount,
      conditions: new Set(sourceRows.map(row => JSON.stringify([...pairCondition(row.experiment), panelSetting(row.experiment)]))).size,
      direction: leftCount === rightCount ? "Mixed / tied" : leftCount > rightCount ? left : right};
  });
  const stability = pairInfluence(paperSummary);
  const paperWeightedLeft = paperSummary.reduce((sum, row) => sum + (row.leftCount + (row.blocks - row.leftCount - row.rightCount) * .5) / row.blocks, 0);
  const paperWeightedRight = paperSummary.reduce((sum, row) => sum + (row.rightCount + (row.blocks - row.leftCount - row.rightCount) * .5) / row.blocks, 0);
  const pairTotal = paperWeightedLeft + paperWeightedRight;
  const pairRanking = [
    {name: left, share: pairTotal ? paperWeightedLeft / pairTotal : 0, wins: leftWins},
    {name: right, share: pairTotal ? paperWeightedRight / pairTotal : 0, wins: rightWins},
  ];
  if (stability.baseline[2] < 0) pairRanking.reverse();
  content.innerHTML = `<section class="panel pair-hero">
    <div class="panel-heading"><div><h2>${esc(left)} vs ${esc(right)}</h2><p>Direct comparisons only; no transitive ranking evidence.</p></div><span class="tag accent">Shareable evidence page</span></div>
    <div class="pair-picker">${pairSelect("Left", left, names)}${pairSelect("Right", right, names)}
      <label class="filter">Domain<arena-picker><select data-pair-filter="benchmarkDomain">${filterOptions("benchmarkDomain", domains, scope.benchmarkDomain)}</select></arena-picker></label>
      ${pairFilterSelect("task", "Task", scope.task, unique(allRows.map(row => row.experiment.task)), "All tasks")}
      ${pairFilterSelect("dataset", "Dataset", scope.dataset, unique(allRows.map(row => row.experiment.dataset)), "All datasets")}
      ${pairFilterSelect("preprocessing", "Preprocessing", scope.preprocessing, unique(allRows.map(row => row.experiment.preprocessing)), "All preprocessing")}
      ${pairFilterSelect("evalProtocol", "Evaluation split", scope.evalProtocol, unique(allRows.map(row => row.experiment.evalProtocol)), "All evaluation splits")}
      ${pairFilterSelect("protocol", "Candidate set", scope.protocol, unique(allRows.map(row => row.experiment.protocol)), "All candidate sets")}
      ${pairFilterSelect("metric", "Metric", scope.metric, unique(allRows.map(row => row.experiment.metric)), "All metrics")}
      ${settings.length || setting ? pairFilterSelect("setting", "Table setting", setting,
        setting && !settings.includes(setting) ? [setting, ...settings] : settings, "All table settings") : ""}
      <label class="filter">Method labels<arena-picker><select data-pair-filter="names">
        <option value="">All mapped names</option>
        <option value="cited" ${namesMode === "cited" ? "selected" : ""}>Allow citation numbers</option>
        <option value="literal" ${namesMode === "literal" ? "selected" : ""}>Names only</option>
      </select></arena-picker></label>
      <label class="filter">Stored scores<arena-picker><select data-pair-filter="retention">
        <option value="">All ranked blocks</option>
        <option value="best" ${retention === "best" ? "selected" : ""}>Best score retained</option>
        <option value="allRows" ${retention === "allRows" ? "selected" : ""}>All scores retained</option>
      </select></arena-picker></label>
      ${repeated.size ? `<label class="filter">Matching results<arena-picker><select data-pair-filter="reuse"><option value="">All publications</option><option value="unique" ${reuse === "unique" ? "selected" : ""}>Count matching cells once</option></select></arena-picker></label>` : ""}
      ${alerts.size || prefix ? `<label class="filter">Recall and HR checks<arena-picker><select data-pair-filter="prefix">
        <option value="">All comparisons</option>
        <option value="omit" ${prefix === "omit" ? "selected" : ""}>Omit flagged scores</option>
        <option value="only" ${prefix === "only" ? "selected" : ""}>Flagged scores only</option>
      </select></arena-picker></label>` : ""}
      ${populationCount || population ? populationFilter(population, true) : ""}
      <button class="secondary confirm" data-action="open-pair">Compare</button>
      ${hasFilters ? '<button class="secondary" data-action="clear-pair-filters">Clear filters</button>' : ""}</div>
    <p class="pair-note" id="pair-feedback" role="status" hidden></p>
    <div class="stats pair-stats">${stat("Source papers", papers.size)}${stat("Experiment blocks", rows.length)}${stat(left + " wins", leftWins)}${stat(right + " wins", rightWins)}</div>
    ${populationCount || population ? `<p class="pair-note"><strong>Evaluation population · ${populationCount} of ${screened.length} blocks flagged before this filter.</strong> Methods may be evaluated on different users or queries. Unflagged blocks have no guarantee of a common population.</p>` : ""}
    <p class="pair-note">Paper outcomes · ${esc(left)} wins ${paperSummary.filter(row => row.direction === left).length} · ${esc(right)} wins ${paperSummary.filter(row => row.direction === right).length} · mixed or tied ${paperSummary.filter(row => row.direction === "Mixed / tied").length}</p>
    ${ties ? `<p class="pair-note">${ties} tied block${ties === 1 ? "" : "s"}.</p>` : ""}
    ${settings.length || setting ? '<p class="pair-note">Table settings come from extraction notes for repeated measurements. Selecting a setting excludes unlabeled rows.</p>' : ""}
    ${retention === "best" || retention === "allRows" ? `<p class="pair-note">Stored scores · ${retained.length} of ${beforeRetention.length} blocks retained. This filter compares stored and ranked rows. Missing PDF rows cannot be detected here.</p>` : ""}
    ${namesMode ? `<p class="pair-note">Method labels · ${named.length} of ${retained.length} blocks retained. Both labels must match the model names after normalizing case and spaces.${namesMode === "cited" ? " A trailing numeric citation such as [11] is allowed." : ""} This also drops valid aliases.</p>` : ""}
    ${repeated.size ? `<p class="pair-note">${scopedRows.filter(row => repeated.has(row)).length} blocks in this slice repeat both model values across matching conditions. The sensitivity view keeps one copy of matching cells, including verified percent conversions. Shared runs require source verification.</p>` : ""}
    ${alerts.size || prefix ? `<p class="pair-note"><strong>Recall and HR checks · ${alerts.size} of ${named.length} blocks flagged before this filter.</strong>
      Under nested rankings with fixed targets, weights and denominators, Recall and hit rate should not decrease. Mean per-query Recall should not exceed the share of queries with a hit. Check the original definitions. Flags use both cutoffs even when one is hidden. Terra drafts are unchecked.</p>` : ""}
    <p class="pair-note">Source papers may share authors or experimental results. Results are comparable only within each displayed condition.</p>
    <div class="pair-actions"><button class="secondary" data-action="export-pair">Download CSV</button><button class="secondary" data-action="copy-latex">Copy LaTeX table</button><button class="secondary" data-action="copy-pair-link">Copy link</button></div>
  </section>
  <section class="panel ranking-panel pair-results"><div class="panel-heading"><div><h2>Pairwise leaderboard</h2><p>Each source paper has equal total weight in this selected slice.</p></div><span class="tag accent">Head-to-head</span></div>
    ${rows.length ? `<div class="scroll"><table><thead><tr><th>Rank</th><th>Model</th><th>Paper-weighted score</th><th>Raw block wins</th><th>Source papers</th><th>Conditions</th></tr></thead><tbody>${pairRanking.map((row, rank) => `<tr><td><span class="rank top-rank">${stability.baseline[2] ? rank + 1 : 1}</span></td><td><button class="text-button model-name" data-model="${esc(row.name)}">${esc(row.name)}</button></td><td><div class="score"><strong>${(100 * row.share).toFixed(1)}%</strong><span><i style="width:${(100 * row.share).toFixed(1)}%"></i></span></div></td><td>${row.wins}</td><td>${papers.size}</td><td>${conditions.length}</td></tr>`).join("")}</tbody></table></div>` : `<div class="empty">${hasFilters && allRows.length ? "No comparisons match these filters." : "No direct comparisons are indexed for this pair."}</div>`}
    ${renderPairInfluence(stability, left, right)}
    ${renderRecallRanges(activePair, query.get("ranges") === "1")}
  </section>
  ${paperSummary.length ? `<section class="panel pair-results"><div class="panel-heading"><div><h2>Paper-level outcomes</h2><p>Each source counts once here, regardless of how many metrics it reports.</p></div></div><div class="scroll"><table><thead><tr><th>Source paper</th><th>Conditions</th><th>Blocks</th><th>${esc(left)} wins</th><th>${esc(right)} wins</th><th>Majority direction</th></tr></thead><tbody>${paperSummary.map(row => `<tr><td><button class="text-button model-name" data-paper="${esc(row.paper.id)}">${esc(row.paper.short)}</button><small>${row.paper.venue} ${row.paper.year}</small></td><td>${row.conditions}</td><td>${row.blocks}</td><td>${row.leftCount}</td><td>${row.rightCount}</td><td><strong>${esc(row.direction)}</strong></td></tr>`).join("")}</tbody></table></div></section>` : ""}
  <section class="panel pair-results"><div class="panel-heading"><div><h2>Direct evidence</h2><p>${conditions.length} distinct evaluation condition${conditions.length === 1 ? "" : "s"}</p></div></div>
  ${rows.length ? `<div class="scroll"><table><thead><tr><th>Paper</th><th>Conditions</th><th>${esc(left)}</th><th>${esc(right)}</th><th>Effect</th><th>Source</th></tr></thead><tbody>${rows.map(row => {
    const e = row.experiment;
    const probe = pairProbe(row.source, e, left, right), preprint = preprintPair(row, left, right);
    const cells = pairCells(row.source, e, left, right);
    return `<tr><td><button class="text-button model-name" data-paper="${esc(row.source.id)}">${esc(row.source.short)}</button><small>${row.source.year}</small>${row.source.terraDraft ? '<small class="terra-source">Terra · Needs review</small>' : ""}</td>
      <td><strong>${esc(e.dataset)} · ${esc(e.metric)}</strong><small>${e.reportedDataset !== e.dataset ? "Reported as " + esc(e.reportedDataset) + " · " : ""}${esc(e.task)}${[e.language, e.backbone, e.trainingCondition].filter(Boolean).map(v => " · " + esc(v)).join("")} · ${esc(e.preprocessing)} · ${esc(e.evalProtocol)} · ${esc(e.protocol)}</small>${populationWarning(e)}${probeNote(probe)}</td>
      <td>${linkedScore(e, row.leftResult, left)}</td><td>${linkedScore(e, row.rightResult, right)}</td><td><strong>${esc(row.outcome === "Tie" ? "Tie" : row.outcome + " wins")}</strong>${editionNote(preprint)}${revisionNote(revisionPairs(row, left, right))}${alerts.has(row) ?
        '<small class="pair-quality caution">Check metric definition</small>' + alerts.get(row).map(note => `<small>${esc(note)}</small>`).join("") : ""}</td>
      <td>${sourceLink(sourceTableUrl(row.source, e), `${e.table}, p. ${e.page}`)}${pairQualityNote(pairQuality(row.source, e, cells, probe, preprint, left, right))}${cellNote(cells, left, right)}${repeated.has(row) ? "<small>Matching panel · " + sourceLink(sourceTableUrl(repeated.get(row).source, repeated.get(row).experiment), repeated.get(row).source.short) + "</small>" : ""}</td></tr>`;
  }).join("")}</tbody></table></div>` : '<div class="empty">No comparisons match this selection. Try wider filters or another pair.</div>'}</section>`;
}
function exportedExperimentId(source, experiment) {
  const keys = window.arenaExperimentKeys?.[source.id];
  if (!keys) return undefined;
  return keys[source.experiments.findIndex(raw => raw.results === experiment.results)];
}
function pairProbe(source, experiment, left, right) {
  if (source.terraDraft) return null;
  const record = window.arenaPairProbes?.[exportedExperimentId(source, experiment)];
  if (!record || left === right || !record.methods.includes(left) || !record.methods.includes(right)) return null;
  return record;
}
function probeNote(record) {
  if (!record) return "";
  const label = record.alternate ? "Linked preprint" : "Source check";
  const check = window.arenaSourceNotes?.probes[record.key];
  const outcomes = {exact: "scores and direction match", unresolved: "unresolved",
    sameWinner: "same outcome, different scores or direction", differentWinner: "different outcome"};
  const first = check ? " · First reading · " + outcomes[check.first] : "";
  const repeat = check?.followup ? " · " + (record.locator ? "With panel hint" : "Repeat") + " · " + outcomes[check.followup] : "";
  return `<small>${sourceLink(record.url, label + " " + record.key)}${esc(first + repeat)}${record.locator ? " · " + esc(record.locator) : ""}</small>`;
}
function pairCells(source, experiment, left, right) {
  const notes = window.arenaSourceNotes;
  if (!notes || source.terraDraft || left === right) return null;
  const panel = notes.cells[exportedExperimentId(source, experiment)];
  if (!panel || panel.source !== source.id ||
      !Object.hasOwn(panel.methods, left) || !Object.hasOwn(panel.methods, right)) return null;
  const copy = notes.supplements[source.id];
  const [a, b] = [panel.methods[left], panel.methods[right]];
  return {a, b, copy, sha256: copy?.sha256 || panel.sha256,
    url: copy?.url || sourceTableUrl(source, experiment),
    status: a[2] && b[2] ? "scores_match" : "scores_differ"};
}
function cellNote(check, left, right) {
  if (!check) return "";
  const {copy, a, b} = check;
  if (copy) {
    const label = copy.mode === "blind" ? "Two agent readings" : "Scores visible to reviewer";
    return `<small>${sourceLink(check.url, "Checked copy " + copy.key + " · p. " + copy.page)} · ${label}</small>`;
  }
  const position = (name, c) => esc(name) + " · line " + c[0] + ", token " + c[1];
  return `<details class="score-check"><summary>PDF cell addresses</summary>
    <small>Page text from pdftotext -layout · Count from 1, including blank lines.</small>
    <small>${position(left, a)}</small><small>${position(right, b)}</small></details>`;
}
function preprintPair(row, left, right) {
  if (!window.arenaPreprintCells || row.source.terraDraft || left === right) return null;
  const record = window.arenaPreprintCells[exportedExperimentId(row.source, row.experiment)];
  return mappedPair(record, row, left, right);
}
function mappedPair(record, row, left, right) {
  if (!record || !Object.hasOwn(record.values, left) || !Object.hasOwn(record.values, right)) return null;
  const a = record.values[left], b = record.values[right];
  const x = Number(a), y = Number(b);
  if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
  const point = comparisonPoint(row.experiment, {value:x}, {value:y});
  const winner = point === 0.5 ? "Tie" : point ? left : right;
  const same = x === row.leftResult.value && y === row.rightResult.value;
  const status = winner !== row.outcome ? "outcome_differs" : same ? "same_values" : "values_differ";
  return {url:record.url, table:record.table, a, b, winner, status};
}
function revisionPairs(row, left, right) {
  const history = window.arenaSourceNotes?.editions;
  if (!history || row.source.terraDraft || left === right || ![left,right].includes(history.method)) return [];
  const versions = history.experiments[exportedExperimentId(row.source, row.experiment)];
  if (!versions) return [];
  return ["v2","v3"].map(version => {
    const doc = versions[version];
    const pair = mappedPair(doc, row, left, right);
    return pair && {...pair, version, model:doc.model};
  });
}
function revisionNote(pairs) {
  if (!pairs.length) return "";
  const lines = pairs.map(p => {
    if (!p) return "<small>Pair absent from this revision.</small>";
    const link = sourceLink(p.url, p.version + " · " + p.table);
    const outcome = p.winner === "Tie" ? "Tie" : p.winner + " wins";
    return `<small>${link} · ${esc(p.model)}<br>${esc(p.a)} / ${esc(p.b)} · ${esc(outcome)}</small>`;
  }).join("");
  return `<details class="score-check"><summary>Compare preprint revisions</summary>${lines}
    <small>Publisher copy unverified. Only the stored comparison counts.</small></details>`;
}
function editionNote(p) {
  if (!p) return "";
  const link = sourceLink(p.url, "Preprint · " + p.table);
  const outcome = p.winner === "Tie" ? "Tie" : p.winner + " wins";
  const note = p.status === "same_values" ? "Same values" :
    p.status === "values_differ" ? "Different values, same outcome" :
    "<strong>Outcome differs · " + esc(outcome) + "</strong>";
  return `<small>${link} · ${esc(p.a)} / ${esc(p.b)}<br>${note}</small>`;
}
function filterRetention(rows, mode) {
  if (mode !== "best" && mode !== "allRows") return rows;
  return rows.filter(({source, experiment}) => {
    const r = rowRetention(source, experiment);
    return r && (mode === "best" ? !r.strictDrop : !r.dropped);
  });
}
function pairQuality(source, e, cells, probe, preprint, left, right) {
  // A manifest pin identifies the linked file, not necessarily the file the extractor saw.
  const link = sourceTableUrl(source, e) || "";
  const pin = link.match(/arxiv\.org\/(?:pdf|abs)\/[0-9]{4}\.[0-9]{4,5}(v[1-9]\d*)(?:\.pdf)?(?=[?#]|$)/i);
  const version = pin?.[1] || "";
  const basis = version ? (version === source.sourceVersion && source.sourceVersionBasis || "pdf") : "";
  const fields = {protocol: "candidates", evalProtocol: "split", preprocessing: "preprocessing"};
  const incomplete = Object.keys(fields).filter(key => !String(e[key] ?? "").trim() ||
    /unspecified|not reported|paper-defined/i.test(e[key])).map(key => fields[key]);
  const inferred = (e.inferredFields || []).map(k => fields[k] || k);
  let check = "not_recorded", label = "No pair check recorded";
  if (source.terraDraft) {
    check = "terra_needs_review";
    label = "Needs review";
  } else if (cells) {
    check = cells.status;
    label = (cells.copy ? "Copy · " : "") + (check === "scores_match" ? "Scores match" : "Scores differ");
  } else if (probe) {
    const first = window.arenaSourceNotes?.probes?.[probe.key]?.first;
    check = first ? "probe_" + first : "probe_only";
    label = (probe.alternate ? "Linked copy" : "First check") + " · " +
      ({exact: "match", unresolved: "unresolved", sameWinner: "same outcome", differentWinner: "different outcome"}[first] || "see details");
  } else if (preprint) {
    check = "preprint_" + preprint.status;
    label = "Preprint check only";
  }
  const condition = !source.terraDraft && window.arenaSourceNotes?.conditions?.[exportedExperimentId(source, e)];
  const cautions = condition?.cautionModels || (condition?.cautionModel ? [condition.cautionModel] : []);
  const applicable = condition && condition.source === source.id &&
    (!cautions.length || cautions.includes(left) || cautions.includes(right));
  return {version, basis, check, label, incomplete, inferred, retention: rowRetention(source, e),
    setting: panelSetting(e), condition: applicable ? condition : null, protocolCaution: !!applicable && cautions.length > 0};
}
function pairQualityNote(q) {
  const hints = [];
  if (q.version) {
    const origin = {manifest: " · manifest link", extraction: " · extraction link"}[q.basis] || "";
    hints.push("PDF " + q.version + origin);
  }
  if (q.incomplete.length) hints.push("Underspecified · " + q.incomplete.join(", "));
  if (q.inferred.length) hints.push("Inferred · " + q.inferred.map(k => k === "datasetEdition" ? "dataset edition" : k).join(", "));
  if (q.retention?.dropped) {
    const r = q.retention;
    hints.push(`${r.ranked} of ${r.stored} stored scores ranked` +
      (r.strictDrop ? ` · best stored score (${r.bestStored}) excluded` : ""));
  }
  if (q.setting) hints.push(q.setting);
  if (q.condition && (!q.setting || q.protocolCaution)) hints.push(q.condition.note);
  const warn = q.protocolCaution || q.incomplete.length || q.inferred.length || /differ|unresolved|needs_review/i.test(q.check);
  return `<span class="pair-quality${warn ? " caution" : ""}">${esc(q.label)}</span>` +
    hints.map(h => `<small>${esc(h)}</small>`).join("");
}
function pairCsv({left, right, rows, repeated = new Map(), namesMode = "", alerts = new Map(), prefix = "", population = ""}) {
  const safeLabel = value => /^[\s]*[=+@-]/.test(value) ? "'" + value : value;
  const quote = value => `"${String(value ?? "").replaceAll('"', '""')}"`;
  const header = ["paper", "source_id", "work_id", "experiment_id", "domain", "year", "task", "dataset", "reported_dataset", "amazon_reviews_release", "query_language", "backbone", "training_condition", "preprocessing", "evaluation_split", "candidate_set", "metric", left, right, "winner", "table", "source_url", "matching_panel_url", "probe_key", "probe_locator", "probe_source_url"];
  const includesTerra = rows.some(row => row.source.terraDraft);
  if (window.arenaPreprintCells) header.push("preprint_url", "preprint_table", "preprint_left", "preprint_right", "preprint_winner", "preprint_comparison");
  const revisions = rows.map(row => revisionPairs(row, left, right));
  const hasRevisions = revisions.some(pairs => pairs.length);
  if (hasRevisions) for (const v of ["v2","v3"]) {
    for (const key of ["url","table","model","left","right","winner"]) header.push("edition_"+v+"_"+key);
  }
  if (includesTerra) header.push("source_review_status");
  if (window.arenaSourceNotes) header.push("probe_first", "probe_repeat", "probe_pdf_sha256",
    "cell_check", "checked_pdf", "checked_pdf_sha256", "left_line", "left_token", "right_line", "right_token", "check_method");
  if (window.arenaSourceNotes?.conditions) header.push("audit_indexer", "audit_backbone", "protocol_caution");
  header.push("panel_axis", "panel_value");
  header.push("source_version", "version_basis", "pair_check", "underspecified_fields", "inferred_fields");
  header.push("stored_scores", "ranked_scores", "best_stored_score", "best_ranked_score", "best_score_retained");
  const multiPage = rows.some(r => scoreLocator(r.experiment, r.leftResult) || scoreLocator(r.experiment, r.rightResult));
  if (multiPage) header.push("left_score_url", "left_score_table", "right_score_url", "right_score_table");
  header.push("population_flag", "population_filter");
  header.push("reported_left", "reported_right", "left_label_match", "right_label_match", "method_label_filter", "recall_hr_flags", "recall_hr_filter");
  const workIds = new Map((window.paperWorkIndex || []).flatMap(work =>
    work.versions.map(v => [v.libraryId || v.id, work.id])));
  return [header, ...rows.map((row, i) => {
    const {source, experiment: e, leftResult, rightResult, outcome} = row;
    const match = repeated.get(row);
    const experimentId = exportedExperimentId(source, e);
    const probe = pairProbe(source, e, left, right);
    const reading = probe && window.arenaSourceNotes?.probes[probe.key];
    const cells = pairCells(source, e, left, right);
    const p = preprintPair(row, left, right);
    const quality = pairQuality(source, e, cells, probe, p, left, right);
    return [source.short, source.id, workIds.get(source.id) || publicationWorkAliases[source.id] || source.id,
      experimentId, e.benchmarkDomain, source.year, e.task, e.dataset, e.reportedDataset,
      amazonDatasetEdition(e.dataset), e.language, e.backbone, e.trainingCondition, e.preprocessing,
      e.evalProtocol, e.protocol, e.metric, leftResult.value, rightResult.value, outcome, e.table,
      sourceTableUrl(source, e), match ? sourceTableUrl(match.source, match.experiment) : "",
      probe?.key, probe?.locator, probe?.url,
      ...(window.arenaPreprintCells ? [p?.url, p?.table, p?.a, p?.b, p?.winner, p?.status] : []),
      ...(hasRevisions ? [0,1].flatMap(j => {
        const version = revisions[i][j];
        return [version?.url, version?.table, version?.model, version?.a, version?.b, version?.winner];
      }) : []),
      ...(includesTerra ? [source.terraDraft ? "terra_needs_review" : "published_corpus"] : []),
      ...(window.arenaSourceNotes ? [reading?.first, reading?.followup, reading?.sha256,
        cells?.status, cells?.url, cells?.sha256, cells?.a[0], cells?.a[1], cells?.b[0], cells?.b[1],
        cells ? (cells.copy?.mode || "pdf_coordinates") : ""] : []),
      ...(window.arenaSourceNotes?.conditions ? [quality.condition?.indexer, quality.condition?.backbone,
        quality.protocolCaution ? quality.condition.note : ""] : []),
      e.panelAxis, e.panelValue,
      quality.version, quality.basis, quality.check, quality.incomplete.join("|"), quality.inferred.join("|"),
      quality.retention.stored, quality.retention.ranked, quality.retention.bestStored,
      quality.retention.bestRanked, !quality.retention.strictDrop,
      ...(multiPage ? [leftResult, rightResult].flatMap(result => {
        const loc = scoreLocator(e, result);
        return [loc?.url, loc?.table];
      }) : []),
      e.populationFlag || "", population || "all",
      safeLabel(leftResult.label), safeLabel(rightResult.label), reportedName(left, leftResult.label),
      reportedName(right, rightResult.label), namesMode || "all",
      safeLabel(alerts.get(row)?.join(" | ") || ""), prefix || "all"];
  })].map(row => row.map(quote).join(",")).join("\n");
}
function latexEscape(value) {
  return String(value ?? "").replaceAll("\\", "\\textbackslash{}").replaceAll("&", "\\&").replaceAll("%", "\\%").replaceAll("_", "\\_").replaceAll("#", "\\#");
}
function pairLatex({left, right, rows}) {
  const terraNote = rows.some(row => row.source.terraDraft) ? " Includes Terra comparisons pending source review." : "";
  const body = rows.map(({source: paper, experiment, leftResult, rightResult, outcome}) => `\\href{${latexEscape(paperSources(paper).landingUrl)}}{${latexEscape(paper.short)}} & ${latexEscape(experiment.dataset)} / ${latexEscape(experiment.metric)} & ${leftResult.value} & ${rightResult.value} & ${latexEscape(outcome)} \\\\`).join("\n");
  return `\\begin{table}[t]\n\\centering\n\\caption{Direct published comparisons of ${latexEscape(left)} and ${latexEscape(right)}.${terraNote}}\n\\begin{tabular}{lllll}\n\\toprule\nSource & Condition & ${latexEscape(left)} & ${latexEscape(right)} & Winner \\\\\n\\midrule\n${body}\n\\bottomrule\n\\end{tabular}\n\\end{table}`;
}
function copyText(value) {
  if (navigator.clipboard?.writeText) return navigator.clipboard.writeText(value);
  const field = document.createElement("textarea");
  field.value = value; document.body.append(field); field.select(); document.execCommand("copy"); field.remove();
  return Promise.resolve();
}
function modelRows(found) {
  return found.length ? found.map(name => {
    const item = catalogByName.get(name);
    return `<article class="library-row"><span class="paper-icon" aria-hidden="true">◈</span><div><button class="text-button model-name" data-model="${esc(name)}">${esc(name)}</button><p>${modelProvenance(name)}</p></div>${item ? sourceLink(item.url, "Original paper") : ""}</article>`;
  }).join("") : '<p class="empty">No matching models.</p>';
}
function commonOpponents(name) {
  const counts = new Map();
  for (const {source: paper, experiment} of entries()) {
    const names = unique([...comparisonRows(paper, experiment).keys()]);
    if (!names.includes(name)) continue;
    for (const opponent of names) if (opponent !== name) counts.set(opponent, (counts.get(opponent) ?? 0) + 1);
  }
  return [...counts].sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 10);
}
function graphLayout(nodes, edges) {
  const width = 1000, height = 650;
  const positions = new Map(nodes.map((node, index) => {
    const angle = 2 * Math.PI * index / Math.max(nodes.length, 1);
    const ring = 170 + 120 * ((index % 7) / 6);
    return [node.name, {x: width / 2 + Math.cos(angle) * ring, y: height / 2 + Math.sin(angle) * ring, vx: 0, vy: 0}];
  }));
  for (let iteration = 0; iteration < 170; iteration += 1) {
    for (let i = 0; i < nodes.length; i += 1) for (let j = i + 1; j < nodes.length; j += 1) {
      const a = positions.get(nodes[i].name), b = positions.get(nodes[j].name);
      const dx = a.x - b.x || .1, dy = a.y - b.y || .1, distance2 = dx * dx + dy * dy;
      const force = 1900 / Math.max(distance2, 100);
      a.vx += dx * force; a.vy += dy * force; b.vx -= dx * force; b.vy -= dy * force;
    }
    for (const edge of edges) {
      const a = positions.get(edge.a), b = positions.get(edge.b);
      if (!a || !b) continue;
      const dx = b.x - a.x, dy = b.y - a.y, distance = Math.hypot(dx, dy) || 1;
      const force = (distance - 105) * .0045;
      a.vx += dx / distance * force; a.vy += dy / distance * force;
      b.vx -= dx / distance * force; b.vy -= dy / distance * force;
    }
    for (const node of nodes) {
      const point = positions.get(node.name);
      point.vx += (width / 2 - point.x) * .0018; point.vy += (height / 2 - point.y) * .0018;
      point.vx *= .78; point.vy *= .78;
      point.x = Math.max(34, Math.min(width - 34, point.x + point.vx));
      point.y = Math.max(34, Math.min(height - 34, point.y + point.vy));
    }
  }
  return positions;
}
async function renderGraph() {
  if (!window.precomputedGraphCache) {
    content.innerHTML = '<div class="panel empty">Loading the comparison graph…</div>';
    try { await loadGraphCache(); } catch { content.innerHTML = '<div class="panel empty">The graph cache could not be loaded.</div>'; return; }
    if (!location.hash.startsWith("#graph")) return;
  }
  const graph = window.precomputedGraphCache?.signature === currentCorpusSignature() && window.precomputedGraphCache.graph?.[graphDomain];
  if (!graph) { content.innerHTML = '<div class="panel empty">The graph cache is unavailable. Rebuild the corpus cache.</div>'; return; }
  const modelColor = name => {
    const palette = ["#2563eb", "#e06c3b", "#13a477", "#8b5cf6", "#d23f77", "#1688a8", "#b67a12", "#5969c7"];
    let hash = 0; for (const character of name) hash = ((hash << 5) - hash + character.charCodeAt(0)) | 0;
    return palette[Math.abs(hash) % palette.length];
  };
  const decorated = graph.edges.filter(edge => edge.papers >= graphMinimumPapers).map(edge => {
    const total = edge.paperA + edge.paperB + edge.paperTies;
    return {...edge, total, contradiction: total ? 1 - Math.abs(edge.paperA - edge.paperB) / total : 0, consensus: total ? Math.max(edge.paperA, edge.paperB) / total : 0};
  });
  const rankedEdges = decorated.filter(edge => graphMode !== "contradictions" || (edge.paperA && edge.paperB) || edge.paperTies)
    .filter(edge => graphMode !== "consensus" || edge.consensus >= .75)
    .sort((a, b) => graphMode === "contradictions" ? b.contradiction * Math.log1p(b.papers) - a.contradiction * Math.log1p(a.papers) : graphMode === "consensus" ? b.papers * b.consensus - a.papers * a.consensus : b.papers - a.papers);
  const chosenNames = new Set();
  for (const edge of rankedEdges) {
    if (!chosenNames.has(edge.a) && chosenNames.size >= graphNodeLimit) continue;
    if (!chosenNames.has(edge.b) && chosenNames.size >= graphNodeLimit) continue;
    chosenNames.add(edge.a); chosenNames.add(edge.b);
    if (chosenNames.size >= graphNodeLimit) break;
  }
  const nodes = graph.nodes.filter(node => chosenNames.has(node.name));
  const included = new Set(nodes.map(node => node.name));
  const edges = rankedEdges.filter(edge => included.has(edge.a) && included.has(edge.b)).slice(0, Math.round(graphNodeLimit * 1.6));
  const neighbors = new Set([graphFocus]);
  for (const edge of edges) if (edge.a === graphFocus || edge.b === graphFocus) { neighbors.add(edge.a); neighbors.add(edge.b); }
  const positions = graphLayout(nodes, edges);
  const segment = (a, b, start, end, color, width, faded) => {
    const x1 = a.x + (b.x - a.x) * start, y1 = a.y + (b.y - a.y) * start;
    const x2 = a.x + (b.x - a.x) * end, y2 = a.y + (b.y - a.y) * end;
    return `<line class="graph-edge-segment ${faded ? "faded" : ""}" x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="${color}" stroke-width="${width}"></line>`;
  };
  const edgeMarkup = edges.map(edge => {
    const a = positions.get(edge.a), b = positions.get(edge.b), total = edge.total || 1;
    const shareA = edge.paperA / total, shareTie = edge.paperTies / total;
    const width = Math.min(10, 2.5 + Math.sqrt(edge.papers) * 1.35).toFixed(1);
    const faded = graphFocus && edge.a !== graphFocus && edge.b !== graphFocus;
    const title = `${edge.a}: ${edge.paperA} papers · ties: ${edge.paperTies} · ${edge.b}: ${edge.paperB} · contradiction ${Math.round(edge.contradiction * 100)}%`;
    return `<g class="graph-edge-group">${segment(a,b,0,shareA,modelColor(edge.a),width,faded)}${shareTie ? segment(a,b,shareA,shareA+shareTie,"#a7b0bf",width,faded) : ""}${segment(a,b,shareA+shareTie,1,modelColor(edge.b),width,faded)}<line class="graph-edge-hit ${faded ? "faded" : ""}" x1="${a.x.toFixed(1)}" y1="${a.y.toFixed(1)}" x2="${b.x.toFixed(1)}" y2="${b.y.toFixed(1)}" data-graph-left="${esc(edge.a)}" data-graph-right="${esc(edge.b)}"><title>${esc(title)}</title></line></g>`;
  }).join("");
  const nodeMarkup = nodes.map((node, index) => {
    const point = positions.get(node.name), radius = Math.min(24, 8 + Math.sqrt(node.papers) * 1.25);
    const faded = graphFocus && !neighbors.has(node.name);
    return `<g class="graph-node ${faded ? "faded" : ""} ${node.name === graphFocus ? "focused" : ""}" data-graph-model="${esc(node.name)}" transform="translate(${point.x.toFixed(1)} ${point.y.toFixed(1)})" tabindex="0" role="button" aria-label="Focus ${esc(node.name)}"><circle r="${radius.toFixed(1)}" fill="${modelColor(node.name)}"></circle><title>${esc(node.name)} · conservative ${node.conservative.toFixed(0)} · ${node.papers} papers</title>${index < 32 || node.name === graphFocus ? `<text y="${(radius + 14).toFixed(1)}">${esc(node.name)}</text>` : ""}</g>`;
  }).join("");
  const controversial = [...decorated].filter(edge => edge.paperA && edge.paperB).sort((a,b) => b.contradiction * Math.log1p(b.papers) - a.contradiction * Math.log1p(a.papers))[0];
  const consensus = [...decorated].filter(edge => Math.max(edge.paperA, edge.paperB) > 0).sort((a,b) => b.papers * b.consensus - a.papers * a.consensus)[0];
  const tested = [...graph.nodes].sort((a,b) => b.papers - a.papers)[0];
  const pairInsight = (label, edge, detail) => edge ? `<button class="graph-insight" data-graph-left="${esc(edge.a)}" data-graph-right="${esc(edge.b)}"><span>${label}</span><strong>${esc(edge.a)} vs ${esc(edge.b)}</strong><small>${detail(edge)}</small></button>` : "";
  content.innerHTML = `<section class="panel graph-panel"><div class="panel-heading"><div><h2>What does the literature agree on?</h2><p>Each edge is split by paper-level outcomes: the color near a model is that model's share of wins; gray denotes tied papers.</p></div><span class="tag accent">${nodes.length} models · ${edges.length} informative edges</span></div>
    <div class="graph-controls"><label class="filter">View<arena-picker><select data-graph-control="mode"><option value="contradictions" ${graphMode === "contradictions" ? "selected" : ""}>Contradictions</option><option value="consensus" ${graphMode === "consensus" ? "selected" : ""}>Strong consensus</option><option value="all" ${graphMode === "all" ? "selected" : ""}>All evidence</option></select></arena-picker></label><label class="filter">Domain<arena-picker><select data-graph-control="domain"><option ${graphDomain === "Recommendation" ? "selected" : ""}>Recommendation</option><option ${graphDomain === "Search" ? "selected" : ""}>Search</option></select></arena-picker></label><label class="filter">Maximum models<arena-picker><select data-graph-control="limit">${[20,30,50].map(value => `<option value="${value}" ${value === graphNodeLimit ? "selected" : ""}>${value}</option>`).join("")}</select></arena-picker></label>${thresholdControl("Minimum shared papers", "graph", graphMinimumPapers, 20)}${graphFocus ? `<button class="secondary" data-action="clear-graph-focus">Show all</button>` : ""}</div>
    <div class="graph-insights">${pairInsight("Best-supported contradiction", controversial, edge => `${Math.round(edge.contradiction*100)}% contradiction · ${edge.papers} papers`)}${pairInsight("Strongest consensus", consensus, edge => `${Math.round(edge.consensus*100)}% same direction · ${edge.papers} papers`)}<button class="graph-insight" data-graph-model="${esc(tested.name)}"><span>Most tested</span><strong>${esc(tested.name)}</strong><small>${tested.papers} source papers · ${tested.matches} pairs</small></button></div>
    <div class="graph-legend"><span><i class="legend-split"><b></b><b></b><b></b></i>Edge length = share of paper wins / ties</span><span><i class="legend-line"></i>Thicker = more source papers</span><span>Click an edge for every source result</span></div>
    <div class="graph-stage">${nodes.length ? `<svg viewBox="0 0 1000 650" role="img" aria-label="Interactive model comparison graph">${edgeMarkup}${nodeMarkup}</svg>` : '<p class="empty">No model pairs meet this evidence threshold.</p>'}</div></section>`;
}
function domainEntries(domain = analysisDomain) {
  return entries().filter(({experiment}) => experiment.benchmarkDomain === domain);
}
function analyzeModel(name) {
  if (modelAnalysisMemo.has(name)) return modelAnalysisMemo.get(name);
  const paperOpponents = new Map(), domains = new Map(), sourcePapers = new Set();
  for (const {paper, source, experiment} of domainEntries()) {
    const resultMap = comparisonRows(source, experiment);
    const selected = resultMap.get(name); if (!selected) continue;
    sourcePapers.add(paper.id);
    domains.set(experiment.benchmarkDomain, (domains.get(experiment.benchmarkDomain) ?? 0) + 1);
    for (const [opponent, row] of resultMap) {
      if (opponent === name) continue;
      const point = comparisonPoint(experiment, selected, row); if (point === null) continue;
      const key = paper.id + "\u0000" + opponent;
      if (!paperOpponents.has(key)) paperOpponents.set(key, {opponent, paper, points: [], datasets: new Set(), blocks: 0});
      const item = paperOpponents.get(key); item.points.push(point); item.datasets.add(experiment.dataset); item.blocks += 1;
    }
  }
  const opponents = new Map();
  for (const item of paperOpponents.values()) {
    const point = item.points.reduce((sum, value) => sum + value, 0) / item.points.length;
    if (!opponents.has(item.opponent)) opponents.set(item.opponent, {name: item.opponent, wins: 0, losses: 0, ties: 0, papers: new Set(), blocks: 0, datasets: new Set()});
    const row = opponents.get(item.opponent); row.papers.add(item.paper.id); row.blocks += item.blocks;
    item.datasets.forEach(dataset => row.datasets.add(dataset));
    if (point > .5) row.wins += 1; else if (point < .5) row.losses += 1; else row.ties += 1;
  }
  const rivals = [...opponents.values()].map(row => ({...row, paperCount: row.papers.size, contradiction: row.wins + row.losses + row.ties ? 1 - Math.abs(row.wins - row.losses) / (row.wins + row.losses + row.ties) : 0}));
  const totals = rivals.reduce((sum, row) => ({wins: sum.wins + row.wins, losses: sum.losses + row.losses, ties: sum.ties + row.ties}), {wins: 0, losses: 0, ties: 0});
  const result = {name, sourcePapers: sourcePapers.size, opponents: rivals.length, domains: [...domains], totals,
    beaters: [...rivals].filter(row => row.losses).sort((a,b) => b.losses - a.losses || b.paperCount - a.paperCount).slice(0, 15),
    beaten: [...rivals].filter(row => row.wins).sort((a,b) => b.wins - a.wins || b.paperCount - a.paperCount).slice(0, 15),
    disputed: [...rivals].filter(row => row.wins && row.losses).sort((a,b) => b.contradiction - a.contradiction || b.paperCount - a.paperCount).slice(0, 10)};
  modelAnalysisMemo.set(name, result); return result;
}
function modelAnalysisHtml(name) {
  const report = analyzeModel(name), total = report.totals.wins + report.totals.losses + report.totals.ties;
  const winRate = total ? Math.round(100 * (report.totals.wins + .5 * report.totals.ties) / total) : 0;
  const rows = (items, lossView) => items.length ? items.map(row => `<tr><td><button class="text-button model-name" data-graph-left="${esc(name)}" data-graph-right="${esc(row.name)}">${esc(row.name)}</button></td><td><strong>${lossView ? row.losses : row.wins}</strong></td><td>${lossView ? row.wins : row.losses}</td><td>${row.ties}</td><td>${row.paperCount}</td><td>${row.datasets.size}</td></tr>`).join("") : '<tr><td colspan="6">No direct evidence.</td></tr>';
  return `<div class="stats analysis-stats">${stat("Source papers", report.sourcePapers)}${stat("Direct opponents", report.opponents)}${stat("Paper-pair score", winRate + "%")}${stat("Domains", report.domains.map(([domain]) => domain).join(" + ") || "None")}</div>
    <div class="analysis-grid"><section class="panel analysis-result"><div class="panel-heading"><div><h3>Models that beat ${esc(name)}</h3><p>Sorted by the number of source papers whose aggregate direction favors the opponent.</p></div></div><div class="scroll"><table><thead><tr><th>Opponent</th><th>Losses</th><th>Wins</th><th>Ties</th><th>Papers</th><th>Datasets</th></tr></thead><tbody>${rows(report.beaters, true)}</tbody></table></div></section>
    <section class="panel analysis-result"><div class="panel-heading"><div><h3>Models beaten by ${esc(name)}</h3><p>Every source paper contributes at most one direction per opponent.</p></div></div><div class="scroll"><table><thead><tr><th>Opponent</th><th>Wins</th><th>Losses</th><th>Ties</th><th>Papers</th><th>Datasets</th></tr></thead><tbody>${rows(report.beaten, false)}</tbody></table></div></section></div>
    ${report.disputed.length ? `<section class="panel analysis-result disputed-list"><div class="panel-heading"><div><h3>Most disputed rivals</h3><p>Pairs with repeated wins in both directions.</p></div></div><div class="opponent-list">${report.disputed.map(row => `<button class="secondary" data-graph-left="${esc(name)}" data-graph-right="${esc(row.name)}">${esc(row.name)} <small>${row.wins}-${row.losses}-${row.ties} · ${row.paperCount} papers</small></button>`).join("")}</div></section>` : ""}`;
}
function paperPairKey(a, b) { return a.localeCompare(b) <= 0 ? a + "\u0000" + b : b + "\u0000" + a; }
function summarizePaperDirections(papers) {
  let a = 0, b = 0, ties = 0;
  for (const points of papers.values()) {
    const mean = points.reduce((sum, point) => sum + point, 0) / points.length;
    if (mean > .5) a += 1; else if (mean < .5) b += 1; else ties += 1;
  }
  return {a, b, ties, papers: papers.size, direction: a > b ? "a" : b > a ? "b" : "tie"};
}
function auditPaper(paperId) {
  if (paperAuditMemo.has(paperId)) return paperAuditMemo.get(paperId);
  const paper = published.find(item => item.id === paperId), selectedPairs = new Map();
  if (!paper) return null;
  for (const entry of domainEntries().filter(entry => entry.paper.id === paperId)) {
    const {source, experiment} = entry;
    const resultMap = comparisonRows(source, experiment);
    const names = [...resultMap.keys()].sort();
    names.forEach((a, index) => names.slice(index + 1).forEach(b => {
      const point = comparisonPoint(experiment, resultMap.get(a), resultMap.get(b)); if (point === null) return;
      const key = paperPairKey(a,b);
      if (!selectedPairs.has(key)) selectedPairs.set(key, {a,b,points:[],datasets:new Set(),domains:new Set()});
      const pair = selectedPairs.get(key); pair.points.push(point); pair.datasets.add(experiment.dataset); pair.domains.add(experiment.benchmarkDomain);
    }));
  }
  const pairsByA = new Map();
  for (const [key, pair] of selectedPairs) { if (!pairsByA.has(pair.a)) pairsByA.set(pair.a, []); pairsByA.get(pair.a).push({key, pair}); pair.external = new Map(); pair.sameDataset = new Map(); }
  for (const {paper: work, source, experiment} of domainEntries()) {
    if (work.id === paperId) continue;
    const resultMap = comparisonRows(source, experiment);
    for (const [a, candidates] of pairsByA) {
      const left = resultMap.get(a); if (!left) continue;
      for (const {pair} of candidates) {
        if (!pair.domains.has(experiment.benchmarkDomain)) continue;
        const right = resultMap.get(pair.b); if (!right) continue;
        const point = comparisonPoint(experiment, left, right); if (point === null) continue;
        if (!pair.external.has(work.id)) pair.external.set(work.id, []); pair.external.get(work.id).push(point);
        if (pair.datasets.has(experiment.dataset)) { if (!pair.sameDataset.has(work.id)) pair.sameDataset.set(work.id, []); pair.sameDataset.get(work.id).push(point); }
      }
    }
  }
  const rows = [...selectedPairs.values()].map(pair => {
    const selectedMean = pair.points.reduce((sum, point) => sum + point, 0) / pair.points.length;
    const selectedDirection = selectedMean > .5 ? "a" : selectedMean < .5 ? "b" : "tie";
    const external = summarizePaperDirections(pair.external), same = summarizePaperDirections(pair.sameDataset);
    const compare = summary => selectedDirection === "tie" || summary.direction === "tie" ? "insufficient" : selectedDirection === summary.direction ? "agrees" : "contradicts";
    return {...pair, selectedDirection, external, same, status: compare(external), sameStatus: compare(same)};
  }).sort((a,b) => Number(b.status === "contradicts") - Number(a.status === "contradicts") || b.external.papers - a.external.papers);
  const score = (field, statusField) => { const comparable = rows.filter(row => row[field].direction !== "tie" && row.selectedDirection !== "tie" && row[field].papers); const agrees = comparable.filter(row => row[statusField] === "agrees").length; return {value: comparable.length ? Math.round(100 * agrees / comparable.length) : null, comparable: comparable.length, agrees}; };
  const result = {paper, rows, overall: score("external","status"), same: score("same","sameStatus")}; paperAuditMemo.set(paperId,result); return result;
}
function paperAuditHtml(paperId) {
  const audit = auditPaper(paperId); if (!audit) return '<div class="panel empty">Paper not found.</div>';
  const scoreText = score => score.value === null ? "N/A" : score.value + "%";
  const direction = (row, selected = true) => { const value = selected ? row.selectedDirection : row.external.direction; return value === "a" ? row.a : value === "b" ? row.b : "Mixed / tied"; };
  const shown = audit.rows.filter(row => row.external.papers).slice(0, 60);
  return `<div class="stats analysis-stats">${stat("Corpus consistency", scoreText(audit.overall))}${stat("Same-dataset consistency", scoreText(audit.same))}${stat("Comparable pairs", audit.overall.comparable)}${stat("Pairs with external evidence", audit.rows.filter(row=>row.external.papers).length)}</div>
    <section class="panel analysis-result"><div class="panel-heading"><div><h3>${esc(audit.paper.short)}: agreement with prior evidence</h3><p>${esc(audit.paper.title)} · A pair agrees when this paper's majority direction matches the majority across other source papers.</p></div>${sourceLink(paperSources(audit.paper).landingUrl,"Open paper")}</div>
    ${shown.length ? `<div class="scroll"><table><thead><tr><th>Model pair</th><th>This paper</th><th>External majority</th><th>External papers</th><th>Same dataset</th><th>Assessment</th></tr></thead><tbody>${shown.map(row => `<tr class="audit-${row.status}"><td><button class="text-button model-name" data-graph-left="${esc(row.a)}" data-graph-right="${esc(row.b)}">${esc(row.a)} vs ${esc(row.b)}</button></td><td>${esc(direction(row))}</td><td>${esc(direction(row,false))}<small>${row.external.a}-${row.external.b}-${row.external.ties}</small></td><td>${row.external.papers}</td><td>${row.same.papers ? `${scoreText({value: row.sameStatus === "agrees" ? 100 : row.sameStatus === "contradicts" ? 0 : null})}<small>${row.same.papers} papers</small>` : "No match"}</td><td><span class="audit-status ${row.status}">${row.status}</span></td></tr>`).join("")}</tbody></table></div>` : '<p class="empty">No external pairwise evidence was found for this paper.</p>'}</section>`;
}
function renderAnalysis() {
  const analysisEntries = domainEntries();
  const names = unique(analysisEntries.flatMap(({source,experiment}) => [...comparisonRows(source, experiment).keys()])).filter(Boolean);
  const eligiblePaperIds = new Set(analysisEntries.map(entry => entry.paper.id));
  const papers = published.filter(paper => eligiblePaperIds.has(paper.id));
  if (!names.includes(analysisModelName)) analysisModelName = names[0] || "";
  if (!eligiblePaperIds.has(analysisPaperId)) analysisPaperId = "";
  content.innerHTML = `<section class="panel analysis-picker">
    <label class="filter">Domain<arena-picker><select data-analysis-domain>${filterOptions("benchmarkDomain", ["Recommendation", "Search"], analysisDomain)}</select></arena-picker></label><div class="panel-heading"><div><h2>Model report</h2><p>Enter a canonical model name to see its direct record across source papers.</p></div></div><div class="analysis-form"><label class="filter">Model<arena-picker><select data-analysis-model>${names.map(name=>`<option value="${esc(name)}" ${name === analysisModelName ? "selected" : ""}>${esc(name)}</option>`).join("")}</select></arena-picker></label><button class="secondary confirm" data-action="analyze-model">Analyze model</button></div></section>
    <div id="model-analysis-result">${modelAnalysisHtml(analysisModelName)}</div>
    <section class="panel analysis-picker paper-audit-picker"><div class="panel-heading"><div><h2>Paper consistency audit</h2><p>Compare every eligible pair in one paper with the direction reported by the rest of the corpus.</p></div></div><div class="analysis-form"><label class="filter">Paper<arena-picker><select data-analysis-paper><option value="">Choose a paper</option>${papers.map(paper=>`<option value="${esc(paper.id)}" ${paper.id === analysisPaperId ? "selected" : ""}>${esc(paper.short)} — ${esc(paper.title)}</option>`).join("")}</select></arena-picker></label><button class="secondary confirm" data-action="analyze-paper">Audit paper</button></div></section>
    <div id="paper-analysis-result">${analysisPaperId ? paperAuditHtml(analysisPaperId) : '<div class="panel empty analysis-prompt">Choose a paper to calculate its agreement with external evidence.</div>'}</div>`;
}
function renderMethodology() {
  content.innerHTML = `<section class="panel prose">
    <h2>From paper tables to rankings</h2>
    <p>A paper is a tournament made up of separate experimental blocks. Pairwise comparisons come from the same block: one source table, task, dataset, preprocessing, evaluation split, candidate set, and metric. The score uses the reported ordering, with equal reported values counting as half a win for each side.</p>
    <h3>Finite benchmark scope</h3>
    <p>Leaderboards are separated into Recommendation and Search. Recommendation contains Top-N, next-item, next-basket, CTR/CVR prediction, and conversational recommendation. Search contains ad-hoc retrieval, re-ranking / learning to rank, generative retrieval, and conversational search. Application variants such as POI, cold-start, cross-domain, passage, product, or entity retrieval are mapped to their underlying task. Other extracted tasks remain discoverable in the paper library and export but are explicitly held out of rankings.</p>
    <h3>Aggregation</h3>
    <p>The prototype first collapses all compatible blocks in one paper into one fractional outcome for each model pair. It then fits a Bayesian Bradley–Terry model with a zero-centered normal prior. The displayed BT rating maps the maximum a posteriori strength estimate to an Elo-like 1200 scale. The Conservative score uses an approximate one-sided 95% lower bound (MAP minus 1.64 standard errors). Standard errors use the full inverse information matrix for up to 180 connected models and diagonal information for larger groups. Models need evidence from at least three papers and three distinct opponents to become Established.</p>
    <h3>Pairwise leaderboard</h3>
    <p>A pairwise page uses only blocks where both selected models were evaluated together. Its headline score first computes each model’s win share inside each source paper and then averages those shares across papers. Thus a paper reporting many datasets, metrics, or cutoffs cannot outweigh another source merely by having a larger table. Raw block wins and every condition remain visible below the leaderboard.</p>
    <h3>Paper consistency audits</h3>
    <p>For every eligible model pair in a selected paper, the audit collapses that paper to one direction and compares it with the majority direction across all other source papers in the same domain. The corpus score is the fraction of externally comparable pairs whose directions agree. The stricter same-dataset score uses only external blocks with a matching canonical dataset. These are literature-agreement measures, not correctness or review scores.</p>
    <h3>Interpretation</h3>
    <p>The general view summarizes reported comparisons in this corpus. Task, preprocessing, temporal split, candidate set, repeated runs, and metric choice all affect comparability and can be filtered independently. Inferred fields are flagged in the evidence view. A version from a source manifest identifies a snapshot and does not verify the original extraction. Exact setup details live with paper evidence. Evidence-only papers are visible in the library but held out of the fit while baseline provenance is checked. Scores use reported point estimates.</p>
    <h3>Model identity</h3>
    <p>The registry links explicit aliases to a canonical model and founding paper. Variants remain distinct. Unresolved labels stay as written and display a pending origin.</p>
    <h3>Reference</h3>
    <p>${sourceLink(kdd.url, kdd.title)} · KDD 2026</p>
  </section>`;
}
function readRankingLink() {
  const params = new URLSearchParams(location.hash.split("?")[1]);
  const domain = params.get("benchmarkDomain");
  if (!["Search", "Recommendation"].includes(domain)) return;
  let subset = entries().filter(({experiment}) => experiment.benchmarkDomain === domain);
  filters.benchmarkDomain = domain;
  for (const field of Object.keys(filters)) {
    if (field === "benchmarkDomain") continue;
    const value = params.get(field);
    const matches = value ? subset.filter(({experiment}) => experiment[field] === value) : [];
    filters[field] = matches.length ? value : "";
    if (matches.length) subset = matches;
  }
  const threshold = Number(params.get("minPapers"));
  minimumPapers = Number.isSafeInteger(threshold) && threshold > 0 ? threshold : 1;
  rankingSort = ["score", "papers", "pairs"].includes(params.get("sort")) ? params.get("sort") : "conservative";
}
function writeRankingLink() {
  if (!window.history?.replaceState) return;
  const params = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  if (minimumPapers > 1) params.set("minPapers", minimumPapers);
  if (rankingSort !== "conservative") params.set("sort", rankingSort);
  history.replaceState(null, "", "#rankings?" + params);
}
function render() {
  const page = location.hash.slice(1).split("?")[0];
  const view = Object.hasOwn(labels, page) ? page : "rankings";
  if (["rankings", "pairs", "analysis", "graph"].includes(view)) {
    selectDomain(new URLSearchParams(location.hash.split("?")[1]).get("benchmarkDomain"));
  }
  if (view === "rankings" && location.hash.startsWith("#rankings?")) readRankingLink();
  document.querySelector("#page-title").textContent = labels[view][0];
  document.querySelector("#page-description").textContent = labels[view][1];
  for (const link of document.querySelectorAll("nav a")) {
    if (link.hash === "#" + view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  content.innerHTML = "";
  ({rankings: renderRankings, graph: renderGraph, analysis: renderAnalysis, pairs: renderPairs, papers: renderPapers, models: renderModels, methodology: renderMethodology})[view]();
}
function openDialog(title, body) {
  dialogBody.innerHTML = `<div class="dialog-heading"><h2 id="dialog-title">${esc(title)}</h2><button class="icon-button" data-action="close" aria-label="Close dialog">×</button></div>${body}`;
  dialog.setAttribute("aria-labelledby", "dialog-title");
  if (!dialog.open) dialog.showModal();
}
const reviewLabels = {extracted: "Extracted", excluded: "Excluded", needs_review: "Needs review"};
function reviewNote(item) {
  return item.reviewDecision ? `<small>${esc(reviewLabels[item.reviewDecision])} · ${esc(item.reviewReason)}</small>` : "";
}
function tableInventoryHtml(paper) {
  if (!paper.tableInventory?.length) return "";
  return `<details class="evidence"><summary>Result tables (${paper.tableInventory.length})</summary><ul>${paper.tableInventory.map(t =>
    `<li>${sourceLink((t.pdfUrl || paper.pdfUrl) + "#page=" + t.page, t.table + " · p. " + t.page)} · ${esc(reviewLabels[t.decision])}${t.reason ? " · " + esc(t.reason) : ""}</li>`
  ).join("")}</ul></details>`;
}
function experimentTable(experiment, currentModel, paper) {
  experiment = experimentDimensions(experiment, paper.id);
  const sorted = [...experiment.results].sort((a, b) => (experiment.direction === "lower" ? 1 : -1) * (a.value - b.value));
  return `<details class="evidence" ${currentModel ? "" : "open"}><summary><strong>${esc(experiment.dataset)} · ${esc(experiment.metric)}</strong><span>${esc(experiment.task)} · ${esc(experiment.evalProtocol)} · ${esc(experiment.protocol)} · ${esc(experiment.table)} · p. ${experiment.page}${experiment.proceedingsPage ? ` · Proceedings PDF p. ${experiment.proceedingsPage} · Printed p. ${experiment.printedPage}` : ""}</span></summary>
  ${paper.terraDraft ? '<p class="terra-source">Terra · Pending source review</p>' : ""}
  ${experiment.terraReportedTask && experiment.terraReportedTask.toLowerCase() !== experiment.task.toLowerCase() ? `<p>Task reported by Terra · ${esc(experiment.terraReportedTask)}</p>` : ""}
  ${experiment.reportedDataset !== experiment.dataset ? `<p>Reported dataset · ${esc(experiment.reportedDataset)}</p>` : ""}
  ${experiment.inferredFields.length ? `<p>Inferred from context · ${esc(experiment.inferredFields.join(", "))}</p>` : ""}
  ${reviewNote(experiment)}
  ${experiment.sourceColumn ? `<p>Source column · ${esc(experiment.sourceColumn)}</p>` : ""}
  ${experiment.trainingCondition ? `<p>Training condition · ${esc(experiment.trainingCondition)}</p>` : ""}
  ${experiment.backbone ? `<p>Backbone · ${esc(experiment.backbone)}</p>` : ""}
  ${experiment.confirmedExperimentOrigin ? `<p>Original experiment · ${sourceLink(experiment.confirmedExperimentOrigin, experiment.confirmedExperimentOrigin)}</p>` : ""}
  ${experiment.language ? `<p>Query language · ${esc(experiment.language)}</p>` : ""}
  <p class="evidence-setup"><strong>Preprocessing:</strong> ${esc(experiment.preprocessing)}</p>
  ${experiment.setup ? `<p class="evidence-setup">${esc(experiment.setup)}</p>` : ""}
  <p class="evidence-setup">${sourceLink(sourceTableUrl(paper, experiment), `View ${experiment.table} in public PDF ↗`)}</p>
  <div class="scroll"><table><thead><tr><th>Table label</th><th>Canonical model</th><th>Reported value</th></tr></thead><tbody>${sorted.map(row => `<tr ${modelName(row) === currentModel ? 'class="highlight"' : ""}><td>${esc(row.label)}${row.sourceAddress ? `<small>Source cell · ${esc(row.sourceAddress)}</small>` : ""}${row.sourceRow ? `<small>Source row · ${esc(row.sourceRow)}</small>` : ""}${row.sourceColumn ? `<small>Source column · ${esc(row.sourceColumn)}</small>` : ""}${reviewNote(row)}${row.confirmedExperimentOrigin ? sourceLink(row.confirmedExperimentOrigin, "Original experiment") : ""}</td><td>${(!paper.agentExtraction || Object.hasOwn(row, "model")) && esc(modelName(row)) || "Unresolved"}${modelName(row) && !comparisonRows(paper, experiment).has(modelName(row)) ? " · evidence only" : ""}</td><td>${linkedScore(experiment, row)}</td></tr>`).join("")}</tbody></table></div></details>`;
}
async function showPaper(id) {
  await loadPaperDetails();
  const paper = published.find(item => item.id === id);
  if (!paper) return;
  const sources = paperSources(paper);
  openDialog(paper.short, `<p class="dialog-meta">${esc(paper.venue)} ${paper.year}${paper.track ? " · " + esc(paper.track) : ""} · ${sourceLink(sources.landingUrl, "Public landing page")} · ${sourceLink(sources.pdfUrl, "Public PDF")}</p><p><strong>${esc(paper.title)}</strong></p><p>${esc(paper.note)}</p>
    ${paper.sourceVersion ? `<p>PDF version · ${esc(paper.sourceVersion)} (${esc(paper.sourceVersionBasis)})</p>` : ""}
    ${paper.pdfSha256 ? `<p>Reviewed PDF SHA-256 · <code>${esc(paper.pdfSha256)}</code></p>` : ""}
    ${tableInventoryHtml(paper)}
    ${paper.experiments.map(experiment => experimentTable(experiment, "", paper)).join("")}`);
}
async function showModel(name) {
  await loadPaperDetails();
  const item = catalogByName.get(name);
  const appearances = modelAppearances(name);
  const opponents = commonOpponents(name);
  openDialog(name, `<p class="dialog-meta">${modelProvenance(name)}</p>
  ${item?.aliasNotes?.length ? `<p>Names in context: ${item.aliasNotes.map(esc).join(" · ")}</p>` : ""}
  ${item?.aliases.length ? `<p>Registered aliases: ${item.aliases.map(esc).join(", ")}</p>` : ""}
  ${opponents.length ? `<h3>Pairwise leaderboards</h3><p class="opponent-list">${opponents.map(([opponent, count]) => `<button class="secondary" data-pair-left="${esc(name)}" data-pair-right="${esc(opponent)}">vs ${esc(opponent)} <small>${count} blocks</small></button>`).join("")}</p>` : ""}
  <h3>Benchmark appearances</h3>${appearances.map(paper => `<section class="model-section"><button class="text-button model-name" data-paper="${esc(paper.id)}">${esc(paper.short)} · ${paper.year}</button>
    ${paper.experiments.filter(experiment => experiment.results.some(row => modelName(row) === name)).map(experiment => experimentTable(experiment, name, paper)).join("")}</section>`).join("")}`);
}
function download(fileName, data) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type: "application/json"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
document.addEventListener("change", event => {
  if (event.target.matches("[data-pair-select]")) {
    content.querySelector("#pair-feedback").hidden = true;
    return;
  }
  if (event.target.matches("[data-analysis-domain]")) {
    selectDomain(event.target.value);
    modelAnalysisMemo.clear();
    paperAuditMemo.clear();
    renderAnalysis();
    return;
  }
  const numberKey = event.target.dataset.thresholdNumber;
  if (numberKey) {
    const slider = event.target.closest(".paper-threshold").querySelector('[type="range"]');
    if (!event.target.value || !event.target.validity.valid) { event.target.value = slider.value; return; }
    slider.value = event.target.value;
    slider.dispatchEvent(new Event("change", {bubbles: true}));
    content.querySelector(`[data-threshold-number="${numberKey}"]`)?.focus();
    return;
  }
  const graphControl = event.target.dataset.graphControl;
  if (graphControl) {
    if (graphControl === "mode") graphMode = event.target.value;
    if (graphControl === "domain") selectDomain(event.target.value);
    if (graphControl === "limit") graphNodeLimit = Number(event.target.value);
    if (graphControl === "papers") graphMinimumPapers = Number(event.target.value);
    graphFocus = "";
    renderGraph();
    if (event.target.tagName === "SELECT") content.querySelector(`[data-graph-control="${graphControl}"]`)?.closest("arena-picker")?.querySelector("input")?.focus();
    return;
  }
  if (event.target.matches("[data-min-papers]")) {
    minimumPapers = Number(event.target.value);
    renderRankings();
    writeRankingLink();
    content.querySelector("[data-min-papers]")?.focus();
    return;
  }
  const key = event.target.dataset.filter;
  if (!key) return;
  if (key === "benchmarkDomain") Object.assign(filters, {
    task: "", dataset: "", preprocessing: "", evalProtocol: "", protocol: "", metric: "", population: "",
  });
  filters[key] = event.target.value;
  renderRankings();
  writeRankingLink();
  content.querySelector(`[data-filter="${key}"]`)?.closest("arena-picker")?.querySelector("input")?.focus();
});
document.addEventListener("input", event => {
  if (event.target.dataset.graphControl === "papers") {
    content.querySelector('[data-threshold-number="graph"]').value = event.target.value;
  }
  if (event.target.matches("[data-min-papers]")) {
    content.querySelector('[data-threshold-number="rank"]').value = event.target.value;
  }
  if (event.target.id === "model-search") renderModels(event.target.value);
});
document.addEventListener("click", event => {
  const tab = event.target.closest("[data-ranking-domain]");
  if (tab) {
    if (tab.dataset.rankingDomain === filters.benchmarkDomain) return;
    selectDomain(tab.dataset.rankingDomain);
    writeRankingLink();
    renderRankings();
    content.querySelector('[data-ranking-domain][aria-pressed=true]')?.focus({preventScroll:true});
    return;
  }
  const graphNode = event.target.closest("[data-graph-model]");
  if (graphNode) { graphFocus = graphNode.dataset.graphModel; renderGraph(); return; }
  const graphEdge = event.target.closest("[data-graph-left]");
  if (graphEdge) {
    const scope = {benchmarkDomain: location.hash.startsWith("#graph") ? graphDomain : analysisDomain};
    location.hash = pairUrl(graphEdge.dataset.graphLeft, graphEdge.dataset.graphRight, scope).slice(1);
    return;
  }
  const button = event.target.closest("button");
  if (!button) return;
  if (button.dataset.rankingSort) {
    rankingSort = button.dataset.rankingSort;
    renderRankings();
    writeRankingLink();
    content.querySelector(`[data-ranking-sort="${rankingSort}"]`).focus();
    return;
  }
  const {model, paper, action, pairLeft, pairRight} = button.dataset;
  if (model) showModel(model);
  if (paper) showPaper(paper);
  if (pairLeft && pairRight) { dialog.close(); location.hash = pairUrl(pairLeft, pairRight).slice(1); }
  if (action === "close") dialog.close();
  if (action === "clear-graph-focus") { graphFocus = ""; renderGraph(); }
  if (action === "analyze-model") {
    const found = content.querySelector("[data-analysis-model]").value;
    if (found) { analysisModelName = found; renderAnalysis(); }
    else content.querySelector("#model-analysis-result").innerHTML = '<div class="panel empty">No canonical model with that name was found.</div>';
  }
  if (action === "analyze-paper") {
    const id = content.querySelector("[data-analysis-paper]").value;
    const found = published.find(paper => paper.id === id);
    if (found) {
      const workId = publicationWorkAliases[found.id] || found.id;
      const evidence = entries().find(({paper}) => (publicationWorkAliases[paper.id] || paper.id) === workId);
      analysisPaperId = evidence?.paper.id || found.id;
      renderAnalysis();
    }
    else content.querySelector("#paper-analysis-result").innerHTML = '<div class="panel empty">No paper matching that title or identifier was found.</div>';
  }
  if (action === "reset") {
    Object.assign(filters, {benchmarkDomain: filters.benchmarkDomain, task: "", dataset: "", preprocessing: "", evalProtocol: "", protocol: "", metric: "", population: ""});
    rankingSort = "conservative";
    minimumPapers = 1;
    renderRankings();
    writeRankingLink();
    content.querySelector('[data-action="reset"]').focus();
  }
  if (action === "export") loadPaperDetails().then(() => download("recsearch-arena-corpus.json", {papers: published.map(paper => ({...paper, ...paperSources(paper), experiments: paper.experiments.map(experiment => ({...experimentDimensions(experiment, paper.id), sourceTableUrl: sourceTableUrl(paper, experiment)}))})), models: catalog}));
  if (action === "clear-pair-filters" && activePair) {
    const {left, right, scope} = activePair;
    location.hash = pairUrl(left, right, {benchmarkDomain: scope.benchmarkDomain});
  }
  if (action === "open-pair") {
    const left = content.querySelector('[data-pair-select="left"]').value;
    const rightInput = content.querySelector('[data-pair-select="right"]');
    const right = rightInput.value;
    if (left === right) {
      const feedback = content.querySelector("#pair-feedback");
      feedback.hidden = false;
      feedback.textContent = "Choose two different models to compare.";
      rightInput.closest("arena-picker").querySelector("input").focus();
      return;
    }
    const scope = Object.fromEntries([...content.querySelectorAll("[data-pair-filter]")].map(select => [select.dataset.pairFilter, select.value]));
    if (content.querySelector(".recall-ranges[open]")) scope.ranges = "1";
    location.hash = pairUrl(left, right, scope).slice(1);
  }
  if ((action === "export-pair" || action === "export-recall") && activePair) {
    const ranges = action === "export-recall";
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([ranges ? recallCsv(activePair) : pairCsv(activePair)], {type: "text/csv"}));
    link.download = `${activePair.left}-vs-${activePair.right}${ranges ? "-ranks" : ""}.csv`.replaceAll(/[^a-z0-9.-]+/gi, "-"); link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
  if (action === "copy-latex" && activePair) copyText(pairLatex(activePair)).then(() => { button.textContent = "LaTeX copied"; });
  if (action === "copy-pair-link" && activePair) copyText(pairShareUrl()).then(() => { button.textContent = "Link copied"; });
});
function loadTerraAsset(file) {
  return new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = file + "?v=20261217a";
    script.onload = resolve;
    script.onerror = reject;
    document.head.append(script);
  });
}

function startArena() {
  window.addEventListener("hashchange", render);
  render();
}

if (document.documentElement?.hasAttribute("data-terra-default")) {
  const status = document.querySelector("#corpus-status");
  Promise.all([
    loadTerraAsset("terra-evidence.js"),
    loadTerraAsset("terra-ranking-cache.js").catch(() => undefined),
  ]).then(() => {
    includeTerraEvidence(globalThis.terraEvidence);
    status.textContent = "Published + Terra";
  }).catch(() => {
    status.textContent = "Published corpus · Terra unavailable";
  }).finally(() => {
    status.hidden = false;
    startArena();
  });
} else {
  startArena();
}
