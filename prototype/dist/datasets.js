// Each group denotes one collection at one stated release / subset granularity.
// Keys tolerate spelling separators only inside explicitly registered names.
const datasetKey = value => value.normalize("NFC").toLowerCase().replace(/[\s._-]+/g, " ").trim();
const datasetNames = new Map();
function registerDataset(name, ...aliases) {
  for (const alias of [name, ...aliases]) {
    const key = datasetKey(alias);
    if (datasetNames.has(key) && datasetNames.get(key) !== name) throw new Error("Conflicting dataset alias: " + alias);
    datasetNames.set(key, name);
  }
}
for (const size of ["100K", "1M", "10M", "20M", "25M", "32M"]) {
  registerDataset("MovieLens-" + size, "ML-" + size, "ML" + size, "MovieLens" + size);
}
registerDataset("MovieLens");
registerDataset("Last.fm", "LastFM");
registerDataset("RetailRocket", "Retail Rocket");
registerDataset("Taobao Ad", "TaobaoAd");
registerDataset("Book-Crossing", "BookCrossing");
registerDataset("Yelp2018", "Yelp 2018");
registerDataset("MS MARCO", "MSMARCO");
registerDataset("MS MARCO Dev", "MS MARCO (dev)");
registerDataset("MS MARCO Passage", "MSMARCO passage");
registerDataset("Natural Questions", "Natural Questions (NQ)", "NaturalQuestions", "NQ");
registerDataset("2WikiMultiHopQA");
registerDataset("MuSiQue");
registerDataset("SCIDOCS");
registerDataset("FiQA-2018", "FiQA2018");
registerDataset("Touché-2020", "Touche-2020", "Touche2020");
registerDataset("MicroLens");

for (const name of ["Yelp", "HotpotQA", "FiQA", "ArguAna", "DBpedia", "Tmall", "Taobao",
  "Criteo", "LoCoMo", "MIND", "ReDial", "Goodreads", "Robust04", "Amazon", "QASPER",
  "TREC-NEWS", "Foursquare NYC", "INSPIRED"]) registerDataset(name);
registerDataset("TREC-COVID", "TRECCOVID");
registerDataset("TriviaQA", "Trivia QA");
registerDataset("Climate-FEVER", "ClimateFEVER");
registerDataset("MSR-VTT", "MSRVTT");
for (const year of [2019, 2020, 2021, 2022, 2023]) {
  const short = String(year).slice(-2);
  registerDataset("TREC DL " + year, "TREC DL " + short, "TREC DL" + short, "TREC-DL'" + short);
}
for (const [name, ...forms] of [
  ["Amazon Shopping Queries (ESCI)", "ESCI (Amazon Shopping Queries)", "Amazon ESCI"], ["Amazon M2"],
  ["BEAVER"], ["TREC DL 2019+2020 (paper average)"],
  ["FilmTrust"], ["Diginetica"], ["Yoochoose"], ["Ta Feng", "TaFeng"], ["Ele.me", "Eleme"],
  ["Ali-CCP"], ["TG-ReDial"], ["OpenDialKG"], ["Douban Book"], ["Douban Movie"],
  ["Last.fm-1K", "LastFM-1K"], ["Foursquare Tokyo", "Foursquare TKY"], ["Yahoo! R3", "YahooR3"],
  ["Yahoo! C14B", "Yahoo C14B"], ["MIND-small", "MIND (small)", "MIND (small version)", "MIND (Microsoft News Dataset, small version)"],
  ["EB-NeRD small", "EBNeRD-Small", "EB-NeRD (small)", "EB-NeRD (small version)"],
  ["EB-NeRD large", "EB-NeRD (large)"], ["CQADupStack"], ["Belebele"], ["DL-HARD", "TREC DL Hard"],
  ["Robust04", "TREC Robust04"], ["MSLR-WEB10K"], ["MSLR-WEB30K"], ["Signal-1M", "Signal1M"],
  ["DBpedia-Entity"], ["AILACaseDocs"], ["MS MARCO Passage Dev", "MS MARCO Passage (Dev)"],
  ["CAsT 2020"], ["CRUX Multi-News", "CRUX-MultiNews"], ["Video Games", "VideoGames", "Video & Games"],
]) registerDataset(name, ...forms);

