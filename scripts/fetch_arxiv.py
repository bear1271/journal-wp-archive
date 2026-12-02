#!/usr/bin/env python3
"""Harvest arXiv econ.* + cs.GT metadata and abstracts via the official export API.

Writes catalog/working_papers/arxiv/<year>.jsonl
"""
import argparse
import collections
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (CATALOG, clean_text, http_get, load_manifest, now_iso,
                    read_jsonl, save_manifest, write_jsonl)

CATEGORIES = ["econ.EM", "econ.GN", "econ.TH", "cs.GT"]
API = "https://export.arxiv.org/api/query"
NS = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom",
      "os": "http://a9.com/-/spec/opensearch/1.1/"}
PAGE = 1000


def text(node, path):
    el = node.find(path, NS)
    return el.text.strip() if el is not None and el.text else ""


FIRST_YEAR = 1991


def fetch_page(search_query, start, page_size):
    slow_retries = 0
    while True:
        query = urllib.parse.urlencode({
            "search_query": search_query,
            "start": start,
            "max_results": page_size,
            "sortBy": "submittedDate",
            "sortOrder": "ascending",
        })
        try:
            return http_get(API + "?" + query, timeout=180, retries=3)
        except urllib.error.HTTPError as exc:
            if exc.code not in (500, 502, 503, 504):
                raise
            if page_size > 200:
                page_size //= 2
                print("    HTTP %d, retry with page_size=%d" % (exc.code, page_size), flush=True)
                time.sleep(15)
                continue
            slow_retries += 1
            if slow_retries > 5:
                raise
            print("    HTTP %d, cooling down 60s (retry %d/5)" % (exc.code, slow_retries),
                  flush=True)
            time.sleep(60)


def harvest_category(category, first_year=FIRST_YEAR, last_year=None):
    out = {}
    last_year = last_year or datetime.now().year
    grand = 0
    for year in range(first_year, last_year + 1):
        search = "cat:%s AND submittedDate:[%d0101 TO %d1231]" % (category, year, year)
        start = 0
        total = None
        got = 0
        while total is None or start < total:
            raw = fetch_page(search, start, PAGE)
            root = ET.fromstring(raw)
            if total is None:
                total_el = root.find("os:totalResults", NS)
                total = int(total_el.text) if total_el is not None else 0
                grand += total
            entries = root.findall("a:entry", NS)
            if not entries:
                break
            for entry in entries:
                raw_id = text(entry, "a:id")
                m = re.search(r"abs/([^v]+)", raw_id)
                if not m:
                    continue
                base_id = m.group(1)
                authors = [text(a, "a:name") for a in entry.findall("a:author", NS)]
                cats = [c.get("term") for c in entry.findall("a:category", NS) if c.get("term")]
                primary_el = entry.find("arxiv:primary_category", NS)
                primary = (primary_el.get("term") if primary_el is not None
                           else (cats[0] if cats else None))
                published = text(entry, "a:published")[:10]
                out[base_id] = {
                    "id": "arxiv-" + base_id,
                    "source": "arxiv",
                    "group": "working_papers",
                    "journal_key": "arxiv",
                    "journal": "arXiv",
                    "primary_category": primary,
                    "categories": cats,
                    "title": clean_text(text(entry, "a:title")),
                    "authors": [a for a in authors if a],
                    "abstract": clean_text(text(entry, "a:summary")) or None,
                    "abstract_source": "arxiv" if text(entry, "a:summary") else None,
                    "published_date": published,
                    "year": int(published[:4]) if published[:4].isdigit() else None,
                    "updated_date": text(entry, "a:updated")[:10],
                    "doi": text(entry, "arxiv:doi") or None,
                    "journal_ref": text(entry, "arxiv:journal_ref") or None,
                    "url": "https://arxiv.org/abs/" + base_id,
                    "fetched_at": now_iso(),
                }
            got += len(entries)
            start += len(entries)
            time.sleep(3.5)
        if got:
            print("  %s %d: %d papers" % (category, year, got), flush=True)
        time.sleep(2)
    print("  %s total: %d papers" % (category, grand), flush=True)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--categories", default=",".join(CATEGORIES))
    args = ap.parse_args()
    records = {}
    for category in args.categories.split(","):
        category = category.strip()
        if not category:
            continue
        print("== arxiv %s ==" % category, flush=True)
        found = harvest_category(category)
        for rid, rec in found.items():
            records.setdefault(rid, rec)
    by_year = collections.defaultdict(dict)
    for rec in records.values():
        if rec["year"]:
            by_year[rec["year"]][rec["id"]] = rec
    for year in sorted(by_year):
        path = "%s/working_papers/arxiv/%d.jsonl" % (CATALOG, year)
        merged = {}
        if os.path.exists(path):
            for rec in read_jsonl(path):
                merged[rec["id"]] = rec
        merged.update(by_year[year])
        rows = sorted(merged.values(), key=lambda r: r["published_date"])
        write_jsonl(path, rows)

    dirpath = "%s/working_papers/arxiv" % CATALOG
    years = {}
    missing = 0
    for fname in sorted(os.listdir(dirpath)):
        if not fname.endswith(".jsonl"):
            continue
        rows = list(read_jsonl(os.path.join(dirpath, fname)))
        years[fname[:-6]] = len(rows)
        missing += sum(1 for r in rows if not r.get("abstract"))
    total = sum(years.values())
    print("catalog now has %d arXiv papers across %d years (missing abstract: %d)"
          % (total, len(years), missing))

    manifest = load_manifest()
    prev_cats = manifest["sources"].get("arxiv", {}).get("categories", [])
    cats = sorted(set(prev_cats) | {c.strip() for c in args.categories.split(",") if c.strip()})
    manifest["sources"]["arxiv"] = {
        "last_run": now_iso(),
        "categories": cats,
        "total": total,
        "abstract_missing": missing,
        "years": {y: n for y, n in sorted(years.items())},
    }
    save_manifest(manifest)


if __name__ == "__main__":
    main()
