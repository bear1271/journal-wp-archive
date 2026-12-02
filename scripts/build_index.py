#!/usr/bin/env python3
"""Rebuild the SQLite FTS5 index from every JSONL file under catalog/."""
import argparse
import glob
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CATALOG, INDEX_DIR, now_iso, read_jsonl

SCHEMA = """
CREATE TABLE papers (
    rowid INTEGER PRIMARY KEY,
    id TEXT UNIQUE NOT NULL,
    source TEXT,
    grp TEXT,
    journal_key TEXT,
    journal TEXT,
    volume TEXT,
    issue TEXT,
    pages TEXT,
    title TEXT,
    authors TEXT,
    abstract TEXT,
    year INTEGER,
    published_date TEXT,
    doi TEXT,
    url TEXT,
    categories TEXT,
    jel TEXT,
    abstract_source TEXT,
    fetched_at TEXT
);
CREATE VIRTUAL TABLE papers_fts USING fts5(
    title, abstract, authors,
    content='papers', content_rowid='rowid',
    tokenize='unicode61 remove_diacritics 2'
);
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.path.join(INDEX_DIR, "papers.sqlite"))
    args = ap.parse_args()
    os.makedirs(os.path.dirname(args.db), exist_ok=True)
    if os.path.exists(args.db):
        os.remove(args.db)
    conn = sqlite3.connect(args.db)
    conn.executescript(SCHEMA)

    files = sorted(glob.glob(os.path.join(CATALOG, "**", "*.jsonl"), recursive=True))
    seen = set()
    rows = []
    counts = {}
    for path in files:
        for rec in read_jsonl(path):
            rid = rec.get("id")
            if not rid or rid in seen:
                continue
            seen.add(rid)
            source = rec.get("source")
            counts[source] = counts.get(source, 0) + 1
            authors = rec.get("authors") or []
            rows.append((
                rid, source, rec.get("group"), rec.get("journal_key"), rec.get("journal"),
                rec.get("volume"), rec.get("issue"), rec.get("pages"), rec.get("title"),
                "; ".join(authors), rec.get("abstract"), rec.get("year"),
                rec.get("published_date"), rec.get("doi"), rec.get("url"),
                "|".join(rec.get("categories") or []),
                "|".join(rec.get("jel") or []),
                rec.get("abstract_source"), rec.get("fetched_at"),
            ))
    conn.executemany(
        "INSERT OR REPLACE INTO papers (id, source, grp, journal_key, journal, volume, issue,"
        " pages, title, authors, abstract, year, published_date, doi, url, categories, jel,"
        " abstract_source, fetched_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    conn.execute("INSERT INTO papers_fts(papers_fts) VALUES('rebuild')")
    conn.commit()
    size_mb = os.path.getsize(args.db) / 1e6
    conn.close()
    print("indexed %d papers from %d files -> %s (%.1f MB)" % (len(rows), len(files), args.db, size_mb))
    print("by source:", counts)
    print("built_at:", now_iso())


if __name__ == "__main__":
    main()
