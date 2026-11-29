# StatPearls Wikipedia Gap Finder

Checks every StatPearls article on the NCBI Bookshelf against English Wikipedia and lists
the gaps StatPearls could help fill:

- **No Wikipedia article** – no page or redirect exists for the topic.
- **Only inside another article** – the title redirects to a section, or only a broader or
  related article exists.
- **Has its own article** – ranked by how many gaps it has and how many people read it:
  stub or short, no section for something StatPearls covers (epidemiology, prognosis,
  differential diagnosis, blood supply …), needs sources, or does not cite StatPearls yet.

**Live tool: https://nethahussain.github.io/statpearls-wikipedia-gaps/**

Paste a StatPearls link such as `https://www.ncbi.nlm.nih.gov/books/NBK551723/` in the search
box to jump to that article. Each row opens to a section-by-section comparison and a ready
`{{cite book}}` reference. The lists can be copied as a wikitext table or for a spreadsheet.

StatPearls is CC BY-NC-ND 4.0: cite it, do not copy its text into Wikipedia.

## Refreshing the data

Python 3 only, no packages to install. No language model is involved; the same inputs give
the same list.

```bash
python3 pipeline/1_fetch_statpearls.py
```

```bash
WIKI_CONTACT="https://en.wikipedia.org/wiki/User:YourUserName" python3 pipeline/2_match_wikipedia.py --refresh
```

```bash
python3 pipeline/3_build.py
```

1. `1_fetch_statpearls.py` – article list, authors, update dates and section headings from the
   NCBI E-utilities API (about 6 minutes). Delete `data/cache/articles.json` and
   `data/cache/sections.json` first to pick up new StatPearls articles.
2. `2_match_wikipedia.py` – finds the Wikipedia article for each title and reads its size,
   class, views, headings, references and clean-up tags (about an hour). Wikimedia allows 200
   requests a minute only when the User-Agent carries a contact, hence `WIKI_CONTACT`; without
   it the script drops to 9 a minute and takes most of a day. It resumes from `data/cache/` if
   interrupted. `--refresh` throws the Wikipedia cache away.
3. `3_build.py` – scores the gaps and writes `docs/` (`index.html` + `data.json`, the folder
   GitHub Pages serves) plus `StatPearls Wikipedia gap finder.html`, a single-file copy with the
   data embedded that opens by double-click. Commit and push `docs/` to update the live tool.

## Files

| Path | What it is |
| --- | --- |
| `docs/` | The live page and its data |
| `pipeline/app.html` | Page template (edit this, then run step 3) |
| `pipeline/3_build.py` | Gap rules: section mapping, stub/short limits, priority |
| `data/` | Downloaded StatPearls list and Wikipedia facts (the cache is not in the repository) |

## Known limits

- Section gaps compare headings only. A topic covered in running text without its own
  heading still shows as a gap.
- Title matching can pick the wrong page for generic titles. Such rows carry a
  “Double-check match” flag (no medical WikiProject on the page, found by search, or
  matched on under half of the title's words).
- “No Wikipedia article” means no page or redirect under the title's variants and nothing
  close in search. The topic may still be described under a quite different name.
