"""Supplement AER pre-1999 coverage from OpenAlex (Crossref only has AER from 1999).

OpenAlex carries title-level records for AER's JSTOR backfile; abstracts are
essentially unavailable for this era, which matches the titles-only scope.
Merges into catalog/economics/aer/<year>.jsonl without touching existing rows.
"""

import argparse
import collections
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CATALOG, CACHE, MAILTO, clean_text, http_get, load_manifest, now_iso, read_jsonl, save_manifest, write_jsonl
from fetch_crossref import TITLE_EXCLUDE_RE, SUFFIX_EXCLUDE_RE

ISSN = "0002-8282"
JOURNAL = {"key": "aer", "group": "economics", "name": "American Economic Review"}
SELECT = ("id,doi,title,publication_year,publication_date,authorships,biblio,"
          "primary_location,type")
CKPT_DIR = os.path.join(CACHE, "openalex_aer")
CKPT = os.path.join(CKPT_DIR, "ckpt.json")
WORKS = os.path.join(CKPT_DIR, "works.jsonl")


def norm_title(t):
    t = re.sub(r"[^a-z0-9 ]", " ", (t or "").lower())
    return re.sub(r"\s+", " ", t).strip()


def oa_json(url, tries=40):
    """OpenAlex intermittently answers 401/429 when the anonymous, IP-shared
    daily budget is tight, so treat those as backoff signals, not failures."""
    for attempt in range(1, tries + 1):
        try:
            return json.loads(http_get(url, timeout=120, retries=1).decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            if exc.code not in (401, 403, 429, 500, 502, 503):
                raise
            wait = 120 if exc.code == 401 else 60
            print("    OpenAlex HTTP %d, waiting %ds (attempt %d/%d)"
                  % (exc.code, wait, attempt, tries), flush=True)
            time.sleep(wait)
    raise RuntimeError("OpenAlex kept throttling; rerun to resume from checkpoint")


def fetch_works(from_year, to_year, api_key=None):
    os.makedirs(CKPT_DIR, exist_ok=True)
    filt = ("primary_location.source.issn:%s,publication_year:%d-%d,type:article"
            % (ISSN, from_year, to_year))
    cursor = "*"
    if os.path.exists(CKPT) and os.path.exists(WORKS):
        with open(CKPT, encoding="utf-8") as f:
            saved = json.load(f)
        if saved.get("filter") == filt:
            cursor = saved.get("cursor") or "*"
            if cursor == "*":
                open(WORKS, "w").close()
            print("  resuming from saved cursor (works on disk: %d)"
                  % sum(1 for _ in open(WORKS, encoding="utf-8")), flush=True)
    while True:
        params = {
            "filter": filt, "per-page": "200", "cursor": cursor,
            "select": SELECT, "mailto": MAILTO,
        }
        if api_key:
            params["api_key"] = api_key
        query = urllib.parse.urlencode(params)
        data = oa_json("https://api.openalex.org/works?" + query)
        batch = data.get("results") or []
        with open(WORKS, "a", encoding="utf-8", newline="\n") as f:
            for w in batch:
                f.write(json.dumps(w, ensure_ascii=False) + "\n")
        cursor = (data.get("meta") or {}).get("next_cursor")
        with open(CKPT, "w", encoding="utf-8") as f:
            json.dump({"filter": filt, "cursor": cursor}, f)
        if not batch or not cursor:
            break
        time.sleep(2.0)
    works = []
    with open(WORKS, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                works.append(json.loads(line))
    return works


def to_record(w):
    title = clean_text(w.get("title") or "")
    if not title or TITLE_EXCLUDE_RE.search(title) or SUFFIX_EXCLUDE_RE.search(title):
        return None, "excluded_title"
    year = w.get("publication_year")
    if not year or not (1911 <= year <= 1998):
        return None, "no_date"
    authors = []
    for a in w.get("authorships") or []:
        name = ((a.get("author") or {}).get("display_name") or "").strip()
        if name:
            authors.append(name)
    if not authors:
        return None, "no_authors"
    doi = (w.get("doi") or "").lower().replace("https://doi.org/", "")
    aid = (w.get("id") or "").rsplit("/", 1)[-1]
    rec_id = doi or ("oaw-" + aid)
    biblio = w.get("biblio") or {}
    pages = ""
    if biblio.get("first_page"):
        pages = biblio["first_page"]
        if biblio.get("last_page"):
            pages += "-" + biblio["last_page"]
    loc = w.get("primary_location") or {}
    url = loc.get("landing_page_url") or (("https://doi.org/" + doi) if doi else
                                         "https://openalex.org/works/" + aid)
    rec = {
        "id": rec_id,
        "source": "openalex",
        "group": JOURNAL["group"],
        "journal_key": JOURNAL["key"],
        "journal": JOURNAL["name"],
        "volume": biblio.get("volume"),
        "issue": biblio.get("issue"),
        "pages": pages,
        "title": title,
        "authors": authors,
        "abstract": None,
        "abstract_source": None,
        "published_date": w.get("publication_date"),
        "year": year,
        "doi": doi or None,
        "url": url,
        "type": w.get("type"),
        "openalex_id": aid,
        "fetched_at": now_iso(),
    }
    return rec, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-year", type=int, default=1911)
    ap.add_argument("--to-year", type=int, default=1998)
    ap.add_argument("--api-key", default=os.environ.get("OPENALEX_API_KEY"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--debug-samples", type=int, default=0)
    args = ap.parse_args()

    print("== AER legacy (OpenAlex) %d-%d ==" % (args.from_year, args.to_year), flush=True)
    works = fetch_works(args.from_year, args.to_year, args.api_key)
    excluded = collections.Counter()
    samples = collections.defaultdict(list)
    recs = {}
    for w in works:
        rec, reason = to_record(w)
        if rec is None:
            excluded[reason] += 1
            if args.debug_samples and len(samples[reason]) < args.debug_samples:
                samples[reason].append(clean_text(w.get("title") or "")[:90])
            continue
        recs[rec["id"]] = rec
        if args.debug_samples and len(samples["KEPT"]) < args.debug_samples:
            samples["KEPT"].append("%s (%d)" % (rec["title"][:80], rec["year"]))
    print("  raw=%d kept=%d excluded=%s" % (len(works), len(recs), dict(excluded)))
    if args.debug_samples:
        for reason, items in sorted(samples.items()):
            print("  [%s]" % reason)
            for t in items:
                print("    - " + t)

    by_year = collections.defaultdict(dict)
    for r in recs.values():
        by_year[r["year"]][r["id"]] = r

    added = 0
    for year, new in sorted(by_year.items()):
        path = "%s/%s/%s/%d.jsonl" % (CATALOG, JOURNAL["group"], JOURNAL["key"], year)
        existing = list(read_jsonl(path)) if os.path.exists(path) else []
        seen_doi = {r.get("doi") for r in existing if r.get("doi")}
        seen_title = {(norm_title(r.get("title")), r.get("year")) for r in existing}
        keep = []
        for r in existing:
            keep.append(r)
        for rid, r in new.items():
            if r.get("doi") and r["doi"] in seen_doi:
                continue
            key = (norm_title(r["title"]), r["year"])
            if key in seen_title:
                continue
            keep.append(r)
            seen_doi.add(r.get("doi"))
            seen_title.add(key)
            added += 1
        keep.sort(key=lambda r: (str(r.get("volume") or ""), str(r.get("issue") or ""),
                                 str(r.get("pages") or ""), r["title"]))
        if not args.dry_run:
            write_jsonl(path, keep)
    print("  merged new records: %d" % added)

    if not args.dry_run:
        manifest = load_manifest()
        manifest["sources"]["openalex_legacy_aer"] = {
            "last_run": now_iso(),
            "years": "%d-%d" % (args.from_year, args.to_year),
            "raw": len(works),
            "kept": len(recs),
            "added": added,
            "excluded": dict(excluded),
        }
        save_manifest(manifest)
    print("done.")


if __name__ == "__main__":
    main()
