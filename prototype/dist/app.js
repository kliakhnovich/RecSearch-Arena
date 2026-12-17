const content = document.querySelector("#content");
const dialog = document.querySelector("#dialog");
const dialogBody = document.querySelector("#dialog-body");
const filters = {benchmarkDomain: "Recommendation", task: "", dataset: "", preprocessing: "", evalProtocol: "", protocol: "", metric: "", population: ""};
let rankingSort = "conservative";
let minimumPapers = 1;
let rankingGroups = [], rankingQuery = "", rankingPage = 0;
const comparisonSelection = new Set();
const graphModes = {contradictions: "Contradictions", consensus: "Strong consensus", all: "All evidence"};
const graphLimits = [20, 30, 50];
const maxSharedPapers = 20;
const defaultGraph = {domain: "Recommendation", mode: "contradictions", limit: 50, minPapers: 3};
let graphDomain = defaultGraph.domain;
let graphNodeLimit = defaultGraph.limit;
let graphMinimumPapers = defaultGraph.minPapers;
let graphMode = defaultGraph.mode;
let graphFocus = "";
let analysisDomain = "Recommendation";
let analysisModelName = "SASRec";
let analysisPaperId = "";
let analysisSection = "";
const auditTable = {query: "", assessment: "", page: 0};
const auditAssessments = {agrees: "Agrees", contradicts: "Contradicts", insufficient: "Inconclusive"};
const auditPageSize = 40;
const modelAnalysisMemo = new Map();
const paperAuditMemo = new Map();
const rankingMemo = new Map();
let normalizedEntryCache = null;
let appearanceIndex = null;
let dialogRequest = 0, modelCard = null, returnToModel = null;
let graphCachePromise = null;
const catalogByName = new Map(catalog.map(item => [item.name, item]));
for (const item of catalog) {
  const name = canonicalModel(item.name);
  if (!catalogByName.has(name)) catalogByName.set(name, item);
}
const rankingPageSize = 100;
const INITIAL_EVIDENCE_ROWS = 80;
const labels = {
  rankings: ["Model rankings", "Choose a task, dataset or metric. Select two models to see where they were tested together."],
  graph: ["Comparison graph", "Explore which models beat each other in direct published comparisons."],
  analysis: ["Evidence analysis", "Inspect a model's record or audit a paper against the rest of the literature."],
  pairs: ["Compare two models", "See which model wins more often, how the answer changes across papers and where each score comes from."],
  papers: ["Paper library", "Find processed papers, source versions, and available work."],
  models: ["Model registry", "Find original papers, aliases, and every indexed benchmark appearance."],
  methodology: ["Methodology", "How RecSearch Arena turns benchmark tables into comparable evidence."],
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
    const unavailable = () => {
      script.remove();
      reject(new Error("Could not load graph cache"));
    };
    script.onload = () => window.precomputedGraphCache ? resolve(window.precomputedGraphCache) : unavailable();
    script.onerror = unavailable;
    document.head.append(script);
  }).catch(error => {
    graphCachePromise = null;
    throw error;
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
  const selected = filters[key];
  if (selected && !values.some(option => option.value === selected)) values = [{value: selected, count: 0}, ...values];
  if (!values.length) return "";
  return `<label class="filter">${title}<arena-picker><select data-filter="${key}">
    <option value="">${placeholder}</option>${filterOptions(key, values, selected)}</select></arena-picker></label>`;
}
const domainExamples = {Recommendation: ["LightGCN", "SASRec"], Search: ["BM25", "Contriever"]};

function selectDomain(domain) {
  if (!Object.hasOwn(domainExamples, domain)) return;
  if (filters.benchmarkDomain !== domain) {
    for (const key of Object.keys(filters)) filters[key] = key === "benchmarkDomain" ? domain : "";
    minimumPapers = 1;
    rankingSort = "conservative";
    rankingPage = 0;
  }
  if (graphDomain !== domain) {
    graphDomain = domain;
    graphFocus = "";
  }
  if (analysisDomain !== domain) {
    analysisDomain = domain;
    analysisModelName = domain === "Search" ? "BM25" : "SASRec";
    analysisPaperId = "";
    analysisSection = "";
    resetAuditTable();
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
    ${mode && !["flagged", "unflagged"].includes(mode) ? filterOptions("population", [{value: mode, count: 0}], mode) : ""}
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

// A paper reporting many metrics should only increase the shared-paper count once.
function sharedPapers(name, scope, evidence = entries()) {
  const counts = new Map();
  for (const {paper, source, experiment} of evidence) {
    if (!matchesRankingScope(experiment, scope)) continue;
    const models = comparisonRows(source, experiment);
    if (!models.has(name)) continue;
    for (const other of models.keys()) {
      if (other === name) continue;
      if (!counts.has(other)) counts.set(other, new Set());
      counts.get(other).add(paper.id);
    }
  }
  return counts;
}

function comparisonTray() {
  const [left, right] = comparisonSelection;
  if (!left) return "";
  const counts = sharedPapers(left, filters);
  const choices = [...comparisonSelection].map(model =>
    `<button type="button" class="selected-model" data-remove-model="${esc(model)}" aria-label="Remove ${esc(model)}">${esc(model)} <span aria-hidden="true">×</span></button>`).join("");
  if (right) {
    const n = counts.get(right)?.size || 0;
    return `<div class="compare-tray">${choices}
      <span>${n ? `${n} shared paper${n === 1 ? "" : "s"}` : "No shared papers with these filters"}</span>
      <a class="secondary confirm" href="${esc(pairUrl(left, right, filters))}">Compare models →</a></div>`;
  }
  const options = rankingGroups.flat().filter(row => counts.has(row.name))
    .map(row => ({value: row.name, count: counts.get(row.name).size}))
    .sort((a,b) => b.count - a.count || a.value.localeCompare(b.value));
  return `<div class="compare-tray">${choices}
    ${options.length ? `<label class="filter">Tested together · shared papers
      <arena-picker><select data-compare-opponent aria-label="Choose a model tested with ${esc(left)}">
      <option value="">Choose a second model</option>${filterOptions("model", options, "")}
      </select></arena-picker></label>` : "No direct opponents in this ranking. Try lowering the minimum paper count."}
  </div>`;
}

function updateComparisonSelection() {
  for (const box of content.querySelectorAll("[data-compare-model]")) {
    box.checked = comparisonSelection.has(box.dataset.compareModel);
    box.disabled = comparisonSelection.size === 2 && !box.checked;
  }
  content.querySelector("#ranking-comparison").innerHTML = comparisonTray();
}

function rankingRows() {
  const names = rankingQuery.trim() ? new Set(findModels(rankingQuery)) : null;
  const matching = [];
  rankingGroups.forEach((group, component) => group.forEach((row, rank) => {
    if (!names || names.has(row.name)) matching.push({row, rank: rank + 1, component});
  }));
  if (!matching.length) {
    rankingPage = 0;
    return '<p class="empty" role="status">No models match this search in the current ranking.</p>';
  }
  const pages = Math.ceil(matching.length / rankingPageSize);
  rankingPage = Math.max(0, Math.min(rankingPage, pages - 1));
  const start = rankingPage * rankingPageSize;
  const shown = matching.slice(start, start + rankingPageSize);
  const groups = new Map();
  for (const result of shown) {
    if (!groups.has(result.component)) groups.set(result.component, []);
    groups.get(result.component).push(result);
  }
  const range = shown.length === 1 ? start + 1 : `${start + 1}–${start + shown.length}`;
  const count = `${range} of ${matching.length.toLocaleString("en")} ${matching.length === 1 ? "model" : "models"}`;
  const controls = `<div class="coverage-pages"><span role="status">${count}</span>
    ${pages > 1 ? `<button type="button" class="secondary" data-ranking-page="-1" ${start === 0 ? "disabled" : ""}>Previous models</button>
    <button type="button" class="secondary" data-ranking-page="1" ${rankingPage + 1 === pages ? "disabled" : ""}>Next models</button>` : ""}</div>`;
  return controls + [...groups].map(([component, entries]) => `<div class="scroll">
    ${rankingGroups.length > 1 ? `<p class="component">Connected group ${component + 1} · Ratings are local to this group</p>` : ""}
    <table><thead><tr><th scope="col">Rank</th><th scope="col">Model</th><th scope="col">${sortHeader("conservative", "Conservative")}</th><th scope="col">${sortHeader("score", "BT rating")}</th><th scope="col">${sortHeader("pairs", "Pairs")}</th><th scope="col">${sortHeader("papers", "Papers")}</th></tr></thead>
    <tbody>${entries.map(({row, rank}) => `<tr><td class="rank-choice"><input type="checkbox" data-compare-model="${esc(row.name)}" aria-label="Compare ${esc(row.name)}" ${comparisonSelection.has(row.name) ? "checked" : comparisonSelection.size === 2 ? "disabled" : ""}><span class="rank ${rank <= 3 ? "top-rank" : ""}">${rank}</span></td>
          <td><button class="text-button model-name" data-model="${esc(row.name)}">${esc(row.name)}</button><small>${modelProvenance(row.name, true)} · <span class="status ${row.status === "Provisional" ? "provisional" : ""}">${row.status}</span> · ${row.opponents.size} opponents</small></td>
          <td><strong>${row.conservative.toFixed(0)}</strong><small>Approx. 95% lower bound</small></td>
          <td><div class="score"><strong>${row.rating.toFixed(0)}</strong><span aria-hidden="true"><i style="width:${(100 / (1 + Math.exp(-row.theta))).toFixed(1)}%"></i></span></div><small>±${(1.64 * (400 / Math.log(10)) * row.se).toFixed(0)}</small></td><td>${row.matches}</td><td>${row.papers.size}</td></tr>`).join("")}</tbody></table>
  </div>`).join("");
}

function updateRankingRows() {
  content.querySelector("#ranking-results").innerHTML = rankingRows();
  writeRankingLink();
}

function matchesRankingScope(experiment, scope) {
  return Object.entries(scope).every(([key, value]) => !value || experiment[key] === value);
}

function renderRankings() {
  const all = entries();
  const selected = all.filter(({experiment}) => matchesRankingScope(experiment, filters));
  const cache = activeRankingCache();
  const matches = cache ? null : buildMatches(selected);
  const components = cachedRankings(matches, cache);
  const maximumPapers = Math.max(1, ...components.flat().map(row => row.papers.size));
  rankingGroups = components
    .map(group => group.filter(row => row.papers.size >= minimumPapers))
    .filter(group => group.length)
    .map(sortedRanking);
  if (!rankingGroups.length) rankingPage = 0;
  for (const name of comparisonSelection) {
    if (!rankingGroups.some(group => group.some(row => row.name === name))) comparisonSelection.delete(name);
  }
  const extraFilters = ["preprocessing", "evalProtocol", "protocol", "population"].filter(key => filters[key]).length;
  const expanded = extraFilters || minimumPapers > 1 || content.querySelector?.(".rank-advanced[open]");
  const papers = [...new Set(selected.map(entry => entry.paper))];
  const datasets = unique(selected.map(entry => entry.experiment.dataset));
  const totalModels = rankingGroups.reduce((count, group) => count + group.length, 0);
  const matchCount = cache ? cache.matchCounts[filters.benchmarkDomain] : matches.length;
  content.innerHTML = `
    ${domainFilter(all)}
    <div class="stats">${stat("Models in view", totalModels)}${stat("Source papers", papers.length)}${stat("Datasets", datasets.length)}${stat("Pairs across papers", matchCount.toLocaleString("en"))}</div>
    <div class="filters ranking-filters">
      ${selectFilter("task", "Task", facetOptions(all, "task"), "All tasks")}
      ${selectFilter("dataset", "Dataset", facetOptions(all, "dataset"), "All datasets")}
      ${selectFilter("metric", "Metric", facetOptions(all, "metric"), "All metrics")}
      <details class="rank-advanced" ${expanded ? "open" : ""}>
        <summary>Protocol and minimum papers${extraFilters || minimumPapers > 1 ? ` (${extraFilters + Number(minimumPapers > 1)} active)` : ""}</summary>
        <div class="advanced-fields">
          ${selectFilter("protocol", "Candidate set", facetOptions(all, "protocol"), "All candidate sets")}
          ${selectFilter("evalProtocol", "Evaluation split", facetOptions(all, "evalProtocol"), "All evaluation splits")}
          ${selectFilter("preprocessing", "Preprocessing", facetOptions(all, "preprocessing"), "All preprocessing")}
          ${populationFilter(filters.population)}
          ${thresholdControl("Minimum source papers", "rank", minimumPapers, Math.max(minimumPapers, maximumPapers))}
        </div>
      </details>
      <button class="text-button reset" data-action="reset">Reset filters</button>
    </div>
    ${filters.population ? '<p class="pair-note">Flagged blocks evaluate methods on different users or queries. Unflagged blocks may still have population differences.</p>' : ""}
    <div class="dashboard">
      <section class="panel ranking-panel">
        <div class="panel-heading">
          <div><h2>Leaderboard</h2><p>${esc(filters.benchmarkDomain)} · ${esc(filters.task || "All tasks")} · ${esc(filters.dataset || "All datasets")} · ${esc(filters.metric || "All metrics")}</p></div>
          <div class="panel-actions"><span class="tag accent">Bradley–Terry</span><button class="secondary" data-action="copy-ranking-link">Copy link</button></div>
        </div>
        ${!matchCount ? '<div class="empty" role="status">No comparisons match these filters. Change a filter or use Reset.</div>' : !rankingGroups.length ? `<div class="empty"><p role="status">No model in this view has at least ${minimumPapers.toLocaleString("en")} source papers.</p>
          <button class="secondary" data-ranking-minimum="${maximumPapers}">Lower minimum to ${maximumPapers.toLocaleString("en")}</button></div>` :
          `<label class="filter ranking-model-search">Search ranked models
            <input id="ranking-model-search" type="search" placeholder="Model name or alias" value="${esc(rankingQuery)}" aria-controls="ranking-results">
          </label><p class="rank-tip">Check two models to compare them with these filters. Click a name for its papers.</p>
          <div id="ranking-results">${rankingRows()}</div>
          <div id="ranking-comparison" aria-live="polite">${comparisonTray()}</div>`}
      </section>
      <aside class="right">
        <section class="panel source-panel"><div class="panel-heading"><div><h2>Evidence in this view</h2><p>Open a paper to inspect its tables.</p></div></div>
        ${papers.length ? papers.slice(0, INITIAL_EVIDENCE_ROWS).map(paper => `<button class="source-row" data-paper="${esc(paper.id)}">
          <span class="paper-icon" aria-hidden="true">▤</span><span><strong>${esc(paper.short)}</strong><small>${esc(paper.venue)} ${paper.year} · ${selected.filter(entry => entry.paper === paper).length} experiment blocks</small></span><span class="source-chevron" aria-hidden="true">›</span></button>`).join("") : '<p class="empty">No source papers in this slice.</p>'}
          ${papers.length > INITIAL_EVIDENCE_ROWS ? `<p class="empty">Showing ${INITIAL_EVIDENCE_ROWS} of ${papers.length} papers.</p>` : ""}<a class="browse" href="#papers">Browse paper library</a>
        </section>
        <section class="context"><h3>Reading the ranking</h3><p>A method can rank highly through shared opponents. Select two models to see whether they have ever been tested together. By default, we sort by a conservative score that discounts uncertain ratings.</p><a href="#methodology">How scores are computed</a></section>
      </aside>
    </div>`;
  if (location.hash.startsWith("#rankings?")) writeRankingLink();
}
const modelPageSize = 50;
let modelSearchIndex, modelSearchQuery = "", modelSearchPage = 0;

function searchableModels() {
  if (!modelSearchIndex) {
    const names = new Set();
    for (const {source, experiment} of entries()) {
      for (const name of comparisonRows(source, experiment).keys()) names.add(name);
    }
    modelSearchIndex = [...names].sort().map(name => {
      const labels = [name, ...filterAliases("model", name)].map(label => label.normalize("NFKC").toLowerCase());
      return {name, labels, normalized: labels.map(normalizeLabel)};
    });
  }
  return modelSearchIndex;
}

function findModels(query) {
  const text = query.normalize("NFKC").trim().toLowerCase();
  const normalized = normalizeLabel(text);
  const items = searchableModels();
  if (!text) return items.map(item => item.name);
  const exact = [], aliases = [], related = [];
  for (const item of items) {
    if (item.labels[0] === text) exact.push(item.name);
    else if (item.labels.includes(text)) aliases.push(item.name);
    else if (normalized ? item.normalized.some(label => label.includes(normalized)) :
      item.labels.some(label => label.includes(text))) related.push(item.name);
  }
  return [...exact, ...aliases, ...related];
}

function readModelsLink() {
  const search = location.hash.split("?")[1];
  if (search === undefined) return;
  const params = new URLSearchParams(search);
  modelSearchQuery = params.get("q") || "";
  const page = Number(params.get("page"));
  modelSearchPage = Number.isSafeInteger(page) && page > 1 ? page - 1 : 0;
}

function renderModelResults() {
  const found = findModels(modelSearchQuery);
  const pages = Math.max(1, Math.ceil(found.length / modelPageSize));
  modelSearchPage = Math.max(0, Math.min(modelSearchPage, pages - 1));
  const models = found.slice(modelSearchPage * modelPageSize, (modelSearchPage + 1) * modelPageSize);
  if (window.history?.replaceState && location.hash.split("?")[0] === "#models") {
    const params = new URLSearchParams();
    if (modelSearchQuery) params.set("q", modelSearchQuery);
    if (modelSearchPage > 0) params.set("page", String(modelSearchPage + 1));
    const hash = params.size ? "#models?" + params : "#models";
    if (location.hash !== hash) window.history.replaceState(null, "", hash);
  }
  content.querySelector("#model-count").textContent = `${found.length.toLocaleString()} matching ${found.length === 1 ? "model" : "models"}`;
  content.querySelector("#model-results").innerHTML =
    (pages > 1 ? `<div class="coverage-pages"><span>Page ${modelSearchPage + 1} of ${pages}</span>
      <button class="secondary" data-model-page="-1" ${modelSearchPage === 0 ? "disabled" : ""}>Previous</button>
      <button class="secondary" data-model-page="1" ${modelSearchPage + 1 >= pages ? "disabled" : ""}>Next</button></div>` : "") +
    modelRows(models);
}

function renderModels() {
  readModelsLink();
  content.innerHTML = `<section class="panel library"><div class="panel-heading"><div><h2>Canonical models</h2>
    <p id="model-count" role="status"></p></div><label class="search"><span class="sr-only">Search models</span>
    <input id="model-search" type="search" placeholder="Search models" value="${esc(modelSearchQuery)}"></label></div><div id="model-results"></div></section>`;
  renderModelResults();
}
function paperWorkId(id) {
  return Object.hasOwn(publicationWorkAliases, id) ? publicationWorkAliases[id] : id;
}

function pairUrl(left, right, scope = {}) {
  const query = new URLSearchParams({left, right});
  for (const [key, value] of Object.entries(scope)) if (value) query.set(key, value);
  return `#pairs?${query}`;
}
function applyPairLink(hash) {
  if (hash === location.hash) return;
  window.addEventListener("hashchange", () => {
    content.querySelector('[data-action="open-pair"]')?.focus({preventScroll:true});
  }, {once:true});
  location.hash = hash;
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

function pairSelect(name, value) {
  return `<label class="filter">${name}<arena-picker><select data-pair-select="${name.toLowerCase()}">${filterOptions("model", value ? [value] : [], value)}</select></arena-picker></label>`;
}
function supplyPickerChoices(selector, choices) {
  for (const select of content.querySelectorAll(selector)) select.parentElement.setChoices(choices);
}
const candidateGroups = new Map([
  ["Full catalog (all variants)", "full catalog"],
  ["Sampled candidates (all variants)", "sampled candidates"],
]);
function pairCandidateMatches(label, requested) {
  const prefix = candidateGroups.get(requested);
  return prefix ? (label || "").toLowerCase().startsWith(prefix) : label === requested;
}
function pairFacetValue(experiment, key) {
  return key === "setting" ? panelSetting(experiment) : experiment[key];
}
function matchesPairScope(experiment, scope, omitted = "") {
  return Object.entries(scope).every(([key, value]) => {
    if (key === omitted || !value) return true;
    const label = pairFacetValue(experiment, key);
    return key === "protocol" ? pairCandidateMatches(label, value) : label === value;
  });
}
function pairFacetOptions(rows, scope, key) {
  const papersByValue = new Map();
  for (const {paper, experiment} of rows) {
    if (!matchesPairScope(experiment, scope, key)) continue;
    const value = pairFacetValue(experiment, key);
    if (!value) continue;
    const values = key === "protocol" ?
      [value, ...[...candidateGroups.keys()].filter(group => pairCandidateMatches(value, group))] : [value];
    for (const label of values) {
      if (!papersByValue.has(label)) papersByValue.set(label, new Set());
      papersByValue.get(label).add(paper.id);
    }
  }
  return [...papersByValue].map(([value, papers]) => ({value, count: papers.size}))
    .sort((a, b) => b.count - a.count || a.value.localeCompare(b.value));
}
function pairFilterSelect(key, title, value, options, placeholder) {
  if (value && !options.some(option => option.value === value)) options = [{value, count: 0}, ...options];
  return `<label class="filter">${title}<arena-picker><select data-pair-filter="${key}"><option value="">${placeholder}</option>${filterOptions(key, options, value)}</select></arena-picker></label>`;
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

// Keep one vote per paper separate from the average within-paper win share.
function pairOverview(left, right, summary, baseline) {
  if (!summary.length) return "";
  const counts = [[0, 0, 0], [0, 0, 0]];
  for (const {blocks, leftCount, rightCount} of summary) {
    counts[0][0] += leftCount;
    counts[0][1] += blocks - leftCount - rightCount;
    counts[0][2] += rightCount;
    counts[1][1 - Math.sign(leftCount - rightCount)]++;
  }
  const [blocks, papers, weighted] = baseline;
  const model = sign => esc(sign > 0 ? left : right);
  let headline;
  if (summary.length === 1) {
    headline = blocks ? `${model(blocks)} leads in the only matching paper.` :
      "The only paper gives neither model more wins.";
  } else if (blocks === papers) {
    headline = papers ? `${model(papers)} leads by both counts.` : "Both counts are tied.";
  } else {
    const raw = blocks ? `${model(blocks)} wins more blocks` : "The block count is tied";
    const votes = papers ? `${model(papers)} wins more papers` : "the paper vote is tied";
    headline = `${raw}, but ${votes}.`;
  }
  const weightedNote = weighted === papers ? "" : weighted
    ? ` Averaging each paper’s win share puts ${model(weighted)} ahead.`
    : " Averaging each paper’s win share gives a tie.";
  return `<section class="pair-overview" aria-label="Two ways to count wins">
    <h3>${headline}</h3>
    <table><thead><tr><th scope="col">Count by</th><th scope="col" class="bars"></th>
      <th scope="col">${esc(left)}</th><th scope="col">Ties</th><th scope="col">${esc(right)}</th></tr></thead>
      <tbody>${counts.map((row, i) => `<tr><th scope="row">${i ? "Papers" : "Blocks"}</th>
        <td class="bars"><div aria-hidden="true">${row.map(n => `<i style="flex:${n}"></i>`).join("")}</div></td>
        ${row.map(n => `<td>${n}</td>`).join("")}</tr>`).join("")}</tbody>
    </table>
    <p>A block compares both models on one metric under the same recorded conditions. A paper votes for whichever model wins more of its blocks. Equal wins count as a tie.${weightedNote}</p>
  </section>`;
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
  const scope = {...activePair.scope, evidence: activePair.evidenceQuery};
  if (activePair.evidencePage > 0) scope.evidencePage = activePair.evidencePage + 1;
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
  const names = searchableModels().map(item => item.name);
  const query = new URLSearchParams(location.hash.split("?")[1] ?? "");
  const [first, second] = domainExamples[filters.benchmarkDomain];
  // Links from another corpus edition can name methods that are absent here.
  // Do not substitute an unrelated pair and display its scores as the answer.
  const requested = ["left", "right"].map(key => query.get(key) || "");
  const missing = requested.filter(name => name && !names.includes(canonicalModel(name)));
  if (missing.length || names.length < 2 || (requested.every(Boolean) &&
      canonicalModel(requested[0]) === canonicalModel(requested[1]))) {
    activePair = null;
    const reason = missing.length ? `This edition has no results for ${missing.map(esc).join(", ")}.` :
      names.length < 2 ? "This edition has fewer than two eligible models." : "These names refer to the same model.";
    content.innerHTML = `<section class="panel empty" role="status"><h2>Comparison unavailable</h2>
      <p>${reason} <a href="#rankings">Choose two models in Rankings</a></p></section>`;
    return;
  }
  let left = canonicalModel(query.get("left") || "") || (names.includes(first) ? first : names[0]);
  let right = canonicalModel(query.get("right") || "") || (names.includes(second) ? second : names.find(name => name !== left));
  if (!names.includes(left)) left = names[0];
  if (!names.includes(right) || right === left) right = names.find(name => name !== left);
  const allRows = pairEvidence(left, right);
  const excludeQuery = (query.get("excludeWork") || "").trim();
  const excludeWork = paperWorkId(excludeQuery && (paperIdentifier(excludeQuery) || excludeQuery));
  const sources = excludeWork ? allRows.filter(row => paperWorkId(row.paper.id) !== excludeWork) : allRows;
  const scope = Object.fromEntries(["benchmarkDomain", "task", "dataset", "preprocessing", "evalProtocol", "protocol", "metric"]
    .map(key => [key, query.get(key) || ""]));
  scope.dataset = canonicalDataset(scope.dataset);
  for (const key of ["evalProtocol", "protocol", "metric"]) scope[key] = canonicalDimensionValue(key, scope[key]);
  const domains = unique(allRows.map(row => row.experiment.benchmarkDomain));
  // An explicit link must never silently show evidence from a different domain.
  scope.benchmarkDomain = Object.hasOwn(domainExamples, scope.benchmarkDomain)
    ? scope.benchmarkDomain : pairDomain(domains, filters.benchmarkDomain) || filters.benchmarkDomain;
  selectDomain(scope.benchmarkDomain);
  const setting = query.get("setting") || "";
  const facetScope = {...scope, setting};
  const repeated = repeatedPanels(sources);
  const reuse = query.get("reuse") || "";
  const retention = query.get("retention") || "";
  const namesMode = ["literal", "cited"].includes(query.get("names")) ? query.get("names") : "";
  const prefix = ["omit","only"].includes(query.get("prefix")) ? query.get("prefix") : "";
  const population = ["flagged", "unflagged"].includes(query.get("population")) ? query.get("population") : "";

  const beforeRetention = reuse === "unique" ? sources.filter(row => !repeated.has(row)) : sources;
  const retained = filterRetention(beforeRetention, retention);
  const named = filterNames(retained, left, right, namesMode);
  const warnings = pairWarnings(named, left, right);
  const screened = prefix ? named.filter(row => warnings.has(row) === (prefix === "only")) : named;
  const available = population ? screened.filter(row => row.experiment.population === population) : screened;

  const scopedRows = sources.filter(({experiment}) => matchesPairScope(experiment, facetScope));
  const inScope = new Set(scopedRows);
  const rows = available.filter(row => inScope.has(row));
  const alerts = new Map([...warnings].filter(([row]) => inScope.has(row)));
  const populationCount = screened.filter(row => inScope.has(row) && row.experiment.populationFlag).length;
  const facets = Object.fromEntries(["task", "dataset", "preprocessing", "evalProtocol", "protocol", "metric", "setting"].map(key =>
    [key, pairFacetOptions(available, facetScope, key)]));
  const linkScope = {...scope, benchmarkDomain: scope.benchmarkDomain || filters.benchmarkDomain,
    setting, reuse, retention, names: namesMode, prefix, population, excludeWork};
  const hasFilters = Object.entries(linkScope).some(([key, value]) => key !== "benchmarkDomain" && key !== "excludeWork" && value);
  const evidenceQuery = query.get("evidence") || "";
  const excludedPaper = excludeWork && (published.find(paper => paper.id === excludeWork) ||
    published.find(paper => paperWorkId(paper.id) === excludeWork));
  const includeWorkLink = excludeWork ? pairUrl(left, right, {
    ...linkScope, excludeWork: "", evidence: evidenceQuery, ranges: query.get("ranges") === "1" ? "1" : "",
  }) : "";
  const requestedPage = Number(query.get("evidencePage"));
  const evidencePage = Number.isSafeInteger(requestedPage) && requestedPage > 1 ? requestedPage - 1 : 0;
  activePair = {left, right, scope: linkScope, rows, repeated, namesMode, alerts, prefix, population,
    ranges: recallRanges(rows), evidenceQuery, evidencePage};
  const canFindSource = evidenceQuery || rows.length > pairEvidencePageSize || rows.some(row => row.source !== rows[0].source);
  const papers = new Set(rows.map(row => row.paper.id));
  const leftWins = rows.filter(row => row.outcome === left).length;
  const rightWins = rows.filter(row => row.outcome === right).length;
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
  const advanced = [scope.preprocessing, scope.evalProtocol, scope.protocol, setting, namesMode,
    retention, reuse, prefix, population].filter(Boolean).length;
  const otherDomain = domains.find(domain => domain !== scope.benchmarkDomain && sources.some(row => row.experiment.benchmarkDomain === domain));
  const inDomain = sources.some(row => row.experiment.benchmarkDomain === scope.benchmarkDomain);
  content.innerHTML = `<section class="panel pair-hero">
    <div class="panel-heading"><div><h2>${esc(left)} vs ${esc(right)}</h2><p>Only results from tables that report both models.</p></div>
      <button class="secondary" data-action="copy-pair-link">Copy link</button></div>
    <div class="pair-picker">${pairSelect("Left", left)}${pairSelect("Right", right)}
      <label class="filter">Domain<arena-picker><select data-pair-filter="benchmarkDomain">${filterOptions("benchmarkDomain", Object.keys(domainExamples), scope.benchmarkDomain)}</select></arena-picker></label>
      ${pairFilterSelect("task", "Task", scope.task, facets.task, "All tasks")}
      ${pairFilterSelect("dataset", "Dataset", scope.dataset, facets.dataset, "All datasets")}
      ${pairFilterSelect("metric", "Metric", scope.metric, facets.metric, "All metrics")}
      <details class="pair-advanced" ${advanced ? "open" : ""}>
      <summary>Protocol, table settings and quality checks${advanced ? ` (${advanced} active)` : ""}</summary>
      <div class="advanced-fields">
      ${pairFilterSelect("preprocessing", "Preprocessing", scope.preprocessing, facets.preprocessing, "All preprocessing")}
      ${pairFilterSelect("evalProtocol", "Evaluation split", scope.evalProtocol, facets.evalProtocol, "All evaluation splits")}
      ${pairFilterSelect("protocol", "Candidate set", scope.protocol, facets.protocol, "All candidate sets")}
      ${facets.setting.length || setting ? pairFilterSelect("setting", "Table setting", setting, facets.setting, "All table settings") : ""}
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
      ${repeated.size || reuse ? `<label class="filter">Matching results<arena-picker><select data-pair-filter="reuse"><option value="">All publications</option><option value="unique" ${reuse === "unique" ? "selected" : ""}>Count matching cells once</option></select></arena-picker></label>` : ""}
      ${alerts.size || prefix ? `<label class="filter">Recall and HR checks<arena-picker><select data-pair-filter="prefix">
        <option value="">All comparisons</option>
        <option value="omit" ${prefix === "omit" ? "selected" : ""}>Omit flagged scores</option>
        <option value="only" ${prefix === "only" ? "selected" : ""}>Flagged scores only</option>
      </select></arena-picker></label>` : ""}
      ${populationCount || population ? populationFilter(population, true) : ""}
      </div></details>
      <div class="compare-actions">
        ${hasFilters ? '<button class="text-button" data-action="clear-pair-filters">Clear filters</button>' : ""}
        <button class="secondary confirm" data-action="open-pair">Compare</button>
      </div></div>
    <p class="pair-note">Option counts are source papers with the other filters applied.</p>
    <p class="pair-note" id="pair-feedback" role="status" hidden></p>
    ${excludeWork ? `<p class="pair-note"><strong>External comparisons</strong> · Excluding ${esc(excludedPaper?.short || excludeWork)}.
      <a class="text-button" href="${esc(includeWorkLink)}">Include audited work</a></p>` : ""}
    ${rows.length ? pairOverview(left, right, paperSummary, stability.baseline) :
      `<div class="empty" role="status">${inDomain ? "No comparisons match these filters." :
        `No direct comparisons in ${esc(scope.benchmarkDomain)} for this pair.`}
        ${!inDomain && otherDomain ? `<a href="${esc(pairUrl(left, right, {benchmarkDomain: otherDomain, excludeWork}))}">See ${esc(otherDomain)} results</a>` : ""}</div>`}
    <div class="stats pair-stats">${stat("Source papers", papers.size)}${stat("Experiment blocks", rows.length)}${stat(esc(left) + " wins", leftWins)}${stat(esc(right) + " wins", rightWins)}</div>
    ${populationCount || population ? `<p class="pair-note"><strong>Evaluation population · ${populationCount} of ${screened.filter(row => inScope.has(row)).length} blocks flagged before this filter.</strong> Methods may be evaluated on different users or queries. Unflagged blocks have no guarantee of a common population.</p>` : ""}
    ${setting ? '<p class="pair-note">This view omits rows without a recorded table setting.</p>' : ""}
    ${retention === "best" || retention === "allRows" ? `<p class="pair-note">Stored scores · ${retained.filter(row => inScope.has(row)).length} of ${beforeRetention.filter(row => inScope.has(row)).length} blocks retained. This filter compares stored and ranked rows. Missing PDF rows cannot be detected here.</p>` : ""}
    ${namesMode ? `<p class="pair-note">Method labels · ${named.filter(row => inScope.has(row)).length} of ${retained.filter(row => inScope.has(row)).length} blocks retained. Both labels must match the model names after normalizing case and spaces.${namesMode === "cited" ? " A trailing numeric citation such as [11] is allowed." : ""} This also drops valid aliases.</p>` : ""}
    ${scopedRows.some(row => repeated.has(row)) ? `<p class="pair-note">Both scores recur under matching conditions in ${scopedRows.filter(row => repeated.has(row)).length} of these blocks. This alone cannot establish reuse. ${reuse === "unique" ? "Repeated scores are excluded." : "Use Matching results to count them once."}</p>` : ""}
    ${alerts.size || prefix ? `<p class="pair-note"><strong>Recall and HR checks · ${alerts.size} of ${named.filter(row => inScope.has(row)).length} blocks flagged before this filter.</strong>
      Under nested rankings with fixed targets, weights and denominators, Recall and hit rate should not decrease. Mean per-query Recall should not exceed the share of queries with a hit. Check the original definitions. Flags use both cutoffs even when one is hidden. Terra drafts are unchecked.</p>` : ""}
    ${rows.length ? `<div class="pair-actions"><button class="secondary" data-action="view-pair-evidence">See source rows ↓</button>${canFindSource ? '<button class="secondary" data-action="find-pair-evidence">Find a paper</button>' : ""}<button class="secondary" data-action="export-pair">Download CSV</button><button class="secondary" data-action="copy-latex">Copy LaTeX table</button></div>` : ""}
  </section>
  ${rows.length ? `<section class="panel ranking-panel pair-results"><div class="panel-heading"><div><h2>Average win share</h2><p>A narrow win and a sweep each get one paper vote above. Here we average the fraction of blocks won in each paper, giving ties half credit. Papers can share authors or results.</p></div></div>
    <div class="scroll"><table><thead><tr><th>Rank</th><th>Model</th><th>Paper-weighted score</th><th>Raw block wins</th><th>Source papers</th><th>Conditions</th></tr></thead><tbody>${pairRanking.map((row, rank) => `<tr><td><span class="rank top-rank">${stability.baseline[2] ? rank + 1 : 1}</span></td><td><button class="text-button model-name" data-model="${esc(row.name)}">${esc(row.name)}</button></td><td><div class="score"><strong>${(100 * row.share).toFixed(1)}%</strong><span><i style="width:${(100 * row.share).toFixed(1)}%"></i></span></div></td><td>${row.wins}</td><td>${papers.size}</td><td>${conditions.length}</td></tr>`).join("")}</tbody></table></div>
    ${renderPairInfluence(stability, left, right)}
    ${renderRecallRanges(activePair, query.get("ranges") === "1")}
  </section>
  <section class="panel pair-results"><div class="panel-heading"><div><h2>Paper-level outcomes</h2><p>Each source counts once here, regardless of how many metrics it reports.</p></div></div><div class="scroll"><table><thead><tr><th>Source paper</th><th>Conditions</th><th>Blocks</th><th>${esc(left)} wins</th><th>${esc(right)} wins</th><th>Majority direction</th></tr></thead><tbody>${paperSummary.map(row => `<tr><td><button class="text-button model-name" data-paper="${esc(row.paper.id)}">${esc(row.paper.short)}</button><small>${row.paper.venue} ${row.paper.year}</small></td><td>${row.conditions}</td><td>${row.blocks}</td><td>${row.leftCount}</td><td>${row.rightCount}</td><td><strong>${esc(row.direction)}</strong></td></tr>`).join("")}</tbody></table></div></section>
  <section class="panel pair-results"><div class="panel-heading"><div><h2 id="evidence-heading" tabindex="-1">Direct evidence</h2><p>${conditions.length} distinct evaluation condition${conditions.length === 1 ? "" : "s"}. Follow a table link to check the published scores.</p></div></div>
    ${canFindSource ? `<label class="filter pair-evidence-search">Search this evidence
      <input id="pair-evidence-search" type="search" placeholder="Paper title, DOI or arXiv ID" value="${esc(evidenceQuery)}" aria-controls="pair-evidence-results"></label>` : ""}
    <div id="pair-evidence-results">${pairEvidencePage(activePair)}</div>
  </section>` : ""}`;
  supplyPickerChoices("[data-pair-select]", names);
}

const pairEvidencePageSize = 40;

function findPairEvidence(rows, query) {
  if (!query.trim()) return rows;
  const identifier = paperIdentifier(query);
  const words = paperSearchText(query).split(" ").filter(Boolean);
  if (!identifier && !words.length) return rows;
  const papers = new Map();
  const searchRecord = paper => {
    if (!papers.has(paper)) {
      const {landingUrl, pdfUrl} = paperSources(paper);
      papers.set(paper, {
        ids: [paper.id, landingUrl, pdfUrl].map(paperIdentifier).filter(Boolean),
        text: paperSearchText([paper.short, paper.title, paper.id].filter(Boolean).join(" ")),
      });
    }
    return papers.get(paper);
  };
  return rows.filter(({paper, source}) => {
    const work = searchRecord(paper), version = searchRecord(source);
    if (identifier) return work.ids.includes(identifier) || version.ids.includes(identifier);
    return words.every(word => work.text.includes(word) || version.text.includes(word));
  });
}

function pairEvidencePage(pair) {
  if (!pair.rows.length) return '<div class="empty">No comparisons match this selection. Try wider filters or another pair.</div>';
  const matching = findPairEvidence(pair.rows, pair.evidenceQuery);
  if (!matching.length) {
    pair.evidencePage = 0;
    return '<div class="empty" role="status">No papers match this search.</div>';
  }
  const pages = Math.ceil(matching.length / pairEvidencePageSize);
  pair.evidencePage = Math.min(pair.evidencePage, pages - 1);
  const start = pair.evidencePage * pairEvidencePageSize;
  const rows = matching.slice(start, start + pairEvidencePageSize);
  const {left, right, alerts, repeated} = pair;
  const range = rows.length === 1 ? start + 1 : `${start + 1}–${start + rows.length}`;
  const count = `${range} of ${matching.length.toLocaleString("en")} ${matching.length === 1 ? "block" : "blocks"}`;
  const controls = `<div class="coverage-pages"><span role="status">${count}</span>
    ${pages > 1 ? `<button type="button" class="secondary" data-pair-evidence-page="-1" ${start === 0 ? "disabled" : ""}>Previous blocks</button>
    <button type="button" class="secondary" data-pair-evidence-page="1" ${pair.evidencePage + 1 === pages ? "disabled" : ""}>Next blocks</button>` : ""}</div>`;
  return controls + `<div class="scroll"><table><thead><tr><th>Paper</th><th>Conditions</th><th>${esc(left)}</th><th>${esc(right)}</th><th>Effect</th><th>Source</th></tr></thead><tbody>${rows.map(row => {
    const e = row.experiment;
    const probe = pairProbe(row.source, e, left, right), preprint = preprintPair(row, left, right);
    const cells = pairCells(row.source, e, left, right);
    return `<tr><td><button class="text-button model-name" data-paper="${esc(row.source.id)}">${esc(row.source.short)}</button><small>${row.source.year}</small>${row.source.terraDraft ? '<small class="terra-source">Terra · Needs review</small>' : ""}</td>
      <td><strong>${esc(e.dataset)} · ${esc(e.metric)}</strong><small>${e.reportedDataset !== e.dataset ? "Reported as " + esc(e.reportedDataset) + " · " : ""}${esc(e.task)}${[e.language, e.backbone, e.trainingCondition].filter(Boolean).map(v => " · " + esc(v)).join("")} · ${esc(e.preprocessing)} · ${esc(e.evalProtocol)} · ${esc(e.protocol)}</small>${populationWarning(e)}${probeNote(probe)}</td>
      <td>${linkedScore(e, row.leftResult, left)}</td><td>${linkedScore(e, row.rightResult, right)}</td><td><strong>${esc(row.outcome === "Tie" ? "Tie" : row.outcome + " wins")}</strong>${editionNote(preprint)}${revisionNote(revisionPairs(row, left, right))}${alerts.has(row) ?
        '<small class="pair-quality caution">Check metric definition</small>' + alerts.get(row).map(note => `<small>${esc(note)}</small>`).join("") : ""}</td>
      <td>${sourceLink(sourceTableUrl(row.source, e), `${e.table}, p. ${e.page}`)}${pairQualityNote(pairQuality(row.source, e, cells, probe, preprint, left, right))}${cellNote(cells, left, right)}${repeated.has(row) ? "<small>Matching panel · " + sourceLink(sourceTableUrl(repeated.get(row).source, repeated.get(row).experiment), repeated.get(row).source.short) + "</small>" : ""}</td></tr>`;
  }).join("")}</tbody></table></div>`;
}

function updatePairEvidence() {
  content.querySelector("#pair-evidence-results").innerHTML = pairEvidencePage(activePair);
  if (window.history?.replaceState) history.replaceState(null, "", pairShareUrl());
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
  const escapes = { "\\": "\\textbackslash{}", "{": "\\{", "}": "\\}", "#": "\\#", "$": "\\$",
    "%": "\\%", "&": "\\&", "_": "\\_", "^": "\\textasciicircum{}", "~": "\\textasciitilde{}", "/": "/\\allowbreak{}" };
  return String(value ?? "").replace(/[\\{}#$%&_^~\/]/g, character => escapes[character]);
}

function latexSource(url, label) {
  const text = latexEscape(label);
  const source = safeUrl(url);
  if (!source) return text;
  const target = source.replace(/[\\{}$^]/g, char => "%" + char.charCodeAt(0).toString(16)).replace(/[%#&_]/g, "\\$&");
  return `\\href{${target}}{${text}}`;
}

function pairLatex({left, right, rows}) {
  const terraNote = rows.some(row => row.source.terraDraft) ? " Includes Terra comparisons pending source review." : "";
  const endRow = "\\\\";
  const heading = `Source & Dataset and metric & ${latexEscape(left)} & ${latexEscape(right)} & Winner ${endRow}`;
  const body = rows.map(({source, experiment, leftResult, rightResult, outcome}) => {
    const url = sourceTableUrl(source, experiment);
    const label = [source.short || source.title || source.id, experiment.table].filter(Boolean).join(" · ");
    const score = result => latexSource(scoreLocator(experiment, result)?.url || url, result.value);
    return `${latexSource(url, label)} & ${latexEscape(experiment.dataset)} / ${latexEscape(experiment.metric)} & ${score(leftResult)} & ${score(rightResult)} & ${latexEscape(outcome)} ${endRow}`;
  });
  return [
    "% Requires longtable and hyperref. Place in a single-column section or appendix.",
    "\\begingroup", "\\small", "\\setlength{\\tabcolsep}{4pt}",
    "\\begin{longtable}{@{}p{0.19\\linewidth}p{0.29\\linewidth}p{0.14\\linewidth}p{0.14\\linewidth}p{0.13\\linewidth}@{}}",
    `\\caption{Direct published comparisons of ${latexEscape(left)} and ${latexEscape(right)}.${terraNote}} ${endRow}`,
    "\\hline", heading, "\\hline", "\\endfirsthead",
    "\\hline", heading, "\\hline", "\\endhead", "\\hline", "\\endfoot",
    ...(body.length ? body : [`\\multicolumn{5}{l}{No comparisons match the selected filters.} ${endRow}`]),
    "\\end{longtable}", "\\endgroup", "",
  ].join("\n");
}

async function copyText(value) {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(value);
      return true;
    }
  } catch { /* Try the browser's selection-based copy path. */ }
  const focused = document.activeElement;
  const field = document.createElement("textarea");
  field.className = "sr-only";
  field.readOnly = true;
  field.value = value;
  (dialog.open ? dialogBody : document.body).append(field);
  field.select();
  try {
    return Boolean(document.execCommand?.("copy"));
  } catch {
    return false;
  } finally {
    field.remove();
    focused?.focus({preventScroll: true});
  }
}

async function copyOrShow(button, value, label, confirmation) {
  const copied = await copyText(value);
  if (!button.isConnected) return;
  if (copied) {
    button.textContent = confirmation;
    return;
  }
  openDialog("Copy " + label, `<label class="filter">Select and copy the text below.
    <textarea id="manual-copy" readonly rows="8">${esc(value)}</textarea></label>`);
  const text = dialogBody.querySelector("#manual-copy");
  text.focus();
  text.select();
}
function modelRows(found) {
  return found.length ? found.map(name => {
    const item = catalogByName.get(name);
    return `<article class="library-row"><span class="paper-icon" aria-hidden="true">◈</span><div><button class="text-button model-name" data-model="${esc(name)}">${esc(name)}</button><p>${modelProvenance(name)}</p></div>${item ? sourceLink(item.url, "Original paper") : ""}</article>`;
  }).join("") : '<p class="empty">No matching models.</p>';
}
function commonOpponents(name, rankingScope = null) {
  const counts = new Map();
  for (const {source, experiment} of entries()) {
    const domain = experiment.benchmarkDomain;
    if (rankingScope?.benchmarkDomain === domain && !matchesRankingScope(experiment, rankingScope)) continue;
    const rows = comparisonRows(source, experiment);
    if (!rows.has(name)) continue;
    if (!counts.has(domain)) counts.set(domain, new Map());
    const opponents = counts.get(domain);
    for (const rival of rows.keys()) {
      if (rival !== name) opponents.set(rival, (opponents.get(rival) ?? 0) + 1);
    }
  }
  return [...counts].sort(([a],[b]) => a.localeCompare(b)).map(([domain, opponents]) => ({
    domain, opponents: [...opponents].sort((a,b) => b[1] - a[1] || a[0].localeCompare(b[0])).slice(0, 8),
  }));
}
function graphNodeRadius(node) {
  return Math.min(24, 8 + Math.sqrt(node.papers) * 1.25);
}

function graphLayout(nodes, edges) {
  const width = 1000, height = 650, marginX = 64, marginY = 44;
  const positions = new Map(nodes.map((node, index) => {
    const angle = 2 * Math.PI * index / Math.max(nodes.length, 1);
    const ring = 170 + 120 * ((index % 7) / 6);
    return [node.name, {x: width / 2 + Math.cos(angle) * ring, y: height / 2 + Math.sin(angle) * ring, vx: 0, vy: 0}];
  }));
  for (let iteration = 0; iteration < 170; iteration += 1) {
    for (let i = 0; i < nodes.length; i += 1) for (let j = i + 1; j < nodes.length; j += 1) {
      const a = positions.get(nodes[i].name), b = positions.get(nodes[j].name);
      const dx = a.x - b.x || .1, dy = a.y - b.y || .1, distance2 = dx * dx + dy * dy;
      const force = 105 / Math.max(distance2, 100);
      a.vx += dx * force; a.vy += dy * force; b.vx -= dx * force; b.vy -= dy * force;
    }
    for (const edge of edges) {
      const a = positions.get(edge.a), b = positions.get(edge.b);
      if (!a || !b) continue;
      const dx = b.x - a.x, dy = b.y - a.y, distance = Math.hypot(dx, dy) || 1;
      const force = (distance - 105) * .009;
      a.vx += dx / distance * force; a.vy += dy / distance * force;
      b.vx -= dx / distance * force; b.vy -= dy / distance * force;
    }
    for (const node of nodes) {
      const point = positions.get(node.name);
      point.vx += (width / 2 - point.x) * .028; point.vy += (height / 2 - point.y) * .048;
      point.vx *= .78; point.vy *= .78;
      point.x = Math.max(marginX, Math.min(width - marginX, point.x + point.vx));
      point.y = Math.max(marginY, Math.min(height - marginY, point.y + point.vy));
    }
  }
  // Forces can push several nodes into the same corner. Keep each settled
  // position when it fits, and move blocked nodes to the nearest free point.
  const settled = [];
  for (const node of nodes) {
    const point = positions.get(node.name), radius = graphNodeRadius(node);
    const fits = (x, y) => settled.every(other =>
      (other.x - x) ** 2 + (other.y - y) ** 2 >= (other.radius + radius + 8) ** 2);
    if (!fits(point.x, point.y)) {
      let nearest = null, distance = Infinity;
      for (let x = marginX; x <= width - marginX; x += 16) {
        for (let y = marginY; y <= height - marginY; y += 16) {
          const candidate = (point.x - x) ** 2 + (point.y - y) ** 2;
          if (candidate < distance && fits(x, y)) {
            nearest = {x, y};
            distance = candidate;
          }
        }
      }
      if (!nearest) {
        const columns = 10, rows = Math.ceil(nodes.length / columns);
        return new Map(nodes.map((item, index) => [item.name, {
          x: marginX + (width - 2 * marginX) * ((index % columns) / (columns - 1)),
          y: marginY + (height - 2 * marginY) * (Math.floor(index / columns) / Math.max(1, rows - 1)),
        }]));
      }
      Object.assign(point, nearest);
    }
    settled.push({x: point.x, y: point.y, radius});
  }
  return positions;
}
function readGraphLink() {
  const params = new URLSearchParams(location.hash.split("?")[1]);
  const domain = params.get("benchmarkDomain");
  selectDomain(Object.hasOwn(domainExamples, domain) ? domain : defaultGraph.domain);
  const mode = params.get("view"), models = Number(params.get("models"));
  const papers = Number(params.get("minPapers"));
  graphMode = Object.hasOwn(graphModes, mode) ? mode : defaultGraph.mode;
  graphNodeLimit = graphLimits.includes(models) ? models : defaultGraph.limit;
  graphMinimumPapers = Number.isSafeInteger(papers) && papers >= 1 && papers <= maxSharedPapers ? papers : defaultGraph.minPapers;
  graphFocus = canonicalModel((params.get("focus") || "").trim());
}
function graphLink() {
  const params = new URLSearchParams({
    benchmarkDomain: graphDomain, view: graphMode, models: graphNodeLimit, minPapers: graphMinimumPapers,
  });
  if (graphFocus) params.set("focus", graphFocus);
  return "#graph?" + params;
}
function writeGraphLink() {
  const link = graphLink();
  if (location.hash.split("?")[0] === "#graph" && location.hash !== link && window.history?.replaceState) {
    history.replaceState(null, "", link);
  }
}
function graphConnections(focus, edges, domain) {
  if (!focus) return "";
  const related = edges.map(edge => {
    const opponent = edge.a === focus ? edge.b : edge.a;
    const link = pairUrl(focus, opponent, {benchmarkDomain: domain});
    return `<li><a class="secondary" href="${esc(link)}">${esc(opponent)} <small>${edge.papers} ${edge.papers === 1 ? "paper" : "papers"}</small></a></li>`;
  }).join("");
  return `<section class="graph-connections" aria-labelledby="graph-connections-title">
    <h3 id="graph-connections-title">Visible comparisons for ${esc(focus)}</h3>
    ${related ? `<ul class="graph-connection-list">${related}</ul>` : '<p>This view contains 0 connections for the selected model.</p>'}
  </section>`;
}
async function renderGraph() {
  writeGraphLink();
  if (!window.precomputedGraphCache) {
    content.innerHTML = '<div class="panel empty">Loading the comparison graph…</div>';
    try {
      await loadGraphCache();
    } catch {
      if (location.hash.split("?")[0] === "#graph") {
        content.innerHTML = '<div class="panel empty">Could not load the comparison graph. <button class="secondary" data-action="retry-graph">Try again</button></div>';
      }
      return;
    }
    if (location.hash.split("?")[0] !== "#graph") return;
  }
  const graph = window.precomputedGraphCache?.signature === currentCorpusSignature() && window.precomputedGraphCache.graph?.[graphDomain];
  if (!graph) { content.innerHTML = '<div class="panel empty">The comparison graph is unavailable for this corpus.</div>'; return; }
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
    const added = Number(!chosenNames.has(edge.a)) + Number(edge.a !== edge.b && !chosenNames.has(edge.b));
    if (chosenNames.size + added > graphNodeLimit) continue;
    chosenNames.add(edge.a); chosenNames.add(edge.b);
    if (chosenNames.size >= graphNodeLimit) break;
  }
  const nodes = graph.nodes.filter(node => chosenNames.has(node.name));
  const included = new Set(nodes.map(node => node.name));
  const edges = rankedEdges.filter(edge => included.has(edge.a) && included.has(edge.b)).slice(0, Math.round(graphNodeLimit * 1.6));
  const focus = included.has(graphFocus) ? graphFocus : "";
  const focusOutsideView = graphFocus && !focus;
  const focusOptions = unique(nodes.map(node => node.name));
  if (focusOutsideView) focusOptions.unshift({value: graphFocus, count: 0});
  const focusedEdges = focus ? edges.filter(edge => edge.a === focus || edge.b === focus) : [];
  const neighbors = new Set([focus, ...focusedEdges.map(edge => edge.a === focus ? edge.b : edge.a)]);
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
    const faded = focus && edge.a !== focus && edge.b !== focus;
    const title = `${edge.a}: ${edge.paperA} papers · ties: ${edge.paperTies} · ${edge.b}: ${edge.paperB} · contradiction ${Math.round(edge.contradiction * 100)}%`;
    return `<g class="graph-edge-group">${segment(a,b,0,shareA,modelColor(edge.a),width,faded)}${shareTie ? segment(a,b,shareA,shareA+shareTie,"#a7b0bf",width,faded) : ""}${segment(a,b,shareA+shareTie,1,modelColor(edge.b),width,faded)}<line class="graph-edge-hit ${faded ? "faded" : ""}" x1="${a.x.toFixed(1)}" y1="${a.y.toFixed(1)}" x2="${b.x.toFixed(1)}" y2="${b.y.toFixed(1)}" data-graph-left="${esc(edge.a)}" data-graph-right="${esc(edge.b)}"><title>${esc(title)}</title></line></g>`;
  }).join("");
  const nodeMarkup = nodes.map((node, index) => {
    const point = positions.get(node.name), radius = graphNodeRadius(node);
    const faded = focus && !neighbors.has(node.name);
    return `<g class="graph-node ${faded ? "faded" : ""} ${node.name === focus ? "focused" : ""}" data-graph-model="${esc(node.name)}" transform="translate(${point.x.toFixed(1)} ${point.y.toFixed(1)})" tabindex="0" role="button" aria-label="Focus ${esc(node.name)}" aria-pressed="${node.name === focus}"><circle r="${radius.toFixed(1)}" fill="${modelColor(node.name)}"></circle><title>${esc(node.name)} · conservative ${node.conservative.toFixed(0)} · ${node.papers} papers</title>${index < 32 || node.name === focus ? `<text y="${(radius + 14).toFixed(1)}">${esc(node.name)}</text>` : ""}</g>`;
  }).join("");
  const controversial = [...decorated].filter(edge => edge.paperA && edge.paperB).sort((a,b) => b.contradiction * Math.log1p(b.papers) - a.contradiction * Math.log1p(a.papers))[0];
  const consensus = [...decorated].filter(edge => Math.max(edge.paperA, edge.paperB) > 0).sort((a,b) => b.papers * b.consensus - a.papers * a.consensus)[0];
  const tested = [...nodes].sort((a,b) => b.papers - a.papers)[0];
  const pairInsight = (label, edge, detail) => edge ? `<button class="graph-insight" data-graph-left="${esc(edge.a)}" data-graph-right="${esc(edge.b)}"><span>${label}</span><strong>${esc(edge.a)} vs ${esc(edge.b)}</strong><small>${detail(edge)}</small></button>` : "";
  content.innerHTML = `<section class="panel graph-panel"><div class="panel-heading"><div><h2>What does the literature agree on?</h2><p>Each edge is split by paper-level outcomes: the color near a model is that model's share of wins; gray denotes tied papers.</p></div><span class="tag accent">${nodes.length} models · ${edges.length} informative edges</span></div>
    <div class="graph-controls">
      <label class="filter">View<arena-picker><select data-graph-control="mode">${Object.entries(graphModes).map(([value,label]) =>
        `<option value="${value}" ${graphMode === value ? "selected" : ""}>${label}</option>`).join("")}</select></arena-picker></label>
      <label class="filter">Domain<arena-picker><select data-graph-control="domain">${filterOptions("benchmarkDomain", Object.keys(domainExamples), graphDomain)}</select></arena-picker></label>
      <label class="filter">Maximum models<arena-picker><select data-graph-control="limit">${filterOptions("limit", graphLimits.map(String), String(graphNodeLimit))}</select></arena-picker></label>
      ${thresholdControl("Minimum shared papers", "graph", graphMinimumPapers, maxSharedPapers)}
      <button class="secondary" data-action="copy-graph-link">Copy link</button>
    </div>
    <div class="graph-insights">${pairInsight("Best-supported contradiction", controversial, edge => `${Math.round(edge.contradiction*100)}% contradiction · ${edge.papers} papers`)}${pairInsight("Strongest consensus", consensus, edge => `${Math.round(edge.consensus*100)}% same direction · ${edge.papers} papers`)}${tested ? `<button class="graph-insight" data-graph-model="${esc(tested.name)}"><span>Most studied model shown</span><strong>${esc(tested.name)}</strong><small>${tested.papers} source papers · ${tested.matches} pairs</small></button>` : ""}</div>
    <div class="graph-legend"><span><i class="legend-split"><b></b><b></b><b></b></i>Colored segments show wins and ties</span><span><i class="legend-line"></i>Thicker = more source papers</span><span>Open an edge or focus a model to find its comparisons</span></div>
    ${nodes.length || graphFocus ? `<div class="graph-focus-controls"><label class="filter">Focus model<arena-picker><select data-graph-control="focus"><option value="">All visible models</option>${filterOptions("model", focusOptions, graphFocus)}</select></arena-picker></label>
      ${graphFocus ? '<button class="secondary" data-action="clear-graph-focus">Clear focus</button>' : ""}
      ${focusOutsideView ? `<p class="dialog-meta" role="status">${esc(graphFocus)} is outside this view.</p>` : ""}</div>` : ""}
    ${graphConnections(focus, focusedEdges, graphDomain)}
    <div class="graph-stage">${nodes.length ? `<svg viewBox="0 0 1000 650" role="group" aria-label="Interactive model comparison graph">${edgeMarkup}${nodeMarkup}</svg>` : '<p class="empty">No model pairs meet this evidence threshold.</p>'}</div></section>`;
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
  const auditedWork = paperWorkId(paperId);
  const pairsByA = new Map();
  for (const [key, pair] of selectedPairs) { if (!pairsByA.has(pair.a)) pairsByA.set(pair.a, []); pairsByA.get(pair.a).push({key, pair}); pair.external = new Map(); pair.sameDataset = new Map(); }
  for (const {paper: work, source, experiment} of domainEntries()) {
    if (paperWorkId(work.id) === auditedWork) continue;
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
function resetAuditTable() {
  Object.assign(auditTable, {query: "", assessment: "", page: 0});
}

function paperAuditPage(audit) {
  const words = auditTable.query ? paperSearchText(auditTable.query).split(" ").filter(Boolean) : [];
  const matching = audit.rows.filter(row => {
    if (!row.external.papers || (auditTable.assessment && row.status !== auditTable.assessment)) return false;
    if (!words.length) return true;
    const label = paperSearchText(row.a + " vs " + row.b);
    return words.every(word => label.includes(word));
  });
  if (!matching.length) {
    auditTable.page = 0;
    const message = audit.rows.some(row => row.external.papers) ?
      "No pairs match these filters." : "No external pairwise evidence was found for this paper.";
    return `<p class="empty" role="status">${message}</p>`;
  }
  const pages = Math.ceil(matching.length / auditPageSize);
  auditTable.page = Math.max(0, Math.min(auditTable.page, pages - 1));
  const start = auditTable.page * auditPageSize;
  const shown = matching.slice(start, start + auditPageSize);
  const direction = (row, value) => value === "a" ? row.a : value === "b" ? row.b : "Mixed / tied";
  const votes = summary => [summary.a, summary.b, summary.ties].join("–");
  const range = shown.length === 1 ? start + 1 : `${start + 1}–${start + shown.length}`;
  const count = `${range} of ${matching.length.toLocaleString("en")} ${matching.length === 1 ? "pair" : "pairs"}`;
  const controls = `<div class="coverage-pages"><span role="status">${count}</span>
    ${pages > 1 ? `<button type="button" class="secondary" data-audit-page="-1" ${start === 0 ? "disabled" : ""}>Previous pairs</button>
    <button type="button" class="secondary" data-audit-page="1" ${auditTable.page + 1 === pages ? "disabled" : ""}>Next pairs</button>` : ""}</div>`;
  const externalLink = row => {
    const href = pairUrl(row.a, row.b, {benchmarkDomain: analysisDomain, excludeWork: paperWorkId(audit.paper.id)});
    const label = `View ${row.external.papers} external ${row.external.papers === 1 ? "paper" : "papers"} for ${row.a} vs ${row.b}`;
    return `<a class="text-button" href="${esc(href)}" aria-label="${esc(label)}">${row.external.papers}</a>`;
  };
  return controls + `<div class="scroll"><table><thead><tr><th>Model pair</th><th>This paper</th><th>External majority</th><th>External papers</th><th>Shared dataset labels</th><th>Assessment</th></tr></thead><tbody>${shown.map(row => `<tr class="audit-${row.status}"><td><button class="text-button model-name" data-graph-left="${esc(row.a)}" data-graph-right="${esc(row.b)}">${esc(row.a)} vs ${esc(row.b)}</button></td><td>${esc(direction(row,row.selectedDirection))}</td><td>${esc(direction(row,row.external.direction))}<small>${votes(row.external)}</small></td><td>${externalLink(row)}</td><td>${row.same.papers ? `${esc(direction(row,row.same.direction))}<small>${votes(row.same)} · ${row.same.papers} ${row.same.papers === 1 ? "paper" : "papers"}</small>` : "No match"}</td><td><span class="audit-status ${row.status}">${auditAssessments[row.status]}</span></td></tr>`).join("")}</tbody></table></div>`;
}

function paperAuditTargets(paperId) {
  const workId = publicationWorkAliases[paperId] || paperId;
  const targets = new Map();
  for (const {paper, experiment} of entries()) {
    if ((publicationWorkAliases[paper.id] || paper.id) === workId) targets.set(experiment.benchmarkDomain, paper.id);
  }
  return targets;
}
function paperAuditSources(paperId, domain) {
  const sources = new Set();
  for (const {paper, source, experiment} of entries()) {
    if (paper.id === paperId && experiment.benchmarkDomain === domain) sources.add(source);
  }
  return [...sources];
}
function paperAuditActions(id) {
  const targets = paperAuditTargets(id);
  const fromAudit = location.hash.startsWith("#analysis?") && targets.get(analysisDomain) === analysisPaperId;
  const links = Object.keys(domainExamples).filter(domain => targets.has(domain) && (!fromAudit || domain !== analysisDomain)).map(domain => {
    const params = new URLSearchParams({benchmarkDomain: domain, paper: targets.get(domain), section: "paper"});
    return `<a class="secondary" href="#analysis?${esc(params)}">Audit in ${domain}</a>`;
  }).join("");
  const back = fromAudit ? '<button class="secondary" data-action="close">Back to audit</button>' : "";
  return links || back ? `<div class="paper-actions">${back}${links}</div>` : "";
}
function paperAuditHtml(paperId) {
  const audit = auditPaper(paperId);
  if (!audit) return '<div class="panel empty">Paper not found.</div>';
  const scoreText = score => score.value === null ? "N/A" : score.value + "%";
  const withEvidence = audit.rows.filter(row => row.external.papers).length;
  const sources = paperAuditSources(paperId, analysisDomain);
  const evidenceButtons = sources.map(source => {
    const label = sources.length === 1 ? "View Arena evidence" : `Evidence · ${source.id}`;
    return `<button type="button" class="secondary" data-paper="${esc(source.id)}">${esc(label)}</button>`;
  }).join("");
  return `<div class="stats analysis-stats">${stat("Corpus consistency", scoreText(audit.overall))}${stat("Same-dataset consistency", scoreText(audit.same))}${stat("Comparable pairs", audit.overall.comparable)}${stat("Pairs with external evidence", withEvidence)}</div>
    <section class="panel analysis-result"><div class="panel-heading"><div><h3>${esc(audit.paper.short)}: agreement with other papers</h3><p>${esc(audit.paper.title)} · We compare majority outcomes in the selected domain. Counts follow the order of the two methods, then ties. Shared dataset labels restrict the other papers to datasets used for the pair in this paper.</p></div>
      <div class="panel-actions">${sourceLink(paperSources(audit.paper).landingUrl,"Open paper")}${evidenceButtons}<button class="secondary" data-action="copy-analysis-link" data-analysis-section="paper">Copy audit link</button></div></div>
      ${withEvidence ? `<div class="coverage-filters"><label class="filter">Search model pairs
        <input id="audit-pair-search" type="search" placeholder="Model names" value="${esc(auditTable.query)}" aria-controls="audit-pair-results"></label>
        <label class="filter">Assessment<arena-picker><select data-audit-assessment><option value="">All assessments</option>
          ${Object.entries(auditAssessments).map(([value,label]) =>
            `<option value="${value}" ${value === auditTable.assessment ? "selected" : ""}>${label}</option>`).join("")}</select></arena-picker></label></div>` : ""}
      <div id="audit-pair-results">${paperAuditPage(audit)}</div>
    </section>`;
}
function updatePaperAuditPage() {
  const area = content.querySelector("#audit-pair-results");
  if (area) area.innerHTML = paperAuditPage(auditPaper(analysisPaperId));
  if (window.history?.replaceState) history.replaceState(null, "", analysisLink());
}

function analysisLink(section = analysisSection) {
  const params = new URLSearchParams({benchmarkDomain: analysisDomain});
  if (analysisModelName) params.set("model", analysisModelName);
  if (analysisPaperId) {
    params.set("paper", analysisPaperId);
    if (section === "paper") params.set("section", section);
    if (auditTable.query) params.set("auditQuery", auditTable.query);
    if (auditTable.assessment) params.set("assessment", auditTable.assessment);
    if (auditTable.page > 0) params.set("auditPage", auditTable.page + 1);
  }
  return "#analysis?" + params;
}

function readAnalysisLink() {
  const params = new URLSearchParams(location.hash.split("?")[1]);
  analysisModelName = modelName({model: params.get("model") || ""});
  analysisPaperId = params.get("paper") || "";
  analysisSection = params.get("section") === "paper" ? "paper" : "";
  auditTable.query = params.get("auditQuery") || "";
  const assessment = params.get("assessment"), page = Number(params.get("auditPage"));
  auditTable.assessment = Object.hasOwn(auditAssessments, assessment) ? assessment : "";
  auditTable.page = Number.isSafeInteger(page) && page > 1 ? page - 1 : 0;
}

function renderAnalysis(navigate = false) {
  const analysisEntries = domainEntries();
  const names = unique(analysisEntries.flatMap(({source,experiment}) => [...comparisonRows(source, experiment).keys()])).filter(Boolean);
  const eligiblePaperIds = new Set(analysisEntries.map(entry => entry.paper.id));
  const papers = published.filter(paper => eligiblePaperIds.has(paper.id));
  if (!names.includes(analysisModelName)) {
    const fallback = analysisDomain === "Search" ? "BM25" : "SASRec";
    analysisModelName = names.includes(fallback) ? fallback : names[0] || "";
  }
  if (analysisPaperId && !eligiblePaperIds.has(analysisPaperId)) {
    const workId = publicationWorkAliases[analysisPaperId] || analysisPaperId;
    analysisPaperId = papers.find(paper => (publicationWorkAliases[paper.id] || paper.id) === workId)?.id || "";
  }
  const paperChoices = [{value: "", label: "Choose a paper"}, ...papers.map(paper => ({
    value: paper.id, label: paper.short + " — " + paper.title,
  }))];
  const selectedPaper = paperChoices.find(choice => choice.value === analysisPaperId) || paperChoices[0];
  const paperResult = analysisPaperId ? paperAuditHtml(analysisPaperId) :
    '<div class="panel empty analysis-prompt">Choose a paper to calculate its agreement with external evidence.</div>';
  const link = analysisLink();
  const updateHistory = navigate ? "pushState" : "replaceState";
  if (location.hash.split("?")[0] === "#analysis" && location.hash !== link) {
    window.history?.[updateHistory](null, "", link);
  }
  content.innerHTML = `<section class="panel analysis-picker">
    <label class="filter">Domain<arena-picker><select data-analysis-domain>${filterOptions("benchmarkDomain", ["Recommendation", "Search"], analysisDomain)}</select></arena-picker></label><div class="panel-heading"><div><h2>Model report</h2><p>Enter a canonical model name to see its direct record across source papers.</p></div><button class="secondary" data-action="copy-analysis-link">Copy link</button></div><div class="analysis-form"><label class="filter">Model<arena-picker><select data-analysis-model>${filterOptions("model", analysisModelName ? [analysisModelName] : [], analysisModelName)}</select></arena-picker></label><button class="secondary confirm" data-action="analyze-model">Analyze model</button></div></section>
    <div id="model-analysis-result" tabindex="-1">${modelAnalysisHtml(analysisModelName)}</div>
    <section class="panel analysis-picker paper-audit-picker"><div class="panel-heading"><div><h2>Paper consistency audit</h2><p>Compare every eligible pair in one paper with the direction reported by the rest of the corpus.</p></div></div><div class="analysis-form"><label class="filter">Paper<arena-picker><select data-analysis-paper><option value="${esc(selectedPaper.value)}">${esc(selectedPaper.label)}</option></select></arena-picker></label><button class="secondary confirm" data-action="analyze-paper">Audit paper</button></div></section>
    <div id="paper-analysis-result" tabindex="-1">${paperResult}</div>`;
  supplyPickerChoices("[data-analysis-model]", names);
  supplyPickerChoices("[data-analysis-paper]", paperChoices);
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
  filters.benchmarkDomain = Object.hasOwn(domainExamples, domain) ? domain : "Recommendation";
  for (const field of ["task", "dataset", "preprocessing", "evalProtocol", "protocol", "metric", "population"]) {
    const value = params.get(field) || "";
    filters[field] = field === "dataset" ? canonicalDataset(value) : canonicalDimensionValue(field, value);
  }
  const threshold = Number(params.get("minPapers"));
  minimumPapers = Number.isSafeInteger(threshold) && threshold > 0 ? threshold : 1;
  rankingSort = ["score", "papers", "pairs"].includes(params.get("sort")) ? params.get("sort") : "conservative";
  rankingQuery = params.get("q") || "";
  const page = Number(params.get("page"));
  rankingPage = Number.isSafeInteger(page) && page > 1 ? page - 1 : 0;
}
function rankingLink() {
  const params = new URLSearchParams(Object.entries(filters).filter(([, value]) => value));
  if (minimumPapers > 1) params.set("minPapers", minimumPapers);
  if (rankingSort !== "conservative") params.set("sort", rankingSort);
  if (rankingQuery) params.set("q", rankingQuery);
  if (rankingPage > 0) params.set("page", rankingPage + 1);
  return "#rankings?" + params;
}
function writeRankingLink() {
  if (window.history?.replaceState) history.replaceState(null, "", rankingLink());
}
function render() {
  if (dialog.open) dialog.close();
  const page = location.hash.slice(1).split("?")[0];
  const view = Object.hasOwn(labels, page) ? page : "rankings";
  if (view === "graph" && location.hash.startsWith("#graph?")) readGraphLink();
  else if (["rankings", "pairs", "analysis"].includes(view)) {
    selectDomain(new URLSearchParams(location.hash.split("?")[1]).get("benchmarkDomain"));
  }
  if (view === "rankings" && location.hash.startsWith("#rankings?")) readRankingLink();
  if (view === "analysis" && location.hash.startsWith("#analysis?")) readAnalysisLink();
  document.querySelector("#page-title").textContent = labels[view][0];
  document.querySelector("#page-description").textContent = labels[view][1];
  for (const link of document.querySelectorAll("nav a")) {
    if (link.hash === "#" + view) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  content.innerHTML = "";
  ({rankings: renderRankings, graph: renderGraph, analysis: renderAnalysis, pairs: renderPairs, papers: renderPapers, models: renderModels, methodology: renderMethodology})[view]();
  if (view === "analysis" && analysisSection === "paper" && analysisPaperId) {
    content.querySelector("#paper-analysis-result").focus();
  }
}
function openDialog(title, body) {
  dialogBody.innerHTML = `<div class="dialog-heading"><h2 id="dialog-title">${esc(title)}</h2><button class="icon-button" data-action="close" aria-label="Close dialog">×</button></div>${body}`;
  dialog.setAttribute("aria-labelledby", "dialog-title");
  if (!dialog.open) dialog.showModal();
  else {
    dialog.scrollTop = 0;
    dialogBody.querySelector('[data-action="close"]').focus({preventScroll: true});
  }
}

dialog.addEventListener?.("close", () => {
  if (dialog.open) return;
  dialogRequest++;
  modelCard = null;
  returnToModel = null;
});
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
function experimentBlock(paper, index, currentModel = "", expanded = false) {
  const experiment = experimentDimensions(paper.experiments[index], paper.id);
  const search = paperSearchText([experiment.dataset, experiment.reportedDataset, experiment.metric, experiment.table,
    experiment.task, experiment.evalProtocol, experiment.preprocessing, experiment.protocol, experiment.language,
    experiment.backbone, experiment.trainingCondition].filter(Boolean).join(" "));
  const conditions = [
    experiment.task, experiment.evalProtocol, experiment.protocol, experiment.table,
    experiment.page && "p. " + experiment.page,
    experiment.proceedingsPage && "Proceedings PDF p. " + experiment.proceedingsPage,
    experiment.printedPage && "Printed p. " + experiment.printedPage,
  ].filter(Boolean).map(esc).join(" · ");
  return `<details class="evidence" data-experiment-index="${index}" data-experiment-paper="${esc(paper.id)}"
    ${currentModel ? `data-experiment-model="${esc(currentModel)}"` : ""} data-experiment-search="${esc(search)}" ${expanded ? "open" : ""}><summary><strong>${esc(experiment.dataset)} · ${esc(experiment.metric)}</strong>
      <span>${conditions}</span></summary>
    <div data-experiment-results>${expanded ? experimentTable(paper.experiments[index], currentModel, paper) : ""}</div></details>`;
}

function experimentTable(experiment, currentModel, paper) {
  experiment = experimentDimensions(experiment, paper.id);
  const sorted = [...experiment.results].sort((a, b) => (experiment.direction === "lower" ? 1 : -1) * (a.value - b.value));
  const eligible = comparisonRows(paper, experiment);
  return `${paper.terraDraft ? '<p class="terra-source">Terra · Pending source review</p>' : ""}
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
  <div class="scroll"><table><thead><tr><th>Table label</th><th>Canonical model</th><th>Reported value</th></tr></thead><tbody>${sorted.map(row => {
    const name = modelName(row);
    const resolved = !paper.agentExtraction || Object.hasOwn(row, "model");
    const provenance = [
      row.sourceAddress && "Source cell · " + row.sourceAddress,
      row.sourceRow && "Source row · " + row.sourceRow,
      row.sourceColumn && "Source column · " + row.sourceColumn,
    ].filter(Boolean).map(label => `<small>${esc(label)}</small>`).join("");
    return `<tr ${currentModel && name === currentModel ? 'class="highlight"' : ""}>
      <td>${esc(row.label)}${provenance}${reviewNote(row)}${sourceLink(row.confirmedExperimentOrigin, "Original experiment")}</td>
      <td>${resolved && esc(name) || "Unresolved"}${name && !eligible.has(name) ? " · evidence only" : ""}</td>
      <td>${linkedScore(experiment, row, row.label)}</td></tr>`;
  }).join("")}</tbody></table></div>`;
}

function paperBlockList(paper) {
  const count = paper.experiments.length;
  if (!count) return '<p>No result blocks are available for this version.</p>';
  return `<section aria-label="Result blocks">
    ${count > 5 ? `<label class="filter">Filter result blocks<input id="paper-block-search" type="search" placeholder="Dataset, metric or table"></label>
      <p class="dialog-meta" role="status" id="paper-block-count">${count} of ${count} blocks</p>` : ""}
    ${paper.experiments.map((_, index) => experimentBlock(paper, index, "", count === 1)).join("")}
  </section>`;
}

async function showPaper(id, back = null) {
  const paper = published.find(item => item.id === id);
  if (!paper) return;
  const request = ++dialogRequest, route = location.hash;
  const sources = paperSources(paper);
  returnToModel = back;
  if (!back) modelCard = null;
  openDialog(paper.short, `${back ? '<button class="secondary" data-action="back-to-model">Back to model</button>' : ""}<p class="dialog-meta">${esc(paper.venue)} ${paper.year}${paper.track ? " · " + esc(paper.track) : ""} · ${sourceLink(sources.landingUrl, "Public landing page")} · ${sourceLink(sources.pdfUrl, "Public PDF")}</p><p><strong>${esc(paper.title)}</strong></p>
    ${paper.terraDraft ? '<p class="terra-source">Terra · Pending source review</p>' : ""}
    ${paperAuditActions(id)}
    <div id="paper-details"><p role="status">Loading evidence…</p></div>`);
  const target = dialogBody.querySelector("#paper-details");
  const loaded = await loadPaperDetails().then(() => true, () => false);
  if (!dialog.open || request !== dialogRequest || route !== location.hash || !target.isConnected) return;
  target.innerHTML = `${loaded ? "" : `<p>Some source details could not load. <button class="secondary" data-retry-paper="${esc(id)}">Retry details</button></p>`}
    ${paper.note ? `<p>${esc(paper.note)}</p>` : ""}
    ${paper.sourceVersion ? `<p>PDF version · ${esc(paper.sourceVersion)} (${esc(paper.sourceVersionBasis)})</p>` : ""}
    ${paper.pdfSha256 ? `<p>Reviewed PDF SHA-256 · <code>${esc(paper.pdfSha256)}</code></p>` : ""}
    ${tableInventoryHtml(paper)}
    ${paperBlockList(paper)}`;
}

const modelAppearancePageSize = 10;

function buildModelCard(name, rankingScope = null) {
  const papers = modelAppearances(name).map(paper => {
    const experiments = [];
    paper.experiments.forEach((experiment, index) => {
      if (experiment.results.some(row => modelName(row) === name)) experiments.push(index);
    });
    const {landingUrl, pdfUrl} = paperSources(paper);
    return {paper, experiments,
      identifiers: [paper.id, landingUrl, pdfUrl].map(paperIdentifier).filter(Boolean),
      search: paperSearchText([paper.id, paper.short, paper.title].join(" "))};
  });
  return {name, papers, opponents: commonOpponents(name, rankingScope), rankingScope, query: "", page: 0};
}

function renderModelCardPapers() {
  const {query, papers} = modelCard;
  const identifier = paperIdentifier(query);
  const words = paperSearchText(query).split(" ").filter(Boolean);
  const matched = papers.filter(item => identifier ? item.identifiers.includes(identifier) :
    words.every(word => item.search.includes(word)));
  const pages = Math.max(1, Math.ceil(matched.length / modelAppearancePageSize));
  modelCard.page = Math.max(0, Math.min(modelCard.page, pages - 1));
  const start = modelCard.page * modelAppearancePageSize;
  const visible = matched.slice(start, start + modelAppearancePageSize);
  dialogBody.querySelector("#model-card-count").textContent =
    `${matched.length.toLocaleString()} matching ${matched.length === 1 ? "paper" : "papers"}`;
  dialogBody.querySelector("#model-card-papers").innerHTML =
    (pages > 1 ? `<div class="coverage-pages"><span>Page ${modelCard.page + 1} of ${pages}</span>
      <button class="secondary" data-model-card-page="-1" ${modelCard.page === 0 ? "disabled" : ""}>Previous</button>
      <button class="secondary" data-model-card-page="1" ${modelCard.page + 1 >= pages ? "disabled" : ""}>Next</button></div>` : "") +
    (visible.length ? visible.map(({paper, experiments}) =>
      `<section class="model-section"><button class="text-button model-name" data-paper="${esc(paper.id)}">${esc(paper.short)} · ${paper.year}</button>
        ${paper.title ? `<p>${esc(paper.title)}</p>` : ""}
        <details class="evidence" data-model-paper="${esc(paper.id)}"><summary>Results (${experiments.length} ${experiments.length === 1 ? "block" : "blocks"})</summary><div data-model-tables></div></details>
      </section>`).join("") : '<p class="empty">No papers match this search.</p>');
}

function modelOpponentLinks({name, opponents, rankingScope}) {
  if (!opponents.length) return "";
  const population = {flagged: "Flagged blocks only", unflagged: "Omit flagged blocks"};
  const conditions = Object.entries(rankingScope ?? {}).filter(([field, value]) => field !== "benchmarkDomain" && value)
    .map(([field, value]) => field === "population" ? population[value] || value : value);
  return `<h3>Most compared methods</h3>${opponents.map(({domain, opponents}) => {
    const inRanking = domain === rankingScope?.benchmarkDomain;
    const scope = inRanking ? rankingScope : {benchmarkDomain: domain};
    const links = opponents.map(([rival,count]) => {
      const href = pairUrl(name, rival, scope);
      return `<a class="secondary" href="${esc(href)}" data-pair-left="${esc(name)}" data-pair-right="${esc(rival)}" data-pair-domain="${esc(domain)}">vs ${esc(rival)} <small>${count} ${count === 1 ? "block" : "blocks"}</small></a>`;
    }).join("");
    return `<h4>${esc(domain)}${conditions.length && !inRanking ? " · All evidence" : ""}</h4>
      ${conditions.length && inRanking ? `<p class="dialog-meta">Ranking filters · ${esc(conditions.join(" · "))}</p>` : ""}
      <p class="opponent-list">${links}</p>`;
  }).join("")}`;
}

function renderModelCard(restore = null) {
  const {name, papers, query} = modelCard;
  const item = catalogByName.get(name);
  openDialog(name, `<p class="dialog-meta">${modelProvenance(name)}</p>
    ${item?.aliasNotes?.length ? `<p>Names in context: ${item.aliasNotes.map(esc).join(" · ")}</p>` : ""}
    ${item?.aliases.length ? `<p>Registered aliases: ${item.aliases.map(esc).join(", ")}</p>` : ""}
    ${modelOpponentLinks(modelCard)}
    <h3>Benchmark appearances (${papers.length})</h3>
    <label class="filter search">Filter papers<input id="model-paper-search" type="search" placeholder="Title, DOI or arXiv ID" value="${esc(query)}"></label>
    <p id="model-card-count" class="dialog-meta" role="status"></p><div id="model-card-papers"></div>`);
  renderModelCardPapers();
  if (restore) {
    dialog.scrollTop = restore.scrollTop;
    [...dialogBody.querySelectorAll("button[data-paper]")].find(button => button.dataset.paper === restore.id)
      ?.focus({preventScroll: true});
  }
}

function showModel(name, rankingScope = null) {
  dialogRequest++;
  returnToModel = null;
  modelCard = buildModelCard(name, rankingScope);
  renderModelCard();
}

document.addEventListener("toggle", async event => {
  const details = event.target;
  if (!details.open || !dialog.contains(details)) return;
  if (details.matches("details[data-experiment-index]")) {
    const target = details.querySelector("[data-experiment-results]");
    if (target.hasChildNodes()) return;
    const paper = published.find(item => item.id === details.dataset.experimentPaper);
    const experiment = paper?.experiments[Number(details.dataset.experimentIndex)];
    if (experiment) target.innerHTML = experimentTable(experiment, details.dataset.experimentModel, paper);
    return;
  }
  if (!modelCard || !details.matches("details[data-model-paper]")) return;
  const target = details.querySelector("[data-model-tables]");
  if (target.dataset.loaded) return;
  const {name, papers} = modelCard;
  const item = papers.find(candidate => candidate.paper.id === details.dataset.modelPaper);
  if (!item) return;
  target.dataset.loaded = "true";
  target.textContent = "Loading tables…";
  await loadPaperDetails().catch(() => undefined);
  if (dialog.open && target.isConnected) target.innerHTML = item.experiments.map(index => experimentBlock(item.paper, index, name)).join("");
}, true);
function download(fileName, data) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type: "application/json"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
document.addEventListener("change", event => {
  if (event.target.matches("[data-audit-assessment]")) {
    auditTable.assessment = event.target.value;
    auditTable.page = 0;
    updatePaperAuditPage();
    return;
  }
  if (event.target.matches("[data-compare-opponent]")) {
    if (event.target.value && comparisonSelection.size === 1) {
      comparisonSelection.add(event.target.value);
      updateComparisonSelection();
      content.querySelector("#ranking-comparison a").focus({preventScroll:true});
    }
    return;
  }
  if (event.target.matches("[data-compare-model]")) {
    const name = event.target.dataset.compareModel;
    if (event.target.checked && comparisonSelection.size < 2) comparisonSelection.add(name);
    else comparisonSelection.delete(name);
    updateComparisonSelection();
    return;
  }
  if (event.target.matches("[data-pair-select], [data-pair-filter]")) {
    const feedback = content.querySelector("#pair-feedback");
    const changed = [...content.querySelectorAll("[data-pair-select], [data-pair-filter]")].some(input =>
      input.value !== (input.dataset.pairSelect ? activePair[input.dataset.pairSelect] : activePair.scope[input.dataset.pairFilter] || ""));
    feedback.hidden = !changed;
    feedback.textContent = "Choose Compare to update the results and exports below.";
    return;
  }
  if (event.target.matches("[data-analysis-domain]")) {
    selectDomain(event.target.value);
    modelAnalysisMemo.clear();
    paperAuditMemo.clear();
    renderAnalysis(true);
    content.querySelector("[data-analysis-domain]")?.closest("arena-picker")?.querySelector("input")?.focus({preventScroll: true});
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
    const focusedSlider = graphControl === "papers" && event.target === document.activeElement;
    if (graphControl === "mode") graphMode = event.target.value;
    if (graphControl === "domain") selectDomain(event.target.value);
    if (graphControl === "limit") graphNodeLimit = Number(event.target.value);
    if (graphControl === "papers") graphMinimumPapers = Number(event.target.value);
    if (graphControl === "focus") graphFocus = event.target.value;
    renderGraph();
    const control = content.querySelector(`[data-graph-control="${graphControl}"]`);
    if (focusedSlider) control?.focus({preventScroll:true});
    else if (event.target.tagName === "SELECT") control?.closest("arena-picker")?.querySelector("input")?.focus();
    return;
  }
  if (event.target.matches("[data-min-papers]")) {
    minimumPapers = Number(event.target.value);
    rankingPage = 0;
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
  rankingPage = 0;
  renderRankings();
  writeRankingLink();
  content.querySelector(`[data-filter="${key}"]`)?.closest("arena-picker")?.querySelector("input")?.focus();
});
document.addEventListener("input", event => {
  if (event.target.id === "ranking-model-search") {
    rankingQuery = event.target.value;
    rankingPage = 0;
    updateRankingRows();
    return;
  }
  if (event.target.id === "audit-pair-search") {
    auditTable.query = event.target.value;
    auditTable.page = 0;
    updatePaperAuditPage();
    return;
  }
  if (event.target.id === "pair-evidence-search" && activePair) {
    activePair.evidenceQuery = event.target.value;
    activePair.evidencePage = 0;
    updatePairEvidence();
    return;
  }
  if (event.target.dataset.graphControl === "papers") {
    content.querySelector('[data-threshold-number="graph"]').value = event.target.value;
  }
  if (event.target.matches("[data-min-papers]")) {
    content.querySelector('[data-threshold-number="rank"]').value = event.target.value;
  }
  if (event.target.id === "paper-block-search") {
    const words = paperSearchText(event.target.value).split(" ").filter(Boolean);
    const blocks = dialogBody.querySelectorAll("details[data-experiment-search]");
    let visible = 0;
    for (const block of blocks) {
      block.hidden = !words.every(word => block.dataset.experimentSearch.includes(word));
      if (!block.hidden) visible++;
    }
    dialogBody.querySelector("#paper-block-count").textContent = `${visible} of ${blocks.length} blocks`;
    return;
  }
  if (event.target.id === "model-paper-search" && modelCard) {
    modelCard.query = event.target.value;
    modelCard.page = 0;
    renderModelCardPapers();
  }
  if (event.target.id === "model-search") {
    modelSearchQuery = event.target.value;
    modelSearchPage = 0;
    renderModelResults();
  }
});
function focusGraphModel(name, keepKeyboardFocus = false) {
  graphFocus = name;
  renderGraph();
  if (keepKeyboardFocus) {
    const nodes = [...content.querySelectorAll(".graph-node")];
    nodes.find(node => node.dataset.graphModel === name)?.focus({preventScroll: true});
  }
}

document.addEventListener("keydown", event => {
  const node = event.target.closest(".graph-node");
  if (!node || (event.key !== "Enter" && event.key !== " ")) return;
  event.preventDefault();
  focusGraphModel(node.dataset.graphModel, true);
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
  if (graphNode) { focusGraphModel(graphNode.dataset.graphModel, graphNode.classList.contains("graph-node")); return; }
  const graphEdge = event.target.closest("[data-graph-left]");
  if (graphEdge) {
    const scope = {benchmarkDomain: location.hash.startsWith("#graph") ? graphDomain : analysisDomain};
    location.hash = pairUrl(graphEdge.dataset.graphLeft, graphEdge.dataset.graphRight, scope).slice(1);
    return;
  }
  const button = event.target.closest("button");
  if (!button) return;
  if (button.dataset.removeModel) {
    comparisonSelection.delete(button.dataset.removeModel);
    updateComparisonSelection();
    (content.querySelector("[data-remove-model]") || content.querySelector("#ranking-model-search")).focus({preventScroll:true});
    return;
  }
  if (button.dataset.auditPage && analysisPaperId) {
    const direction = button.dataset.auditPage;
    auditTable.page += Number(direction);
    updatePaperAuditPage();
    const next = content.querySelector(`[data-audit-page="${direction}"]:not(:disabled)`)
      || content.querySelector("[data-audit-page]:not(:disabled)");
    next?.focus({preventScroll: true});
    return;
  }
  if (button.dataset.pairEvidencePage && activePair) {
    const direction = button.dataset.pairEvidencePage;
    activePair.evidencePage += Number(direction);
    updatePairEvidence();
    const next = content.querySelector(`[data-pair-evidence-page="${direction}"]:not(:disabled)`)
      || content.querySelector("[data-pair-evidence-page]:not(:disabled)");
    next?.focus({preventScroll: true});
    return;
  }
  if (button.dataset.retryPaper) {
    showPaper(button.dataset.retryPaper, returnToModel);
    return;
  }
  if (button.dataset.modelCardPage && modelCard) {
    const direction = button.dataset.modelCardPage;
    modelCard.page += Number(direction);
    renderModelCardPapers();
    const next = dialogBody.querySelector(`[data-model-card-page="${direction}"]:not(:disabled)`)
      || dialogBody.querySelector("[data-model-card-page]:not(:disabled)");
    next?.focus({preventScroll: true});
    return;
  }
  if (button.dataset.modelPage) {
    const direction = button.dataset.modelPage;
    modelSearchPage += Number(direction);
    renderModelResults();
    const next = content.querySelector(`[data-model-page="${direction}"]:not(:disabled)`)
      || content.querySelector("[data-model-page]:not(:disabled)");
    next?.focus({preventScroll: true});
    return;
  }
  if (button.dataset.rankingPage) {
    const direction = button.dataset.rankingPage;
    rankingPage += Number(direction);
    updateRankingRows();
    const next = content.querySelector(`[data-ranking-page="${direction}"]:not(:disabled)`)
      || content.querySelector("[data-ranking-page]:not(:disabled)");
    next?.focus({preventScroll: true});
    return;
  }
  if (button.dataset.rankingSort) {
    rankingSort = button.dataset.rankingSort;
    rankingPage = 0;
    renderRankings();
    writeRankingLink();
    content.querySelector(`[data-ranking-sort="${rankingSort}"]`).focus();
    return;
  }
  if (button.dataset.rankingMinimum) {
    minimumPapers = Number(button.dataset.rankingMinimum);
    renderRankings();
    writeRankingLink();
    content.querySelector('[data-threshold-number="rank"]')?.focus();
    return;
  }
  const {model, paper, action} = button.dataset;
  if (action === "copy-ranking-link") {
    copyOrShow(button, new URL(rankingLink(), location.href).href, "ranking link", "Link copied");
  }
  if (model) showModel(model, button.closest("#ranking-results") ? {...filters} : null);
  if (paper) showPaper(paper, modelCard && button.closest("#model-card-papers") ?
    {id: paper, scrollTop: dialog.scrollTop} : null);
  if (action === "back-to-model" && modelCard && returnToModel) {
    const restore = returnToModel;
    returnToModel = null;
    renderModelCard(restore);
  }
  if (action === "close") dialog.close();
  if (action === "retry-graph") renderGraph();
  if (action === "copy-graph-link") {
    copyOrShow(button, new URL(graphLink(), location.href).href, "graph link", "Link copied");
  }
  if (action === "clear-graph-focus") {
    focusGraphModel("");
    const input = content.querySelector('[data-graph-control="focus"]')?.closest("arena-picker")?.querySelector("input");
    (input || content.querySelector('[data-action="copy-graph-link"]'))?.focus({preventScroll: true});
  }
  if (action === "copy-analysis-link") {
    const url = new URL(location.href);
    const section = button.dataset.analysisSection || "";
    url.hash = analysisLink(section);
    copyOrShow(button, url.href, section ? "audit link" : "report link", "Link copied");
  }
  if (action === "analyze-model") {
    analysisSection = "";
    const name = content.querySelector("[data-analysis-model]").value;
    if (name) { analysisModelName = name; renderAnalysis(true); }
    else content.querySelector("#model-analysis-result").innerHTML = '<div class="panel empty">Choose a model to analyze.</div>';
    content.querySelector("#model-analysis-result").focus();
  }
  if (action === "analyze-paper") {
    const id = content.querySelector("[data-analysis-paper]").value;
    if (id !== analysisPaperId) resetAuditTable();
    analysisPaperId = id;
    analysisSection = id ? "paper" : "";
    renderAnalysis(true);
    content.querySelector("#paper-analysis-result").focus();
  }
  if (action === "reset") {
    comparisonSelection.clear();
    Object.assign(filters, {benchmarkDomain: filters.benchmarkDomain, task: "", dataset: "", preprocessing: "", evalProtocol: "", protocol: "", metric: "", population: ""});
    rankingSort = "conservative";
    minimumPapers = 1;
    rankingQuery = "";
    rankingPage = 0;
    renderRankings();
    writeRankingLink();
    content.querySelector('[data-action="reset"]').focus();
  }
  if (action === "export") loadPaperDetails().then(() => download("recsearch-arena-corpus.json", {papers: published.map(paper => ({...paper, ...paperSources(paper), experiments: paper.experiments.map(experiment => ({...experimentDimensions(experiment, paper.id), sourceTableUrl: sourceTableUrl(paper, experiment)}))})), models: catalog}));
  if (action === "find-pair-evidence") content.querySelector("#pair-evidence-search")?.focus();
  if (action === "view-pair-evidence") {
    const heading = content.querySelector("#evidence-heading");
    heading.focus({preventScroll:true});
    heading.scrollIntoView({block:"start"});
  }
  if (action === "clear-pair-filters" && activePair) {
    const {left, right, scope, evidenceQuery} = activePair;
    applyPairLink(pairUrl(left, right, {benchmarkDomain: scope.benchmarkDomain, evidence: evidenceQuery, excludeWork: scope.excludeWork}));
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
    if (activePair?.scope.excludeWork) scope.excludeWork = activePair.scope.excludeWork;
    if (left === activePair?.left && right === activePair.right) scope.evidence = activePair.evidenceQuery;
    applyPairLink(pairUrl(left, right, scope));
  }
  if ((action === "export-pair" || action === "export-recall") && activePair) {
    const ranges = action === "export-recall";
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([ranges ? recallCsv(activePair) : pairCsv(activePair)], {type: "text/csv"}));
    link.download = `${activePair.left}-vs-${activePair.right}${ranges ? "-ranks" : ""}.csv`.replaceAll(/[^a-z0-9.-]+/gi, "-"); link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
  if (action === "copy-latex" && activePair) copyOrShow(button, pairLatex(activePair), "LaTeX table", "LaTeX copied");
  if (action === "copy-pair-link" && activePair) copyOrShow(button, pairShareUrl(), "comparison link", "Link copied");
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
  let headingTarget = null;
  const focusHeading = () => {
    document.querySelector("#page-title").focus({preventScroll:true});
    window.scrollTo(0, 0);
  };
  document.addEventListener("click", event => {
    if (event.defaultPrevented || event.button !== 0 || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const link = event.target.closest('nav a[href^="#"], footer a[href^="#"], .brand[href^="#"]');
    if (!link) return;
    if (link.hash === location.hash) focusHeading();
    else headingTarget = link.hash;
  });
  window.addEventListener("hashchange", event => {
    const focusView = headingTarget === location.hash;
    headingTarget = null;
    render();
    if (focusView) focusHeading();
    else if (location.hash.startsWith("#pairs") && !new URL(event.oldURL).hash.startsWith("#pairs")) {
      window.scrollTo(0, 0);
    }
  });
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
