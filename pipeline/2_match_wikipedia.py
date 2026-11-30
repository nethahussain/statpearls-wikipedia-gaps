#!/usr/bin/env python3
"""Step 2 - find the English Wikipedia article for every StatPearls article
and collect facts about it (size, quality class, pageviews, headings,
reference count, clean-up tags, whether it already cites StatPearls).

Everything is rule-based (title variants -> redirects -> Wikipedia search with
a word-overlap score). No language model is involved, so a re-run gives the
same answer.

Input : data/statpearls.json
Output: data/wikipedia.json
Re-running resumes from data/cache/.  Use --refresh to re-read Wikipedia.
"""
import difflib, json, os, re, sys, time, threading, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
CACHE = os.path.join(DATA, "cache")
API = "https://en.wikipedia.org/w/api.php"
# Wikimedia rate limits (2026): 10 requests/minute for scripts that do not identify
# themselves, 200/minute when the User-Agent carries a contact (URL or e-mail).
# Set the contact with:   WIKI_CONTACT="https://en.wikipedia.org/wiki/User:Example" python3 2_match_wikipedia.py
CONTACT = os.environ.get("WIKI_CONTACT", "").strip()
UA = ("StatPearlsWikipediaGapFinder/1.0 (%s) python-urllib" % CONTACT) if CONTACT \
    else "StatPearlsWikipediaGapFinder/1.0 (offline research script) python-urllib"
PER_MINUTE = float(os.environ.get("WIKI_RPM", "150" if CONTACT else "9"))

PREFIX_TYPES = ["Anatomy", "Neuroanatomy", "Physiology", "Biochemistry", "Histology",
                "Embryology", "Genetics"]
REGIONS = ["Head and Neck", "Shoulder and Upper Limb", "Thorax", "Abdomen and Pelvis", "Back",
           "Bony Pelvis and Lower Limb", "Skin (Integument)", "Skin"]
# StatPearls often puts a sub-region in front of the structure: "Thigh Femoral Artery"
SUBREGIONS = {"thigh", "forearm", "wrist", "hand", "arm", "leg", "foot", "eye", "ear", "nose",
              "neck", "head", "shoulder", "elbow", "knee", "ankle", "hip", "pelvis", "abdomen",
              "thorax", "back", "scalp", "face", "orbit", "larynx", "pharynx", "heart", "lung",
              "calf", "finger", "toe", "axilla", "brain", "skull", "mouth", "tongue", "chest"}
# "Leg Bones" must not be narrowed to "Bones", nor "Thorax, Wall" to "Wall"
GENERIC = {"bone", "muscle", "nerve", "artery", "arterie", "vein", "wall", "joint", "ligament", "compartment",
           "lymphatic", "fascia", "triangle", "region", "skin", "movement", "vessel", "tendon", "structure",
           "and", "of", "the"}
STOP = {"of", "the", "and", "in", "a", "an", "for", "to", "with", "on", "by", "or", "at", "from"}


# ------------------------------------------------------------------ titles
def sentence_case(s):
    def keep(part):  # acronyms, "COVID-19", "McArdle", single capitals as in "X-linked"
        return (part.isupper() or any(c.isdigit() for c in part) or any(c.isupper() for c in part[1:]))

    out = []
    for i, w in enumerate(s.split(" ")):
        parts = re.split(r"([-–/])", w)
        for j in range(0, len(parts), 2):
            if (i == 0 and j == 0) or keep(parts[j]):
                continue
            parts[j] = parts[j][:1].lower() + parts[j][1:]
        out.append("".join(parts))
    return " ".join(out)


def singular_word(w):
    lw = w.lower()
    if len(lw) < 4:
        return w
    if lw.endswith("ies"):
        return w[:-3] + "y"
    if lw.endswith(("sses", "xes", "ches", "shes", "zes")):
        return w[:-2]
    if lw.endswith("s") and not lw.endswith(("ss", "is", "us")):
        return w[:-1]
    return w


def singular(s):
    parts = s.rsplit(" ", 1)
    parts[-1] = singular_word(parts[-1])
    return " ".join(parts)


def acronym_of(acr, phrase):
    """True when the acronym stands for the whole phrase (first and last initials agree)."""
    letters = [c.lower() for c in acr if c.isalpha()]
    if letters and letters[-1] == "s" and acr[-1] == "s":
        letters = letters[:-1]
    words = [w for w in re.split(r"[\s\-–/]+", phrase) if w and w[0].isalpha() and w.lower() not in STOP]
    if not letters or not words or len(words) > len(letters) + 1:
        return False
    return words[0][0].lower() == letters[0] and words[-1][0].lower() == letters[-1]


