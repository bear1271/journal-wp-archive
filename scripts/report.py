#!/usr/bin/env python3
"""Print a coverage report over the local catalog."""
import glob
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CATALOG, read_jsonl

def main():
    stats = defaultdict(lambda: {"n": 0, "abs": 0, "years": set()})
    for path in glob.glob(os.path.join(CATALOG, "**", "*.jsonl"), recursive=True):
        for rec in read_jsonl(path):
            key = rec.get("journal_key") or rec.get("source")
            s = stats[key]
            s["n"] += 1
            s["abs"] += bool(rec.get("abstract"))
            if rec.get("year"):
                s["years"].add(rec["year"])
    total = sum(s["n"] for s in stats.values())
    total_abs = sum(s["abs"] for s in stats.values())
    print("%-14s %6s %6s %7s  %s" % ("journal", "papers", "abs", "cover", "years"))
    for key, s in sorted(stats.items()):
        years = sorted(s["years"])
        span = "%d-%d" % (years[0], years[-1]) if years else "-"
        print("%-14s %6d %6d %6.1f%%  %s" % (key, s["n"], s["abs"], 100.0 * s["abs"] / max(s["n"], 1), span))
    print("%-14s %6d %6d %6.1f%%" % ("TOTAL", total, total_abs, 100.0 * total_abs / max(total, 1)))


if __name__ == "__main__":
    main()
