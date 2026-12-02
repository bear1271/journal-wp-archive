#!/usr/bin/env python3
"""Render human-readable per-issue tables of contents (Markdown) from the
journal JSONL catalog into toc/<group>/<journal>/."""
import glob
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CATALOG, TOC_DIR, read_jsonl
from journals import JOURNALS

JOURNAL_KEYS = {j["key"]: j for j in JOURNALS}


def sort_key(value):
    m = re.match(r"\d+", str(value or ""))
    return int(m.group()) if m else 10 ** 9


def safe_name(value):
    return re.sub(r"[^0-9A-Za-z._-]+", "-", str(value or "na")).strip("-") or "na"


def render_issue(journal, issue_key, rows):
    rows.sort(key=lambda r: (sort_key(r.get("pages")), r["title"]))
    vol, iss = issue_key
    year = rows[0].get("year")
    if re.fullmatch(r"y\d{4}", str(vol)):
        header = "# %s \u2014 Year %s (Issue %s)" % (journal["name"], str(vol)[1:], iss)
    else:
        header = "# %s \u2014 Vol. %s, Issue %s (%s)" % (journal["name"], vol, iss, year)
    lines = [header, ""]
    for r in rows:
        pages = r.get("pages") or ""
        lines.append("## %s" % r["title"])
        if r.get("authors"):
            lines.append("*%s*" % "; ".join(r["authors"]))
        meta = []
        if pages:
            meta.append("pp. %s" % pages)
        if r.get("doi"):
            meta.append("[DOI](%s)" % r["url"])
        if meta:
            lines.append(meta[0] + (" \u00b7 " + meta[1] if len(meta) > 1 else ""))
        lines.append("")
        if r.get("abstract"):
            lines.append("> " + r["abstract"])
            lines.append("")
    return "\n".join(lines)


def main():
    files = glob.glob(os.path.join(CATALOG, "*", "*", "*.jsonl"))
    by_journal = defaultdict(list)
    for path in files:
        parts = path.replace("\\", "/").split("/")
        key = parts[-2]
        if key in JOURNAL_KEYS:
            by_journal[key].extend(read_jsonl(path))
    total = 0
    for key, records in sorted(by_journal.items()):
        journal = JOURNAL_KEYS[key]
        issues = defaultdict(list)
        for r in records:
            vol = r.get("volume") or "y%s" % (r.get("year") or "na")
            key_issue = (vol, r.get("issue") or "n/a")
            issues[key_issue].append(r)
        outdir = os.path.join(TOC_DIR, journal["group"], key)
        os.makedirs(outdir, exist_ok=True)
        for (vol, iss), rows in sorted(issues.items(),
                                       key=lambda kv: (sort_key(kv[0][0]), sort_key(kv[0][1]))):
            name = "v%s_i%s.md" % (safe_name(vol), safe_name(iss))
            with open(os.path.join(outdir, name), "w", encoding="utf-8", newline="\n") as f:
                f.write(render_issue(journal, (vol, iss), rows) + "\n")
            total += 1
    print("wrote %d TOC files under %s" % (total, TOC_DIR))


if __name__ == "__main__":
    main()