def parse_title(title):
    """Split a StatPearls title into (type, flags, ordered candidate topics)."""
    t = title.strip()
    flags = []
    while True:
        m = re.search(r"\s*\((Archived|Nursing)\)\s*$", t)
        if not m:
            break
        flags.append(m.group(1).lower())
        t = t[:m.start()].strip()
    kind = "Clinical"
    core = t
    if re.match(r"Case Study\b", t, re.I):
        kind = "Case study"
    elif re.match(r"EMS\b", t):
        kind = "EMS"
    for p in PREFIX_TYPES:
        m = re.match(rf"{p}\s*(?:,|:|-|–)\s+(.*)$", t)
        if m:
            kind, core = p, m.group(1).strip()
            for r in REGIONS:
                m2 = re.match(rf"{re.escape(r)}\s*(?:,|:)\s*(.*)$", core)
                if m2 and m2.group(1):
                    core = m2.group(1).strip()
                    break
            break

    cands = []  # (text, level) level: 'title' | 'synonym' | 'narrowed' | 'broader'

    def add(text, level):
        text = re.sub(r"\s+", " ", text).strip(" ,:-–")
        if len(text) < 2:
            return
        # sentence case first: Wikipedia's medical articles use it, while a Title Case page is
        # often a film, game or journal of the same name ("Dead Space")
        for v in (sentence_case(text), text, sentence_case(singular(text)), singular(text)):
            if v and (v, level) not in cands and not any(c[0] == v for c in cands):
                cands.append((v, level))

    add(core, "title")
    # "Systemic Sclerosis (Scleroderma)" -> both names
    m = re.match(r"^(.*?)\s*\(([^()]*)\)\s*(.*)$", core)
    main = core
    if m:
        before, inside, after = m.group(1).strip(), m.group(2).strip(), m.group(3).strip()
        main = (before + " " + after).strip()
        add(main, "title")
        if len(inside) > 2:
            acronym = sum(c.isupper() or c.isdigit() for c in inside) >= 2 and " " not in inside
            if after:
                # "Magnetic Resonance Imaging (MRI) Safety ...": MRI is only part of the topic
                if acronym:
                    add(inside, "broader")
            elif not acronym or acronym_of(inside, before):
                add(inside, "synonym")   # "Systemic Sclerosis (Scleroderma)", "... Heparin (LMWH)"
            else:
                add(inside, "broader")   # "Cardiac Manifestations of Coronavirus (COVID-19)"
    main_nocolon = main
    if kind in PREFIX_TYPES:
        w = main.split(" ")
        rest = [singular_word(x.lower()) for x in w[1:]]
        if len(w) > 1 and w[0].lower() in SUBREGIONS and not all(x in GENERIC for x in rest):
            add(" ".join(w[1:]), "narrowed")
    # "The Ketogenic Diet: Clinical Applications" -> broader article "Ketogenic Diet"
    for sep in (":", " - ", " – "):
        if sep in main:
            head = main.split(sep)[0].strip()
            head = re.sub(r"^(The|A|An)\s+", "", head)
            add(head, "broader")
            main_nocolon = head
            break
    m = re.match(r"^(.*?)\s+(Overview|Review|Basics|Fundamentals)$", main)
    if m:
        add(m.group(1), "title")
    search_q = main if kind != "Case study" else ""
    return kind, flags, cands, search_q, main_nocolon


def tokens(s):
    s = re.sub(r"[’']s\b", "", s.lower())          # "Beevor's sign" = "Beevor sign"
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return {singular_word(w) for w in s.split() if w not in STOP}


def similarity(a, b):
    A, B = tokens(a), tokens(b)
    if not A or not B:
        return 0.0
    if difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() >= 0.92:
        return 1.0                                   # spelling variants: uridyl- / uridylyltransferase
    return len(A & B) / len(A | B)


def contained(hit, query):
    """The search hit is the parent topic: all its words occur in the StatPearls title."""
    H, Q = tokens(hit), tokens(query)
    return bool(H) and H < Q and any(len(w) >= 4 and w.isalpha() for w in H)


# ------------------------------------------------------------------ API
_lock = threading.Lock()
_pace = threading.Lock()
_next_slot = [0.0]


