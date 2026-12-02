"""Ingest AER 1991-1998 from the official AEA RePEc archive (ReDIF files).

These years are absent from Crossref and are the only window where RePEc's
AER archive still carries official abstracts. Rows merge into existing year
files; title matches upgrade the abstract instead of duplicating the record.
"""

import collections
import json
import os
import re
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CACHE, CATALOG, clean_text, load_manifest, now_iso, read_jsonl, save_manifest, write_jsonl
from fetch_crossref import TITLE_EXCLUDE_RE, SUFFIX_EXCLUDE_RE, is_book_review

BASE = "https://www.aeaweb.org/RePEc/aea/aecrev/"
CACHE_DIR = os.path.join(CACHE, "repec_aer")
JOURNAL = {"key": "aer", "group": "economics", "name": "American Economic Review"}
MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"], 1)}

FIELD_RE = re.compile(r"^([A-Za-z][A-Za-z0-9-]*):\s?(.*)$")


def download_chunks():
    os.makedirs(CACHE_DIR, exist_ok=True)
    paths = []
    for i in range(1, 31):
        name = "p%daer.rdf" % i
        path = os.path.join(CACHE_DIR, name)
        if not os.path.exists(path):
            req = urllib.request.Request(BASE + name, headers={
                "User-Agent": "journal-wp-archive/0.1 (mailto:research@example.org)"})
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = resp.read()
            if data:
                with open(path, "wb") as f:
                    f.write(data)
            time.sleep(1.0)
        if os.path.exists(path):
            paths.append(path)
    return paths


def parse_redif(text):
    records, cur, field = [], {}, None
    for line in text.splitlines():
        if not line.strip():
            if cur:
                records.append(cur)
                cur, field = {}, None
            continue
        if line[0].isspace() and field:
            cur[field] += " " + line.strip()
            continue
        m = FIELD_RE.match(line)
        if not m:
            if field:
                cur[field] += " " + line.strip()
            continue
        field, value = m.group(1), m.group(2).strip()
        if field == "Author-Name":
            cur.setdefault("Author-Name", []).append(value)
        else:
            cur[field] = value
    if cur:
        records.append(cur)
    return records


def norm_title(t):
    t = re.sub(r"[^a-z0-9 ]", " ", (t or "").lower())
    return re.sub(r"\s+", " ", t).strip()


def clean_abstract(text):
    text = clean_text(text or "")
    text = re.sub(r"\s*Copyright\s+\d{4}\s+by\s+(the\s+)?American Economic Association\.?\s*$",
                  "", text)
    text = re.sub(r"(?i)^abstract[:.\s]*", "", text).strip()
    return text or None


def to_record(rec):
    title = clean_text(rec.get("Title") or "")
    if not title:
        return None, "no_title"
    if TITLE_EXCLUDE_RE.search(title) or SUFFIX_EXCLUDE_RE.search(title):
        return None, "excluded_title"
    year_s = rec.get("Year") or ""
    if not year_s.isdigit():
        return None, "no_date"
    year = int(year_s)
    authors = [a for a in rec.get("Author-Name", []) if a]
    if not authors:
        return None, "no_authors"
    pages = (rec.get("Pages") or "").strip()
    abstract = clean_abstract(rec.get("Abstract"))
    if is_book_review(title, title, pages, year, bool(abstract)):
        return None, "book_review"
    handle = rec.get("Handle") or ""
    tail = re.sub(r"^RePEc:aea:aecrev:", "", handle).replace(":", "")
    rid = "repec-aea-aecrev-" + (tail or norm_title(title).replace(" ", "-")[:60])
    month = MONTHS.get((rec.get("Month") or "").strip().lower(), 1)
    doi = (rec.get("DOI") or "").lower() or None
    return {
        "id": rid,
        "source": "repec",
        "group": JOURNAL["group"],
        "journal_key": JOURNAL["key"],
        "journal": JOURNAL["name"],
        "volume": rec.get("Volume"),
        "issue": rec.get("Issue"),
        "pages": pages,
        "title": title,
        "authors": authors,
        "abstract": abstract,
        "abstract_source": "repec" if abstract else None,
        "published_date": "%04d-%02d-01" % (year, month),
        "year": year,
        "doi": doi,
        "url": "https://ideas.repec.org/a/aea/aecrev/%s.html" % tail if tail else None,
        "type": "journal-article",
        "fetched_at": now_iso(),
    }, None


def main():
    stats = collections.Counter()
    records = []
    for path in download_chunks():
        text = open(path, encoding="utf-8", errors="replace").read()
        for rec in parse_redif(text):
            out, reason = to_record(rec)
            if out is None:
                stats[reason] += 1
                continue
            if not (1991 <= out["year"] <= 1998):
                stats["out_of_range"] += 1
                continue
            records.append(out)
    stats["parsed"] = len(records)

    by_year = collections.defaultdict(list)
    for r in records:
        by_year[r["year"]].append(r)
    added = upgraded = 0
    for year, new in sorted(by_year.items()):
        path = "%s/%s/%s/%d.jsonl" % (CATALOG, JOURNAL["group"], JOURNAL["key"], year)
        existing = list(read_jsonl(path)) if os.path.exists(path) else []
        by_key = {}
        for r in existing:
            if r.get("doi"):
                by_key[("doi", r["doi"])] = r
            by_key[("title", norm_title(r.get("title")), r.get("year"))] = r
        for r in new:
            match = None
            if r.get("doi") and ("doi", r["doi"]) in by_key:
                match = by_key[("doi", r["doi"])]
            elif ("title", norm_title(r["title"]), r["year"]) in by_key:
                match = by_key[("title", norm_title(r["title"]), r["year"])]
            if match is not None:
                if r["abstract"] and not match.get("abstract"):
                    match["abstract"] = r["abstract"]
                    match["abstract_source"] = "repec"
                    upgraded += 1
                continue
            existing.append(r)
            added += 1
        existing.sort(key=lambda r: (str(r.get("volume") or ""), str(r.get("issue") or ""),
                                     str(r.get("pages") or ""), r["title"]))
        write_jsonl(path, existing)
    print("RePEc AER: %s; added=%d abstract_upgrades=%d"
          % (dict(stats), added, upgraded))

    manifest = load_manifest()
    manifest["sources"]["repec_aer"] = {
        "last_run": now_iso(), "years": "1991-1998", "added": added,
        "abstract_upgrades": upgraded, "excluded": {k: v for k, v in stats.items()},
    }
    save_manifest(manifest)
    print("done.")


if __name__ == "__main__":
    main()
