#!/usr/bin/env python3
"""Step 1 - download the list of every StatPearls article from NCBI.

Uses only the public NCBI E-utilities API (no scraping of the Bookshelf pages):
  * PubMed  -> one record per StatPearls article (title, NBK id, PMID, last update)
  * Books   -> one record per section of each article (the headings)

Output: data/statpearls.json
Re-running resumes from the cache in data/cache/.
"""
import json, os, sys, time, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "..", "data")
CACHE = os.path.join(DATA, "cache")
os.makedirs(CACHE, exist_ok=True)

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
TOOL = "statpearls_wikipedia_gap_finder"
UA = "StatPearlsWikipediaGapFinder/1.0 (offline research script)"
PAUSE = 0.4  # NCBI allows 3 requests/second without an API key


def call(endpoint, params, tries=6):
    params = dict(params, tool=TOOL, retmode="json")
    body = urllib.parse.urlencode(params).encode()
    for attempt in range(tries):
        try:
            req = urllib.request.Request(EUTILS + endpoint, data=body, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                txt = r.read().decode("utf-8", "replace")
            time.sleep(PAUSE)
            # strict=False: NCBI sometimes leaves raw control characters in strings
            d = json.loads(txt, strict=False)
            if "error" in d and "result" not in d and "esearchresult" not in d:
                raise RuntimeError(d["error"])
            return d
        except Exception as e:  # noqa
            wait = 2 + attempt * 4
            print(f"  retry {attempt+1} after error: {e} (waiting {wait}s)", file=sys.stderr)
            time.sleep(wait)
    raise SystemExit(f"NCBI request failed repeatedly: {endpoint}")


def cached(name, fn):
    path = os.path.join(CACHE, name)
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    val = fn()
    with open(path + ".tmp", "w") as f:
        json.dump(val, f)
    os.replace(path + ".tmp", path)
    return val


# ---------------------------------------------------------------- articles
def fetch_articles():
    s = call("esearch.fcgi", {"db": "pubmed", "term": '"StatPearls"[Book]', "retmax": 10000})
    res = s["esearchresult"]
    ids, count = res["idlist"], int(res["count"])
    print(f"PubMed lists {count} StatPearls articles")
    if count > len(ids):
        # PubMed returns at most 10,000 ids per query; split by publication-date sort order
        raise SystemExit("More than 10,000 articles: split the PubMed query (e.g. by title initial).")
    out = []
    for i in range(0, len(ids), 200):
        chunk = ids[i:i + 200]
        d = call("esummary.fcgi", {"db": "pubmed", "id": ",".join(chunk)})["result"]
        for pmid in chunk:
            r = d.get(pmid)
            if not r or r.get("bookname") != "statpearls":
                continue
            nbk = next((a["value"] for a in r.get("articleids", []) if a["idtype"] == "bookaccession"), "")
            out.append({
                "pmid": pmid,
                "nbk": nbk,
                "title": r.get("title", "").rstrip(". ").strip(),
                "updated": r.get("docdate", ""),
                "chapter": r.get("chapter", ""),
                "authors": [x.get("name", "") for x in r.get("authors", []) if x.get("name")],
            })
        print(f"  articles {min(i+200, len(ids))}/{len(ids)}", end="\r", flush=True)
    print()
    return out


# ---------------------------------------------------------------- sections
def fetch_sections():
    s = call("esearch.fcgi", {"db": "books", "term": "statpearls[book]", "usehistory": "y", "retmax": 0})
    res = s["esearchresult"]
    count, webenv, qk = int(res["count"]), res["webenv"], res["querykey"]
    print(f"Bookshelf lists {count} StatPearls records (articles + sections)")
    secs = {}
    step = 500
    for start in range(0, count, step):
        d = call("esummary.fcgi", {"db": "books", "WebEnv": webenv, "query_key": qk,
                                   "retstart": start, "retmax": step})["result"]
        for uid in d.get("uids", []):
            r = d[uid]
            if r.get("rtype") != "sec":
                continue
            nbk = r.get("chapteraccessionid", "")
            # rid looks like NBK551723/article-28500.s15 ; deeper levels have more dots
            sid = r.get("rid", "").split("/")[-1]
            depth = sid.count(".")
            if depth > 1:
                continue  # keep top-level headings only
            secs.setdefault(nbk, []).append((sid, r.get("title", "").strip()))
        print(f"  sections {min(start+step, count)}/{count}", end="\r", flush=True)
    print()

    def order(item):
        tail = item[0].rsplit(".s", 1)[-1]
        return int(tail) if tail.isdigit() else 999

    # [number, title]: the number gives the anchor of the section on the Bookshelf page (#article-28500.s3)
    return {k: [[order(x), x[1]] for x in sorted(v, key=order)] for k, v in secs.items()}


# ---------------------------------------------------------------- abstracts
def fetch_abstracts(pmids):
    """PMID -> abstract text. Used only to work out the specialty of each article."""
    import xml.etree.ElementTree as ET
    out = {}
    for i in range(0, len(pmids), 200):
        chunk = pmids[i:i + 200]
        body = urllib.parse.urlencode({"db": "pubmed", "id": ",".join(chunk), "retmode": "xml", "tool": TOOL}).encode()
        for attempt in range(6):
            try:
                req = urllib.request.Request(EUTILS + "efetch.fcgi", data=body, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=180) as r:
                    root = ET.fromstring(r.read())
                break
            except Exception as e:  # noqa
                print(f"  retry {attempt+1} after error: {e}", file=sys.stderr)
                time.sleep(3 + attempt * 5)
        else:
            raise SystemExit("NCBI efetch failed repeatedly")
        time.sleep(PAUSE)
        for doc in root.iter("BookDocument"):
            pmid = doc.findtext("PMID") or ""
            out[pmid] = " ".join("".join(t.itertext()).strip() for t in doc.iter("AbstractText"))
        print(f"  abstracts {min(i+200, len(pmids))}/{len(pmids)}", end="\r", flush=True)
    print()
    return out


def main():
    arts = cached("articles.json", fetch_articles)
    sample = int(os.environ.get("SP_SAMPLE") or 0)
    if sample:
        # quick test of the whole pipeline (used by the GitHub workflow's dry run): an evenly
        # spread sample of articles, no section headings. Never use this for the published list.
        arts = sorted(arts, key=lambda a: a["title"].lower())
        arts = arts[::max(1, len(arts) // sample)][:sample]
        secs = {}
        print(f"SAMPLE MODE: {len(arts)} articles, section headings skipped")
        ab_path = os.path.join(CACHE, "abstracts.json")
        if not os.path.exists(ab_path):
            with open(ab_path, "w") as f:
                json.dump(fetch_abstracts([a["pmid"] for a in arts]), f)
    else:
        secs = cached("sections_numbered.json", fetch_sections)
        cached("abstracts.json", lambda: fetch_abstracts([a["pmid"] for a in arts]))   # read by step 3
    n_with = 0
    for a in arts:
        pairs = secs.get(a["nbk"], [])
        a["sections"] = [t for _, t in pairs]
        a["secnums"] = [n for n, _ in pairs]
        n_with += bool(a["sections"])
    arts.sort(key=lambda a: a["title"].lower())
    with open(os.path.join(DATA, "statpearls.json"), "w") as f:
        json.dump(arts, f, ensure_ascii=False)
    print(f"Wrote data/statpearls.json: {len(arts)} articles, {n_with} with section headings")


if __name__ == "__main__":
    main()
