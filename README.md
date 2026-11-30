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

What the page does:

- **Find a topic.** Paste a StatPearls link such as `https://www.ncbi.nlm.nih.gov/books/NBK551723/`
  in the search box to jump to that article.
- **Filter by specialty.** General (internal) medicine with its subspecialties, radiology and
  nuclear medicine, and 25 more. Rules are in `pipeline/specialties.py`.
- **See how to bridge each gap.** Every row opens to a section-by-section comparison, a list of
  steps (which section to add and where, which StatPearls section covers it, when a redirect is
  the better fix), an outline to copy and a ready `{{cite book}}` reference.
- **Refresh from Wikipedia.** The green button re-reads the articles in the current list live
  from Wikipedia in the browser and recomputes their gaps. It also notices when a missing
  article has been written. New StatPearls articles and re-matching need the scripts below.
- **Export.** Copy the current list as a wikitext table or for a spreadsheet.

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

1. `1_fetch_statpearls.py` – article list, authors, update dates, section headings and abstracts
   from the NCBI E-utilities API (about 10 minutes). Delete `data/cache/articles.json`,
   `data/cache/sections_numbered.json` and `data/cache/abstracts.json` first to pick up new
   StatPearls articles. The abstracts stay in the cache and are only used to assign specialties.
2. `2_match_wikipedia.py` – finds the Wikipedia article for each title and reads its size,
   class, views, headings, references and clean-up tags (about an hour). Wikimedia allows 200
   requests a minute only when the User-Agent carries a contact, hence `WIKI_CONTACT`; without
   it the script drops to 9 a minute and takes most of a day. It resumes from `data/cache/` if
   interrupted. `--refresh` throws the Wikipedia cache away.
3. `3_build.py` – scores the gaps and writes `docs/` (`index.html` + `data.json`, the folder
   GitHub Pages serves) plus `StatPearls Wikipedia gap finder.html`, a single-file copy with the
   data embedded that opens by double-click. Commit and push `docs/` to update the live tool.

## Automatic refresh

`.github/workflows/refresh.yml` runs the three steps on GitHub every Monday and publishes the
result. A build that lost many articles or matches is not published (`pipeline/check_build.py`).
To start it by hand: Actions tab → “Refresh data” → “Run workflow”. Tick “dry run” for a
five-minute test on a 150-article sample that publishes nothing.

## Files

| Path | What it is |
| --- | --- |
| `docs/` | The live page and its data |
| `pipeline/app.html` | Page template (edit this, then run step 3) |
| `pipeline/3_build.py` | Gap rules: section mapping, stub/short limits, priority |
| `pipeline/specialties.py` | Specialty rules: title terms, abstract terms, Wikidata labels |
| `data/` | Downloaded StatPearls list and Wikipedia facts (the cache is not in the repository) |

## Known limits

- Section gaps compare headings only. A topic covered in running text without its own
  heading still shows as a gap.
- Title matching can pick the wrong page for generic titles. Such rows carry a
  “Double-check match” flag (no medical WikiProject on the page, found by search, or
  matched on under half of the title's words).
- Specialties come from keywords and from Wikidata, so some articles are filed too widely
  and about 8% are not classified at all.
- Suggestions follow from the detected gaps by rule; they do not read the article.
- “No Wikipedia article” means no page or redirect under the title's variants and nothing
  close in search. The topic may still be described under a quite different name.
