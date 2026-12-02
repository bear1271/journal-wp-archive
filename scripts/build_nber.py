#!/usr/bin/env python3
"""Build NBER working-paper catalog from NBER's official bulk metadata CSVs.

Source: https://www.nber.org/research/data/nber-working-papers-and-chapters-metadata
Files are cached under .cache/nber/. Run with --refresh to re-download.
"""
import argparse
import collections
import csv
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (CACHE, CATALOG, clean_text, http_get, http_json,
                    load_manifest, now_iso, save_manifest, write_jsonl)

BASE = "http://data.nber.org/nber_paper_chapter_metadata/csv/"
FILES = ["title.csv", "date.csv", "auths.csv", "jel.csv", "ref.csv", "abs.csv"]
CACHE_DIR = os.path.join(CACHE, "nber")
PAPER_RE = re.compile(r"^[wht]\d{4,5}$")


def ensure_files(refresh=False):
    os.makedirs(CACHE_DIR, exist_ok=True)
    for name in FILES:
        path = os.path.join(CACHE_DIR, name)
        if refresh or not os.path.exists(path):
            print("downloading", name, flush=True)
            data = http_get(BASE + name, timeout=300)
            with open(path + ".tmp", "wb") as f:
                f.write(data)
            os.replace(path + ".tmp", path)


def read_map(filename, value_field, multi=False):
    path = os.path.join(CACHE_DIR, filename)
    out = collections.defaultdict(list) if multi else {}
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        for row in csv.DictReader(f):
            paper = (row.get("paper") or "").strip()
            if not paper:
                continue
            value = (row.get(value_field) or "").strip()
            if multi:
                if value:
                    out[paper].append(value)
            else:
                out[paper] = value
    return out


def patch_recent_authors(needed, min_year, refresh=False):
    """Newest papers carry author=NULL in the bulk CSVs; the public listing API
    has them. Cache results so re-runs are cheap."""
    cache_path = os.path.join(CACHE_DIR, "authors_recent.json")
    cache = {}
    if os.path.exists(cache_path) and not refresh:
        with open(cache_path, encoding="utf-8") as f:
            cache = json.load(f)
    needed = set(needed)
    found = {k: v for k, v in cache.items() if k in needed}
    page = 1
    while needed - set(found) and page <= 40:
        url = ("https://www.nber.org/api/v1/working_page_listing/contentType/"
               "working_paper/_/_/search?page=%d&perPage=100&sortBy=public_date" % page)
        try:
            data = http_json(url, timeout=60)
        except Exception as exc:  # noqa: BLE001
            print("  author patch api failed:", exc)
            break
        results = data.get("results") or []
        if not results:
            break
        years = []
        for item in results:
            match = re.search(r"/papers/([wht]\d+)", item.get("url") or "")
            if match:
                cache[match.group(1)] = [clean_text(a) for a in item.get("authors") or []]
            year_match = re.search(r"(\d{4})", item.get("displaydate") or "")
            if year_match:
                years.append(int(year_match.group(1)))
        found = {k: v for k, v in cache.items() if k in needed}
        if years and min(years) < min_year:
            break
        page += 1
        time.sleep(0.5)
    with open(cache_path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False)
    os.replace(cache_path + ".tmp", cache_path)
    return {k: v for k, v in found.items() if v}


def parse_abstracts():
    """abs.csv quirk: commas inside the abstract were rewritten as '","'.
    Rebuild by replacing the sequence back and dropping empty version columns."""
    out = {}
    path = os.path.join(CACHE_DIR, "abs.csv")
    with open(path, encoding="utf-8", errors="replace", newline="") as f:
        for line in f:
            line = line.rstrip("\r\n")
            if not line.startswith('"'):
                continue
            body = line[1:]
            if "\t" not in body[:16]:
                continue
            paper, rest = body.split("\t", 1)
            if not PAPER_RE.match(paper):
                continue
            text = rest.replace('","', ",")
            text = re.sub(r'[",\s]+$', "", text)
            text = text.replace("\\n", " ")
            text = clean_text(text)
            if text and text != "\\N":
                out[paper] = text
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--no-patch", action="store_true", help="skip author backfill via listing API")
    args = ap.parse_args()
    ensure_files(args.refresh)

    titles = read_map("title.csv", "title")
    dates = read_map("date.csv", "issue_date")
    authors = read_map("auths.csv", "name", multi=True)
    jel = read_map("jel.csv", "jel", multi=True)
    abstracts = parse_abstracts()
    published_doi = {}
    with open(os.path.join(CACHE_DIR, "ref.csv"), encoding="utf-8", errors="replace", newline="") as f:
        for row in csv.DictReader(f):
            paper = (row.get("paper") or "").strip()
            doi = (row.get("doi") or "").strip()
            if paper and doi and doi.upper() != "NULL" and paper not in published_doi:
                published_doi[paper] = doi

    by_year = collections.defaultdict(list)
    missing_abs = 0
    null_author_papers = {}
    for paper, issue_date in dates.items():
        if not PAPER_RE.match(paper) or not issue_date[:4].isdigit():
            continue
        year = int(issue_date[:4])
        title = clean_text(titles.get(paper, ""))
        if not title or title in ("None", "NULL", "\\N"):
            continue
        abstract = abstracts.get(paper)
        if not abstract:
            missing_abs += 1
        paper_authors = [a for a in authors.get(paper, []) if a and a != "NULL"]
        if not paper_authors and paper not in ("w13800", "w21929"):  # withdrawn papers
            null_author_papers[paper] = year
        rec = {
            "id": "nber-" + paper,
            "source": "nber",
            "group": "working_papers",
            "journal_key": "nber",
            "journal": "NBER Working Paper",
            "number": paper,
            "title": title,
            "authors": paper_authors,
            "abstract": abstract,
            "abstract_source": "nber-bulk" if abstract else None,
            "jel": jel.get(paper, []),
            "published_doi": published_doi.get(paper),
            "published_date": issue_date,
            "year": year,
            "url": "https://www.nber.org/papers/" + paper,
            "fetched_at": now_iso(),
        }
        by_year[year].append(rec)

    if null_author_papers and not args.no_patch:
        print("patched authors for %d recent papers via listing API" % len(null_author_papers))
        patched = patch_recent_authors(null_author_papers.keys(),
                                       min(null_author_papers.values()), args.refresh)
        for rows in by_year.values():
            for rec in rows:
                if not rec["authors"] and rec["number"] in patched:
                    rec["authors"] = patched[rec["number"]]
    author_missing = sum(1 for rows in by_year.values() for rec in rows if not rec["authors"])

    total = 0
    for year, rows in sorted(by_year.items()):
        rows.sort(key=lambda r: r["number"])
        write_jsonl("%s/working_papers/nber/%d.jsonl" % (CATALOG, year), rows)
        total += len(rows)
    print("wrote %d NBER working papers across %d years (missing abstract: %d, missing authors: %d)"
          % (total, len(by_year), missing_abs, author_missing))

    manifest = load_manifest()
    manifest["sources"]["nber"] = {
        "last_run": now_iso(),
        "total": total,
        "abstract_missing": missing_abs,
        "author_missing": author_missing,
        "years": {str(y): len(v) for y, v in sorted(by_year.items())},
    }
    save_manifest(manifest)


if __name__ == "__main__":
    main()