registerDataset("BEIR (mean over 6 datasets: SciFact, NFCorpus, FiQA, ArguAna, SciDocs, TREC-COVID)",
  "BEIR (average of 6 datasets: arguana, scidocs, fiqa, nfcorpus, scifact, trec-covid)");
function registerSubsets(suite, subsets) {
  for (const [name, ...aliases] of subsets) {
    registerDataset(suite + " (" + name + ")", ...[name, ...aliases].flatMap(alias => [
      suite + " " + alias, suite + " (" + alias + ")", suite + " / " + alias,
      suite + ": " + alias, alias + " (" + suite + ")",
    ]));
  }
}
// BEIR's named subsets are listed at https://github.com/beir-cellar/beir.
registerSubsets("BEIR", [
  ["NFCorpus"], ["SciFact"], ["DBpedia", "DBpedia-Entity"], ["SCIDOCS"],
  ["TREC-COVID", "TRECCOVID", "Covid", "TREC-COVID, T-Covid"], ["NQ", "Natural Questions"],
  ["ArguAna"], ["FEVER"], ["HotpotQA"], ["Climate-FEVER", "ClimateFEVER", "C-FEVER", "Climate", "Climate-FEVER, C-FEVER"],
  ["Robust04"], ["FiQA-2018", "FiQA2018", "FiQA"], ["Quora"], ["TREC-NEWS", "News"],
  ["Touché-2020", "Touche", "Touché", "Touche-2020", "Touche2020", "Webis-Touche-2020"],
  ["Signal-1M", "Signal", "Signal-1M (RT)"], ["MS MARCO"], ["CQADupStack"], ["BioASQ"],
]);
registerDataset("BEIR (NQ)", "BEIR (NQ) (Natural Questions)", "BEIR NQ (Natural Questions)");
registerSubsets("BRIGHT", [
  ["Pony"], ["AoPS"], ["Biology", "Bio"], ["Earth Science", "Earth"], ["Economics", "Econ"],
  ["Psychology", "Psy"], ["Robotics", "Rob"], ["LeetCode", "Leet"], ["Sustainable Living", "Sus", "Sust. Living"],
  ["Stack Overflow", "StackOverflow", "Stack"], ["TheoremQA Questions", "TheoQ", "TheoQ.", "TheoremQA-Question", "TheoremQA - Q"],
  ["TheoremQA Theorems", "TheoT", "TheoT.", "TheoremQA-Theorem", "TheoremQA - T"],
]);
registerSubsets("TEMPO", ["Bitcoin", "Cardano", "Iota", "Monero", "Law", "Quant", "Travel"].map(x => [x]));
registerSubsets("LongEmbed", [["NarrativeQA"], ["Needle"], ["Passkey"], ["QMSum"], ["SummScreenFD", "summ_screen_fd"], ["2WikiMQA", "WikiMQA"]]);
registerSubsets("LoTTE", [["pooled"]]);
for (const [code, language] of Object.entries({ar:"Arabic", bn:"Bengali", zh:"Chinese", en:"English", fi:"Finnish",
  fr:"French", de:"German", hi:"Hindi", id:"Indonesian", ja:"Japanese", ko:"Korean", fa:"Persian", ru:"Russian",
  es:"Spanish", sw:"Swahili", te:"Telugu", th:"Thai", yo:"Yoruba"})) {
  registerDataset("MIRACL (" + language + ")", "MIRACL (" + code + ")", "MIRACL-" + code, "MIRACL: " + language + " (" + code + ")");
}
for (const year of [2019, 2020]) {
  const name = "TREC DL " + year, short = String(year).slice(-2);
  registerDataset(name, name + " (DL" + short + ")", name + " (DL-" + short + ")");
  registerDataset(name + " (passage)", name + " (MS MARCO Passage)", name + " (MS MARCO passages)", name + " (DL" + short + ") passage", "MS MARCO Passage (" + name + ")");
}
for (const [short, full] of [["04","Robust"], ["21","News"], ["17","Core"]]) {
  registerDataset("FollowIR (" + full + short + ")", "FollowIR " + full + " '" + short);
}

