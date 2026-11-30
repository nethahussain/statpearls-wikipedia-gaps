#!/usr/bin/env python3
"""Refuse to publish a build that looks broken.

Compares the freshly built docs/data.json with the one in the last commit. A run that lost
many articles, matches, section lists or specialties (an API outage, a changed response
format) fails here, so the live page keeps its previous data.
"""
import json, os, subprocess, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def stats(rows):
    return {
        "articles": len(rows),
        "with own Wikipedia article": sum(r["s"] == "article" for r in rows),
        "with section headings": sum(bool(r.get("ss")) for r in rows),
        "with a specialty": sum(bool(r.get("sp")) for r in rows),
    }


def main():
    with open(os.path.join(ROOT, "docs", "data.json")) as f:
        new = stats(json.load(f)["rows"])
    print("new build:", new)
    sample = int(os.environ.get("SP_SAMPLE") or 0)
    if sample:
        ok = new["articles"] >= 0.9 * sample and new["with own Wikipedia article"] >= 0.3 * new["articles"] \
            and new["with a specialty"] >= 0.6 * new["articles"]
        print("sample run", "looks fine" if ok else "FAILED the sanity check")
        sys.exit(0 if ok else 1)
    old_json = subprocess.run(["git", "show", "HEAD:docs/data.json"], cwd=ROOT, capture_output=True, text=True).stdout
    old = stats(json.loads(old_json)["rows"])
    print("published :", old)
    need = {"articles": 0.97, "with own Wikipedia article": 0.9, "with section headings": 0.9, "with a specialty": 0.85}
    bad = [k for k, share in need.items() if new[k] < share * old[k]]
    if bad:
        print("NOT PUBLISHING: these counts dropped too far:", ", ".join(bad))
        sys.exit(1)
    print("build accepted")


if __name__ == "__main__":
    main()
