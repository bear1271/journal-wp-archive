# Journal & Working Papers Archive

可复现的采集流水线：构建本地可检索的**期刊目录 + 摘要库**，覆盖政治学与经济学顶刊、NBER 工作论文和 arXiv 预印本。

只保存元数据、摘要与原文链接，不保存全文。输出为逐行 JSONL（每条记录一行）、SQLite FTS5 全文索引，以及按期生成的 Markdown 目录页。

> **本仓库只包含代码与文档。** 抓取到的数据与派生索引不再分发——摘要和元数据版权归各自出版社/作者所有。请在本地运行流水线生成自己的副本。

English: [README.md](README.md)

## 收录范围

| 类别 | 期刊 | ISSN | 起始年 |
|---|---|---|---|
| 政治学 | American Political Science Review | 0003-0554 | 1906 |
| 政治学 | American Journal of Political Science | 0092-5853（旧刊号 0026-3397，1957–1965） | 1957 |
| 政治学 | The Journal of Politics | 0022-3816 | 1939 |
| 经济学 | American Economic Review | 0002-8282 | 1911 |
| 经济学 | Econometrica | 0012-9682 | 1933 |
| 经济学 | Journal of Political Economy | 0022-3808 | 1892 |
| 经济学 | The Quarterly Journal of Economics | 0033-5533 | 1886 |
| 经济学 | The Review of Economic Studies | 0034-6527 | 1933 |
| AEA 子刊 | AEJ: Applied / Macro / Micro / Economic Policy | 1945-7782 / 1945-7707 / 1945-7669 / 1945-7731 | 2009 |
| AEA 子刊 | AER: Insights | 2640-205X | 2019 |
| 工作论文 | NBER Working Papers | — | 1973 |
| 工作论文 | arXiv econ.EM / econ.GN / econ.TH / cs.GT | — | 全量 |

书评、front/back matter、编者按、勘误等非研究内容会被启发式规则剔除（见 `scripts/fetch_crossref.py`）。AER 五月号 "Papers and Proceedings" 属于正刊，包含在内；2018 年起单独出版的 *AEA Papers and Proceedings*（ISSN 2574-0768）不收录。

2000 年以前多数期次只有题录——出版社未向数据源提供那一时期的摘要。AER 1991–1998 的摘要从 AEA 的 RePEc 档案补全，AER 1911–1990 的题录来自 OpenAlex。

## 数据源

| 来源 | 用途 | 说明 |
|---|---|---|
| Crossref REST API | 期刊元数据与摘要 | 游标分页、polite pool |
| OpenAlex Works API | AER 1911–1990；摘要补齐 | 持续使用需免费 API key |
| RePEc / ReDIF（AEA） | AER 1991–1998 摘要 | AEA 官方档案 |
| NBER 批量元数据 CSV | NBER 工作论文 | 含摘要、JEL、已发表版本 DOI |
| arXiv export API | econ.EM / econ.GN / econ.TH / cs.GT | 按年切分查询，绕过深分页限制 |

## 目录结构

```
scripts/                  # 采集、建库、索引、检索
  journals.py             # 期刊注册表（ISSN、起始年）
  fetch_crossref.py       # Crossref 采集与过滤
  fetch_openalex_legacy.py# AER 1911–1990（OpenAlex）
  fetch_repec_aer.py      # AER 1991–1998 摘要（RePEc）
  build_nber.py           # NBER 批量元数据
  fetch_arxiv.py          # arXiv 分类采集
  fix_mojibake.py         # 修复源数据中的双重编码
  build_index.py          # SQLite FTS5 索引
  render_toc.py           # 按期生成 Markdown 目录
  report.py               # 覆盖率报告
  search.py               # 命令行检索
schema.json               # 记录字段说明
manifest.json             # 各源同步统计
```

本地生成（已被 git 忽略，可随时重建）：

```
catalog/                  # 唯一事实来源：{group}/{journal}/{year}.jsonl
index/papers.sqlite       # FTS5 索引
toc/                      # Markdown 目录页
.cache/                   # 原始下载缓存
```

## 环境要求

- Python 3.10+
- 仅标准库，无第三方依赖
- SQLite 支持 FTS5（CPython 自带即可）

AER 1911–1990 回溯需要免费 OpenAlex key（`POST https://api.openalex.org/api-keys`，需邮箱验证），通过环境变量提供：

```bash
export OPENALEX_API_KEY=...
```

请勿将 key 提交到仓库。

## 快速开始

```bash
# 期刊（创刊至今年，含 OpenAlex 摘要补齐）
python scripts/fetch_crossref.py

# AER 2000 年前
python scripts/fetch_openalex_legacy.py   # 1911–1990 题录（需 OPENALEX_API_KEY）
python scripts/fetch_repec_aer.py         # 1991–1998 摘要

# 工作论文
python scripts/build_nber.py              # 首次运行下载约 55MB CSV
python scripts/fetch_arxiv.py

# 修复源数据编码问题，然后生成派生输出
python scripts/fix_mojibake.py
python scripts/build_index.py
python scripts/render_toc.py
python scripts/report.py

# 检索
python scripts/search.py "monetary policy" --journal qje,restud --from-year 2015
python scripts/search.py "tariff" --source nber --json
```

单本/单年调试：

```bash
python scripts/fetch_crossref.py --journals qje --from-year 2024 --to-year 2024 --dry-run
```

## 增量更新

各采集脚本按 DOI / 论文编号幂等覆盖，可重复运行：

```bash
python scripts/fetch_crossref.py --from-year 2025
python scripts/build_nber.py --refresh
python scripts/fetch_arxiv.py
python scripts/fix_mojibake.py
python scripts/build_index.py && python scripts/render_toc.py
```

采集脚本必须**串行执行**：它们都会读写 `manifest.json`，并发运行会互相覆盖统计。

## 记录格式

每条记录一行 JSON，字段定义见 `schema.json`。核心字段：

- `id`、`source`、`journal_key`、`journal`
- `title`、`authors`、`abstract`、`abstract_source`
- `year`、`volume`、`issue`、`pages`、`published_date`
- `doi`、`url`

## 已知限制

- **摘要覆盖随年代变化**：2000 年后基本齐全；2000 年前多为题录，因为数据源本身没有摘要。
- **过滤是启发式的**：短评与回复已从书评规则中豁免，但极少数评论或短评仍可能误判。
- **编码修复是尽力而为**：源数据存在双重编码；修复脚本处理可逆情况，并对源数据丢失字节的记录使用人工核对过的修正表。
- **arXiv 分页**：export API 拒绝深偏移，因此按年份切分查询。
- **数据权利**：摘要与元数据版权归各自权利人。本仓库不分发任何采集数据，使用者需自行遵守各数据源的使用条款。

## 许可证

代码采用 [MIT 许可证](LICENSE)，版权所有 (c) 2026 bear1271。

该许可仅覆盖本仓库的代码与文档；采集到的摘要与元数据版权仍归各自权利人所有。
