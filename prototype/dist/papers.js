const coverageLabels = {
  previously_indexed: "Outside current selection", queued: "Available", assigned: "Assigned", extracted: "Extracted", reference_only: "Reference only",
  no_eligible_results: "No eligible results", needs_review: "Needs review", version_review: "Check versions",
  partial_review: "Extracted with open reviews",
};
const coverageRankingLabels = {ranked: "In ranking", Search: "Search", Recommendation: "Recommendation", not_ranked: "Not in ranking"};
const coverageFilters = {query: "", venue: "", year: "", status: "", ranking: "", collection: ""};
const coverageFacetTitles = {venue:"Source", year:"Year", status:"Status", ranking:"Ranking", collection:"Collection"};
const workPageSize = 40;
let coveragePage = 0;
let coverageRows;
let coverageLoading;
let coverageLoadAttempt = 0;
let filteredWorks = [];

function workStatus(work) {
  const versions = work.versions;
  if (versions.some(v => v.possibleVersions?.length)) return "version_review";
  for (const status of ["needs_review", "extracted", "reference_only", "no_eligible_results"]) {
    if (versions.some(v => v.status === status)) {
      if (status === "extracted" && versions.some(v => v.scopedReview)) return "partial_review";
      return status;
    }
  }
  if (work.owner) return "assigned";
  return versions.every(v => v.status === "previously_indexed") ? "previously_indexed" : "queued";
}

function coverageLink(path) {
  return location.protocol === "file:" || ["localhost", "127.0.0.1"].includes(location.hostname)
    ? "../../" + path : "./" + path;
}

function paperSearchText(value) {
  return String(value ?? "").normalize("NFKD").toLowerCase()
    .replace(/\p{M}/gu, "").replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}

