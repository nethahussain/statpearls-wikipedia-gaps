#!/usr/bin/env python3
"""Step 3 - turn the StatPearls list and the Wikipedia facts into gaps, and
build the page.

Input : data/statpearls.json, data/wikipedia.json, pipeline/app.html
Output: docs/index.html + docs/data.json      (served by GitHub Pages)
        StatPearls Wikipedia gap finder.html   (single file, opens by double-click)
"""
import difflib, importlib.util, json, math, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
DATA = os.path.join(ROOT, "data")
SITE = os.path.join(ROOT, "docs")
os.makedirs(SITE, exist_ok=True)

# StatPearls heading -> (what a Wikipedia editor would call it, words that count as
# "Wikipedia already has a section for this" when found in any heading of the article)
SECTION_MAP = {
    "Etiology": ("Causes", r"caus|etiolog|aetiolog|risk factor|genetic|trigger"),
    "Epidemiology": ("Epidemiology", r"epidemiolog|prevalence|incidence|frequency|demograph|occurrence"),
    "Pathophysiology": ("Pathophysiology", r"pathophysiolog|mechanism|pathogenesis|patholog|physiolog"),
    "Histopathology": ("Histopathology", r"histo|patholog|microscop|biops|morpholog"),
    "History and Physical": ("Signs and symptoms", r"sign|symptom|presentation|clinical feature|characteristic|manifestation"),
    "Evaluation": ("Diagnosis", r"diagnos|evaluation|investigation|test|work-?up|imaging|screening|detection|assessment"),
    "Treatment / Management": ("Treatment", r"treatment|management|therap|surg|medication|intervention"),
    "Differential Diagnosis": ("Differential diagnosis", r"differential"),
    "Prognosis": ("Prognosis", r"prognos|outcome|outlook|survival|mortality|recovery"),
    "Complications": ("Complications", r"complication|sequela|risk|adverse"),
    "Staging": ("Staging / classification", r"stag|classif|grading|types"),
    "Indications": ("Medical uses", r"\buse[sd]?\b|usage|indication|application|purpose"),
    "Contraindications": ("Contraindications", r"contraindication|caution|warning|precaution"),
    "Mechanism of Action": ("Mechanism of action", r"mechanism|pharmacolog|pharmacodynamic"),
    "Adverse Effects": ("Adverse effects", r"adverse|side effect|safety|toxic|risk"),
    "Toxicity": ("Overdose / toxicity", r"overdos|toxic|poison"),
    "Technique or Treatment": ("Technique", r"technique|procedure|method|approach|process|description|treatment"),
    "Structure and Function": ("Structure / function", r"structure|function|anatomy"),
    "Structure": ("Structure", r"structure|anatomy"),
    "Function": ("Function", r"function|role|physiolog"),
    "Embryology": ("Development", r"development|embryolog|origin"),
    "Development": ("Development", r"development|embryolog|origin"),
    "Blood Supply and Lymphatics": ("Blood supply", r"blood|vascula|arter|vein|lymph|circulation|supply"),
    "Nerves": ("Nerve supply", r"nerve|innervation|supply"),
    "Physiologic Variants": ("Variation", r"variation|variant|anomal"),
    "Clinical Significance": ("Clinical significance", r"clinical|significance|patholog|disease|disorder|injur|medical|dysfunction|condition|society"),
    "Mechanism": ("Mechanism", r"mechanism|physiolog|function|regulation|process"),
    "Related Testing": ("Testing", r"test|measure|diagnos|assay|clinical"),
}
import sys
sys.path.insert(0, HERE)
import specialties  # noqa: E402

_spec = importlib.util.spec_from_file_location("matcher", os.path.join(HERE, "2_match_wikipedia.py"))
matcher = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(matcher)

# StatPearls also publishes how-to, training and practice-management pieces. They are kept,
# but given their own type so that the list of clinical topics is not cluttered by them.
GUIDANCE = re.compile(r"\b(How To|Simulation|Training|Overcoming|Advancing|Differentiating|Versus|vs\.?|Protocols?|"
                      r"Guide|Guidelines?|Strategies|Best Practices?|Curriculum|Debriefing|Competenc\w+|Leadership|"
                      r"Interprofessional|Clinical Practice|Legal|Ethic\w*|Documentation|Implications|Role of|Use of|"
                      r"Principles|Considerations|Educat\w+|Teaching|Faculty|Residen\w+|Workforce|Billing|Coding|"
                      r"Malpractice|Accreditation|Practice Management)\b", re.I)

MONTHS = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}


def iso(d):
    m = re.match(r"(\d{4})(?: (\w{3}))?(?: (\d{1,2}))?", d or "")
    if not m:
        return ""
    y, mo, da = m.group(1), MONTHS.get(m.group(2) or "", 0), m.group(3)
    return y + (f"-{mo:02d}" if mo else "") + (f"-{int(da):02d}" if mo and da else "")


