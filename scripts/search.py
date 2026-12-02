#!/usr/bin/env python3
"""Full-text search over the local catalog (SQLite FTS5).

Examples:
  python scripts/search.py "monetary policy"
  python scripts/search.py "climate" --journal qje,restud --from-year 2015
  python scripts/search.py "tariff" --source nber --limit 10
  python scripts/search.py "monetary" --json
"""
import argparse
import json
import os
import sqlite3
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import INDEX_DIR

DEFAULT_DB = os.path.join(INDEX_DIR, "papers.sqlite")


def build_sql(args):
    where = ["papers_fts MATCH ?"]
    params = [args.query]
    if args.journal:
        keys = [k.strip() for k in args.journal.split(",") if k.strip()]
        where.append("journal_key IN (%s)" % ",".join("?" * len(keys)))
        params.extend(keys)
    if args.source:
        where.append("source = ?")
        params.append(args.source)
    if args.from_year:
        where.append("year >= ?")
        params.append(args.from_year)
    if args.to_year:
        where.append("year <= ?")
        params.append(args.to_year)
    sql = ("SELECT p.title, p.authors, p.journal, p.year, p.volume, p.issue, p.pages,"
           " p.url, p.doi, p.source, bm25(papers_fts) AS rank,"
           " snippet(papers_fts, 1, '[[', ']]', ' \u2026 ', 28) AS snip"
           " FROM papers_fts JOIN papers p ON p.rowid = papers_fts.rowid"
           " WHERE " + " AND ".join(where) + " ORDER BY rank LIMIT ?")
    params.append(args.limit)
    return sql, params


def run(conn, args):
    sql, params = build_sql(args)
    try:
        return conn.execute(sql, params).fetchall()
    except sqlite3.OperationalError:
        quote = '"' + args.query.replace('"', '""') + '"'
        args.query = quote
        sql, params = build_sql(args)
        return conn.execute(sql, params).fetchall()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("--journal", help="comma-separated journal keys (apsr,qje,nber,...)")
    ap.add_argument("--source", help="crossref | nber | arxiv")
    ap.add_argument("--from-year", type=int)
    ap.add_argument("--to-year", type=int)
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--db", default=DEFAULT_DB)
    args = ap.parse_args()
    if not os.path.exists(args.db):
        sys.exit("index not found: %s (run scripts/build_index.py first)" % args.db)
    conn = sqlite3.connect("file:%s?mode=ro" % args.db, uri=True)
    rows = run(conn, args)
    if args.json:
        out = [{
            "title": r[0], "authors": r[1], "journal": r[2], "year": r[3],
            "volume": r[4], "issue": r[5], "pages": r[6], "url": r[7],
            "doi": r[8], "source": r[9], "snippet": r[11],
        } for r in rows]
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return
    for i, (title, authors, journal, year, vol, issue, pages, url, doi, source, _rank, snip) in enumerate(rows, 1):
        loc = journal or source
        if vol:
            loc += " %s%s" % (vol, "(%s)" % issue if issue else "")
        if pages:
            loc += ", pp. " + str(pages)
        print("%2d. %s (%s, %s)" % (i, title, loc, year))
        print("    %s" % (authors or ""))
        if snip:
            print("    %s" % snip)
        print("    %s" % (url or doi or ""))
        print()


if __name__ == "__main__":
    main()
