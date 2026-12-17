function normalizeLabel(label) {
  return String(label ?? "").normalize("NFKC").toLowerCase().replace(/[^a-z0-9+]/g, "");
}

// A reported model is an identity. Typography and variant suffixes can be meaningful.
const identity = name => typeof name === "string" ? name.normalize("NFC").trim() : "";
// Only registered spellings are interchangeable. Punctuation such as ★, + or
// a version suffix is part of every other model's identity.
function spellingGroups(groups) {
  const spellings = new Map();
  for (const [name, ...forms] of groups) {
    for (const form of [name, ...forms]) {
      const key = form.toLowerCase();
      if (spellings.has(key) && spellings.get(key) !== name) throw new Error("Ambiguous spelling: " + form);
      spellings.set(key, name);
    }
  }
  return spellings;
}
const modelSpellings = spellingGroups([
  ["S³-Rec", "S3-Rec", "S3Rec", "S^3-Rec"],
  ["BGE-M3"], ["multilingual-e5-large"], ["SPLADE-v3"], ["SPLADE++"], ["ColBERTv2", "ColBERT v2", "ColBERT-v2"],
  ["E5-base-v2"], ["E5-large-v2"], ["E5-large"], ["E5-base"], ["E5-small"], ["bge-reranker-v2-m3"],
  ["bge-base-en-v1.5"], ["embeddinggemma-300m"], ["all-MiniLM-L6-v2"], ["Qwen3-Embedding"], ["gpt-oss-120b"],
  ["monoT5"], ["BM25+RM3", "BM25 + RM3"], ["TF-IDF", "TFIDF"],
  ["BPR-MF", "BPRMF"], ["ItemKNN", "Item-KNN"], ["UserKNN", "User-KNN"], ["SR-GNN", "SRGNN"],
  ["DCNv2", "DCN-v2", "DCN_V2"], ["TIFU-KNN", "TIFUKNN"], ["MultiVAE", "Multi-VAE", "MultVAE", "Mult-VAE"],
  ["LC-Rec", "LCRec"], ["LLM-ESR", "LLMESR"], ["TALLRec"], ["iALS"], ["Atten-Mixer", "AttenMixer"],
]);
const canonicalModel = name => modelSpellings.get(name.toLowerCase()) ?? name;
const declaredModels = new Set(catalog.map(item => identity(item.name)));
const aliasTargets = new Map();
const reviewedAliases = new Map();
for (const item of catalog) {
  for (const alias of [item.name, ...item.aliases]) {
    const key = identity(alias).toLowerCase();
    if (!aliasTargets.has(key)) aliasTargets.set(key, new Set());
    aliasTargets.get(key).add(item.name);
    if (item.reviewedAliases) {
      if (!reviewedAliases.has(key)) reviewedAliases.set(key, new Set());
      reviewedAliases.get(key).add(item.name);
    }
  }
}
function modelName(row) {
  if (Object.hasOwn(row, "model")) {
    const name = canonicalModel(identity(row.model));
    if (!name || declaredModels.has(name)) return name;
    const verified = reviewedAliases.get(name.toLowerCase());
    return verified?.size === 1 ? canonicalModel(verified.values().next().value) : name;
  }
  const label = canonicalModel(identity(row.label));
  if (declaredModels.has(label)) return label;
  const targets = aliasTargets.get(label.toLowerCase());
  return targets ? (targets.size === 1 ? canonicalModel(targets.values().next().value) : "") : label;
}
function isRankableResult(paper, row) {
  // The hand-curated legacy JS corpus encodes identities in the label field.
  return row.rankingEligible !== false && Number.isFinite(row.value) &&
    (!paper.agentExtraction || Object.hasOwn(row, "model")) && Boolean(modelName(row));
}
const blockCache = new WeakMap();
// This only describes the rows the library has. A missing method or entire
// table in the source PDF is outside its scope.
function rowRetention(source, experiment) {
  const rows = comparisonRows(source, experiment);
  if (!rows.size) return null;
  const stored = experiment.results.map(row => row.value).filter(Number.isFinite);
  const kept = [...rows.values()].map(row => row.value);
  const better = experiment.direction === "higher" ? Math.max : Math.min;
  const bestStored = stored.reduce((a, b) => better(a, b));
  const bestRanked = kept.reduce((a, b) => better(a, b));
  const tied = stored.filter(v => v === bestStored).length;
  return {stored: stored.length, ranked: kept.length, dropped: stored.length - kept.length,
    bestStored, bestRanked, topTied: tied > 1, topRowsLost: tied - kept.filter(v => v === bestStored).length,
    strictDrop: bestStored !== bestRanked};
}
// Some comparisons join rows printed in different tables of the same PDF.
function scoreLocator(experiment, row) {
  if (!Number.isSafeInteger(row?.sourcePage) || row.sourcePage < 1 ||
      !row.sourceTable || !experiment.sourceTableUrl?.startsWith("https://")) return null;
  const url = experiment.sourceTableUrl.split("#")[0] + "#page=" + row.sourcePage;
  return {url, page: row.sourcePage, table: row.sourceTable};
}
function comparisonRows(source, experiment) {
  if (!blockCache.has(source)) blockCache.set(source, new WeakMap());
  const sourceCache = blockCache.get(source);
  if (sourceCache.has(experiment)) return sourceCache.get(experiment);
  const rows = new Map(), conflicts = new Set();
  if (["higher", "lower"].includes(experiment.direction) && experiment.rankingEligible !== false) {
    for (const row of experiment.results) {
      if (!isRankableResult(source, row)) continue;
      const name = modelName(row);
      if (rows.has(name) && rows.get(name).value !== row.value) conflicts.add(name);
      else rows.set(name, row);
    }
    for (const name of conflicts) rows.delete(name);
  }
  sourceCache.set(experiment, rows);
  return rows;
}
function comparisonPoint(experiment, left, right) {
  if (left.value === right.value) return 0.5;
  return Number(experiment.direction === "lower" ? left.value < right.value : left.value > right.value);
}
const dimensionAliases = {
  metric: spellingGroups([
    ["Macro-F1", "Macro F1", "MacroF1", "Macro_F1"], ["BERTScore-F1", "BERTScore F1", "BERTScore_F1", "BERTScoreF1"], ["LogLoss", "Log loss", "Log-loss", "Log_loss"],
    ["GAUC"], ["ROC-AUC", "ROC AUC"], ["Spearman rho", "SpearmanRho"], ["Kendall tau", "KendallTau"],
  ]),
  preprocessing: spellingGroups([
    ["5-core item filtering + sessions with at least 2 items", "5-core item filtering + sessions of length 1 removed"],
    ...[3,5,10,15,20].map(n => ["Minimum " + n + " user interactions", "Minimum " + n + " interactions per user"]),
    ["Minimum 5 item interactions", "Minimum 5 interactions per item"],
  ]),
  evalProtocol: spellingGroups([
    ["Per-user temporal split", "Per-user chronological split", "Per-user chronological split (paper-defined)"],
    ["Per-user chronological 80/10/10 split", "Per-user temporal split (8:1:1)", "Per-user chronological 8:1:1 train/val/test split", "Per-user chronological 8:1:1 train/validation/test split"],
    ["Chronological 80/10/10 split", "Chronological 8:1:1 split", "Chronological 8:1:1 train/validation/test split", "Chronological 8:1:1 train/valid/test split (paper-defined)"],
    ["Per-user random 80/10/10 split of interactions", "Per-user random 8:1:1 train/val/test split"],
    ["Random split 80/10/10", "Random split 8:1:1 (train/validation/test)", "Random split 0.8/0.1/0.1 (train/validation/test)", "Random split 8:1:1 train/val/test following prior work"],
    ["Random split 70/10/20", "Random split 7:1:2 (train/validation/test)", "Random split 7:1:2 train/val/test following prior work"],
    ["Per-user random 70/10/20 split of interactions", "Per-user random split 70/10/20 (train/validation/test)", "Per-user random split 7:1:2 (train/validation/test)", "Per-user random 70/10/20 split of interactions (train/validation/test)"],
    ["Per-user leave-last-out (last item test, second-to-last validation)", "Per-user temporal leave-one-out (last interaction test, second-to-last validation)",
      ...["chronologically sorted sequences; last item test, second-to-last validation", "final item = test, penultimate = validation, rest = training",
        "last interaction = test, second-last = validation", "last interaction test, penultimate validation", "last interaction test, second-last validation, rest training",
        "last interaction test, second-to-last validation", "last item = test, penultimate = validation", "last item = test, second-last = validation, rest = train",
        "last item test, second-last validation", "most recent interaction = test, second-to-last = validation, rest = training"].map(detail => "Per-user leave-one-out (" + detail + ")")],
    ["Official BEIR split (zero-shot evaluation)", "Official BEIR split, standard zero-shot retrieval setting"],
    ["Per-user leave-last-out", "Per-user leave-one-out (leave-last-out)", "Per-user leave-one-out chronological split"],
    ["Official MS MARCO dev split"], ["Official MS MARCO dev split (6,980 queries)", "Official MS MARCO Dev set (6,980 queries)"],
    ["Global temporal split (80/10/10)", "Global temporal split (8:1:1)", "Global temporal split (8:1:1 chronological train/valid/test)"],
    ["Dataset-provided split", "Dataset-provided train/validation/test split"],
  ]),
  protocol: spellingGroups([
    ["Full collection", "Full corpus"], ["Full catalog excluding training items", "All unrated items (full catalog excluding training items)", "Full catalog (training positives masked)", "Full catalog (excluding items seen in user's training history)", "Full catalog (all items not seen in training ranked per user)"],
    ["Candidate policy unspecified", "Not reported"], ["BM25 top-100 candidates", "BM25 top-100 pool", "Sampled candidates: BM25 top-100"],
    ["Sampled candidates: 999 negatives", "Sampled candidates: 1000 items (1 positive + 999 negatives)"],
    ["Sampled candidates: 99 negatives", "Sampled candidates: 99 negatives per positive, rank among 100 candidates", "Sampled candidates: 99 negatives (100 candidates per test case)", "Sampled candidates: 99 negatives (candidate set of 100)", "Sampled candidates: 99 negatives (1 held-out positive + 99 negatives = 100 per user)"],
  ]),
};
const metricFamilies = spellingGroups([
  ["NDCG"], ["MAP"], ["MRR"], ["HR", "Hit", "Hits", "HitRate", "Hit Rate", "Hit Ratio"],
  ["Precision", "Prec"], ["Recall"], ["Acc", "Accuracy"], ["Gini"], ["F1", "F-1", "F1 Score", "F1-score"],
]);
function canonicalMetric(text) {
  const match = text.match(/^([a-z][a-z0-9 -]*?)(?:\s*@\s*(\d+)(k?))?(\s+\([^()]+\))?$/i);
  if (!match) return text;
  const [, label, cutoff, thousands, qualifier] = match;
  const key = label.toLowerCase();
  let family = metricFamilies.get(key);
  if (cutoff && key === "p") family = "Precision";
  if (cutoff && key === "r") family = "Recall";
  if (!family) return text;
  const name = family === "Acc" && !cutoff ? "Accuracy" : family;
  return name + (cutoff ? "@" + Number(cutoff) * (thousands ? 1000 : 1) : "") + (qualifier || "");
}
function sampledPolicy(text) {
  // A total pool size alone does not establish how many negatives were sampled.
  const match = text.match(/^Sampled candidates: (?:1 (?:positive|ground truth) \+ |target \+ )?(\d+) (random )?negatives?(?: \+ 1 (?:positive|target|(?:held-out )?ground[- ]truth(?: item)?))?(?: \((?:(?:N|M)=)?(\d+)(?:[- ](?:items?|candidates?|item (?:candidate set(?: incl\. ground truth)?|pool))| per instance)?\))?$/i);
  if (!match || (match[3] && Number(match[3]) !== Number(match[1]) + 1)) return text;
  return "Sampled candidates: " + match[1] + (match[2] ? " random" : "") + (match[1] === "1" ? " negative" : " negatives");
}
function canonicalDimensionValue(key, value) {
  if (!value) return value;
  const text = String(value).trim().replace(/\s+/gu, " ");
  const exact = dimensionAliases[key]?.get(text.toLowerCase());
  if (exact) return exact;
  if (key === "metric") return canonicalMetric(text);
  if (key === "protocol") return sampledPolicy(text);
  if (key === "preprocessing") {
    if (/^paper-defined preprocessing\s*\(/i.test(text)) return "Paper-defined preprocessing";
    if (/^not reported\s*\(/i.test(text)) return "Not reported";
  }
  return text;
}

// A deliberately finite benchmark taxonomy. Narrow application variants are
// folded into the underlying prediction task; unrelated IR/ML tasks remain in
// the paper library but do not enter a leaderboard.
function benchmarkTask(value) {
  const task = String(value ?? "").trim();
  const lower = task.toLowerCase();
  if ([
    "top-n recommendation", "cross-domain recommendation", "poi recommendation",
    "continual top-n recommendation", "user cold-start recommendation",
    "item cold-start recommendation", "group recommendation",
    "ephemeral group recommendation", "news recommendation",
  ].includes(lower)) return {benchmarkDomain: "Recommendation", task: "Top-N recommendation"};
  if (lower === "next-item recommendation") return {benchmarkDomain: "Recommendation", task: "Next-item recommendation"};
  if (lower === "next-basket recommendation") return {benchmarkDomain: "Recommendation", task: "Next-basket recommendation"};
  if (["ctr prediction", "sequential ctr prediction", "cross-domain ctr prediction", "cvr prediction"].includes(lower)) {
    return {benchmarkDomain: "Recommendation", task: "CTR/CVR prediction"};
  }
  if (["conversational recommendation", "conversational item recommendation", "llm personalized recommendation assistant (query-conditioned)"].includes(lower)) {
    return {benchmarkDomain: "Recommendation", task: "Conversational recommendation"};
  }
  if ([
    "cross-lingual ad-hoc retrieval", "cross-language ad-hoc retrieval",
    "ad-hoc retrieval", "passage retrieval", "document retrieval", "product search",
    "entity search", "api retrieval", "tool retrieval", "tool retrieval (mcp server retrieval)",
    "table retrieval", "instruction-following retrieval", "instruction-following table retrieval",
  ].includes(lower)) return {benchmarkDomain: "Search", task: "Ad-hoc retrieval"};
  if (lower === "re-ranking" || lower === "pairwise ranking" || lower.startsWith("learning to rank")) {
    return {benchmarkDomain: "Search", task: "Re-ranking / LTR"};
  }
  if (lower === "generative retrieval") return {benchmarkDomain: "Search", task: "Generative retrieval"};
  if (lower === "conversational search") return {benchmarkDomain: "Search", task: "Conversational search"};
  return null;
}

// Source-specific evaluation sets. Candidate catalog size and user population
// are independent. Never infer common users from a missing flag.
function populationFlag(sourceId, e) {
  if (sourceId === "arxiv:2603.13253" && e.page === 11 && e.table === "Table 3")
    return "candidate_users";
  if (sourceId === "arxiv:2601.18009" && e.page === 10 && e.table === "Table 3")
    return "denoised_users";
  if (sourceId === "arxiv:2601.09523" && e.page === 6 && e.table === "Table 4" && e.metric === "NDCG|FC@10")
    return "covered_queries";
  return null;
}

function experimentDimensions(experiment, sourceId) {
  let dataset = experiment.reportedDataset ? experiment.dataset : canonicalDataset(experiment.dataset, experiment.setup, sourceId);
  let backbone = experiment.backbone;
  let trainingCondition = experiment.trainingCondition;
  // KuaiLive, Tables 3 and 4. Streamer IDs persist across sessions,
  // while room IDs identify individual sessions of the same dataset.
  if (sourceId === "doi:10.1145/3805712.3808587" && ["Table 3", "Table 4"].includes(experiment.table)) {
    const panel = dataset.match(/^KuaiLive \(Item: (Room|Streamer)\)$/);
    if (panel && !trainingCondition) {
      dataset = "KuaiLive";
      trainingCondition = "Item: " + panel[1];
    }
  }
  // Stresa, Table 2, p. 6. Frozen Qwen encoders vary within each
  // MicroLens dataset. Keep the printed label for the source link and CSV.
  if (sourceId === "arxiv:2607.10909" && experiment.table === "Table 2") {
    const panel = dataset.match(/^(MicroLens-(?:50|100)K) \((Qwen3-VL-Embedding-(?:2|8)B)\)$/);
    if (panel && (!backbone || backbone === panel[2])) {
      dataset = panel[1];
      backbone = panel[2];
    }
  }
  // Table 2 and its sensitivity tables give the backbone alongside the dataset.
  // https://arxiv.org/html/2601.01753v1
  if (sourceId === "arxiv:2601.01753") {
    const panel = dataset.match(/^(.+) \(((?:RecFormer|BLaIR)-(?:base|large))(?:, (.+))?\)$/);
    if (panel) {
      dataset = canonicalDataset(panel[1].replace(/^Amazon-/, "Amazon "), experiment.setup, sourceId);
      backbone = panel[2];
      trainingCondition = panel[3];
    }
  }
  const setup = (experiment.setup ?? "").toLowerCase();
  const metric = (experiment.metric ?? "").toLowerCase();
  const task = experiment.task ?? (
    setup.includes("target domain") || setup.includes("cross-domain") ? "Cross-domain recommendation" :
    setup.includes("basket") ? "Next-basket recommendation" :
    metric.includes("auc") || metric.includes("logloss") ?
      (setup.includes("sequence") || setup.includes("sequential") ? "Sequential CTR prediction" : "CTR prediction") :
    "Next-item recommendation"
  );
  const classification = benchmarkTask(task);
  const preprocessing = experiment.preprocessing ?? (
    setup.includes("five-core") ? "5-core filtering" :
    setup.includes("fewer than five") ? "Minimum 5 item interactions" :
    setup.includes("below three") ? "Minimum 3 user interactions" :
    setup.includes("item-frequency filtering") ? "Item-frequency filtering" :
    setup.includes("tiger preprocessing") || setup.includes("tiger-style") ? "TIGER preprocessing" :
    setup.includes("shared preprocessing") ? "Shared paper preprocessing" :
    setup.includes("released") || setup.includes("official") ? "Released benchmark preprocessing" :
    "Not reported"
  );
  const evalProtocol = experiment.evalProtocol ?? (
    setup.includes("global timepoint") && setup.includes("leave-one-out") ? "Global temporal + leave-one-out" :
    setup.includes("leave-one-basket") ? "Leave-one-basket-out" :
    setup.includes("leave-one-out") ? "Per-user leave-one-out" :
    setup.includes("80/10/10") ? "Per-user 80/10/10 split" :
    setup.includes("official timestamped splits") ? "Official temporal split" :
    setup.includes("released") && setup.includes("split") ? "Released benchmark split" :
    "Not reported"
  );
  const inferredFields = new Set(experiment.inferredFields || []);
  if (inferredDatasetEdition(sourceId, dataset)) inferredFields.add("datasetEdition");
  for (const [field, value] of Object.entries({task, preprocessing, evalProtocol})) {
    if (experiment[field] == null && value !== "Not reported") inferredFields.add(field);
  }
  const flag = populationFlag(sourceId, experiment);
  return {
    ...experiment, inferredFields: [...inferredFields],
    populationFlag: flag, population: flag ? "flagged" : "unflagged",
    reportedDataset: experiment.reportedDataset ?? experiment.dataset,
    dataset, backbone, trainingCondition,
    reportedTask: task,
    reportedPreprocessing: preprocessing, reportedEvalProtocol: evalProtocol,
    reportedProtocol: experiment.protocol, reportedMetric: experiment.metric,
    benchmarkDomain: classification?.benchmarkDomain ?? "Out of scope",
    task: classification?.task ?? "Out of scope",
    preprocessing: canonicalDimensionValue("preprocessing", preprocessing),
    evalProtocol: canonicalDimensionValue("evalProtocol", evalProtocol),
    protocol: canonicalDimensionValue("protocol", experiment.protocol || "Candidate policy unspecified"),
    metric: canonicalDimensionValue("metric", experiment.metric),
  };
}

let terraEvidenceDigest = "";
function includeTerraEvidence(bundle) {
  if (!bundle?.digest || !Array.isArray(bundle.papers) || !bundle.coverage) {
    throw new Error("Terra evidence is unavailable");
  }
  if (terraEvidenceDigest) return;
  const workId = id => publicationWorkAliases[id] || id;
  const works = new Set(published.map(paper => workId(paper.id)));
  const pending = new Set(pendingPublicationVersions);
  for (const paper of bundle.papers) {
    if (!paper.terraDraft || pending.has(paper.id) || works.has(workId(paper.id))) continue;
    published.push(paper);
    works.add(workId(paper.id));
  }
  terraEvidenceDigest = bundle.digest;
}

function currentCorpusSignature() {
  const experimentCount = published.reduce((sum, paper) => sum + paper.experiments.length, 0);
  const valueCount = published.reduce((sum, paper) => sum + paper.experiments.reduce((n, experiment) => n + experiment.results.length, 0), 0);
  const signature = ["comparisons-v3", publicationCorpusDigest, published.length, experimentCount, valueCount];
  if (terraEvidenceDigest) signature.push(terraEvidenceDigest);
  return signature.join(":");
}
// Keep each version in the library. One work supplies at most one paper vote.
function rankingEvidence() {
  const pending = new Set(pendingPublicationVersions);
  const versions = new Map();
  for (const paper of published) {
    if (paper.referenceOnly || pending.has(paper.id) || !paper.experiments.length) continue;
    const workId = publicationWorkAliases[paper.id] || paper.id;
    if (!versions.has(workId)) versions.set(workId, []);
    versions.get(workId).push(paper);
  }
  const evidence = [];
  for (const [workId, group] of versions) {
    const primary = group.find(p => p.id === workId && p.experiments.some(e =>
      (!e.task || benchmarkTask(e.task)) && comparisonRows(p, e).size >= 2
    )) || group.find(p => p.id !== workId) || group[0];
    for (const source of group) {
      for (const experiment of source.experiments) {
        if (source !== primary && experiment.verifiedAdditional !== true) continue;
        evidence.push({paper: primary, source, experiment});
      }
    }
  }
  return evidence;
}
function scopedRankingEntries() {
  return rankingEvidence().map(({paper, source, experiment}) =>
    ({paper, source, experiment: experimentDimensions(experiment, source.id)})).filter(({source, experiment}) =>
    experiment.benchmarkDomain !== "Out of scope" && comparisonRows(source, experiment).size >= 2);
}
function buildMatches(entries) {
  const observations = new Map();
  for (const {paper, source = paper, experiment} of entries) {
    const rows = comparisonRows(source, experiment);
    const names = [...rows.keys()].sort();
    for (let i = 0; i < names.length; i++) {
      const a = names[i];
      for (let j = i + 1; j < names.length; j++) {
        const b = names[j];
        const point = comparisonPoint(experiment, rows.get(a), rows.get(b));
        const key = JSON.stringify([paper.id, a, b]);
        if (!observations.has(key)) observations.set(key, {a, b, paper, sum: 0, blocks: 0});
        const match = observations.get(key);
        match.sum += point;
        match.blocks++;
      }
    }
  }
  const paperPairCounts = new Map();
  for (const match of observations.values()) paperPairCounts.set(match.paper.id, (paperPairCounts.get(match.paper.id) ?? 0) + 1);
  return [...observations.values()].map(match => ({
    ...match,
    point: match.sum / match.blocks,
    weight: 1 / paperPairCounts.get(match.paper.id),
  }));
}

function invertPositiveMatrix(matrix) {
  const n = matrix.length;
  const augmented = matrix.map((row, i) => [...row, ...Array.from({length: n}, (_, j) => Number(i === j))]);
  for (let column = 0; column < n; column += 1) {
    let pivot = column;
    for (let row = column + 1; row < n; row += 1) if (Math.abs(augmented[row][column]) > Math.abs(augmented[pivot][column])) pivot = row;
    [augmented[column], augmented[pivot]] = [augmented[pivot], augmented[column]];
    const divisor = augmented[column][column];
    if (Math.abs(divisor) < 1e-12) return null;
    for (let j = 0; j < 2 * n; j += 1) augmented[column][j] /= divisor;
    for (let row = 0; row < n; row += 1) {
      if (row === column) continue;
      const factor = augmented[row][column];
      for (let j = 0; j < 2 * n; j += 1) augmented[row][j] -= factor * augmented[column][j];
    }
  }
  return augmented.map(row => row.slice(n));
}

function fitRankings(matches) {
  const neighbors = new Map();
  for (const {a, b} of matches) {
    if (!neighbors.has(a)) neighbors.set(a, new Set());
    if (!neighbors.has(b)) neighbors.set(b, new Set());
    neighbors.get(a).add(b);
    neighbors.get(b).add(a);
  }
  const unseen = new Set(neighbors.keys());
  const components = [];
  while (unseen.size) {
    const names = [unseen.values().next().value];
    unseen.delete(names[0]);
    for (const name of names) {
      for (const opponent of neighbors.get(name)) {
        if (unseen.delete(opponent)) names.push(opponent);
      }
    }
    const ratings = new Map(names.map(name => [name, {name, theta: 0, papers: new Set(), opponents: new Set(), matches: 0, wins: 0, ties: 0}]));
    const relevant = matches.filter(match => ratings.has(match.a));
    for (const {a, b, point, paper} of relevant) {
      for (const [name, result] of [[a, point], [b, 1 - point]]) {
        const row = ratings.get(name);
        row.papers.add(paper.id);
        row.opponents.add(name === a ? b : a);
        row.matches += 1;
        row.wins += Number(result === 1);
        row.ties += Number(result === 0.5);
      }
    }
    const priorSigma = 1.5;
    const ridge = 1 / (priorSigma * priorSigma);
    const index = new Map(names.map((name, i) => [name, i]));
    const edges = relevant.map(m => ({i: index.get(m.a), j: index.get(m.b), point: m.point, weight: m.weight}));
    // A diagonal upper bound on the logistic Hessian (including the ridge)
    // gives each coordinate a stable step even in large sparse components.
    const curvature = new Float64Array(names.length).fill(ridge);
    for (const edge of edges) {
      curvature[edge.i] += edge.weight / 2;
      curvature[edge.j] += edge.weight / 2;
    }
    const theta = new Float64Array(names.length);
    const gradient = new Float64Array(names.length);
    for (let iteration = 0; iteration < 1200; iteration++) {
      for (let i = 0; i < names.length; i++) gradient[i] = -ridge * theta[i];
      for (const {i, j, point, weight} of edges) {
        const residual = weight * (point - 1 / (1 + Math.exp(theta[j] - theta[i])));
        gradient[i] += residual;
        gradient[j] -= residual;
      }
      for (let i = 0; i < names.length; i++) theta[i] += gradient[i] / curvature[i];
      if (gradient.every(value => Math.abs(value) < 1e-8)) break;
    }
    const diagonal = new Float64Array(names.length).fill(ridge);
    const information = names.length <= 180 ? names.map(() => Array(names.length).fill(0)) : null;
    for (const {i, j, weight} of edges) {
      const probability = 1 / (1 + Math.exp(theta[j] - theta[i]));
      const value = weight * probability * (1 - probability);
      diagonal[i] += value;
      diagonal[j] += value;
      if (information) {
        information[i][j] -= value;
        information[j][i] -= value;
      }
    }
    if (information) diagonal.forEach((value, i) => { information[i][i] = value; });
    const covariance = information && invertPositiveMatrix(information);
    const eloScale = 400 / Math.log(10);
    for (const [name, row] of ratings) {
      const i = index.get(name);
      row.theta = theta[i];
      row.se = covariance
        ? Math.sqrt(Math.max(0, covariance[i][i]))
        : Math.sqrt(1 / Math.max(diagonal[i], 1e-12));
      row.rating = 1200 + eloScale * row.theta;
      row.conservative = 1200 + eloScale * (row.theta - 1.64 * row.se);
      row.status = row.papers.size >= 3 && row.opponents.size >= 3 ? "Established" : "Provisional";
    }
    components.push([...ratings.values()].sort((a, b) => b.conservative - a.conservative || b.rating - a.rating || a.name.localeCompare(b.name)));
  }
  return components.sort((a, b) => b.length - a.length);
}