def same_topic(alias, page, names, strict=False):
    """Is the redirect just another name for the article? True when the alias is close to the
    article title or to a name the article gives in bold / as a synonym in its opening."""
    a = alias.lower()
    cands = [page.lower()] + list(names or [])
    for c in cands:
        if matcher.similarity(a, c) >= (0.85 if strict else 0.5) or \
                difflib.SequenceMatcher(None, a, c).ratio() >= (0.9 if strict else 0.8):
            return True
    if strict:
        return False
    at = matcher.tokens(a)
    pool = set()
    for c in cands:
        pool |= matcher.tokens(c)
    return bool(at) and at <= pool


def build_rows():
    with open(os.path.join(DATA, "statpearls.json")) as f:
        arts = json.load(f)
    with open(os.path.join(DATA, "wikipedia.json")) as f:
        wp = json.load(f)
    matches, pages = wp["matches"], wp["pages"]
    wd_spec = wp.get("wd_specialty", {})
    abstracts = {}
    ab_path = os.path.join(DATA, "cache", "abstracts.json")   # written by step 1; titles alone still work
    if os.path.exists(ab_path):
        with open(ab_path) as f:
            abstracts = json.load(f)
    else:
        print("note: data/cache/abstracts.json is missing, specialties use titles only (run step 1)")
    spec_index = {k: i for i, (k, _, _) in enumerate(specialties.SPECIALTIES)}
    rows = []
    sec_names, sec_index = [], {}

    def sec_id(name):
        if name not in sec_index:
            sec_index[name] = len(sec_names)
            sec_names.append(name)
        return sec_index[name]

    for a in arts:
        m = matches.get(a["nbk"])
        if not m:
            continue
        row = {"n": a["nbk"], "p": a["pmid"], "t": a["title"], "k": m["type"],
               "f": "".join(x[0] for x in m["flags"]), "u": iso(a["updated"]),
               "au": a.get("authors", []) if isinstance(a.get("authors"), list) else [],
               "ss": [sec_id(x) for x in a["sections"]],
               "sn": a.get("secnums") or [],               # section numbers -> anchors on the Bookshelf page
               "ch": a.get("chapter", "")}
        # a Wikipedia-style title for an article that does not exist yet
        row["sg"] = matcher.sentence_case(matcher.parse_title(a["title"])[4])
        core = matcher.parse_title(a["title"])[2][0][0]
        if row["k"] == "Clinical" and (GUIDANCE.search(a["title"]) or len(core.split()) >= 8):
            row["k"] = "Guidance and practice"
        st = m["status"]
        topic = matcher.parse_title(a["title"])[3]
        # a search hit that names the topic in its opening is the topic's article after all
        if st in ("possible", "missing"):
            cand = m.get("page") or m.get("nearest") or ""
            cpg = pages.get(cand)
            if cand and cpg and topic and not matcher.is_dab(cpg) and not matcher.tagged_nonmedical(cpg) \
                    and same_topic(topic, cand, cpg.get("names"), strict=True):
                m = dict(m, status="matched", page=cand, via="search")
                st = "matched"
        pg = pages.get(m.get("page") or "") if m.get("page") else None
        # a search hit can be a disambiguation or set-index page: that is not an article
        if pg and matcher.is_dab(pg):
            m = dict(m, status="missing", dab=m["page"], page="", nearest="")
            st, pg = "missing", None
        via = m.get("via", "")
        if st == "skip":
            row["s"] = "skip"
        elif st == "matched" and pg and not m.get("fragment") and via.startswith("redirect") \
                and not same_topic(m.get("matched_as") or "", m["page"], pg.get("names")):
            row["s"] = "within"   # e.g. "Neuroretinitis" -> "Optic neuritis"
            row["c"] = "redirect"
        elif st == "matched" and pg and not m.get("fragment"):
            row["s"] = "article"
            row["c"] = ("exact" if via == "title" else "redirect" if via == "redirect"
                        else "search" if via == "search" else "disambig" if via == "disambiguated" else "variant")
        elif st in ("matched", "broader", "possible") and pg:
            row["s"] = "within"
            row["c"] = "section" if m.get("fragment") else ("broader" if st == "broader" else "related")
            if m.get("fragment"):
                row["fr"] = m["fragment"].replace("_", " ")
        else:
            row["s"] = "none"
            near = pages.get(m.get("nearest") or "")
            if m.get("nearest") and not (near and matcher.is_dab(near)):
                row["nr"] = m["nearest"]
            if m.get("dab"):
                row["dab"] = m["dab"]
        if row["s"] in ("article", "within"):
            row.update({"w": m["page"], "l": pg["len"], "q": pg["cls"] or "", "i": pg["imp"] or "",
                        "pv": pg["views"], "r": pg["refs"], "d": pg["desc"], "m": int(matcher.is_medical(pg)),
                        "tg": pg["tags"], "cn": pg["cn"],
                        "ct": int(a["nbk"] in pg["sp_cited"]),
                        "ca": int(bool(pg["sp_cited"]) or pg["sp_any"])})
            if m.get("matched_as") and m["matched_as"] != m["page"]:
                row["ma"] = m["matched_as"]
            if m.get("base"):
                row["bs"] = m["base"]
            # the matched title uses under half of the words of the StatPearls topic, e.g.
            # "Bones (Ilium, Ischium, and Pubis)" matched as "Bones": worth a second look
            ct, mt = matcher.tokens(core), matcher.tokens(m.get("base") or m.get("matched_as") or m["page"])
            if ct and len(ct & mt) / len(ct) < 0.5:
                row["ck"] = 1
        if row["s"] == "article":
            heads = [h[1].lower() for h in pg["heads"]]
            missing, present, considered = [], [], 0
            seen = set()
            for s in a["sections"]:
                if s not in SECTION_MAP:
                    continue
                label, pat = SECTION_MAP[s]
                if label in seen:
                    continue
                seen.add(label)
                considered += 1
                (present if any(re.search(pat, h) for h in heads) else missing).append(label)
            row["ms"], row["ps"] = missing, present
            row["wh"] = [h[1] for h in pg["heads"] if h[0] == 2 and not re.match(
                r"(?i)(see also|references?|external links?|notes?|further reading|bibliography|sources|citations|footnotes|gallery|additional images)$", h[1])]
            size = "stub" if (pg["cls"] == "Stub" or pg["len"] < 4000) else \
                   "short" if (pg["cls"] == "Start" or pg["len"] < 10000) else ""
            sources = bool(set(pg["tags"]) & {"medref", "refimprove", "primary"}) or pg["cn"] >= 2 or pg["refs"] < 5
            row["z"] = size
            row["sr"] = int(sources)
            gaps = (2 if size == "stub" else 1 if size == "short" else 0) + min(len(missing), 5) \
                + int(sources) + int("update" in pg["tags"])
            row["g"] = gaps
            row["pr"] = round(gaps * math.log10(pg["views"] + 10), 1)
        wd = wd_spec.get(row.get("w", ""), []) if row["s"] == "article" else []
        row["sp"] = [spec_index[k] for k in specialties.classify(a["title"], abstracts.get(a["pmid"], ""),
                                                                 row["k"], a["sections"], wd)]
        if row["s"] == "none":
            # titles the live refresh tries, to see whether the article has been written since
            row["cd"] = [c for c, level in matcher.parse_title(a["title"])[2] if level != "broader"][:6]
        rows.append(row)
    return rows, wp.get("generated", ""), sec_names


