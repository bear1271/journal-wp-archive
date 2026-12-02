#!/usr/bin/env python3
"""Fetch journal metadata + abstracts from Crossref, backfill missing abstracts
from OpenAlex, and write per-journal-per-year JSONL under catalog/<group>/<key>/.

Usage:
  python scripts/fetch_crossref.py                     # all journals, 2000-2026
  python scripts/fetch_crossref.py --journals apsr,jop --dry-run
"""
import argparse
import collections
import os
import re
import sys
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import (CATALOG, MAILTO, chunks, clean_text, http_json, load_manifest,
                    now_iso, reconstruct_inverted, save_manifest, write_jsonl)
from journals import BY_KEY, JOURNALS

SELECT = ("DOI,title,author,issued,published-print,published-online,volume,issue,"
          "page,abstract,container-title,subtitle,article-number,type,URL")

TITLE_EXCLUDE_RE = re.compile(
    r"^(review (essay|article)s?|book reviews?|front matter|back matter|cover and (front|back) matter|"
    r"table of contents|title page|index( to volume.*)?|list of reviewers|"
    r"notes? from the editors?|editors?\s*['\u2019]?\s*note|editorial board|"
    r"reviewers,? \d{4}|.*external reviewers|manuscript referees|"
    r"in this issue|from the editors?|corrigendum|erratum|correction|retraction|"
    r"volume information|list of members|list of officers|minutes of|"
    r"(annual |financial )?report of the (treasurer|secretary|board|directors)|"
    r"treasurer'?s report|constitution( and by-?laws)?|by-?laws|errata|"
    r"proceedings of the annual meeting|annual meeting|"
    r"briefer notices|book notes|books received|list of books received|"
    r"new books|publications received|selected recent publications)\b",
    re.I)
SUFFIX_EXCLUDE_RE = re.compile(
    r"[\u2013\u2014-]\s*(corrigendum|erratum|correction|retraction( notice)?)\s*$", re.I)
PAGE_PREFIX_RE = re.compile(r"^[A-Za-z]")
# Short items that are research commentary, not book reviews (old econ journals
# are full of 1-3 page comments/rejoinders that the span heuristic would drop).
COMMENTISH_RE = re.compile(
    r"\b(comments?|repl(y|ies)|rejoinder|response|discussion|symposium|"
    r"addend(um|a)|note|correction|errata)\b", re.I)


def page_span(pages):
    if not pages:
        return None
    m = re.match(r"^(\d+)\s*[-\u2013]\s*(\d+)$", pages.strip())
    if not m:
        return None
    lo, hi = int(m.group(1)), int(m.group(2))
    return hi - lo + 1 if hi >= lo else None


def duplicated_title(title):
    norm = re.sub(r"[^a-z0-9 ]", " ", title.lower())
    norm = re.sub(r"\s+", " ", norm).strip()
    return len(norm) > 50 and norm[:30] in norm[30:]


def is_book_review(raw_title, title, pages, year, has_abstract):
    lead = raw_title.strip()
    span = page_span(pages)
    marker = lead.startswith("<i>") or ". By " in lead or "Edited by" in lead or ". Edited" in lead
    if marker and span is not None and span <= 5:
        return True
    if duplicated_title(title) and span is not None and span <= 6:
        return True
    if span is not None and span <= 3 and year <= 2020 and not has_abstract:
        return not COMMENTISH_RE.search(title)
    return False


def parse_date(item):
    for field in ("issued", "published-print", "published-online"):
        parts = (item.get(field) or {}).get("date-parts") or []
        if parts and parts[0] and parts[0][0]:
            return parts[0]
    return None


def iso_date(parts):
    if not parts:
        return None
    y = parts[0]
    m = parts[1] if len(parts) > 1 else 1
    d = parts[2] if len(parts) > 2 else 1
    return "%04d-%02d-%02d" % (y, m, d)


