# Journal & Working Papers Archive

A reproducible pipeline for building a local, searchable archive of **tables of contents and abstracts** for top political science and economics journals, NBER working papers, and arXiv preprints.

The pipeline stores metadata, abstracts, and links to the original articles — never full text. Outputs are plain JSONL files (one record per line), a SQLite FTS5 full-text index, and per-issue Markdown TOC pages.

> **This repository contains code and documentation only.** Harvested data and derived indexes are not redistributed, because abstracts and metadata remain under the rights of their respective publishers and authors. Run the pipeline locally to build your own copy.

中文说明见 [README.zh-CN.md](README.zh-CN.md).

## Coverage

| Group | Venue | ISSN | From |
|---|---|---|---|
| Political science | American Political Science Review | 0003-0554 | 1906 |
| Political science | American Journal of Political Science | 0092-5853 (legacy 0026-3397, 1957–1965) | 1957 |
| Political science | The Journal of Politics | 0022-3816 | 1939 |
| Economics | American Economic Review | 0002-8282 | 1911 |
| Economics | Econometrica | 0012-9682 | 1933 |
| Economics | Journal of Political Economy | 0022-3808 | 1892 |
| Economics | The Quarterly Journal of Economics | 0033-5533 | 1886 |
| Economics | The Review of Economic Studies | 0034-6527 | 1933 |
| AEA journals | AEJ: Applied / Macro / Micro / Economic Policy | 1945-7782 / 1945-7707 / 1945-7669 / 1945-7731 | 2009 |
| AEA journals | AER: Insights | 2640-205X | 2019 |
| Working papers | NBER Working Papers | — | 1973 |
| Working papers | arXiv econ.EM / econ.GN / econ.TH / cs.GT | — | Full history |

Book reviews, front/back matter, editorial notes, corrigenda, and similar non-research items are filtered out with heuristics (see `scripts/fetch_crossref.py`). The AER May "Papers and Proceedings" issues are included; the separately published *AEA Papers and Proceedings* (ISSN 2574-0768, from 2018) is not.

Most pre-2000 issues are title-level records: publishers did not deposit abstracts for those years. AER 1991–1998 abstracts are recovered from the AEA RePEc archive, and AER 1911–1990 records come from OpenAlex.

## Data sources

| Source | Used for | Notes |
|---|---|---|
| Crossref REST API | Journal metadata and abstracts | Cursor pagination, polite pool |
| OpenAlex Works API | AER 1911–1990; abstract backfill | Requires a free API key for sustained use |
| RePEc / ReDIF (AEA) | AER 1991–1998 abstracts | Official AEA archive |
| NBER bulk metadata CSV | NBER working papers | Includes abstracts, JEL codes, published-version DOIs |
| arXiv export API | econ.EM / econ.GN / econ.TH / cs.GT | Year-split queries work around the export API deep-pagination limit |

## Repository layout

```
scripts/                  # harvest, build, index, search
  journals.py             # journal registry (ISSNs, start years)
  fetch_crossref.py       # Crossref harvest + filtering
  fetch_openalex_legacy.py# AER 1911–1990 via OpenAlex
  fetch_repec_aer.py      # AER 1991–1998 abstracts via RePEc
  build_nber.py           # NBER bulk metadata
  fetch_arxiv.py          # arXiv category harvest
  fix_mojibake.py         # repair double-encoded text in source data
  build_index.py          # SQLite FTS5 index
  render_toc.py           # per-issue Markdown TOC
  report.py               # coverage report
  search.py               # CLI search
schema.json               # record schema
manifest.json             # per-source sync stats
```

Generated locally (git-ignored, rebuildable):

```
catalog/                  # source of truth: {group}/{journal}/{year}.jsonl
index/papers.sqlite       # FTS5 index
toc/                      # Markdown TOC pages
.cache/                   # raw downloaded files
```

## Requirements

- Python 3.10+
- Standard library only (no third-party packages)
- SQLite with FTS5 (bundled with CPython)

For the AER 1911–1990 backfill, request a free OpenAlex key (`POST https://api.openalex.org/api-keys`, email verification required) and expose it via the environment:

```bash
export OPENALEX_API_KEY=...
```

Never commit the key.

## Quick start

```bash
# Journals (full history to present, with OpenAlex abstract backfill)
python scripts/fetch_crossref.py

# AER pre-2000
python scripts/fetch_openalex_legacy.py   # 1911–1990 titles (needs OPENALEX_API_KEY)
python scripts/fetch_repec_aer.py         # 1991–1998 abstracts

# Working papers
python scripts/build_nber.py              # downloads ~55MB CSV on first run
python scripts/fetch_arxiv.py

# Repair source-data encoding issues, then build derived outputs
python scripts/fix_mojibake.py
python scripts/build_index.py
python scripts/render_toc.py
python scripts/report.py

# Search
python scripts/search.py "monetary policy" --journal qje,restud --from-year 2015
python scripts/search.py "tariff" --source nber --json
```

Run a single journal or year for debugging:

```bash
python scripts/fetch_crossref.py --journals qje --from-year 2024 --to-year 2024 --dry-run
```

## Incremental updates

All harvest scripts are idempotent and keyed by DOI or paper ID:

```bash
python scripts/fetch_crossref.py --from-year 2025
python scripts/build_nber.py --refresh
python scripts/fetch_arxiv.py
python scripts/fix_mojibake.py
python scripts/build_index.py && python scripts/render_toc.py
```

Run harvest scripts **serially**: they all read and rewrite `manifest.json`, so concurrent runs overwrite each other's stats.

## Record format

Each record is one JSON object per line; field definitions are in `schema.json`. Core fields:

- `id`, `source`, `journal_key`, `journal`
- `title`, `authors`, `abstract`, `abstract_source`
- `year`, `volume`, `issue`, `pages`, `published_date`
- `doi`, `url`

## Known limitations

- **Abstract coverage varies by era.** The 2000s onward are largely complete; most pre-2000 issues are title-level only because the sources carry no abstracts.
- **Filtering is heuristic.** Short comments and replies are exempted from the book-review rules, but a small number of reviews or remarks may be misclassified.
- **Encoding repair is best-effort.** Some source records were double-encoded; the repair script fixes reversible cases and applies a small, manually verified table for records where the source dropped bytes.
- **arXiv pagination.** The export API rejects deep offsets, so queries are split by year.
- **Data rights.** Abstracts and metadata belong to their respective rights holders. This repository ships no harvested data; users are responsible for complying with each source's terms of use.

## License

Code is released under the [MIT License](LICENSE). Copyright (c) 2026 bear1271.

The license covers this repository's code and documentation only; harvested abstracts and metadata remain under the rights of their respective holders.