function paperIdentifier(value) {
  let text = String(value ?? "").trim().normalize("NFKC").toLowerCase();
  try { text = decodeURIComponent(text).toLowerCase(); } catch { /* Leave malformed escapes as typed. */ }
  const arxiv = text.match(/^(?:arxiv:\s*|(?:https?:\/\/)?(?:(?:www|export)\.)?arxiv\.org\/(?:abs|pdf|html)\/)?(\d{4}\.\d{4,5}|[a-z][a-z.-]*\/\d{7})(?:v\d+)?(?:\.pdf)?\/?(?:[?#].*)?$/);
  if (arxiv) return "arxiv:" + arxiv[1];
  const doi = text.match(/^(?:doi:\s*|(?:https?:\/\/)?(?:dx\.)?doi\.org\/|https?:\/\/[^/\s]+\/doi\/(?:abs\/|full\/|pdf\/|epdf\/)?)?(10\.\d{4,9}\/[^?#\s]+)(?:[?#].*)?$/);
  return doi ? "doi:" + doi[1] : "";
}

function prepareCoverage() {
  const library = new Set(published.map(p => p.id));
  const rankingBySource = new Map();
  for (const {paper, source, experiment} of entries()) {
    if (!rankingBySource.has(source.id)) rankingBySource.set(source.id, new Map());
    rankingBySource.get(source.id).set(experiment.benchmarkDomain, paper.id);
  }
  return window.paperWorkIndex.map(work => {
    const versions = work.versions.map(v => {
      const terraDraft = terraEvidenceDigest && v.status === "queued" ? globalThis.terraEvidence?.coverage[v.id] : null;
      const rankingTargets = [...(rankingBySource.get(v.libraryId || v.id) || [])]
        .map(([domain, paper]) => ({domain, paper}));
      return {...v, ...(terraDraft ? {status: "needs_review", terraDraft} : {}),
        library: library.has(v.libraryId || v.id), rankingTargets};
    });
    const rankingDomains = [...new Set(versions.flatMap(v => v.rankingTargets.map(target => target.domain)))].sort();
    return {...work, versions, title: versions[0].title, status: workStatus({...work, versions}),
      ranked: rankingDomains.length > 0, rankingDomains,
      terraRanked: versions.some(v => v.terraDraft && v.rankingTargets.length),
      identifiers: new Set([work.id, ...versions.flatMap(v => [v.id, v.url])].map(paperIdentifier).filter(Boolean)),
      searchTitle: paperSearchText(versions[0].title),
      search: paperSearchText([work.id, ...versions.flatMap(v => [v.id, v.title, v.url])].join(" "))};
  }).sort((a, b) => a.title.localeCompare(b.title) || a.id.localeCompare(b.id));
}

function coverageSelect(key, label) {
  return `<label class="filter">${label}<arena-picker><select aria-label="${label}" data-coverage="${key}"><option value="">All</option></select></arena-picker></label>`;
}

function matchesCoverageVersion(version, omitted) {
  return (omitted === "venue" || !coverageFilters.venue || version.venue === coverageFilters.venue) &&
    (omitted === "year" || !coverageFilters.year || String(version.year) === coverageFilters.year) &&
    (omitted === "collection" || !coverageFilters.collection || version.matchedBy?.length > 0);
}

function matchesCoverageRanking(work) {
  const value = coverageFilters.ranking;
  if (!value) return true;
  if (value === "ranked") return work.ranked;
  if (value === "not_ranked") return !work.ranked;
  return work.rankingDomains.includes(value);
}

function coverageFacet(works, key) {
  const counts = new Map();
  for (const work of works) {
    if (key !== "status" && coverageFilters.status && work.status !== coverageFilters.status) continue;
    if (key !== "ranking" && !matchesCoverageRanking(work)) continue;
    const versions = work.versions.filter(version => matchesCoverageVersion(version, key));
    if (!versions.length) continue;
    const values = key === "status" ? [work.status] : key === "ranking" ?
      (work.ranked ? ["ranked", ...work.rankingDomains] : ["not_ranked"]) : new Set(versions.map(version =>
      key === "venue" ? version.venue : key === "year" ? String(version.year || "") :
      version.matchedBy?.length ? "screened" : ""));
    for (const value of values) if (value) counts.set(value, (counts.get(value) || 0) + 1);
  }
  return counts;
}

function renderCoverageFacets(works) {
  for (const select of document.querySelectorAll("[data-coverage]")) {
    const key = select.dataset.coverage;
    const counts = coverageFacet(works, key);
    const selected = coverageFilters[key];
    if (selected && !counts.has(selected)) counts.set(selected, 0);
    const values = key === "ranking" ? Object.keys(coverageRankingLabels).filter(value => counts.has(value)) :
      [...counts.keys()].sort((a,b) => key === "year" ? b.localeCompare(a) : a.localeCompare(b));
    select.innerHTML = '<option value="">All</option>' + values.map(value => {
      const label = key === "status" ? coverageLabels[value] : key === "ranking" ? coverageRankingLabels[value] :
        key === "collection" ? "arXiv recommendation candidates" : value;
      return `<option value="${esc(value)}" ${selected === value ? "selected" : ""} data-display="${esc(label)}">${esc(label)} (${counts.get(value).toLocaleString("en")})</option>`;
    }).join("");
    select.parentElement.setChoices(null);
    select.parentElement.sync();
  }
}

function readCoverageLink() {
  const search = location.hash.split("?")[1];
  if (search === undefined) return;
  const params = new URLSearchParams(search);
  for (const key of Object.keys(coverageFilters)) {
    coverageFilters[key] = params.get(key === "query" ? "q" : key) || "";
  }
  const page = Number(params.get("page"));
  coveragePage = Number.isSafeInteger(page) && page > 1 ? page - 1 : 0;
}

function writeCoverageLink() {
  if (!window.history?.replaceState || location.hash.split("?")[0] !== "#papers") return;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(coverageFilters)) {
    if (value) params.set(key === "query" ? "q" : key, value);
  }
  if (coveragePage > 0) params.set("page", String(coveragePage + 1));
  const hash = params.size ? "#papers?" + params : "#papers";
  if (location.hash !== hash) window.history.replaceState(null, "", hash);
}

async function renderPapers() {
  if (!coverageRows) {
    content.innerHTML = '<p class="empty" role="status">Loading paper index…</p>';
    if (!coverageLoading && Array.isArray(window.paperWorkIndex)) coverageLoading = Promise.resolve();
    if (!coverageLoading) coverageLoading = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      const retry = coverageLoadAttempt ? `&retry=${coverageLoadAttempt}` : "";
      script.src = `paper-index.js?v=20261215a${retry}`;
      const unavailable = () => { script.remove(); reject(new Error("Index unavailable")); };
      script.onload = () => Array.isArray(window.paperWorkIndex) ? resolve() : unavailable();
      script.onerror = unavailable;
      document.head.append(script);
    });
    try {
      await coverageLoading;
      coverageRows = prepareCoverage();
    } catch {
      coverageLoading = null;
      coverageLoadAttempt++;
      if (location.hash.split("?")[0] === "#papers") content.innerHTML = '<p class="empty" role="status">Could not load the index. <button class="secondary" data-coverage-retry>Retry</button></p>';
      return;
    }
  }
  if (location.hash.split("?")[0] !== "#papers") return;
  const versions = coverageRows.flatMap(w => w.versions);
  const venues = unique(versions.map(v => v.venue));
  const years = unique(versions.map(v => String(v.year))).reverse();
  readCoverageLink();
  if (!venues.includes(coverageFilters.venue)) coverageFilters.venue = "";
  if (!years.includes(coverageFilters.year)) coverageFilters.year = "";
  if (!Object.hasOwn(coverageLabels, coverageFilters.status)) coverageFilters.status = "";
  if (!Object.hasOwn(coverageRankingLabels, coverageFilters.ranking)) coverageFilters.ranking = "";
  if (coverageFilters.collection !== "screened") coverageFilters.collection = "";
  const venueStats = conferenceStats().map(row => `<tr><th>${esc(row.label)}</th><td>${row.total}</td><td>${row.ranking}</td><td>${row.evidenceOnly}</td></tr>`).join("");
  content.innerHTML = `<section class="panel library coverage-library"><div class="panel-heading"><div><h2>Paper index</h2><p>${coverageRows.length.toLocaleString()} works · ${versions.length.toLocaleString()} source records</p></div>
    <div class="library-actions"><button class="secondary" data-coverage-csv>Export filtered CSV</button><button class="secondary" data-action="export">Export corpus JSON</button><a class="secondary" href="recsys-2026-index.json" download>RecSys 2026 index</a></div></div>
    <div class="coverage-filters"><label class="filter">Search<input type="search" id="coverage-search" placeholder="Title, DOI or arXiv ID" value="${esc(coverageFilters.query)}"></label>
    ${Object.entries(coverageFacetTitles).map(([key, label]) => coverageSelect(key, label)).join("")}
    <button class="secondary" type="button" data-coverage-clear>Clear filters</button></div>
    <div id="coverage-results"></div></section>
    <details class="panel coverage-summary"><summary>Coverage of the published corpus</summary><div class="scroll"><table>
    <thead><tr><th>Source</th><th>Library records</th><th>In ranking</th><th>Evidence only</th></tr></thead>
    <tbody>${venueStats}</tbody></table></div></details>`;
  renderCoverageResults();
}

function sourceInventory(id) {
  const review = window.arenaSourceInventories?.[id];
  const copy = window.arenaSourceNotes?.supplements[id];
  if (copy) {
    const reading = copy.mode === "blind"
      ? "Two agents independently recovered the same " + copy.count + " scores from the page images and plain text."
      : "An agent checked " + copy.count + " scores against the PDF with Arena values visible.";
    return `<details class="evidence"><summary>Source audit · ${esc(copy.key)} · Copy with publication DOI</summary>
      <p>${sourceLink(copy.url, copy.table + " · PDF p. " + copy.page)} · ${esc(reading)}</p>
      <small>Later source check · Recorded columns only. Conditions and other tables may still need review.</small>
      <small>PDF SHA-256 · <code>${esc(copy.sha256)}</code></small></details>`;
  }
  if (!review) return "";
  const editions = {"arxiv": "Pinned arXiv PDF", "repository-copy": "Copy with publication DOI",
    "linked-preprint": "Alternate preprint", "web-text": "Publisher text only"};
  const entries = review.panels.map(p => {
    const link = sourceLink(review.url + "#page=" + p.page, p.name + " · p. " + p.page);
    const status = p.excluded || "Example pair · " + p.labels.join(" vs ") + " · " + p.values.join(" / ") + " · " + p.metric;
    return `<li>${link} · ${esc(status)}</li>`;
  });
  return `<details class="evidence"><summary>Source audit · ${esc(review.key)} · ${esc(editions[review.edition])}</summary>
    <p>${sourceLink(review.url, "Open source")} · ${esc(review.reason)}</p>
    ${entries.length ? `<ul>${entries.join("")}</ul>` : ""}
    <small>Two automated inventories. An example checks two values, not the full table.</small></details>`;
}

function versionRow(v) {
  const analysis = window.arenaPublicRelease ? "" : v.terraDraft ? " · " + sourceLink("./" + v.terraDraft.path, "Terra review file")
    : v.extraction ? ` · <a href="${esc(coverageLink(v.extraction))}" target="_blank" rel="noopener">Extraction JSON</a>` : "";
  const tables = v.library ? ` · <button class="text-button" data-paper="${esc(v.libraryId || v.id)}">View evidence</button>` : "";
  const ranking = v.rankingTargets?.length ? " · Ranked: " + v.rankingTargets.map(({domain, paper}) => {
    const params = new URLSearchParams({benchmarkDomain: domain, paper, section: "paper"});
    return `<a href="#analysis?${esc(params)}" aria-label="Audit in ${esc(domain)}">${esc(domain)} audit</a>`;
  }).join(" / ") : v.library ? " · Evidence only" : "";
  return `<div class="coverage-version">${sourceLink(v.url, v.venue + " " + v.year) || esc(v.venue + " " + v.year)} · ${esc(v.id)} · ${esc(v.status === "queued" ? "No extraction for this version" : coverageLabels[v.scopedReview ? "partial_review" : v.status] || v.status)}${analysis}${tables}${ranking}${sourceInventory(v.id)}
    ${v.possibleVersions?.length ? `<small>Possible matches: ${v.possibleVersions.map(id => esc(id)).join(", ")}</small>` : ""}</div>`;
}

function renderCoverageResults() {
  const identifier = paperIdentifier(coverageFilters.query);
  const words = paperSearchText(coverageFilters.query).split(" ").filter(Boolean);
  const matches = coverageRows.filter(work => identifier ? work.identifiers.has(identifier) :
    words.every(word => work.search.includes(word)));
  filteredWorks = matches.filter(work => (!coverageFilters.status || work.status === coverageFilters.status) &&
    matchesCoverageRanking(work) && work.versions.some(version => matchesCoverageVersion(version)));
  renderCoverageFacets(matches);
  if (!identifier && words.length > 1) {
    const phrase = words.join(" ");
    const matchesTitle = work => Number(work.searchTitle.includes(phrase));
    filteredWorks.sort((a, b) => matchesTitle(b) - matchesTitle(a));
  }
  const pages = Math.max(1, Math.ceil(filteredWorks.length / workPageSize));
  coveragePage = Math.max(0, Math.min(coveragePage, pages - 1));
  writeCoverageLink();
  document.querySelector("[data-coverage-clear]").disabled = !Object.values(coverageFilters).some(Boolean);
  const page = filteredWorks.slice(coveragePage * workPageSize, (coveragePage + 1) * workPageSize);
  const rows = page.map(w => `<tr><td><strong>${esc(w.title)}</strong>${w.versions.map(versionRow).join("")}</td>
    <td>${esc(coverageLabels[w.status])}</td><td>${w.issue ? sourceLink(w.issue, w.owner) : "—"}</td><td>${w.ranked ? esc(w.rankingDomains.join(" / ")) + (w.terraRanked ? " · Terra" : "") : "No"}</td></tr>`).join("");
  document.querySelector("#coverage-results").innerHTML = `<div class="coverage-pages"><span role="status">${filteredWorks.length.toLocaleString()} matching ${filteredWorks.length === 1 ? "work" : "works"} · Page ${coveragePage + 1} of ${pages}</span>
    <button class="secondary" data-coverage-page="-1" ${coveragePage === 0 ? "disabled" : ""}>Previous</button>
    <button class="secondary" data-coverage-page="1" ${coveragePage + 1 >= pages ? "disabled" : ""}>Next</button></div>
    ${rows ? `<div class="scroll"><table class="coverage-table"><thead><tr><th>Work and versions</th><th>Status</th><th>Owner</th><th>In ranking</th></tr></thead><tbody>${rows}</tbody></table></div>` : '<p class="empty">No works match these filters.</p>'}`;
}

function coverageCsv(works) {
  const rows = [["work_id", "title", "versions", "sources", "years", "status", "owner", "issue", "in_ranking", "extractions", "ranking_domains", "ranked_versions"]];
  for (const w of works) rows.push([w.id, w.title, w.versions.map(v => v.id).join(" | "),
    w.versions.map(v => v.venue).join(" | "), w.versions.map(v => v.year).join(" | "), w.status, w.owner || "", w.issue || "",
    w.ranked, w.versions.map(v => v.extraction || v.terraDraft?.path).filter(Boolean).join(" | "),
    w.rankingDomains.join(" | "), w.versions.filter(v => v.rankingTargets.length)
      .map(v => v.id + " (" + v.rankingTargets.map(target => target.domain).join(", ") + ")").join(" | ")]);
  return rows.map(row => row.map(value => {
    const text = String(value).replace(/^([=+@\-\t\r])/, "'$1");
    return '"' + text.replaceAll('"', '""') + '"';
  }).join(",")).join("\r\n");
}

document.addEventListener("input", event => {
  if (event.target.id !== "coverage-search") return;
  coverageFilters.query = event.target.value;
  coveragePage = 0;
  renderCoverageResults();
});
document.addEventListener("change", event => {
  const key = event.target.dataset.coverage;
  if (!key) return;
  coverageFilters[key] = event.target.value;
  coveragePage = 0;
  renderCoverageResults();
});
document.addEventListener("click", event => {
  const button = event.target.closest("button");
  if (!button) return;
  if (button.hasAttribute("data-coverage-retry")) renderPapers().then(() => {
    if (location.hash.split("?")[0] !== "#papers" || document.activeElement !== document.body) return;
    document.querySelector("#coverage-search, [data-coverage-retry]")?.focus({preventScroll:true});
  });
  if (button.hasAttribute("data-coverage-clear")) {
    for (const key of Object.keys(coverageFilters)) coverageFilters[key] = "";
    coveragePage = 0;
    writeCoverageLink();
    renderPapers().then(() => document.querySelector("#coverage-search")?.focus({preventScroll: true}));
  }
  if (button.dataset.coveragePage) {
    coveragePage += Number(button.dataset.coveragePage);
    renderCoverageResults();
    const next = document.querySelector(`[data-coverage-page="${button.dataset.coveragePage}"]:not(:disabled)`)
      || document.querySelector("[data-coverage-page]:not(:disabled)");
    next?.focus({preventScroll: true});
  }
  if (button.hasAttribute("data-coverage-csv")) {
    const link = document.createElement("a");
    const url = URL.createObjectURL(new Blob([coverageCsv(filteredWorks)], {type: "text/csv;charset=utf-8"}));
    link.href = url;
    link.download = "arena-paper-index.csv";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
});