def normalize(item, journal):
    raw_title = " ".join(item.get("title") or [])
    title = clean_text(raw_title)
    if not title:
        return None, "no_title"
    pages = item.get("page") or item.get("article-number") or ""
    if PAGE_PREFIX_RE.match(pages or ""):
        return None, "front_back_matter"
    if TITLE_EXCLUDE_RE.search(title) or SUFFIX_EXCLUDE_RE.search(title):
        return None, "editorial_back_matter"
    date_parts = parse_date(item)
    if not date_parts:
        return None, "no_date"
    year = int(date_parts[0])
    authors = []
    for a in item.get("author") or []:
        name = " ".join(x for x in (a.get("given"), a.get("family")) if x).strip()
        if not name:
            name = (a.get("name") or "").strip()
        if name:
            authors.append(name)
    if not authors:
        return None, "no_authors"
    abstract = clean_text(item.get("abstract") or "")
    if abstract.lower().startswith("abstract"):
        abstract = re.sub(r"(?i)^abstract[:.\s]*", "", abstract).strip()
    if is_book_review(raw_title, title, pages, year, bool(abstract)):
        return None, "book_review"
    doi = (item.get("DOI") or "").lower()
    if not doi:
        return None, "no_doi"
    rec = {
        "id": doi,
        "source": "crossref",
        "group": journal["group"],
        "journal_key": journal["key"],
        "journal": journal["name"],
        "volume": item.get("volume"),
        "issue": item.get("issue"),
        "pages": pages,
        "title": title,
        "authors": authors,
        "abstract": abstract or None,
        "abstract_source": "crossref" if abstract else None,
        "published_date": iso_date(date_parts),
        "year": year,
        "doi": doi,
        "url": item.get("URL") or "https://doi.org/" + doi,
        "type": item.get("type"),
        "fetched_at": now_iso(),
    }
    return rec, None


def fetch_raw(journal, from_year, to_year, issn=None):
    filt = "from-pub-date:%d-01-01,until-pub-date:%d-12-31,type:journal-article" % (from_year, to_year)
    cursor = "*"
    items = []
    issn = issn or journal["issn"]
    while True:
        query = urllib.parse.urlencode({
            "filter": filt, "rows": "500", "cursor": cursor,
            "mailto": MAILTO, "select": SELECT,
        })
        url = "https://api.crossref.org/journals/%s/works?%s" % (issn, query)
        data = http_json(url, timeout=120)
        msg = data["message"]
        batch = msg.get("items") or []
        items.extend(batch)
        next_cursor = msg.get("next-cursor")
        if not batch or not next_cursor:
            break
        cursor = next_cursor
        time.sleep(2.0)
    return items


def backfill_openalex(records, journal_key):
    missing = [r for r in records if not r["abstract"]]
    if not missing:
        return 0
    filled = 0
    for chunk in chunks([r["doi"] for r in missing], 40):
        filt = "doi:" + "|".join(chunk)
        query = urllib.parse.urlencode({
            "filter": filt, "per-page": "50",
            "select": "doi,abstract_inverted_index", "mailto": MAILTO,
        })
        try:
            data = http_json("https://api.openalex.org/works?" + query)
        except Exception as exc:  # noqa: BLE001
            print("  openalex backfill failed for %s: %s" % (journal_key, exc))
            break
        lookup = {}
        for w in data.get("results", []):
            doi = (w.get("doi") or "").lower().replace("https://doi.org/", "")
            abstract = reconstruct_inverted(w.get("abstract_inverted_index"))
            if doi and abstract:
                lookup[doi] = abstract
        for r in records:
            if not r["abstract"] and r["doi"] in lookup:
                r["abstract"] = lookup[r["doi"]]
                r["abstract_source"] = "openalex"
                filled += 1
        time.sleep(1.0)
    return filled


