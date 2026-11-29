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
        if len(w) > 1 and w[0].lower() in SUBREGIONS:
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
MED_PROJECTS = ("medicine", "anatomy", "pharmacology", "physiology", "molecular biology", "neuroscience",
                "psychology", "biology", "health", "nursing", "dentistry", "veterinary", "microbiology",
                "virus", "genetics", "disability", "autism", "chemi", "biochem", "psychiatr", "medical",
                "epidemiology", "toxicology", "death", "cell", "first aid", "emergency", "covid", "aids",
                "sexology", "drugs", "food", "sports", "ophthalm", "radiology", "pathology", "hospital")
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
        "medical": any(any(k in pr.lower() for k in MED_PROJECTS) for pr in projects),
        "projects": projects[:12],
        "views": views,
        "refs": len(re.findall(r"<ref(?:\s[^>/]*)?>", text)) + len(re.findall(r"\{\{\s*sfnp?\s*\|", low)),
        "heads": heads,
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


# ------------------------------------------------------------------ main
def main():
    if "--refresh" in sys.argv:
        for n in ("lookup.json", "search.json", "pages.json"):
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

    def first_hit(cands, levels, allow_dab=False):
        for c, level in cands:
            if level in levels and lk.get(c) and (allow_dab or not lk[c]["dab"]):
                return c, level, lk[c]
        return None

    matches, need_search = {}, {}
    for a in arts:
        kind, flags, cands, q, _ = parsed[a["nbk"]]
        m = {"type": kind, "flags": flags, "status": "missing", "page": "", "via": "", "note": ""}
        matches[a["nbk"]] = m
        if kind == "Case study":
            m["status"] = "skip"
            continue
        hit = first_hit(cands, ("title", "synonym", "narrowed"))
        if hit:
            c, level, info = hit
            m.update(status="matched", page=info["target"],
                     via=("redirect" if info["redirect"] else "title") + ("" if level == "title" else "/" + level),
                     fragment=info["fragment"], matched_as=c)
        else:
            need_search[a["nbk"]] = q
    print(f"direct/redirect matches: {sum(m['status']=='matched' for m in matches.values())}; "
          f"searching Wikipedia for {len(need_search)} more")

    sr = run_searches(sorted(set(need_search.values())))
    for nbk, q in need_search.items():
        m = matches[nbk]
        kind, flags, cands, _, _ = parsed[nbk]
        best, best_sim = None, 0.0
        for h in sr.get(q, []):
            s = max(similarity(q, h["title"]), similarity(q, h["redirect"]) if h["redirect"] else 0)
            if s > best_sim:
                best, best_sim = h, s
        top = sr.get(q, [{}])[0].get("title", "") if sr.get(q) else ""
        broader = first_hit(cands, ("broader",))
        dab = first_hit(cands, ("title", "synonym"), allow_dab=True)
        if best and best_sim >= 0.85:
            m.update(status="matched", page=best["title"], via="search", sim=round(best_sim, 2))
        elif broader:
            m.update(status="broader", page=broader[2]["target"], via="broader title",
                     note="Only a broader article was found")
        elif best and best_sim >= 0.5:
            m.update(status="possible", page=best["title"], via="search", sim=round(best_sim, 2),
                     note="Related article - check whether it covers the topic")
        elif any(contained(h["title"], q) for h in sr.get(q, [])):
            parent = next(h["title"] for h in sr[q] if contained(h["title"], q))
            m.update(status="broader", page=parent, via="search",
                     note="Only a broader article was found")
        else:
            m.update(status="missing", page="", nearest=top, sim=round(best_sim, 2))
        if dab and m["status"] != "matched":
            m["dab"] = dab[2]["target"]

    # the closest search hit of an unmatched topic is read too: step 3 checks whether that
    # article names the topic in its opening (e.g. as a bold synonym)
    titles = sorted({m["page"] for m in matches.values() if m["page"]}
                    | {m["nearest"] for m in matches.values() if m.get("nearest")})
    print(f"reading {len(titles)} Wikipedia articles")
    pages = fetch_page_facts(titles, pmid2nbk, sp_nbks)

    with open(os.path.join(DATA, "wikipedia.json"), "w") as f:
        json.dump({"generated": time.strftime("%Y-%m-%d"), "matches": matches,
                   "pages": {t: pages.get(t) for t in titles}}, f, ensure_ascii=False)
    from collections import Counter
    print("status:", dict(Counter(m["status"] for m in matches.values())))
    print("Wrote data/wikipedia.json")


if __name__ == "__main__":
    main()