def wait_turn():
    """Space requests evenly so the per-minute limit is never exceeded."""
    with _pace:
        now = time.time()
        slot = max(now, _next_slot[0])
        _next_slot[0] = slot + 60.0 / PER_MINUTE
    if slot > now:
        time.sleep(slot - now)


def api(params, tries=12):
    params = dict(params, format="json", formatversion="2", maxlag="5")
    body = urllib.parse.urlencode(params).encode()
    for attempt in range(tries):
        wait_turn()
        wait = 5 + attempt * 10
        try:
            req = urllib.request.Request(API, data=body, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                d = json.loads(r.read().decode("utf-8"))
            if "error" in d:
                if d["error"].get("code") == "maxlag":
                    time.sleep(5)
                    continue
                raise RuntimeError(d["error"].get("info", str(d["error"])))
            return d
        except urllib.error.HTTPError as e:
            ra = e.headers.get("Retry-After", "")
            if ra.isdigit():
                wait = int(ra) + 2  # the server says how long to stay away
            msg = f"HTTP {e.code}"
        except Exception as e:  # noqa
            msg = str(e)
        with _lock:
            print(f"\n  retry {attempt+1}: {msg} (waiting {wait}s)", file=sys.stderr, flush=True)
        time.sleep(wait)
    raise SystemExit("Wikipedia API failed repeatedly")


def query_all(params):
    """Run a query, follow every 'continue', and merge the page objects."""
    pages, extra = {}, {"normalized": [], "redirects": []}
    cont = {}
    while True:
        d = api(dict(params, action="query", **cont))
        q = d.get("query", {})
        for k in extra:
            extra[k] += q.get(k, [])
        for p in q.get("pages", []):
            key = p.get("title")
            cur = pages.setdefault(key, {})
            for k, v in p.items():
                if isinstance(v, list) and isinstance(cur.get(k), list):
                    cur[k] += v
                elif isinstance(v, dict) and isinstance(cur.get(k), dict):
                    cur[k].update(v)
                else:
                    cur[k] = v
        if "continue" not in d:
            return pages, extra
        cont = d["continue"]


def load(name, default):
    p = os.path.join(CACHE, name)
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f)
    return default


def save(name, val):
    p = os.path.join(CACHE, name)
    with open(p + ".tmp", "w") as f:
        json.dump(val, f, ensure_ascii=False)
    os.replace(p + ".tmp", p)


