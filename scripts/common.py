import gzip
import html as htmlmod
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOG = os.path.join(ROOT, "catalog")
CACHE = os.path.join(ROOT, ".cache")
INDEX_DIR = os.path.join(ROOT, "index")
TOC_DIR = os.path.join(ROOT, "toc")
MANIFEST_PATH = os.path.join(ROOT, "manifest.json")

MAILTO = "research@example.org"
USER_AGENT = "journal-wp-archive/0.1 (mailto:%s)" % MAILTO

TAG_RE = re.compile(r"<[^>]+>")


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def http_get(url, retries=6, timeout=90, headers=None, backoff=5):
    hdrs = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}
    if headers:
        hdrs.update(headers)
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                return data
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (400, 404, 410):
                raise
            time.sleep(backoff * (2 ** attempt))
        except Exception as e:  # noqa: BLE001 - transport errors, keep retrying
            last = e
            time.sleep(backoff * (2 ** attempt))
    raise last


def http_json(url, **kwargs):
    return json.loads(http_get(url, **kwargs).decode("utf-8", "replace"))


def clean_text(s):
    if not s:
        return ""
    s = htmlmod.unescape(s)
    s = TAG_RE.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def chunks(seq, size):
    for i in range(0, len(seq), size):
        yield seq[i:i + size]


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


def write_jsonl(path, records):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def load_manifest():
    if os.path.exists(MANIFEST_PATH):
        with open(MANIFEST_PATH, encoding="utf-8") as f:
            return json.load(f)
    return {"schema_version": 1, "sources": {}}


def save_manifest(manifest):
    manifest["updated_at"] = now_iso()
    tmp = MANIFEST_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    os.replace(tmp, MANIFEST_PATH)


def reconstruct_inverted(inv):
    if not inv:
        return None
    positions = {}
    for word, idxs in inv.items():
        for i in idxs:
            positions[i] = word
    return " ".join(positions[i] for i in sorted(positions))
