const coverageLabels = {
  previously_indexed: "Outside current selection", queued: "Available", assigned: "Assigned", extracted: "Extracted", reference_only: "Reference only",
  no_eligible_results: "No eligible results", needs_review: "Needs review", version_review: "Check versions",
  partial_review: "Extracted with open reviews",
};
const coverageFilters = {query: "", venue: "", year: "", status: "", collection: ""};
const workPageSize = 40;
let coveragePage = 0;
let coverageRows;
let coverageLoading;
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

function prepareCoverage() {
  const library = new Set(published.map(p => p.id));
  const ranked = new Set(entries().filter(({source, experiment}) =>
    comparisonRows(source, experiment).size >= 2
  ).map(({source}) => source.id));
  return window.paperWorkIndex.map(work => {
    const versions = work.versions.map(v => {
      const terraDraft = terraEvidenceDigest && v.status === "queued" ? globalThis.terraEvidence?.coverage[v.id] : null;
      return {...v, ...(terraDraft ? {status: "needs_review", terraDraft} : {}),
        library: library.has(v.libraryId || v.id)};
    });
    return {...work, versions, title: versions[0].title, status: workStatus({...work, versions}),
      ranked: versions.some(v => ranked.has(v.libraryId || v.id)),
      terraRanked: versions.some(v => v.terraDraft && ranked.has(v.libraryId || v.id)),
      search: versions.map(v => [v.id, v.title, v.url].join(" ")).join(" ").normalize("NFKC").toLowerCase()};
  }).sort((a, b) => a.title.localeCompare(b.title) || a.id.localeCompare(b.id));
}

function coverageSelect(key, label, options) {
  return `<label class="filter">${label}<arena-picker><select aria-label="${esc(label)}" data-coverage="${key}"><option value="">All</option>${options.map(([id, name]) =>
    `<option value="${esc(id)}" ${coverageFilters[key] === id ? "selected" : ""}>${esc(name)}</option>`).join("")}</select></arena-picker></label>`;
}

async function renderPapers() {
  if (!coverageRows) {
    content.innerHTML = '<p class="empty" role="status">Loading paper index…</p>';
    if (!coverageLoading && window.paperWorkIndex) coverageLoading = Promise.resolve();
    if (!coverageLoading) coverageLoading = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "paper-index.js?v=20261215a";
      script.onload = resolve;
      script.onerror = () => { script.remove(); reject(new Error("Index unavailable")); };
      document.head.append(script);
    });
    try {
      await coverageLoading;
      coverageRows = prepareCoverage();
    } catch {
      coverageLoading = null;
      if (location.hash.split("?")[0] === "#papers") content.innerHTML = '<p class="empty">Could not load the index. <button data-coverage-retry>Retry</button></p>';
      return;
    }
  }
  if (location.hash.split("?")[0] !== "#papers") return;
  const versions = coverageRows.flatMap(w => w.versions);
  const venues = unique(versions.map(v => v.venue));
  const years = unique(versions.map(v => String(v.year))).reverse();
  const statuses = Object.entries(coverageLabels);
  const venueStats = conferenceStats().map(row => `<tr><th>${esc(row.label)}</th><td>${row.total}</td><td>${row.ranking}</td><td>${row.evidenceOnly}</td></tr>`).join("");
  content.innerHTML = `<section class="panel library"><div class="panel-heading"><div><h2>Paper index</h2><p>${coverageRows.length.toLocaleString()} works · ${versions.length.toLocaleString()} source records</p></div>
    <div class="library-actions"><button class="secondary" data-coverage-csv>Export filtered CSV</button><button class="secondary" data-action="export">Export corpus JSON</button><a class="secondary" href="recsys-2026-index.json" download>RecSys 2026 index</a></div></div>
    <div class="coverage-filters"><label class="filter">Search<input type="search" id="coverage-search" placeholder="Title, DOI or arXiv ID" value="${esc(coverageFilters.query)}"></label>
    ${coverageSelect("venue", "Source", venues.map(x => [x, x]))}${coverageSelect("year", "Year", years.map(x => [x, x]))}${coverageSelect("status", "Status", statuses)}
    ${coverageSelect("collection", "Collection", [["screened", "arXiv recommendation candidates"]])}</div>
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
  return `<div class="coverage-version">${sourceLink(v.url, v.venue + " " + v.year) || esc(v.venue + " " + v.year)} · ${esc(v.id)} · ${esc(v.status === "queued" ? "No extraction for this version" : coverageLabels[v.scopedReview ? "partial_review" : v.status] || v.status)}${analysis}${tables}${sourceInventory(v.id)}
    ${v.possibleVersions?.length ? `<small>Possible matches: ${v.possibleVersions.map(id => esc(id)).join(", ")}</small>` : ""}</div>`;
}

function renderCoverageResults() {
  const query = coverageFilters.query.trim().normalize("NFKC").toLowerCase();
  filteredWorks = coverageRows.filter(w => (!query || w.search.includes(query)) &&
    (!coverageFilters.status || w.status === coverageFilters.status) &&
    w.versions.some(v => (!coverageFilters.venue || v.venue === coverageFilters.venue) &&
      (!coverageFilters.year || String(v.year) === coverageFilters.year) &&
      (!coverageFilters.collection || v.matchedBy?.length)));
  const pages = Math.max(1, Math.ceil(filteredWorks.length / workPageSize));
  coveragePage = Math.max(0, Math.min(coveragePage, pages - 1));
  const page = filteredWorks.slice(coveragePage * workPageSize, (coveragePage + 1) * workPageSize);
  const rows = page.map(w => `<tr><td><strong>${esc(w.title)}</strong>${w.versions.map(versionRow).join("")}</td>
    <td>${esc(coverageLabels[w.status])}</td><td>${w.issue ? sourceLink(w.issue, w.owner) : "—"}</td><td>${w.terraRanked ? "Yes · Terra" : w.ranked ? "Yes" : "No"}</td></tr>`).join("");
  document.querySelector("#coverage-results").innerHTML = `<div class="coverage-pages"><span role="status">${filteredWorks.length.toLocaleString()} matching ${filteredWorks.length === 1 ? "work" : "works"} · Page ${coveragePage + 1} of ${pages}</span>
    <button class="secondary" data-coverage-page="-1" ${coveragePage === 0 ? "disabled" : ""}>Previous</button>
    <button class="secondary" data-coverage-page="1" ${coveragePage + 1 >= pages ? "disabled" : ""}>Next</button></div>
    ${rows ? `<div class="scroll"><table class="coverage-table"><thead><tr><th>Work and versions</th><th>Status</th><th>Owner</th><th>In ranking</th></tr></thead><tbody>${rows}</tbody></table></div>` : '<p class="empty">No works match these filters.</p>'}`;
}

function coverageCsv(works) {
  const rows = [["work_id", "title", "versions", "sources", "years", "status", "owner", "issue", "in_ranking", "extractions"]];
  for (const w of works) rows.push([w.id, w.title, w.versions.map(v => v.id).join(" | "),
    w.versions.map(v => v.venue).join(" | "), w.versions.map(v => v.year).join(" | "), w.status, w.owner || "", w.issue || "",
    w.ranked, w.versions.map(v => v.extraction || v.terraDraft?.path).filter(Boolean).join(" | ")]);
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
  if (button.hasAttribute("data-coverage-retry")) renderPapers();
  if (button.dataset.coveragePage) {
    coveragePage += Number(button.dataset.coveragePage);
    renderCoverageResults();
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