# ------------------------------------------------------------------ stage A: title lookup
def lookup_titles(strings):
    """title string -> {'target', 'redirect', 'fragment', 'dab'} or None if no such page."""
    res = load("lookup.json", {})
    todo = [s for s in strings if s not in res]
    for i in range(0, len(todo), 50):
        chunk = todo[i:i + 50]
        pages, extra = query_all({"titles": "|".join(chunk), "redirects": "1",
                                  "prop": "pageprops", "ppprop": "disambiguation"})
        norm = {n["from"]: n["to"] for n in extra["normalized"]}
        redir = {r["from"]: r for r in extra["redirects"]}
        for s in chunk:
            t = norm.get(s, s)
            r = redir.get(t)
            target = r["to"] if r else t
            p = pages.get(target)
            if not p or p.get("missing") or p.get("invalid") or p.get("ns", 0) != 0:
                res[s] = None
            else:
                res[s] = {"target": target, "redirect": bool(r),
                          "fragment": (r or {}).get("tofragment", ""),
                          "dab": "disambiguation" in p.get("pageprops", {})}
        if (i // 50) % 4 == 0:
            save("lookup.json", res)
        print(f"  title lookups {min(i+50, len(todo))}/{len(todo)}", end="\r", flush=True)
    save("lookup.json", res)
    print()
    return res


# ------------------------------------------------------------------ stage B: search
def run_searches(queries):
    res = load("search.json", {})
    todo = [q for q in queries if q not in res]
    done = [0]

    def one(q):
        d = api({"action": "query", "list": "search", "srsearch": q, "srnamespace": "0",
                 "srlimit": "5", "srprop": "redirecttitle"})
        hits = [{"title": h["title"], "redirect": h.get("redirecttitle", "")}
                for h in d.get("query", {}).get("search", [])]
        with _lock:
            res[q] = hits
            done[0] += 1
            if done[0] % 25 == 0:
                save("search.json", res)
            print(f"  searches {done[0]}/{len(todo)}", end="\r", flush=True)

    with ThreadPoolExecutor(3) as ex:
        list(ex.map(one, todo))
    save("search.json", res)
    print()
    return res


# ------------------------------------------------------------------ stage C: page facts
TAG_PATTERNS = {
    "medref": r"\{\{\s*(more medical citations needed|medref|medical citations needed|more medical references|mcn\s*\||refimprove medical)",
    "refimprove": r"\{\{\s*(more citations needed|refimprove|more references|unreferenced|more footnotes|more sources|citations needed\s*[|}])",
    "primary": r"\{\{\s*(primary sources|medprimary)",
    "update": r"\{\{\s*(update|out of date|outdated)\s*[|}]",
    "expand": r"\{\{\s*(expand section|empty section|incomplete|missing information)",
    "stub": r"\{\{\s*[^{}|]*-?stub\s*\}\}",
}
CN_PATTERN = r"\{\{\s*(citation needed|cn|fact|medical citation needed|medcn|mcn|cite needed)\s*[|}]"
# A Wikipedia page counts as medical when its talk page carries one of these WikiProjects.
MED_RE = re.compile(r"\b(medicine|medical|anatomy|pharmacology|physiology|molecular biology|neuroscience|"
                    r"psychology|psychiatry|biology|health|nursing|dentistry|veterinary|microbiology|viruses|"
                    r"genetics|disability|autism|chemicals|chemistry|biochemistry|epidemiology|toxicology|"
                    r"first aid|emergency|covid-19|hiv|sexology|ophthalmology|optometry|radiology|pathology|"
                    r"hospitals|sanitation|neurology|physical therapy|occupational safety)\b", re.I)
# ... and is certainly not the medical topic when it is a film, album, journal, person, place or company.
NONTOPIC_PROJECTS = {"albums", "songs", "comics", "video games", "anime and manga", "novels", "biography",
                     "cities", "companies", "mythology", "soap operas", "academic journals", "musicians",
                     "media franchises"}
NONTOPIC_DESC = re.compile(r"\b(studio album|live album|album by|song by|single by|\d{4} (\w+ )*film|film by|"
                           r"film directed|television series|tv series|video game|novel by|academic journal|"
                           r"scientific journal|medical journal|comic book|rock band)\b"
                           r"|\(\d{4}\s*[–-]\s*\d{4}\)|\(born \d{4}\)", re.I)
HOUSEKEEPING = {"Project-independent assessment", "Articles for creation", "Requested articles",
                "Guild of Copy Editors", "Spoken Wikipedia"}
DAB_DESCRIPTIONS = {"Topics referred to by the same term", "Index of articles associated with the same name",
                    "Index of chemical compounds with the same name", "Index of animals with the same common name",
                    "Index of plants with the same common name", "Index of enzymes associated with the same name"}


def is_nontopic(f):
    f = f or {}
    return any(x.lower() in NONTOPIC_PROJECTS for x in f.get("projects") or []) \
        or bool(NONTOPIC_DESC.search(f.get("desc") or ""))


def is_medical(f):
    return bool(MED_RE.search(" | ".join((f or {}).get("projects") or []))) and not is_nontopic(f)


def tagged_nonmedical(f):
    """The page has WikiProject tags and none of them is medical (untagged pages are unknown)."""
    pj = [x for x in ((f or {}).get("projects") or []) if x not in HOUSEKEEPING]
    return bool(pj) and not is_medical(f)


def is_dab(f):
    return bool(f) and (f.get("dab") or f.get("desc") in DAB_DESCRIPTIONS)


# Qualifiers that mark the medical sense of an ambiguous title, best first, by StatPearls type:
# "Orbit (anatomy)", "Radius (bone)", "Shock (circulatory)", "Depression (clinical)".
ANAT_Q = ["anatomy", "human anatomy", "vertebrate anatomy", "anatomical", "bone", "muscle", "nerve", "artery",
          "vein", "organ", "leg", "eye", "ear", "embryology", "histology", "biology", "human"]
PHYS_Q = ["physiology", "physiological", "biology", "vertebrate eye", "eye", "circulatory", "medicine", "medical"]
BIOC_Q = ["biochemistry", "molecular biology", "biology", "genetics", "chemistry", "protein", "enzyme"]
CLIN_Q = ["medicine", "medical", "clinical", "disease", "disorder", "medical condition", "condition", "pathology",
          "symptom", "medical sign", "sign", "syndrome", "infection", "injury", "circulatory", "epidemiology",
          "surgery", "surgical", "procedure", "medical procedure", "pharmacology", "drug", "medication",
          "psychiatry", "psychology", "mood", "mental disorder", "eyelid", "skin", "finger", "dental", "dentistry",
          "electrocardiography", "cardiology", "neurology", "ophthalmology", "dermatology", "obstetrics",
          "emergency", "physical", "health", "healthcare", "nursing", "anesthesia", "radiology"]
QUALIFIERS = {"Anatomy": ANAT_Q + CLIN_Q, "Neuroanatomy": ANAT_Q + CLIN_Q, "Histology": ANAT_Q + CLIN_Q,
              "Embryology": ["embryology"] + ANAT_Q + CLIN_Q, "Physiology": PHYS_Q + ANAT_Q + CLIN_Q,
              "Biochemistry": BIOC_Q + PHYS_Q + CLIN_Q, "Genetics": BIOC_Q + PHYS_Q + CLIN_Q}
ALL_Q = set(ANAT_Q + PHYS_Q + BIOC_Q + CLIN_Q)
STRICT_TYPES = {"Anatomy", "Neuroanatomy", "Histology", "Embryology"}

def hatnote_targets(f, came_from, exact):
    """Pages a hatnote sends readers to when they arrived under the name `came_from`."""
    out = []
    key = singular(came_from.lower())
    for h in f.get("hat") or []:
        kind, par = h[0], h[1:]
        if kind in ("redirect", "redirect2", "redirect-distinguish"):
            n = 2 if kind == "redirect2" else 1
            if not any(singular(x.lower()) == key for x in par[:n]):
                continue
            rest = par[n:]
            out += rest if kind == "redirect-distinguish" else rest[1::2]
        elif exact and kind == "about":
            out += par[2::2]
        elif exact and kind == "for":
            out += par[1:]
    clean = []
    for t in out:
        t = re.sub(r"\[\[|\]\]", "", t).split("#")[0].split("{{!}}")[0].strip()
        if t and "=" not in t and t.lower() not in ("and", "other uses") and t not in clean:
            clean.append(t)
    return clean


def fetch_alternatives(bases):
    """base title -> [[qualifier, 'Base (qualifier)', target, fragment], ...] for the qualifiers above."""
    res = load("alts.json", {})
    todo = [b for b in bases if b not in res]
    found = {}
    for i, b in enumerate(todo):
        d = api({"action": "query", "list": "allpages", "apprefix": b[:1].upper() + b[1:] + " (",
                 "apnamespace": "0", "aplimit": "100"})
        out = []
        for pg in d.get("query", {}).get("allpages", []):
            mm = re.match(r"^(.*) \(([^()]*)\)$", pg["title"])
            if mm and mm.group(1).lower() == b.lower() and mm.group(2).lower() in ALL_Q:
                out.append([mm.group(2).lower(), pg["title"]])
        found[b] = out
        print(f"  ambiguous titles {i+1}/{len(todo)}", end="\r", flush=True)
    if todo:
        print()
        lk = lookup_titles(sorted({t for v in found.values() for _, t in v}))
        for b, v in found.items():
            res[b] = [[q, t, lk[t]["target"], lk[t]["fragment"]] for q, t in v if lk.get(t) and not lk[t]["dab"]]
        save("alts.json", res)
    return res


CLASS_RANK = ["FA", "GA", "A", "B", "C", "Start", "Stub", "List", "FL"]


def clean_heading(h):
    h = re.sub(r"<[^>]+>", "", h)
    h = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", h)
    h = re.sub(r"\{\{[^}]*\}\}", "", h)
    return h.replace("'''", "").replace("''", "").strip()


def facts_from_page(p, pmid2nbk, sp_nbks):
    rev = (p.get("revisions") or [{}])[0]
    text = rev.get("slots", {}).get("main", {}).get("content", "") or ""
    low = text.lower()
    heads = [[len(m.group(1)), clean_heading(m.group(2))]
             for m in re.finditer(r"^(={2,4})\s*(.*?)\s*\1\s*$", text, re.M)]
    nbks = set(re.findall(r"NBK\d+", text))
    cited = {n for n in nbks if n in sp_nbks}
    for pm in re.findall(r"pmid\s*=\s*(\d+)", low):
        if pm in pmid2nbk:
            cited.add(pmid2nbk[pm])
    for pm in re.findall(r"pubmed\.ncbi\.nlm\.nih\.gov/(\d+)", low):
        if pm in pmid2nbk:
            cited.add(pmid2nbk[pm])
    lead = re.split(r"\n==", text, maxsplit=1)[0]
    names = [clean_heading(b) for b in re.findall(r"\'\'\'(.+?)\'\'\'", lead)]
    for syn in re.findall(r"\|\s*synonyms?\s*=\s*([^\n|]*)", lead, re.I):
        names += [clean_heading(x) for x in re.split(r",|;|<br\s*/?>", syn)]
    names = [n.strip(" '\".,;:()").lower() for n in names]
    names = sorted({n for n in names if 2 < len(n) < 80})[:25]
    hats = [[h.group(1).lower().strip()] + [x.strip() for x in h.group(2).split("|")]
            for h in re.finditer(r"\{\{\s*(about|for|redirect|redirect2|redirect-distinguish|other uses of)\s*\|"
                                 r"([^{}]*)\}\}", lead[:4000], re.I)]
    tags = [k for k, pat in TAG_PATTERNS.items() if re.search(pat, low)]
    ass = p.get("pageassessments", {}) or {}
    projects = sorted(ass.keys())
    med = ass.get("Medicine") or {}
    cls = med.get("class", "")
    if not cls:
        ranks = [a.get("class", "") for a in ass.values() if a.get("class", "") in CLASS_RANK]
        if ranks:
            cls = max(set(ranks), key=ranks.count)
    views = sum(v for v in (p.get("pageviews") or {}).values() if v)
    return {
        "len": p.get("length", 0),
        "desc": p.get("description", ""),
        "dab": "disambiguation" in (p.get("pageprops") or {}),
        "cls": cls,
        "imp": med.get("importance", ""),
        "medical": is_medical({"projects": projects, "desc": p.get("description", "")}),
        "projects": projects,
        "views": views,
        "refs": len(re.findall(r"<ref(?:\s[^>/]*)?>", text)) + len(re.findall(r"\{\{\s*sfnp?\s*\|", low)),
        "heads": heads,
        "hat": hats,      # hatnotes: "for the pharmacological term, see Effective dose"
        "names": names,   # bold terms and infobox synonyms of the lead: the names the article answers to
        "sp_any": "statpearls" in low,
        "sp_cited": sorted(cited),
        "tags": tags,
        "cn": len(re.findall(CN_PATTERN, low)),
        "touched": rev.get("timestamp", ""),
    }


def fetch_page_facts(titles, pmid2nbk, sp_nbks):
    res = load("pages.json", {})
    todo = [t for t in titles if t not in res]
    batch = 25
    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        pages, _ = query_all({"titles": "|".join(chunk),
                              "prop": "info|description|pageassessments|pageviews|revisions|pageprops",
                              "ppprop": "disambiguation",
                              "palimit": "max", "pvipdays": "30",
                              "rvprop": "content|timestamp", "rvslots": "main"})
        for t in chunk:
            p = pages.get(t)
            res[t] = facts_from_page(p, pmid2nbk, sp_nbks) if p and not p.get("missing") else None
        if (i // batch) % 4 == 0:
            save("pages.json", res)
        print(f"  page facts {min(i+batch, len(todo))}/{len(todo)}", end="\r", flush=True)
    save("pages.json", res)
    print()
    return res


# ------------------------------------------------------------------ Wikidata: health specialty
def fetch_wikidata_specialties(titles):
    """Wikipedia title -> list of 'health specialty' (P1995) labels of its Wikidata item."""
    res = load("wd_specialty.json", {})
    todo = [t for t in titles if t not in res]
    for i in range(0, len(todo), 150):
        chunk = todo[i:i + 150]
        values = " ".join('"%s"@en' % t.replace("\\", "\\\\").replace('"', '\\"') for t in chunk)
        query = ("SELECT ?title ?specLabel WHERE { VALUES ?title { %s } "
                 "?art schema:about ?item; schema:isPartOf <https://en.wikipedia.org/>; schema:name ?title. "
                 "?item wdt:P1995 ?spec. ?spec rdfs:label ?specLabel. FILTER(LANG(?specLabel)='en') }" % values)
        body = urllib.parse.urlencode({"query": query, "format": "json"}).encode()
        for attempt in range(6):
            try:
                req = urllib.request.Request("https://query.wikidata.org/sparql", data=body,
                                             headers={"User-Agent": UA, "Accept": "application/sparql-results+json"})
                with urllib.request.urlopen(req, timeout=120) as r:
                    rows = json.loads(r.read().decode("utf-8"))["results"]["bindings"]
                break
            except Exception as e:  # noqa
                print(f"\n  Wikidata retry {attempt+1}: {e}", file=sys.stderr, flush=True)
                time.sleep(10 + attempt * 15)
        else:
            raise SystemExit("Wikidata query service failed repeatedly")
        for t in chunk:
            res[t] = []
        for b in rows:
            res[b["title"]["value"]].append(b["specLabel"]["value"])
        time.sleep(1.5)
        save("wd_specialty.json", res)
        print(f"  Wikidata specialties {min(i+150, len(todo))}/{len(todo)}", end="\r", flush=True)
    if todo:
        print()
    return res


# ------------------------------------------------------------------ main
def main():
    if "--refresh" in sys.argv:
        for n in ("lookup.json", "search.json", "pages.json", "alts.json", "wd_specialty.json"):
            p = os.path.join(CACHE, n)
            if os.path.exists(p):
                os.remove(p)
    src = os.path.join(DATA, "statpearls.json")
    if not os.path.exists(src):  # step 1 still fetching section headings: the article list is enough here
        src = os.path.join(CACHE, "articles.json")
    with open(src) as f:
        arts = json.load(f)
    pmid2nbk = {a["pmid"]: a["nbk"] for a in arts}
    sp_nbks = {a["nbk"] for a in arts}

    parsed = {a["nbk"]: parse_title(a["title"]) for a in arts}
    all_cands = sorted({c for (_, _, cands, _, _) in parsed.values() for c, _ in cands})
    print(f"{len(arts)} StatPearls articles -> {len(all_cands)} title variants to look up")
    lk = lookup_titles(all_cands)
    sr = load("search.json", {})
    pages = load("pages.json", {})
    alts = load("alts.json", {})
    need = {"search": set(), "facts": set(), "alts": set(), "lookup": set(), "refacts": set()}

    def facts(title):
        if title not in pages:
            need["facts"].add(title)
            return None
        return pages[title]

    def pick_alt(base, kind):
        """The medical 'Base (qualifier)' page for an ambiguous or wrongly matched title."""
        if base not in alts:
            need["alts"].add(base)
            return None
        order = QUALIFIERS.get(kind, CLIN_Q + ANAT_Q)
        best = None
        for q, title, target, frag in alts[base]:
            f = facts(target)
            if not f or is_dab(f) or not is_medical(f):
                continue
            rank = order.index(q) if q in order else len(order) + 1
            if best is None or rank < best[0]:
                best = (rank, title, target, frag)
        return best

    def pick_hat(f, title, came_from, exact):
        """The medical page that the hatnote of a non-medical page points to, if there is exactly one."""
        if "hat" not in f:
            need["refacts"].add(title)      # cached before hatnotes were recorded
            return None
        found = {}
        for t in hatnote_targets(f, came_from, exact):
            if t not in lk:
                need["lookup"].add(t)
                continue
            info = lk[t]
            if not info or info["dab"]:
                continue
            tf = facts(info["target"])
            if tf and not is_dab(tf) and is_medical(tf):
                found[info["target"]] = info
        if len(found) == 1:
            target, info = next(iter(found.items()))
            return (0, target, target, info["fragment"])
        return None

    def resolve(a):
        kind, flags, cands, q, _ = parsed[a["nbk"]]
        m = {"type": kind, "flags": flags, "status": "missing", "page": "", "via": "", "note": ""}
        if kind == "Case study":
            m["status"] = "skip"
            return m
        strict = kind in STRICT_TYPES
        rejected = set()

        def disambiguated(base, alt):
            m.update(status="matched", page=alt[2], via="disambiguated", fragment=alt[3] or "",
                     matched_as=alt[1], base=base)
            return m

        # 1. the title itself, in its variants
        for c, level in cands:
            info = lk.get(c)
            if level == "broader" or not info:
                continue
            if info["dab"]:
                alt = pick_alt(c, kind)
                if alt:
                    return disambiguated(c, alt)
                m["dab"] = info["target"]
                continue
            f = facts(info["target"])
            if f and is_dab(f):
                rejected.add(info["target"])
                continue
            if f and tagged_nonmedical(f):
                alt = pick_alt(c, kind) or pick_hat(f, info["target"], c, not info["redirect"])
                if alt:
                    return disambiguated(c, alt)
                if is_nontopic(f) or strict or level != "title":
                    rejected.add(info["target"])      # a same-named page from another field
                    continue
            m.update(status="matched", page=info["target"],
                     via=("redirect" if info["redirect"] else "title") + ("" if level == "title" else "/" + level),
                     fragment=info["fragment"], matched_as=c)
            return m

        # 2. Wikipedia search
        if not q:
            return m
        if q not in sr:
            need["search"].add(q)
            return m
        scored = []
        for h in sr[q]:
            if h["title"] in rejected:
                continue
            sim = max(similarity(q, h["title"]), similarity(q, h["redirect"]) if h["redirect"] else 0)
            scored.append((sim, h))
        scored.sort(key=lambda x: -x[0])       # stable: Wikipedia's own order breaks ties
        for sim, h in scored:
            if sim < 0.85:
                break
            f = facts(h["title"])
            if f is None:
                m.update(status="matched", page=h["title"], via="search", sim=round(sim, 2))  # provisional
                return m
            if is_dab(f):
                alt = pick_alt(h["title"], kind) if similarity(q, h["title"]) >= 0.85 else None
                if alt:
                    return disambiguated(h["title"], alt)
                m.setdefault("dab", h["title"])
                continue
            if tagged_nonmedical(f):
                # a page from another field is only accepted on a full, unambiguous, multi-word title match
                name = h["redirect"] if h["redirect"] and similarity(q, h["redirect"]) >= sim else h["title"]
                same = tokens(q) == tokens(name) and len(tokens(q)) >= 2
                if is_nontopic(f) or strict or m.get("dab") or not same:
                    continue
            m.update(status="matched", page=h["title"], via="search", sim=round(sim, 2))
            return m

        def usable(title):                       # a guess must at least land on a medical or untagged page
            f = facts(title)
            return f is None or not (is_dab(f) or tagged_nonmedical(f))

        for c, level in cands:                   # "The Ketogenic Diet: Clinical Applications" -> Ketogenic diet
            info = lk.get(c)
            if level == "broader" and info and not info["dab"] and usable(info["target"]):
                m.update(status="broader", page=info["target"], via="broader title",
                         note="Only a broader article was found")
                return m
        for sim, h in scored:
            if 0.5 <= sim < 0.85 and usable(h["title"]):
                m.update(status="possible", page=h["title"], via="search", sim=round(sim, 2),
                         note="Related article - check whether it covers the topic")
                return m
        for sim, h in scored:
            if contained(h["title"], q) and usable(h["title"]):
                m.update(status="broader", page=h["title"], via="search",
                         note="Only a broader article was found")
                return m
        for h in sr[q]:                          # nothing close: remember the closest real article
            f = facts(h["title"])
            if h["title"] not in rejected and not (f and is_dab(f)):
                m["nearest"] = h["title"]
                break
        return m

    # resolve, fetch whatever the decisions still needed (search results, page facts,
    # "Title (qualifier)" alternatives), and resolve again until nothing is missing
    matches = {}
    for rnd in range(1, 9):
        for k in need:
            need[k].clear()
        matches = {a["nbk"]: resolve(a) for a in arts}
        n = {k: len(v) for k, v in need.items()}
        print(f"round {rnd}: still to fetch {n}")
        if not any(n.values()):
            break
        if need["search"]:
            sr = run_searches(sorted(need["search"]))
        if need["alts"]:
            alts = fetch_alternatives(sorted(need["alts"]))
        if need["lookup"]:
            lk = lookup_titles(sorted(need["lookup"]))
        if need["refacts"]:
            for t in need["refacts"]:
                pages.pop(t, None)
            save("pages.json", pages)
            need["facts"] |= need["refacts"]
        if need["facts"]:
            pages = fetch_page_facts(sorted(need["facts"]), pmid2nbk, sp_nbks)

    titles = sorted({m["page"] for m in matches.values() if m["page"]}
                    | {m["nearest"] for m in matches.values() if m.get("nearest")})
    wd = fetch_wikidata_specialties(sorted({m["page"] for m in matches.values() if m["page"]}))
    with open(os.path.join(DATA, "wikipedia.json"), "w") as f:
        json.dump({"generated": time.strftime("%Y-%m-%d"), "matches": matches,
                   "pages": {t: pages.get(t) for t in titles},
                   "wd_specialty": {t: wd[t] for t in titles if wd.get(t)}}, f, ensure_ascii=False)
    from collections import Counter
    print("status:", dict(Counter(m["status"] for m in matches.values())))
    print("via:", dict(Counter(m["via"] for m in matches.values() if m["status"] == "matched")))
    print("Wrote data/wikipedia.json")


if __name__ == "__main__":
    main()