// Category names vary by release. All Beauty, Luxury Beauty and Beauty and Personal Care
// are distinct categories. A source calling its category simply Beauty keeps that label.
const amazonCategories = new Map();
const categoryKey = s => datasetKey(s.replace(/&/g, " and ").replace(/,/g, " ")).replace(/\s+/g, " ");
for (const [name, ...forms] of [
  ["CDs and Vinyl", "CD", "CDs", "CD & Vinyl"], ["Digital Music"], ["Music"],
  ["Video Games", "VideoGames", "Video & Games", "Video and Games", "VG", "Game", "Games"],
  ["Clothing, Shoes and Jewelry", "Clothing", "Clothes", "Clothing Shoes Jewelry"],
  ["Fashion"], ["All Beauty"], ["Luxury Beauty", "Luxury"], ["Beauty"], ["Beauty and Personal Care"],
  ["Sports and Outdoors", "Sport", "Sports", "Sports and Outdoor"],
  ["Toys and Games", "Toys", "Toy"], ["Electronics", "Electronic", "Elec"],
  ["Musical Instruments", "Instruments", "Instrument", "Music Instruments"],
  ["Movies and TV", "Movies", "Movie", "MovieTV", "Movie and TV"], ["Video"],
  ["Baby", "Baby Products"], ["Grocery and Gourmet Food", "Grocery", "Food", "Foods", "Groceries"],
  ["Office Products", "Office"], ["Home and Kitchen", "Home"], ["Kitchen"],
  ["Industrial and Scientific", "Industrial", "Scientific", "Science"],
  ["Cell Phones and Accessories", "Cell Phones", "Cellphones", "Phones", "Phone", "Cell"],
  ["Arts, Crafts and Sewing", "Arts Crafts and Sewing", "Arts and Crafts", "Art", "Arts"],
  ["Pet Supplies", "Pets", "Pet"], ["Prime Pantry", "Pantry"], ["Tools and Home Improvement", "Tools"],
  ["Health and Personal Care"], ["Health and Household"], ["Health"], ["Books", "Book"],
  ["Kindle Store", "Kindle"], ["Software"], ["Appliances"], ["Automotive", "Auto"], ["Gift Cards"], ["Subscription Boxes"],
  ["Patio, Lawn and Garden"], ["Sports Collectibles"], ["Collectibles and Fine Art"],
  ["Amazon Fresh"], ["Handmade Products"], ["Camera and Photo"], ["Magazine Subscriptions"],
  ["Video Shorts"], ["Unique Finds"], ["Jewelry"], ["Watches"],
]) {
  for (const form of [name, ...forms]) {
    const key = categoryKey(form);
    if (amazonCategories.has(key) && amazonCategories.get(key) !== name) throw new Error("Conflicting Amazon category: " + form);
    amazonCategories.set(key, name);
  }
}
const abbreviation = {AKindle:"Kindle Store", MI:"Musical Instruments", VG:"Video Games", IS:"Industrial and Scientific", BP:"Baby",
  ACS:"Arts, Crafts and Sewing", SO:"Sports and Outdoors", TG:"Toys and Games", BPC:"Beauty and Personal Care",
  "BPC-23":"Beauty and Personal Care", "A-Beauty":"Beauty", "A-Gift":"Gift Cards"};