def main():
    rows, generated, sec_names = build_rows()
    payload = {"generated": generated, "sec": sec_names,
               # StatPearls heading -> [Wikipedia label, pattern that a Wikipedia heading must match]
               "map": {k: [v[0], v[1]] for k, v in SECTION_MAP.items()},
               "spec": [[k, label, int(member)] for k, label, member in specialties.SPECIALTIES],
               # the same rules the page uses when it re-checks Wikipedia live
               "live": {"med": matcher.MED_RE.pattern, "nontopic": sorted(matcher.NONTOPIC_PROJECTS),
                        "tags": matcher.TAG_PATTERNS, "cn": matcher.CN_PATTERN, "classes": matcher.CLASS_RANK},
               "rows": rows}
    data_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(SITE, "data.json"), "w") as f:
        f.write(data_json)
    with open(os.path.join(HERE, "app.html")) as f:
        app = f.read()
    cut = app.index('<div class="wrap">')          # everything before it is <head> material
    page = ('<!doctype html>\n<html lang="en">\n<head>\n' + app[:cut] + '</head>\n<body>\n'
            + app[cut:] + "\n</body>\n</html>\n")
    # served version: the page fetches data.json that sits next to it
    with open(os.path.join(SITE, "index.html"), "w") as f:
        f.write(page.replace("/*__INLINE_DATA__*/", ""))
    # single-file version: data embedded, works from the file system
    inline = "window.SPW_DATA=" + data_json.replace("</", "<\\/") + ";"
    with open(os.path.join(ROOT, "StatPearls Wikipedia gap finder.html"), "w") as f:
        f.write(page.replace("/*__INLINE_DATA__*/", inline))

    from collections import Counter
    c = Counter(r["s"] for r in rows)
    print(f"{len(rows)} StatPearls articles | no article: {c['none']} | only within another article: {c['within']} "
          f"| own article: {c['article']} | case studies skipped: {c['skip']}")
    art = [r for r in rows if r["s"] == "article"]
    print(f"of the {len(art)} with an article: {sum(r['ct'] for r in art)} already cite the StatPearls article, "
          f"{sum(1 for r in art if r['g'] > 0)} have at least one gap")
    print(f"data.json {len(data_json)/1e6:.1f} MB")


if __name__ == "__main__":
    main()
