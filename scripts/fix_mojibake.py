"""Repair UTF-8 text that was double-encoded as cp1252/latin-1 (e.g. "SÃ¶nmez" -> "Sönmez").

Only strings containing mojibake markers are considered, and a repair is
accepted only when the strict round-trip re-encode -> UTF-8 decode succeeds.
Rewrites catalog JSONL files in place; safe to run repeatedly.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import CATALOG, read_jsonl, write_jsonl

MARKERS = ("Ã", "Â", "â€", "Ð", "Ñ", "Å")
ENCODINGS = ("cp1252", "latin-1")

# Source data lost bytes entirely (e.g. NBER CSV dropped the final byte of
# "Jordà"), so generic round-trip repair cannot recover them. Spellings
# verified against nber.org and the published AER record.
MANUAL_FIXES = [
    ("\u00c3\u0092scar Jord\u00c3", "Òscar Jordà"),
    ("Gregori Galofr\u00c3\u00a9-Vil\u00c3", "Gregori Galofré-Vilà"),
    ("Odilon C\u00c2mara", "Odilon Câmara"),
    ("Francesco Pappad\u00c3", "Francesco Pappadà"),
    ("Guglielmo Zappal\u00c3", "Guglielmo Zappalà"),
]


def has_marker(s):
    return any(m in s for m in MARKERS)


def to_bytes(s):
    """Re-assemble bytes treating each char as cp1252, falling back to latin-1.

    Mixed per-character encodings occur in the wild (some bytes decoded with
    cp1252, others with latin-1), so a whole-string encode would fail.
    """
    out = bytearray()
    for ch in s:
        for enc in ENCODINGS:
            try:
                out += ch.encode(enc)
                break
            except UnicodeEncodeError:
                continue
        else:
            return None
    return bytes(out)


def fix_str(s):
    changed = False
    for old, new in MANUAL_FIXES:
        if old in s:
            s = s.replace(old, new)
            changed = True
    for _ in range(2):  # allow double mojibake
        if not has_marker(s):
            break
        b = to_bytes(s)
        if b is None:
            break
        try:
            cand = b.decode("utf-8")
        except UnicodeDecodeError:
            break
        if cand == s:
            break
        s = cand
        changed = True
    return s, changed


def fix_obj(obj):
    if isinstance(obj, str):
        s, ch = fix_str(obj)
        return s, 1 if ch else 0
    if isinstance(obj, list):
        out, n = [], 0
        for v in obj:
            nv, c = fix_obj(v)
            out.append(nv)
            n += c
        return out, n
    if isinstance(obj, dict):
        out, n = {}, 0
        for k, v in obj.items():
            nv, c = fix_obj(v)
            out[k] = nv
            n += c
        return out, n
    return obj, 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--samples", type=int, default=10)
    args = ap.parse_args()

    files = 0
    changed_files = 0
    changed_fields = 0
    samples = []
    for root, _, names in os.walk(CATALOG):
        for name in sorted(names):
            if not name.endswith(".jsonl"):
                continue
            path = os.path.join(root, name)
            files += 1
            rows = list(read_jsonl(path))
            out_rows = []
            file_changed = 0
            for row in rows:
                fixed, n = fix_obj(row)
                file_changed += n
                if n and len(samples) < args.samples:
                    samples.append((path, row.get("id"), row.get("authors"), fixed.get("authors")))
                out_rows.append(fixed)
            if file_changed:
                changed_files += 1
                changed_fields += file_changed
                if not args.dry_run:
                    write_jsonl(path, out_rows)

    for path, rid, before, after in samples:
        print("%s %s\n  before: %s\n  after:  %s" % (
            os.path.relpath(path, CATALOG), rid, before, after))
    print("scanned %d files; %d files changed, %d string fields repaired%s"
          % (files, changed_files, changed_fields, " (dry run)" if args.dry_run else ""))


if __name__ == "__main__":
    main()