const releasePattern = "2013|2014|2018|2023";
const reviewPrefix = /^amazon(?:[\s_-]+(?:product[\s_-]+)?reviews?(?:[\s_-]+(?:data|dataset))?)?(?=$|[\s():—_'-]|’)/i;
const reviewedSources = new Map();
const inferredEditions = new Map();
// The evidence log records the pinned paper, page and basis for each label.
// A matching DOI on a preprint does not certify the proceedings edition.
// See artifacts/www2027/editions/amazon.json.
for (const [source, categories, explicit = []] of [
  ["arxiv:2602.09445", "Sports|Toys|Beauty and Personal Care|Arts", "all"],
  ["arxiv:2601.17787", "Musical Instruments|Industrial", ["Musical Instruments"]],
  ["arxiv:2602.12612", "CDs|Electronics|Office"],
  ["doi:10.1145/3805712.3809942", "Sports|Toys|Beauty and Personal Care|Arts"],
  ["doi:10.1145/3705328.3748077", "Industrial|Video Games|Musical Instruments"],
  ["doi:10.1145/3805712.3809952", "Books"],
]) {
  sourceCategories(source, "2023", categories);
  if (explicit === "all") continue;
  const inferred = [...reviewedSources.get(source).keys()].filter(name => !explicit.includes(name));
  inferredEditions.set(source, new Set(inferred.map(name => "Amazon 2023 " + name)));
}
// DGCDR names both domains and reports both targets. Preserve the printed
// target because the prose and Table 3 disagree on transfer direction.
const dgSource = "doi:10.1145/3705328.3748044";
const dgLabels = new Map(["Elec&Cloth (target Cloth)", "Elec&Cloth (target Elec)",
  "Sport&Cloth (target Cloth)", "Sport&Cloth (target Sport)"].map(label =>
    ["Amazon " + label, "Amazon 2023 " + label]));
inferredEditions.set(dgSource, new Set(dgLabels.values()));

function inferredDatasetEdition(sourceId, dataset) {
  return inferredEditions.get(sourceId)?.has(dataset) ?? false;
}

function sourceCategories(id, release, categories) {
  if (!reviewedSources.has(id)) reviewedSources.set(id, new Map());
  const mapping = reviewedSources.get(id);
  for (const label of categories.split("|")) {
    const category = amazonCategories.get(categoryKey(label));
    if (!category || mapping.has(category)) throw new Error("Invalid reviewed category: " + id + " " + label);
    mapping.set(category, release);
  }
}
// Each row is scoped to the listed categories in the paper's dataset description.
// arXiv identifiers resolve at https://arxiv.org/html/<id>, DOI identifiers at https://doi.org/<id>.
for (const [source, release, categories] of [
  // GenCI §3.1 and SAGER Appendix A.1. The setup only expands the first metric.
  ["2601.18251", "2023", "Fashion|Instruments"], ["2604.14972", "", "MovieTV"],
  ["2601.04291", "2014", "Health|Electronics|Books"],
  ["2601.22925", "2014", "Office|Books|Toys|Clothing"], ["10.1145/3805712.3809533", "2014", "Office|Books|Toys|Clothing"],
  ["2602.08559", "", "Book"], ["10.1145/3805712.3809854", "2023", "Movies"],
  ["2608.03899", "2023", "Beauty|Automotive|Movies|Video Games|Electronics|Digital Music|Cell|Arts|Baby|Books|Instruments|Office|Appliances|Software|Pet"],
  ["2601.09306", "", "Instruments|Games|Arts"], ["10.1145/3773966.3777961", "", "Instruments|Games|Arts"],
  ["2601.14697", "2018", "Luxury|Scientific|Instruments|Arts"], ["2603.00700", "2014", "Beauty|Pet"],
  ["2604.09553", "2018", "Beauty"],
  ["2603.02653", "2023", "Beauty|Baby|Health|Video"], ["2603.02653", "", "Movie|Book"],
  ["10.1145/3805712.3809615", "", "Beauty|Sports|Grocery|Home"],
  ["10.1145/3805712.3809735", "", "Beauty|Sports|Toys|Video"], ["10.1145/3805712.3809623", "", "Baby|Sports|Clothing"],
  ["2605.07129", "2014", "CDs"],
  // The conference and arXiv versions identify the same source in their dataset sections.
  ["2604.26760", "2018", "CDs|Toys|Games|Instruments"], ["10.1145/3805712.3809559", "2018", "CDs|Toys|Games|Instruments"],
  ["2605.04559", "2014", "CDs"], ["10.1145/3805712.3809535", "2014", "CDs"],
  ["10.1145/3805712.3809622", "", "CDs|Instruments"], // VRec (arXiv:2603.07725)
  ["2604.26247", "", "CDs|Games|Baby|Software"], ["10.1145/3805712.3809616", "", "CDs|Games|Baby|Software"],
  // IntervalLLM cites Hou et al. (2024), the source for Amazon Reviews 2023.
  ["10.1145/3705328.3748013", "2023", "Games|CDs|Books"],
  ["2601.18009", "2018", "CDs"], ["2602.19702", "2023", "CDs|Video Games|Software"],
  ["2606.27684", "2018", "CDs|Toys|Video Games"], ["2603.07725", "", "CDs|Instruments"],
  ["10.1145/3773078.3831811", "2018", "CDs|Movies|Books|Cell|Electronics"],
  ["2607.01485", "2023", "Books|Movies|CDs|Video Games|Instruments|Sports"],
  ["2602.04278", "", "CDs|Instruments"], ["2604.23522", "2018", "Beauty|Toys"],
  ["2604.23810", "2023", "Electronics|Kindle Store"],
  ["10.1145/3773078.3831777", "2014", "Clothing|Sports|Electronics|Phone"],
  ["2601.08275", "", "Beauty|Toys|Sports"], // 2018 in its datasets section refers to Yelp.
  ["2604.04038", "2014", "Beauty|Toys|Sports|Games"],
  ["10.1145/3805712.3809560", "2014", "Beauty|Toys|Sports|Games"],
  ["2603.17450", "2014", "Beauty|Toys|Sports|Clothing"], ["2601.12301", "2014", "Beauty|Sports|Toys"],
  ["2601.10933", "2014", "Beauty|Sports|Toys"], ["2607.12425", "", "Beauty|Instruments"],
  ["2602.21957", "", "Beauty"], ["2602.18759", "2014", "Beauty"], ["2602.10633", "", "Beauty"],
  ["2605.25330", "", "Beauty|Scientific|Cell"], ["2601.19276", "2014", "Beauty|Games|Electronics"],
  ["2602.13573", "2014", "Sports|Beauty|Toys|CDs|Office|Pet|Baby"], ["2602.13573", "2023", "Science|Instruments"],
  ["2601.16556", "2014", "Beauty|Sports|Toys|CDs"], ["2601.16872", "2014", "CDs|Clothing"],
  ["2607.23762", "2014", "Beauty|Sports|Toys|CDs"], ["2602.05945", "2014", "Sports|Beauty|CDs"],
  ["2602.08837", "2018", "Fashion|Video Games|CDs"], ["2602.22521", "2018", "CDs"],
  ["2605.21967", "2023", "CDs|Instruments|Video Games"], ["2602.19728", "2023", "Video Games|Industrial|CDs"],
  ["2603.10673", "2023", "CDs|Movies"], ["2602.20093", "2023", "CDs|Video Games|Instruments|Office|Arts|Toys|Grocery"],
  ["2601.06798", "2014", "Beauty|Sports|Toys"], ["2601.08816", "2018", "Books"],
  ["2601.18457", "2018", "Toys|Sports|Office"], ["2602.00682", "2014", "Baby|Sports|Electronics"],
  ["2602.03692", "2018", "Games|Sports|Toys"], ["2602.07207", "2014", "Sports|Clothing|Electronics|Baby"],
  ["2602.09744", "2023", "Video Games"], ["2602.11062", "2014", "Baby|Sports|Clothing"],
  ["2602.17410", "2018", "Instruments|Arts|Games"], ["2602.20877", "2014", "Office|Grocery|Pet|Toys|Beauty|Clothing"],
  ["2603.01536", "2014", "Baby|Sports|Clothing"], ["2603.02730", "2014", "Office|Grocery|Beauty"],
  ["2603.23183", "2023", "Games|Office|Industrial"], ["2603.29259", "2014", "Toys|Beauty|Home"],
  ["2604.03654", "2014", "Baby|Sports|Clothing"], ["2604.14114", "2014", "Beauty|Sports|Home"],
  ["2604.15581", "2023", "Beauty"], ["2604.16121", "2014", "Beauty"], ["2605.17366", "2018", "Clothing"],
  ["2605.18044", "2014", "Baby|Sports|Clothing|Pet|Beauty"], ["2605.22073", "2014", "Baby|Sports|Electronics"],
  ["2607.25346", "2014", "Beauty|Sports|Toys"], ["2607.27002", "2014", "Toys|Beauty|Clothing|Office"],
  ["2602.07847", "2018", "Arts|Games|Instruments"], ["2607.25209", "2018", "Luxury Beauty|Industrial|Instruments|Arts"],
  ["10.1145/3705328.3748055", "2018", "Arts|Games|Instruments"],
  ["10.1145/3773078.3831771", "2018", "CDs|Movies|Video Games"],
  ["10.1145/3773078.3831770", "2014", "Beauty|Pet"], ["10.1145/3773078.3831815", "2023", "Games|Toys|Books|Electronics"],
  ["10.1145/3773078.3841287", "2014", "Beauty|Sports|Toys"], ["10.1145/3805712.3809578", "2023", "Game|Instruments|Scientific"],
  ["10.1145/3805712.3809662", "2023", "Games|Software|Cell"], ["10.1145/3805712.3809720", "2023", "Game|Instrument|Office|Scientific"],
  ["10.1145/3773966.3777943", "2018", "Games|Arts|Instruments|Scientific|Pantry"],
]) sourceCategories((source.startsWith("10.") ? "doi:" : "arxiv:") + source, release, categories);

registerDataset("Amazon-Book", "AmazonBook");
const paperLabels = new Map([
  ["arxiv:2601.08275", {Yelp: "Yelp2018"}],
  ["arxiv:2602.20093", {Video: "Video Games", Music: "Musical Instruments"}],
]);
const editionToken = new RegExp("^(?:" + releasePattern + ")(?![0-9])");
const decoration = /^[\s():,'"_–—-]+|[\s():,'"_–—-]+$/g;
const collectionPattern = "Amazon(?:[ _-]+(?:Product[ _-]+)?Reviews?(?:[ _-]+(?:Data|Dataset))?)?";
const suffixCollection = new RegExp("^(.+?)\\s*\\((" + collectionPattern + ")(?:[-\\s]+(" + releasePattern + "))?\\)$", "i");
const shortEdition = /^(.+?)\s*\((?:Amazon\s+)?Reviews?[\s'-]*(2013|2014|2018|2023|13|14|18|23)\)$/i;
const lookupCategory = text => amazonCategories.get(categoryKey(text));

// Match a category in its own setup. Another Amazon dataset in a pooled experiment
// cannot establish the provenance or release of this row.
const categoryMentions = new Map();
for (const [alias, category] of amazonCategories) {
  if (!categoryMentions.has(category)) categoryMentions.set(category, []);
  categoryMentions.get(category).push(alias.split(" ").map(word => word === "and" ? "(?:and|&)" : word).join("[ ,_–—-]+"));
}
for (const [category, forms] of categoryMentions) {
  const name = "(?:" + forms.sort((a, b) => b.length - a.length).join("|") + ")";
  const continuation = category === "Beauty" || category === "Health" ? "|[ ,_-]+(?:and|&)[ _-]+(?:Personal|Household)" : "";
  const sep = "[\\s:'\"‘’()_–—-]+";
  categoryMentions.set(category, [
    new RegExp("\\b" + collectionPattern + sep + "(?:(" + releasePattern + ")" + sep + ")?" + name + "(?![\\p{L}\\p{N}]" + continuation + ")", "giu"),
    new RegExp("\\b" + name + "\\s*\\(" + collectionPattern + "(?:[ -]+(" + releasePattern + "))?\\)", "giu"),
  ]);
}
function formatAmazon(category, year) {
  const label = category === "Baby" && year === "2023" ? "Baby Products" : category;
  return ["Amazon", year, label].filter(Boolean).join(" ");
}

function canonicalDataset(value, setup = "", sourceId = "") {
  const reported = String(value ?? "").trim();
  if (!reported) return reported;
  if (sourceId === dgSource && dgLabels.has(reported)) return dgLabels.get(reported);
  const overrides = paperLabels.get(sourceId);
  const sourceLabel = overrides && Object.hasOwn(overrides, reported) ? overrides[reported] : "";
  if (sourceLabel === "Yelp2018") return sourceLabel;
  // An arrow encodes source and target. Keep the order and exclude pooled pairs.
  const directed = reported.match(/^Amazon[ (]+(?:Amazon[- ])?([A-Za-z]+)\s*(?:->|→)\s*(?:Amazon[- ])?([A-Za-z]+)\)?$/i);
  if (directed) return "Amazon " + directed[1] + " → " + directed[2];
  const text = (sourceLabel || reported).replace(/[’‘]/g, "'");
  const source = reviewedSources.get(sourceId);
  const known = datasetNames.get(datasetKey(text));
  if (known === "Amazon-Book") {
    return source?.has("Books") ? formatAmazon("Books", source.get("Books")) : known;
  }
  let categoryText = text, year = "", explicit = false;
  const expandedRelease = text.match(/^.+?\s*\(([^()]+),\s*Amazon(?: Reviews?)? (2013|2014|2018|2023)\)$/i);
  if (expandedRelease && lookupCategory(expandedRelease[1])) return formatAmazon(lookupCategory(expandedRelease[1]), expandedRelease[2]);
  const categoryInParens = text.match(/^(.+?)\s*\(Amazon (.+)\)$/i);
  if (categoryInParens && lookupCategory(categoryInParens[1]) && lookupCategory(categoryInParens[1]) === lookupCategory(categoryInParens[2])) {
    return canonicalDataset("Amazon " + categoryInParens[2], setup, sourceId);
  }
  const suffix = text.match(shortEdition) || text.match(suffixCollection);
  if (suffix) {
    categoryText = suffix[1];
    const token = suffix[suffix.length - 1];
    if (token) year = token.length === 2 ? "20" + token : token;
    explicit = true;
  }
  const prefix = categoryText.match(reviewPrefix) || categoryText.match(/^Amazon(?=CDs?$)/i);
  if (prefix) {
    explicit = true;
    categoryText = categoryText.slice(prefix[0].length).replace(decoration, "");
    const edition = categoryText.match(editionToken);
    if (edition) {
      if (year && year !== edition[0]) return reported;
      year = edition[0];
      categoryText = categoryText.slice(year.length).replace(decoration, "");
    }
    if (!categoryText) return year ? "Amazon Reviews " + year : "Amazon";
  }
  const trailingYear = explicit && categoryText.match(/^(.+?)[ (:-]+(2013|2014|2018|2023)\)?$/);
  if (trailingYear && lookupCategory(trailingYear[1])) {
    if (year && year !== trailingYear[2]) return reported;
    year = trailingYear[2];
    categoryText = trailingYear[1];
  }
  let category = lookupCategory(categoryText);
  // An author may expand a shorthand inside parentheses or attach an acronym.
  if (!category) {
    const expanded = categoryText.match(/^(.+?)\s*\((.+?)\)?$/);
    if (expanded) {
      const first = lookupCategory(expanded[1]);
      if (first && (abbreviation[expanded[2]] === first || lookupCategory(expanded[2]) === first)) category = first;
    }
  }
  if (category) {
    const evidence = categoryMentions.get(category).flatMap(pattern => [...String(setup).matchAll(pattern)]);
    const evaluationMentions = evidence.filter(match => {
      const clause = match.input.slice(0, match.index).split(/[.;\n]/).pop();
      return !/pre[- ]?train(?:ing|ed)?\b/i.test(clause);
    });
    const editions = new Set(evaluationMentions.map(match => match[1]).filter(Boolean));
    const verified = source?.get(category);
    if (verified) editions.add(verified);
    if (explicit || verified !== undefined || evaluationMentions.length) {
      return formatAmazon(category, year || (editions.size === 1 ? [...editions][0] : ""));
    }
  }
  if (known) return known;
  const qualified = reported.match(/^(.+?)\s+(\([^()]+\)|\[[^\[\]]+\])$/);
  if (qualified) return canonicalDataset(qualified[1], setup, sourceId) + " " + qualified[2];
  return reported;
}

// Use the resolved identity, including explicit subsets. Other Amazon products
// such as ESCI, M2 and Amazon-Book remain in the regular dataset list.
function amazonDatasetEdition(value) {
  const year = value.match(/^Amazon(?:[ -]+(?:Product )?Reviews?)?[ (:_-]+(2013|2014|2018|2023)\b/i);
  if (year) {
    const second = value.match(suffixCollection) || value.match(/\s+\((2013|2014|2018|2023)\)$/);
    if (second && second.at(-1) && second.at(-1) !== year[1]) return null;
    return year[1];
  }
  if (value.startsWith("Amazon ") && lookupCategory(value.slice(7).replace(/\s+\(.*$/, ""))) return "unspecified";
  return null;
}
if (typeof module !== "undefined") module.exports = {canonicalDataset, amazonDatasetEdition};