def run_journal(journal, from_year, to_year, dry_run, use_openalex, debug_samples=0):
    print("== %s (%s) ==" % (journal["name"], journal["issn"]), flush=True)
    t0 = time.time()
    raw = fetch_raw(journal, from_year, to_year)
    for extra in journal.get("extra_issns") or []:
        lo = max(from_year, extra["from_year"])
        hi = min(to_year, extra["to_year"])
        if lo <= hi:
            print("  + legacy ISSN %s (%d-%d)" % (extra["issn"], lo, hi), flush=True)
            raw += fetch_raw(journal, lo, hi, extra["issn"])
    records = {}
    excluded = collections.Counter()
    samples = collections.defaultdict(list)
    for item in raw:
        rec, reason = normalize(item, journal)
        if rec is None:
            excluded[reason] += 1
            if debug_samples and len(samples[reason]) < debug_samples:
                samples[reason].append(clean_text(" ".join(item.get("title") or []))[:90])
            continue
        records[rec["id"]] = rec
        if debug_samples and len(samples["KEPT"]) < debug_samples:
            samples["KEPT"].append(rec["title"][:90])
    recs = list(records.values())
    filled = 0
    if use_openalex and not dry_run:
        filled = backfill_openalex(recs, journal["key"])
    by_year = collections.defaultdict(list)
    for r in recs:
        by_year[r["year"]].append(r)
    if not dry_run:
        for year, rows in sorted(by_year.items()):
            path = "%s/%s/%s/%d.jsonl" % (CATALOG, journal["group"], journal["key"], year)
            rows.sort(key=lambda r: (str(r.get("volume") or ""), str(r.get("issue") or ""),
                                     str(r.get("pages") or ""), r["title"]))
            write_jsonl(path, rows)
    total = len(recs)
    with_abs = sum(1 for r in recs if r["abstract"])
    stats = {
        "raw": len(raw),
        "kept": total,
        "excluded": dict(excluded),
        "abstract_crossref": sum(1 for r in recs if r["abstract_source"] == "crossref"),
        "abstract_openalex": sum(1 for r in recs if r["abstract_source"] == "openalex"),
        "abstract_missing": sum(1 for r in recs if not r["abstract"]),
        "years": {str(y): len(v) for y, v in sorted(by_year.items())},
        "fetched_at": now_iso(),
    }
    print("  raw=%d kept=%d excluded=%s" % (len(raw), total, dict(excluded)))
    if debug_samples:
        for reason, items in sorted(samples.items()):
            print("  [%s]" % reason)
            for t in items:
                print("    - " + t)
    print("  abstracts: crossref=%d openalex=%d missing=%d (%.1f%% covered) [%.1fs]"
          % (stats["abstract_crossref"], stats["abstract_openalex"],
             stats["abstract_missing"], 100.0 * with_abs / max(total, 1), time.time() - t0))
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--journals", default="all", help="comma-separated keys, or 'all'")
    ap.add_argument("--from-year", type=int, default=None,
                    help="default: each journal's start_year (2000 if unset)")
    ap.add_argument("--to-year", type=int, default=None, help="default: current year (2026)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-openalex", action="store_true")
    ap.add_argument("--debug-samples", type=int, default=0)
    args = ap.parse_args()
    keys = [j["key"] for j in JOURNALS] if args.journals == "all" else args.journals.split(",")
    manifest = load_manifest()
    source = manifest["sources"].setdefault("crossref", {})
    journals_mf = source.setdefault("journals", {})
    for key in keys:
        journal = BY_KEY[key]
        from_year = args.from_year if args.from_year is not None else journal.get("start_year", 2000)
        to_year = args.to_year if args.to_year is not None else 2026
        if from_year > to_year:
            print("== %s: nothing in %d-%d, skipped ==" % (key, from_year, to_year), flush=True)
            continue
        stats = run_journal(journal, from_year, to_year,
                            args.dry_run, not args.no_openalex, args.debug_samples)
        if not args.dry_run:
            prev = journals_mf.get(key) or {}
            years = dict(prev.get("years") or {})
            years.update(stats["years"])
            stats["years"] = {y: n for y, n in sorted(years.items(), key=lambda kv: int(kv[0]))}
            stats["kept"] = sum(stats["years"].values())
            excl = collections.Counter(prev.get("excluded") or {})
            excl.update(stats["excluded"])
            stats["excluded"] = dict(excl)
            for field in ("raw", "abstract_crossref", "abstract_openalex", "abstract_missing"):
                stats[field] += prev.get(field) or 0
            journals_mf[key] = stats
            save_manifest(manifest)
    if not args.dry_run:
        source["last_run"] = now_iso()
        save_manifest(manifest)
    print("done.")


if __name__ == "__main__":
    main()
